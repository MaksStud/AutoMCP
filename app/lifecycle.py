from typing import Any

from core.config import settings
from app.lifecycle_meta import Lifecycle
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
