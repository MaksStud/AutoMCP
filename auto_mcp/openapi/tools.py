from typing import Any

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

from auto_mcp.constants import JSON_CONTENT_TYPE
from auto_mcp.openapi.validation import ArgumentsValidator


class Tool(BaseModel):
    """MCP tool description as it is shown to the client in ``tools/list``."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    description: str = ""
    input_schema: dict[str, Any] = Field(alias="inputSchema")
    method: str = Field(exclude=True)
    path: str = Field(exclude=True)
    param_locations: dict[str, str] = Field(exclude=True)
    body_content_type: str = Field(default=JSON_CONTENT_TYPE, exclude=True)
    _validator: ArgumentsValidator = PrivateAttr()

    def model_post_init(self, __context: Any) -> None:
        """
        Compile the argument validator once the tool is built.

        :param __context: Pydantic's validation context; not used.
        """
        self._validator = ArgumentsValidator(self.input_schema)

    def validate_arguments(self, arguments: Any) -> list[str]:
        """
        Check call arguments against this tool's ``inputSchema``.

        :param arguments: Argument values given by the LLM.
        :returns: One message per problem; empty if the arguments are valid.
        """
        return self._validator.validate(arguments)


class ToolRegistry:
    """The only place where all tools are gathered: ``name`` -> tool."""

    def __init__(self) -> None:
        """Start with no tools."""
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """
        Add a tool to the registry, replacing any tool with the same name.

        :param tool: The tool to register.
        """
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        """
        Find a tool by its name.

        :param name: The tool name.
        :returns: The tool, or ``None`` if it is not registered.
        """
        return self._tools.get(name)

    def list_tools(self) -> list[Tool]:
        """
        Return all registered tools.

        :returns: The tools in registration order.
        """
        return list(self._tools.values())
