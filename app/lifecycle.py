from typing import Any

from core.config import settings
from app.lifecycle_meta import Lifecycle
from app.api_client import api_client
from app.registry import registry
from app.tools import tool_registry


@registry.register
class Initialize(Lifecycle):
    method = "initialize"

    def build_result(self) -> dict[str, Any]:
        return {
            "protocolVersion": self.params["protocolVersion"],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "my-server", "version": settings.version},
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
            return {"content": [{"type": "text", "text": f"Unknown tool: {name}"}], "isError": True}

        response = api_client.call(tool, self.params.get("arguments", {}))

        return {
            "content": [{"type": "text", "text": response.text}],
            "isError": response.is_error,
        }
