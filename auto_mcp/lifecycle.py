from typing import Any

import httpx

from auto_mcp.api_client import api_client
from auto_mcp.constants import SERVER_NAME, VERSION
from auto_mcp.lifecycle_meta import Lifecycle
from auto_mcp.registry import registry
from auto_mcp.tools import tool_registry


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
        tool = tool_registry.get(name)
        if tool is None:
            return self._text_result(f"Unknown tool: {name}", is_error=True)

        try:
            response = api_client.call(tool, self.params.get("arguments", {}))
        except httpx.HTTPError as error:
            return self._text_result(f"API request failed: {error!r}", is_error=True)

        return self._text_result(response.text, is_error=response.is_error)

    def _text_result(self, text: str, is_error: bool) -> dict[str, Any]:
        return {"content": [{"type": "text", "text": text}], "isError": is_error}
