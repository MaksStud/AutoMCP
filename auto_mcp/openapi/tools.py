from typing import Any

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, computed_field

from auto_mcp.constants import JSON_CONTENT_TYPE
from auto_mcp.openapi.access import Access
from auto_mcp.openapi.validation import ArgumentsValidator


class BaseTool(BaseModel):
    """MCP tool description as it is shown to the client in ``tools/list``."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    description: str = ""
    input_schema: dict[str, Any] = Field(alias="inputSchema")
    access: Access | None = Field(default=None, exclude=True)
    _validator: ArgumentsValidator = PrivateAttr()

    def model_post_init(self, __context: Any) -> None:
        """
        Compile the argument validator once the tool is built.

        :param __context: Pydantic's validation context; not used.
        """
        self._validator = ArgumentsValidator(self.input_schema)

    @property
    def level(self) -> Access:
        """
        How dangerous the tool is.

        :returns: The level that was set, or the most dangerous one if nothing is known.
        """
        return self.access or Access.DESTRUCTIVE

    @computed_field
    @property
    def annotations(self) -> dict[str, bool]:
        """
        Tell the client whether to ask the person before a call.

        :returns: The MCP hints for the level of the tool.
        """
        return {"readOnlyHint": self.level is Access.READ, "destructiveHint": self.level is Access.DESTRUCTIVE}

    def validate_arguments(self, arguments: Any) -> list[str]:
        """
        Check call arguments against this tool's ``inputSchema``.

        :param arguments: Argument values given by the LLM.
        :returns: One message per problem; empty if the arguments are valid.
        """
        return self._validator.validate(arguments)


class Tool(BaseTool):
    """A tool that stands for one API operation."""

    method: str = Field(exclude=True)
    path: str = Field(exclude=True)
    param_locations: dict[str, str] = Field(alias="paramLocations", exclude=True)
    body_content_type: str = Field(default=JSON_CONTENT_TYPE, alias="bodyContentType", exclude=True)
    response_schema: dict[str, Any] | None = Field(default=None, alias="responseSchema", exclude=True)
    # Set once an LLM or a person wrote the descriptions, so that regenerating the tools keeps them.
    described: bool = Field(default=False, exclude=True)

    @property
    def level(self) -> Access:
        """
        How dangerous the tool is.

        :returns: The level saved in the tools file, or the one its HTTP method implies.
        """
        return self.access or Access.of_method(self.method)


class ToolRegistry:
    """The only place where all tools are gathered: ``name`` -> tool."""

    def __init__(self) -> None:
        """Start with no tools."""
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        """
        Add a tool to the registry, replacing any tool with the same name.

        :param tool: The tool to register.
        """
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        """
        Find a tool by its name.

        :param name: The tool name.
        :returns: The tool, or ``None`` if it is not registered.
        """
        return self._tools.get(name)

    def list_tools(self) -> list[BaseTool]:
        """
        Return all registered tools.

        :returns: The tools in registration order.
        """
        return list(self._tools.values())

    def api_tools(self) -> list[Tool]:
        """
        Return the tools that stand for one API operation.

        :returns: The tools in registration order.
        """
        return [tool for tool in self._tools.values() if isinstance(tool, Tool)]
