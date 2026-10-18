from abc import ABC, abstractmethod
from typing import Any


class Lifecycle(ABC):
    """Базовий крок MCP: сам описує свій ``method`` і будує свій ``result``."""

    method: str

    def __init__(self, request: dict[str, Any]) -> None:
        self.id: int | str = request["id"]
        self.params: dict[str, Any] = request.get("params", {})

    @abstractmethod
    def build_result(self) -> dict[str, Any]:
        """Повернути унікальний result цього кроку."""

    def to_dict(self) -> dict[str, Any]:
        """Загорнути result у конверт JSON-RPC.

        :returns: Готова відповідь для клієнта.
        """
        return {"jsonrpc": "2.0", "id": self.id, "result": self.build_result()}
