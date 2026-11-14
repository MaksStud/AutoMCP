from abc import ABC, abstractmethod
from typing import Any


class Lifecycle(ABC):
    """The basic MCP step: it defines its own ``method`` and constructs its own ``result``."""

    method: str

    def __init__(self, request: dict[str, Any]) -> None:
        self.id: int | str = request["id"]
        self.params: dict[str, Any] = request.get("params", {})

    @abstractmethod
    def build_result(self) -> dict[str, Any]:
        """Return the unique result of this step."""

    def to_dict(self) -> dict[str, Any]:
        """
        Wrap the result in a JSON-RPC envelope.

        :returns: A ready-made reply for the client.
        """
        return {"jsonrpc": "2.0", "id": self.id, "result": self.build_result()}
