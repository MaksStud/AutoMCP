import json
import sys
from typing import Any

import app.lifecycle  # noqa: F401 — імпорт потрібен лише для реєстрації кроків
from app.errors import PARSE_ERROR, build_error
from app.registry import registry


def send(message: dict[str, Any]) -> None:
    """
    Send a single response to the client via stdout.

    :param message: Response in JSON-RPC format.
    """
    sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> None:
    """Read requests from stdin and respond to each one, except for 'notification'."""
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")

    for line in sys.stdin:
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            send(build_error(None, PARSE_ERROR, "Parse error"))
            continue
        if "id" not in request:
            continue
        send(registry.handle(request))


if __name__ == "__main__":
    main()
