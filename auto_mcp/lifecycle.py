import logging
from typing import Any

import httpx

from auto_mcp.api_client import api_client
from auto_mcp.constants import SERVER_NAME, VERSION
from auto_mcp.lifecycle_meta import Lifecycle
from auto_mcp.registry import registry
from auto_mcp.tools import tool_registry

logger = logging.getLogger("auto_mcp")


@registry.register
class Initialize(Lifecycle):
    method = "initialize"

    def build_result(self) -> dict[str, Any]:
        return {
            "protocolVersion": self.params["protocolVersion"],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME, "version": VERSION},
        }


@registry.register
class Ping(Lifecycle):
    method = "ping"

    def build_result(self) -> dict[str, Any]:
        return {}



@registry.register
class ToolsList(Lifecycle):
    method = "tools/list"

    def build_result(self) -> dict[str, Any]:
        tools = tool_registry.list_tools()

        return {"tools": [tool.model_dump(by_alias=True) for tool in tools]}


@registry.register
class ToolsCall(Lifecycle):
    method = "tools/call"

    def build_result(self) -> dict[str, Any]:
        name = self.params["name"]
        arguments = self.params.get("arguments", {})
        logger.info("Tool call: %s %s", name, arguments)

        tool = tool_registry.get(name)
        if tool is None:
            logger.warning("Unknown tool: %s", name)
            return self._text_result(f"Unknown tool: {name}", is_error=True)

        try:
            response = api_client.call(tool, arguments)
        except httpx.HTTPError as error:
            logger.error("Tool %s failed: %r", name, error)
            return self._text_result(f"API request failed: {error!r}", is_error=True)

        logger.info("Tool %s returned HTTP %s", name, response.status_code)

        return self._text_result(response.text, is_error=response.is_error)

    def _text_result(self, text: str, is_error: bool) -> dict[str, Any]:
        return {"content": [{"type": "text", "text": text}], "isError": is_error}
