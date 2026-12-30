from dataclasses import dataclass
from typing import Any


class InvalidParamsError(Exception):
    """The parameters of a request cannot be used; the message says why."""


@dataclass(frozen=True)
class JsonRpcError:
    """A JSON-RPC 2.0 error: a standard code and a short message for the client."""

    code: int
    message: str

    def response(self, request_id: int | str | None) -> dict[str, Any]:
        """
        Build the error response to a request.

        :param request_id: The request ID; ``None`` if the request could not be read.
        :returns: A response with ``error`` instead of ``result``.
        """
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": self.code, "message": self.message}}
