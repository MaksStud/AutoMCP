import logging
from typing import Any

import httpx

from auto_mcp.constants import API_REQUEST_FAILED, INVALID_ARGUMENTS, TOOL_CRASHED, UNKNOWN_TOOL, VERSION
from auto_mcp.multi_step.executor import MultiStepExecutor
from auto_mcp.multi_step.tool import MultiStepTool
from auto_mcp.protocol.step import Lifecycle
from auto_mcp.openapi.tools import BaseTool, Tool

logger = logging.getLogger("auto_mcp")


class Initialize(Lifecycle):
    """``initialize``: agree on the protocol version and announce the server and its capabilities."""

    method = "initialize"

    async def build_result(self) -> dict[str, Any]:
        """
        Answer the client's ``initialize``.

        :returns: The protocol version the client asked for, the ``tools`` capability and the server name and version.
        """
        return {
            "protocolVersion": self.params["protocolVersion"],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": self.context.name, "version": VERSION},
        }


class Ping(Lifecycle):
    """``ping``: tell the client the server is alive."""

    method = "ping"

    async def build_result(self) -> dict[str, Any]:
        """
        Answer a ``ping``.

        :returns: An empty result, as MCP requires.
        """
        return {}


class ToolsList(Lifecycle):
    """``tools/list``: show the client every tool."""

    method = "tools/list"

    async def build_result(self) -> dict[str, Any]:
        """
        List the tools.

        :returns: ``tools`` with the name, description and input schema of each tool.
        """
        tools = self.context.tools.list_tools()

        return {"tools": [tool.model_dump(by_alias=True) for tool in tools]}


class ToolsCall(Lifecycle):
    """``tools/call``: run one tool, or the steps of a multi-step tool, against the API."""

    method = "tools/call"

    async def build_result(self) -> dict[str, Any]:
        """
        Validate the arguments of a tool call and run it against the API.

        :returns: The MCP tool result; ``isError`` is true if the tool is unknown, the arguments
            are invalid or the API call failed.
        """
        name = self.params["name"]
        arguments = self.params.get("arguments", {})
        logger.info("Tool call: %s %s", name, arguments)

        tool = self.context.tools.get(name)
        if tool is None:
            return self._unknown_tool(name)

        try:
            return await self._run(tool, arguments)
        except Exception as error:  # one broken tool must not stop the server
            logger.exception("Tool %s crashed", name)
            return self._text_result(TOOL_CRASHED.format(name=name, error=error), is_error=True)

    async def _run(self, tool: BaseTool, arguments: Any) -> dict[str, Any]:
        """
        Validate the arguments and run a tool.

        :param tool: The tool.
        :param arguments: The arguments as the client sent them.
        :returns: The MCP tool result.
        """
        problems = tool.validate_arguments(arguments)
        if problems:
            return self._invalid_arguments(tool.name, problems)

        if isinstance(tool, MultiStepTool):
            executor = MultiStepExecutor(self.context.tools, self.context.api_client)
            text, is_error = await executor.run(tool, arguments)
            return self._text_result(text, is_error)

        return await self._call_api(tool, arguments)

    def _unknown_tool(self, name: str) -> dict[str, Any]:
        """
        Build the error result for a tool that is not registered.

        :param name: The requested tool name.
        :returns: An error tool result naming the unknown tool.
        """
        logger.warning("Unknown tool: %s", name)

        return self._text_result(UNKNOWN_TOOL.format(name=name), is_error=True)

    def _invalid_arguments(self, name: str, problems: list[str]) -> dict[str, Any]:
        """
        Build the error result for arguments that do not match the tool's schema.

        :param name: The called tool name.
        :param problems: The validation messages, one per problem.
        :returns: An error tool result listing every problem.
        """
        logger.warning("Invalid arguments for %s: %s", name, problems)
        details = "\n".join(problems)

        return self._text_result(f"{INVALID_ARGUMENTS}\n{details}", is_error=True)

    async def _call_api(self, tool: Tool, arguments: dict[str, Any]) -> dict[str, Any]:
        """
        Call the API for a tool and wrap the response.

        :param tool: The tool whose operation is called.
        :param arguments: Already validated argument values.
        :returns: A tool result with the response body; an error result if the request failed or
            the API answered with an error status.
        """
        try:
            response = await self.context.api_client.call(tool, arguments)
        except httpx.HTTPError as error:
            logger.error("Tool %s failed: %r", tool.name, error)
            return self._text_result(f"{API_REQUEST_FAILED} {error!r}", is_error=True)

        logger.info("Tool %s returned HTTP %s", tool.name, response.status_code)

        return self._text_result(response.text, is_error=response.is_error)

    def _text_result(self, text: str, is_error: bool) -> dict[str, Any]:
        """
        Wrap a text in the MCP tool result format.

        :param text: The text shown to the model.
        :param is_error: Whether the text describes a failure.
        :returns: A tool result with a single text content item.
        """
        return {"content": [{"type": "text", "text": text}], "isError": is_error}


STEPS: tuple[type[Lifecycle], ...] = (Initialize, Ping, ToolsList, ToolsCall)
