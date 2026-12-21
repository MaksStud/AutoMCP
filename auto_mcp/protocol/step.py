from abc import ABC, abstractmethod
from typing import Any

from auto_mcp.protocol.context import ServerContext


class Lifecycle(ABC):
    """The basic MCP step: it defines its own ``method`` and constructs its own ``result``."""

    method: str

    def __init__(self, request: dict[str, Any], context: ServerContext) -> None:
        """
        :param request: The JSON-RPC request this step answers.
        :param context: The shared state of the server.
        """
        self.context: ServerContext = context
        self.id: int | str = request["id"]
        self.params: dict[str, Any] = request.get("params", {})

    @abstractmethod
    async def build_result(self) -> dict[str, Any]:
        """Return the unique result of this step."""

    async def to_dict(self) -> dict[str, Any]:
        """
        Wrap the result in a JSON-RPC envelope.

        :returns: A ready-made reply for the client.
        """
        return {"jsonrpc": "2.0", "id": self.id, "result": await self.build_result()}
