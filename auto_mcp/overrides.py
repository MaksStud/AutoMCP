import json
import logging
from pathlib import Path
from typing import Any

from auto_mcp.tools import ToolRegistry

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
    if not isinstance(tools, dict) or not all(isinstance(entry, dict) for entry in tools.values()):
        raise OverridesError(f'Overrides file {path} must look like {{"tools": {{"<tool>": {{...}}}}}}')

    return tools


def apply_overrides(registry: ToolRegistry, overrides: ToolOverrides) -> None:
    """
    Replace tool and parameter descriptions with the ones from the overrides.

    Entries that match nothing or have the wrong type are skipped with a warning.

    :param registry: The tools to update in place.
    :param overrides: Tool name -> ``{"description": str, "parameters": {dotted path: str}}``.
    """
    for name, entry in overrides.items():
        tool = registry.get(name)
        if tool is None:
            logger.warning("Override for unknown tool %s skipped", name)
            continue

        if "description" in entry:
            if isinstance(entry["description"], str):
                tool.description = entry["description"]
            else:
                logger.warning("Override for %s description skipped: description must be a string", name)
        for path, text in entry.get("parameters", {}).items():
            _set_parameter(tool.input_schema, path, text, f"{name} parameter {path}")


def _set_parameter(schema: dict[str, Any], path: str, text: Any, label: str) -> None:
    """
    Set the description of the schema property addressed by a dotted path.

    :param schema: The tool's ``inputSchema``, updated in place.
    :param path: Property names joined by dots, e.g. ``body.name``.
    :param text: The new description.
    :param label: What the override is for, used in warnings.
    """
    node: dict[str, Any] | None = schema
    for part in path.split("."):
        node = node.get("properties", {}).get(part) if node is not None else None
    if node is None:
        logger.warning("Override for %s skipped: no such property", label)
        return

    _set_text(node, "description", text, label)


def _set_text(target: dict[str, Any], key: str, text: Any, label: str) -> None:
    """
    Store ``text`` under ``key`` if it is a string.

    :param target: The dict to update.
    :param key: The key to set.
    :param text: The candidate value.
    :param label: What the override is for, used in warnings.
    """
    if not isinstance(text, str):
        logger.warning("Override for %s skipped: description must be a string", label)
        return

    target[key] = text
