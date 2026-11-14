from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Tool(BaseModel):
    """MCP tool description as it is shown to the client in ``tools/list``."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    description: str = ""
    input_schema: dict[str, Any] = Field(alias="inputSchema")


class ToolRegistry:
    """The only place where all tools are gathered: ``name`` -> tool."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """
        Add a tool to the registry, replacing any tool with the same name.

        :param tool: The tool to register.
        """
        self._tools[tool.name] = tool

    def list_tools(self) -> list[Tool]:
        """
        Return all registered tools.

        :returns: The tools in registration order.
        """
        return list(self._tools.values())


tool_registry = ToolRegistry()
