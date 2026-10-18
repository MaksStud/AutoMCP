from typing import Any

# Стандартні коди JSON-RPC 2.0.
PARSE_ERROR: int = -32700
METHOD_NOT_FOUND: int = -32601


def build_error(request_id: int | str | None, code: int, message: str) -> dict[str, Any]:
    """Зібрати відповідь-помилку JSON-RPC.

    :param request_id: id запиту; ``None``, якщо запит не вдалося прочитати.
    :param code: Код помилки JSON-RPC.
    :param message: Короткий опис помилки для клієнта.
    :returns: Відповідь з ``error`` замість ``result``.
    """
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
