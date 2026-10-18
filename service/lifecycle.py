from typing import Any

from core.config import settings
from service.lifecycle_meta import Lifecycle
from service.registry import registry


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
