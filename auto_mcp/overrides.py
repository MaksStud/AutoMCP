import json
import logging
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from auto_mcp.tools import Tool, ToolRegistry

logger = logging.getLogger("auto_mcp")

ToolOverrides = dict[str, dict[str, Any]]


class OverridesError(ValueError):
    """The overrides file is missing, unreadable or has the wrong shape."""


def load_overrides(path: Path) -> ToolOverrides:
    """
    Read an overrides file.

    :param path: Path to the JSON file shaped ``{"tools": {<tool name>: {...}}}``.
    :returns: The ``tools`` mapping: tool name -> its override entry.
    :raises OverridesError: if the file is missing, is not valid JSON or has the wrong top-level shape.
    """
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise OverridesError(f"Cannot read overrides file {path}: {error}") from error

    tools = document.get("tools") if isinstance(document, dict) else None
    if not isinstance(tools, dict) or not _all_objects(tools.values()):
        raise OverridesError(f'Overrides file {path} must look like {{"tools": {{"<tool>": {{...}}}}}}')

    return tools


def _all_objects(values: Iterable[Any]) -> bool:
    """
    Check that every value is a JSON object.

    :param values: The values to check.
    :returns: ``True`` if all of them are dicts.
    """
    return all(isinstance(value, dict) for value in values)


def apply_overrides(registry: ToolRegistry, overrides: ToolOverrides) -> None:
    """
    Replace tool and parameter descriptions with the ones from the overrides.

    Entries that match nothing or have the wrong type are skipped with a warning.

    :param registry: The tools to update in place.
    :param overrides: Tool name -> ``{"description": str, "parameters": {dotted path: str}}``.
    """
    entries = overrides.items()

    for name, entry in entries:
        tool = registry.get(name)
        if tool is None:
            logger.warning("Override for unknown tool %s skipped", name)
            continue

        _apply_entry(tool, entry)


def _apply_entry(tool: Tool, entry: dict[str, Any]) -> None:
    """
    Apply the override entry of one tool.

    :param tool: The tool to update in place.
    :param entry: ``{"description": str, "parameters": {dotted path: str}}``; malformed parts are skipped with a warning.
    """
    if "description" in entry:
        if _is_text(entry["description"]):
            tool.description = entry["description"]
        else:
            logger.warning("Override for %s description skipped: it must be a non-empty string", tool.name)

    parameters = entry.get("parameters", {})
    if not isinstance(parameters, dict):
        logger.warning("Override parameters of %s skipped: they must be an object", tool.name)
        return

    descriptions = parameters.items()

    for path, text in descriptions:
        _set_parameter(tool.input_schema, path, text, f"{tool.name} parameter {path}")


def _set_parameter(schema: dict[str, Any], path: str, text: Any, label: str) -> None:
    """
    Set the description of the schema property addressed by a dotted path.

    :param schema: The tool's ``inputSchema``, updated in place.
    :param path: Property names joined by dots, e.g. ``body.name``; array schemas are entered through ``items``.
    :param text: The new description.
    :param label: What the override is for, used in warnings.
    """
    node: Any = schema
    parts = path.split(".")

    for part in parts:
        node = _child(node, part)

    if not isinstance(node, dict):
        logger.warning("Override for %s skipped: no such property", label)
    elif not _is_text(text):
        logger.warning("Override for %s skipped: it must be a non-empty string", label)
    else:
        node["description"] = text


def _child(node: Any, name: str) -> Any:
    """
    Find a property of a schema, looking through array ``items``.

    :param node: A schema (or anything a malformed spec put in its place).
    :param name: The property name.
    :returns: The property schema, or ``None`` if there is none.
    """
    if isinstance(node, dict) and "properties" not in node and "items" in node:
        node = node["items"]

    return node.get("properties", {}).get(name) if isinstance(node, dict) else None


def _is_text(value: Any) -> bool:
    """
    Check that a value can serve as a description.

    :param value: The candidate.
    :returns: ``True`` for a string with some non-blank content.
    """
    return isinstance(value, str) and bool(value.strip())
