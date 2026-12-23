import json
from typing import Any

from pydantic import BaseModel, Field

from auto_mcp.constants import (
    DRAFT_ARGUMENT_HELP,
    DRAFT_BAD_PATH,
    DRAFT_INPUT_ARGUMENT_HELP,
    DRAFT_OUTPUT_HELP,
    DRAFT_UNKNOWN_INPUT,
    DRAFT_VALUE_HELP,
    TASK_NEEDS_HELP,
    TASK_REASON_HELP,
)
from auto_mcp.openapi.tools import Tool


class InputDraft(BaseModel):
    """An input of a multi-step tool, described by the tool argument it is like."""

    name: str
    tool: str
    argument: str = Field(description=DRAFT_INPUT_ARGUMENT_HELP)
    required: bool


class ArgumentDraft(BaseModel):
    """One argument of a step."""

    path: str = Field(description=DRAFT_ARGUMENT_HELP)
    value: str = Field(description=DRAFT_VALUE_HELP)


class StepDraft(BaseModel):
    """One API call."""

    id: str
    tool: str
    arguments: list[ArgumentDraft] = Field(default_factory=list)


class OutputDraft(BaseModel):
    """One field of the result."""

    name: str
    value: str = Field(description=DRAFT_VALUE_HELP)


class RecipeDraft(BaseModel):
    """A multi-step tool as the model writes it: flat lists, because free-form objects are poorly supported by providers."""

    name: str
    description: str
    inputs: list[InputDraft] = Field(default_factory=list)
    steps: list[StepDraft]
    output: list[OutputDraft] = Field(default_factory=list, description=DRAFT_OUTPUT_HELP)


class RecipeDrafts(BaseModel):
    """The answer of the model when it offers tools itself."""

    tools: list[RecipeDraft]


class TaskAnswer(BaseModel):
    """The answer of the model to one task of the user."""

    tool: RecipeDraft | None = None
    reason: str = Field(default="", description=TASK_REASON_HELP)
    needs: list[str] = Field(default_factory=list, description=TASK_NEEDS_HELP)


class RecipeAssembler:
    """Turns the model's drafts into entries of ``multi_step_tools``."""

    def __init__(self, tools: list[Tool]) -> None:
        """
        :param tools: The API tools whose schemas the drafts refer to.
        """
        self._tools = {tool.name: tool for tool in tools}

    def assemble(self, draft: RecipeDraft) -> dict[str, Any]:
        """
        Build one entry; whether it can run is checked separately.

        :param draft: The model's draft.
        :returns: The entry.
        :raises ValueError: if an input is copied from an unknown argument, or an argument path leads through a plain value.
        """
        properties = {item.name: self._input_schema(item) for item in draft.inputs}
        required = [item.name for item in draft.inputs if item.required]
        entry = {
            "name": draft.name,
            "description": draft.description,
            "inputSchema": {"type": "object", "properties": properties, "required": required},
            "steps": [{"id": step.id, "tool": step.tool, "arguments": self._arguments(step)} for step in draft.steps],
        }
        output = {item.name: self._value(item.value, None) for item in draft.output}

        return {**entry, "output": output} if output else entry

    def _input_schema(self, item: InputDraft) -> dict[str, Any]:
        """
        Copy the schema of the argument an input is like.

        :param item: The input.
        :returns: The schema.
        :raises ValueError: if there is no such argument.
        """
        schema = self._argument_schema(item.tool, item.argument)
        if schema is None:
            raise ValueError(DRAFT_UNKNOWN_INPUT.format(name=item.name, tool=item.tool, argument=item.argument))

        return schema

    def _arguments(self, step: StepDraft) -> dict[str, Any]:
        """
        Build the arguments of a step from its dotted paths.

        :param step: The step.
        :returns: The arguments, nested where the paths are.
        :raises ValueError: if a path leads through a plain value.
        """
        arguments: dict[str, Any] = {}

        for argument in step.arguments:
            *parents, name = argument.path.split(".")
            node = arguments
            for parent in parents:
                node = node.setdefault(parent, {})
                if not isinstance(node, dict):
                    raise ValueError(DRAFT_BAD_PATH.format(id=step.id, path=argument.path))
            node[name] = self._value(argument.value, self._argument_schema(step.tool, argument.path))

        return arguments

    def _argument_schema(self, tool_name: str, path: str) -> dict[str, Any] | None:
        """
        Find the schema of a tool argument.

        :param tool_name: The tool.
        :param path: The argument, with dots for fields inside it.
        :returns: The schema, or ``None`` if there is no such tool or argument.
        """
        tool = self._tools.get(tool_name)
        schema: Any = tool.input_schema if tool is not None else None
        parts = path.split(".")

        for part in parts:
            schema = schema.get("properties", {}).get(part) if isinstance(schema, dict) else None

        return schema if isinstance(schema, dict) else None

    def _value(self, text: str, schema: dict[str, Any] | None) -> Any:
        """
        Read a value written by the model.

        :param text: A reference or a literal.
        :param schema: The schema of the argument, if it is known.
        :returns: The reference as it is; a JSON literal as its value, unless the argument needs a string; other text unchanged.
        """
        if text.startswith("$"):
            return text
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            return text

        needs_text = schema is not None and schema.get("type") == "string"

        return text if needs_text and not isinstance(value, str) else value
