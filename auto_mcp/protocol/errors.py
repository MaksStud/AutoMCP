from typing import Any

# Стандартні коди JSON-RPC 2.0.
PARSE_ERROR: int = -32700
INVALID_REQUEST: int = -32600
METHOD_NOT_FOUND: int = -32601


def build_error(request_id: int | str | None, code: int, message: str) -> dict[str, Any]:
    """
    Retrieve a JSON-RPC error response.

    :param request_id: the request ID; ``None`` if the request could not be read.
    :param code: The JSON-RPC error code.
    :param message: A brief description of the error for the client.
    :returns: A response with ``error`` instead of ``result``.
    """
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
