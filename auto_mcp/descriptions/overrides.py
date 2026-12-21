import json
import logging
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from auto_mcp.constants import (
    OVERRIDE_DESCRIPTION_NOT_TEXT,
    OVERRIDE_NO_SUCH_PROPERTY,
    OVERRIDE_NOT_TEXT,
    OVERRIDE_PARAMETERS_NOT_OBJECT,
    OVERRIDE_UNKNOWN_TOOL,
    OVERRIDES_UNREADABLE,
    OVERRIDES_WRONG_SHAPE,
)
from auto_mcp.openapi.tools import Tool, ToolRegistry

logger = logging.getLogger("auto_mcp")

ToolOverrides = dict[str, dict[str, Any]]


class OverridesError(ValueError):
    """The overrides file is missing, unreadable or has the wrong shape."""


class DescriptionOverrides:
    """Reads the descriptions file and puts its texts into the tools."""

    def load(self, path: Path) -> ToolOverrides:
        """
        Read an overrides file.

        :param path: Path to the JSON file shaped ``{"tools": {<tool name>: {...}}}``.
        :returns: The ``tools`` mapping: tool name -> its override entry.
        :raises OverridesError: if the file is missing, is not valid JSON or has the wrong top-level shape.
        """
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise OverridesError(OVERRIDES_UNREADABLE.format(path=path, error=error)) from error

        tools = document.get("tools") if isinstance(document, dict) else None
        if not isinstance(tools, dict) or not self._all_objects(tools.values()):
            raise OverridesError(OVERRIDES_WRONG_SHAPE.format(path=path))

        return tools

    def apply(self, registry: ToolRegistry, overrides: ToolOverrides) -> list[str]:
        """
        Replace tool and parameter descriptions with the ones from the overrides.

        Entries that match nothing or have the wrong type are skipped with a warning.

        :param registry: The tools to update in place.
        :param overrides: Tool name -> ``{"description": str, "parameters": {dotted path: str}}``.
        :returns: One message per skipped entry; empty if everything applied.
        """
        problems: list[str] = []
        entries = overrides.items()

        for name, entry in entries:
            tool = registry.get(name)
            if tool is None:
                problems.append(OVERRIDE_UNKNOWN_TOOL.format(name=name))
            else:
                problems.extend(self._apply_entry(tool, entry))

        for problem in problems:
            logger.warning(problem)

        return problems

    def _all_objects(self, values: Iterable[Any]) -> bool:
        """
        Check that every value is a JSON object.

        :param values: The values to check.
        :returns: ``True`` if all of them are dicts.
        """
        return all(isinstance(value, dict) for value in values)

    def _apply_entry(self, tool: Tool, entry: dict[str, Any]) -> list[str]:
        """
        Apply the override entry of one tool.

        :param tool: The tool to update in place.
        :param entry: ``{"description": str, "parameters": {dotted path: str}}``.
        :returns: One message per malformed part that was skipped.
        """
        problems: list[str] = []

        if "description" in entry:
            if self._is_text(entry["description"]):
                tool.description = entry["description"]
            else:
                problems.append(OVERRIDE_DESCRIPTION_NOT_TEXT.format(name=tool.name))

        parameters = entry.get("parameters", {})
        if not isinstance(parameters, dict):
            return [*problems, OVERRIDE_PARAMETERS_NOT_OBJECT.format(name=tool.name)]

        descriptions = parameters.items()

        for path, text in descriptions:
            problem = self._set_parameter(tool.input_schema, path, text, f"{tool.name} parameter {path}")
            if problem is not None:
                problems.append(problem)

        return problems

    def _set_parameter(self, schema: dict[str, Any], path: str, text: Any, label: str) -> str | None:
        """
        Set the description of the schema property addressed by a dotted path.

        :param schema: The tool's ``inputSchema``, updated in place.
        :param path: Property names joined by dots, e.g. ``body.name``; array schemas are entered through ``items``.
        :param text: The new description.
        :param label: What the override is for, used in the message.
        :returns: Why the override was skipped, or ``None`` if it was applied.
        """
        node: Any = schema
        parts = path.split(".")

        for part in parts:
            node = self._child(node, part)

        if not isinstance(node, dict):
            return OVERRIDE_NO_SUCH_PROPERTY.format(label=label)
        if not self._is_text(text):
            return OVERRIDE_NOT_TEXT.format(label=label)

        node["description"] = text

        return None

    def _child(self, node: Any, name: str) -> Any:
        """
        Find a property of a schema, looking through array ``items`` (named explicitly or not).

        :param node: A schema (or anything a malformed spec put in its place).
        :param name: The property name.
        :returns: The property schema, or ``None`` if there is none.
        """
        if not isinstance(node, dict):
            return None
        if name == "items" and "items" in node:
            return node["items"]
        if "properties" not in node and "items" in node:
            node = node["items"]

        return node.get("properties", {}).get(name) if isinstance(node, dict) else None

    def _is_text(self, value: Any) -> bool:
        """
        Check that a value can serve as a description.

        :param value: The candidate.
        :returns: ``True`` for a string with some non-blank content.
        """
        return isinstance(value, str) and bool(value.strip())
