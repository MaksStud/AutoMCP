import json
import os
from pathlib import Path
from typing import Any

from jsonschema import SchemaError
from pydantic import ValidationError

from auto_mcp.constants import (
    TOOLS_FILE_BAD_TOOL,
    TOOLS_FILE_DUPLICATE,
    TOOLS_FILE_NO_TOOLS,
    TOOLS_FILE_NOT_SAVED,
    TOOLS_FILE_UNREADABLE,
    TOOLS_FILE_WRONG_SHAPE,
)
from auto_mcp.openapi.tools import Tool


class ToolsFileError(ValueError):
    """The tools file is missing, unreadable or has the wrong shape."""


class ToolsFile:
    """The JSON file the server reads: ``tools``, ``multi_step_tools`` and ``prompts``."""

    def __init__(self, path: Path) -> None:
        """
        :param path: Path to the file; it may not exist yet.
        """
        self._path = path

    def has_tools(self) -> bool:
        """
        Check whether ``tools`` was generated.

        :returns: ``False`` if there is no file or it has no ``tools``.
        :raises ToolsFileError: if the file is there but unusable.
        """
        return "tools" in self._read()

    def read_tools(self) -> list[Tool]:
        """
        Read the tools that stand for API operations.

        :returns: The tools in file order.
        :raises ToolsFileError: if ``tools`` was not generated yet, or the file or one of its tools is unusable.
        """
        document = self._read()
        if "tools" not in document:
            raise ToolsFileError(TOOLS_FILE_NO_TOOLS.format(path=self._path))

        tools = [self._parse(entry) for entry in document["tools"]]
        names = [tool.name for tool in tools]
        repeated = sorted({name for name in names if names.count(name) > 1})
        if repeated:
            raise ToolsFileError(TOOLS_FILE_DUPLICATE.format(path=self._path, names=", ".join(repeated)))

        return tools

    def read_recipes(self) -> list[Any]:
        """
        Read the multi-step tools as they are written, without checking each of them.

        :returns: The entries of ``multi_step_tools``; empty if there are none.
        :raises ToolsFileError: if the file is unusable.
        """
        return self._read().get("multi_step_tools", [])

    def write_tools(self, tools: list[Tool]) -> None:
        """
        Replace ``tools`` and keep the rest of the file.

        :param tools: The tools to save.
        :raises ToolsFileError: if the file is there but unusable.
        """
        entries = [self.entry(tool) for tool in tools]

        self._write({"multi_step_tools": [], **self._read(), "tools": entries})

    def write_recipes(self, recipes: list[Any]) -> None:
        """
        Replace ``multi_step_tools`` and keep the rest of the file.

        :param recipes: The entries to save.
        :raises ToolsFileError: if the file is there but unusable.
        """
        self._write({**self._read(), "multi_step_tools": recipes})

    def read_prompts(self) -> list[Any]:
        """
        Read the prompts as they are written, without checking each of them.

        :returns: The entries of ``prompts``; empty if there are none.
        :raises ToolsFileError: if the file is unusable.
        """
        return self._read().get("prompts", [])

    def write_prompts(self, prompts: list[Any]) -> None:
        """
        Replace ``prompts`` and keep the rest of the file.

        :param prompts: The entries to save.
        :raises ToolsFileError: if the file is there but unusable.
        """
        self._write({**self._read(), "prompts": prompts})

    @staticmethod
    def entry(tool: Tool) -> dict[str, Any]:
        """
        Turn a tool into its entry in the file.

        :param tool: The tool.
        :returns: Everything needed to show and call the tool; ``described`` and ``access`` only if they are set.
        """
        entry = {
            "name": tool.name,
            "description": tool.description,
            "inputSchema": tool.input_schema,
            "method": tool.method,
            "path": tool.path,
            "paramLocations": tool.param_locations,
            "bodyContentType": tool.body_content_type,
            "responseSchema": tool.response_schema,
        }

        if tool.described:
            entry["described"] = True
        if tool.access is not None:
            entry["access"] = tool.access.value

        return entry

    def _parse(self, entry: Any) -> Tool:
        """
        Build a tool from its entry.

        :param entry: An item of ``tools``.
        :returns: The tool.
        :raises ToolsFileError: if a field is missing or wrong.
        """
        try:
            return Tool.model_validate(entry)
        except (ValidationError, SchemaError) as error:
            raise ToolsFileError(TOOLS_FILE_BAD_TOOL.format(path=self._path, error=error)) from error

    def _read(self) -> dict[str, Any]:
        """
        Read the file and check its top-level shape.

        :returns: The document; empty if there is no file.
        :raises ToolsFileError: if the file is not valid JSON or has the wrong shape.
        """
        if not self._path.exists():
            return {}
        try:
            document = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ToolsFileError(TOOLS_FILE_UNREADABLE.format(path=self._path, error=error)) from error

        if not isinstance(document, dict) or not self._has_lists(document):
            raise ToolsFileError(TOOLS_FILE_WRONG_SHAPE.format(path=self._path))

        return document

    def _has_lists(self, document: dict[str, Any]) -> bool:
        """
        Check that the known keys, where present, hold a list.

        :param document: The content of the file.
        :returns: ``True`` if the shape is right.
        """
        return all(isinstance(document.get(key, []), list) for key in ("tools", "multi_step_tools", "prompts"))

    def _write(self, document: dict[str, Any]) -> None:
        """
        Save the file; the old content stays until the new one is completely written.

        :param document: Its new content.
        :raises ToolsFileError: if the content cannot be encoded or written.
        """
        draft = self._path.with_name(f"{self._path.name}.tmp")
        text = json.dumps(document, ensure_ascii=False, indent=2) + "\n"

        try:
            draft.write_bytes(text.encode("utf-8"))
            os.replace(draft, self._path)
        except (OSError, ValueError) as error:
            draft.unlink(missing_ok=True)
            raise ToolsFileError(TOOLS_FILE_NOT_SAVED.format(path=self._path, error=error)) from error
