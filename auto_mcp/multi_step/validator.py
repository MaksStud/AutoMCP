from typing import Any

from jsonschema import SchemaError
from pydantic import ValidationError
from referencing import Registry, Resource
from referencing.exceptions import Unresolvable
from referencing.jsonschema import DRAFT202012

from auto_mcp.constants import (
    RECIPE_ARGUMENT_MAY_BE_MISSING,
    RECIPE_BAD_REFERENCE,
    RECIPE_BAD_SCHEMA_REF,
    RECIPE_INPUT_NOT_OBJECT,
    RECIPE_MISSING_ARGUMENT,
    RECIPE_NAME_TAKEN,
    RECIPE_NOT_OBJECT,
    RECIPE_PROBLEM,
    RECIPE_REPEATED_STEP,
    RECIPE_UNKNOWN_ARGUMENT,
    RECIPE_UNKNOWN_TOOL,
)
from auto_mcp.multi_step.references import INPUT, Reference, References
from auto_mcp.multi_step.tool import MultiStepTool, Step
from auto_mcp.openapi.access import Access
from auto_mcp.openapi.tools import Tool


class RecipeValidator:
    """Checks that a multi-step tool can run with the API tools there are."""

    def __init__(self, tools: list[Tool]) -> None:
        """
        :param tools: The API tools the steps may use.
        """
        self._tools = {tool.name: tool for tool in tools}
        self._references = References()

    def validate_all(self, entries: list[Any]) -> tuple[list[MultiStepTool], list[str]]:
        """
        Check the entries of ``multi_step_tools`` one by one.

        :param entries: The entries as they are written in the file.
        :returns: The tools that can run, and one message per problem of the others.
        """
        tools: list[MultiStepTool] = []
        problems: list[str] = []

        for entry in entries:
            taken = {tool.name for tool in tools}
            try:
                tool, entry_problems = self.validate(entry, taken)
            except Exception as error:  # one broken recipe must not stop the server
                tool, entry_problems = None, [RECIPE_PROBLEM.format(name=entry.get("name"), problem=repr(error))]
            problems.extend(entry_problems)
            if tool is not None:
                tools.append(tool)

        return tools, problems

    def validate(self, entry: Any, taken: set[str]) -> tuple[MultiStepTool | None, list[str]]:
        """
        Check one entry of ``multi_step_tools``.

        :param entry: The entry as it is written in the file.
        :param taken: Names that other multi-step tools already have.
        :returns: The tool and no problems, or ``None`` and one message per problem.
        """
        name = entry.get("name") if isinstance(entry, dict) else None
        if not isinstance(entry, dict):
            return None, [RECIPE_PROBLEM.format(name=name, problem=RECIPE_NOT_OBJECT)]

        try:
            tool = MultiStepTool.model_validate(entry)
        except (ValidationError, SchemaError) as error:
            return None, [RECIPE_PROBLEM.format(name=name, problem=error)]

        problems = [RECIPE_PROBLEM.format(name=name, problem=problem) for problem in self._problems(tool, taken)]

        if problems:
            return None, problems
        tool.access = Access.strictest([self._tools[step.tool].level for step in tool.steps])

        return tool, []

    def _problems(self, tool: MultiStepTool, taken: set[str]) -> list[str]:
        """
        Check a well-formed multi-step tool.

        :param tool: The tool.
        :param taken: Names that other multi-step tools already have.
        :returns: One message per problem.
        """
        problems = [RECIPE_NAME_TAKEN] if tool.name in taken or tool.name in self._tools else []
        if tool.input_schema.get("type") != "object":
            return [*problems, RECIPE_INPUT_NOT_OBJECT]
        problems.extend(self._schema_ref_problems(tool.input_schema))
        schemas: dict[str, Any] = {INPUT: tool.input_schema}

        for step in tool.steps:
            if step.id in schemas:
                problems.append(RECIPE_REPEATED_STEP.format(id=step.id))
            problems.extend(self._step_problems(step, schemas))
            used = self._tools.get(step.tool)
            schemas[step.id] = used.response_schema if used is not None else None

        return [*problems, *self._reference_problems(tool.output, schemas)]

    def _step_problems(self, step: Step, schemas: dict[str, Any]) -> list[str]:
        """
        Check one step.

        :param step: The step.
        :param schemas: ``input`` and the ids of the earlier steps -> the schema of their value.
        :returns: One message per problem.
        """
        problems = self._reference_problems(step.arguments, schemas)
        used = self._tools.get(step.tool)
        if used is None:
            return [*problems, RECIPE_UNKNOWN_TOOL.format(id=step.id, tool=step.tool)]

        known = used.input_schema.get("properties", {})
        problems.extend(RECIPE_UNKNOWN_ARGUMENT.format(id=step.id, argument=name) for name in step.arguments if name not in known)

        return [*problems, *self._required_problems(step.id, step.arguments, used.input_schema, schemas[INPUT])]

    def _required_problems(self, step_id: str, value: Any, schema: Any, input_schema: dict[str, Any], path: str = "") -> list[str]:
        """
        Find required fields that a literal object lacks or may lack, at any depth.

        :param step_id: The step the value belongs to.
        :param value: The arguments of the step, or a part of them.
        :param schema: The schema of the value.
        :param input_schema: The input schema of the multi-step tool.
        :param path: Where the value is in the arguments, ending with a dot; empty for the arguments themselves.
        :returns: One message per field.
        """
        if not isinstance(schema, dict):
            return []
        if isinstance(value, list):
            children = [(str(index), item, schema.get("items")) for index, item in enumerate(value)]
        elif isinstance(value, dict):
            children = [(name, item, schema.get("properties", {}).get(name)) for name, item in value.items()]
        else:
            return []

        required = schema.get("required", []) if isinstance(value, dict) else []
        missing = [name for name in required if name not in value]
        uncertain = [name for name in required if self._is_optional_input(value.get(name), input_schema)]
        problems = [RECIPE_MISSING_ARGUMENT.format(id=step_id, argument=f"{path}{name}") for name in missing]
        problems.extend(RECIPE_ARGUMENT_MAY_BE_MISSING.format(id=step_id, argument=f"{path}{name}") for name in uncertain)

        for name, item, child_schema in children:
            problems.extend(self._required_problems(step_id, item, child_schema, input_schema, f"{path}{name}."))

        return problems

    def _schema_ref_problems(self, schema: dict[str, Any]) -> list[str]:
        """
        Find the ``$ref`` of an input schema that lead nowhere.

        :param schema: The input schema of a multi-step tool.
        :returns: One message per reference.
        """
        resource = Resource(contents=schema, specification=DRAFT202012)
        resolver = Registry().with_resource("", resource).resolver()
        problems: list[str] = []

        for ref in self._schema_refs(schema):
            try:
                resolver.lookup(ref)
            except Unresolvable:
                problems.append(RECIPE_BAD_SCHEMA_REF.format(ref=ref))

        return problems

    def _schema_refs(self, node: Any) -> list[str]:
        """
        List every ``$ref`` of a schema.

        :param node: The schema or a part of it.
        :returns: The references, at any depth.
        """
        if isinstance(node, list):
            return [ref for item in node for ref in self._schema_refs(item)]
        if not isinstance(node, dict):
            return []

        own = [node["$ref"]] if isinstance(node.get("$ref"), str) else []

        return [*own, *self._schema_refs(list(node.values()))]

    def _is_optional_input(self, value: Any, input_schema: dict[str, Any]) -> bool:
        """
        Check whether an argument disappears when the agent leaves an input, or a field on the way to it, out.

        :param value: The argument in the recipe.
        :param input_schema: The input schema of the multi-step tool.
        :returns: ``True`` for a reference to an existing input that may be left out.
        """
        reference = self._references.parse(value)
        if reference is None or reference.source != INPUT:
            return False

        schema: Any = input_schema
        for name in reference.path:
            if not isinstance(schema, dict) or name not in schema.get("properties", {}):
                return False
            if name not in schema.get("required", []):
                return True
            schema = schema["properties"][name]

        return False

    def _reference_problems(self, template: Any, schemas: dict[str, Any]) -> list[str]:
        """
        Check the references of a template.

        :param template: The arguments of a step or the output.
        :param schemas: ``input`` and the ids of the finished steps -> the schema of their value.
        :returns: One message per reference that points nowhere.
        """
        references = self._references.find(template)

        return [RECIPE_BAD_REFERENCE.format(reference=reference) for reference in references if not self._points_somewhere(reference, schemas)]

    def _points_somewhere(self, reference: Reference, schemas: dict[str, Any]) -> bool:
        """
        Check a reference as far as the schemas allow.

        :param reference: The reference.
        :param schemas: ``input`` and the ids of the finished steps -> the schema of their value.
        :returns: ``False`` if the value cannot be there.
        """
        if reference.source not in schemas:
            return False
        if reference.source == INPUT and (not reference.path or reference.path[0] not in schemas[INPUT].get("properties", {})):
            return False

        schema = schemas[reference.source]
        for part in reference.path:
            if not self._is_complete(schema):
                return True
            schema = self._child(schema, part)
            if schema is None:
                return False

        return True

    def _is_complete(self, schema: Any) -> bool:
        """
        Check whether a schema tells every value there can be.

        :param schema: A schema, or ``None`` if it is unknown.
        :returns: ``False`` if a path into it cannot be checked.
        """
        if not isinstance(schema, dict) or schema.get("additionalProperties"):
            return False
        if any(key in schema for key in ("allOf", "anyOf", "oneOf")):
            return False

        if "properties" in schema:
            return isinstance(schema["properties"], dict)

        return isinstance(schema.get("type"), str) and schema["type"] != "object"

    def _child(self, schema: dict[str, Any], part: str) -> Any:
        """
        Go one step down a complete schema.

        :param schema: The schema.
        :param part: A property name or a list index.
        :returns: The schema of the child, or ``None`` if there is no such child.
        """
        if "properties" in schema:
            return schema["properties"].get(part)

        is_list = schema["type"] == "array" and part.isdecimal()

        return schema.get("items", {}) if is_list else None
