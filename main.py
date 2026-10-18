import json
import sys
from typing import Any

import service.lifecycle  # noqa: F401 — імпорт потрібен лише для реєстрації кроків
from service.errors import PARSE_ERROR, build_error
from service.registry import registry


def send(message: dict[str, Any]) -> None:
    """Надіслати одну відповідь клієнту через stdout.

    :param message: Відповідь у форматі JSON-RPC.
    """
    sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> None:
    """Читати запити з stdin і відповідати на кожен, крім notification."""
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")

    for line in sys.stdin:
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            # Запит не прочитався, тому його id невідомий; специфікація вимагає null.
            send(build_error(None, PARSE_ERROR, "Parse error"))
            continue
        if "id" not in request:
            continue
        send(registry.handle(request))


if __name__ == "__main__":
    main()
