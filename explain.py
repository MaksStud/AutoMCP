import json
import sys

JSONRPC_VERSION: str = "2.0"


def send(message: dict) -> None:
    """Надіслати одну відповідь клієнту через stdout.

    :param message: Відповідь у форматі JSON-RPC.
    """
    # Один JSON = один рядок; \n показує клієнту, де кінець повідомлення.
    # ensure_ascii=False, щоб кирилиця не ставала М...
    sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
    # Без flush відповідь може застрягти в буфері, і клієнт зависне.
    sys.stdout.flush()


def log(text: str) -> None:
    """Записати налагоджувальне повідомлення в stderr (stdout зайнятий протоколом).

    :param text: Текст для логу.
    """
    sys.stderr.write(text + "\n")


def step1_initialize(request: dict) -> None:
    """Відповісти на знайомство ``initialize``.

    :param request: Запит від клієнта з ``id`` і ``params``.
    """
    params = request["params"]

    # params.clientInfo: візитка клієнта. Лише логуємо, на протокол не впливає.
    client = params["clientInfo"]
    log(f"Підключився клієнт: {client['name']} {client['version']}")

    # params.capabilities: що вміє клієнт. Нашому серверу це не потрібно, ігноруємо.

    send({
        # Маркер формату, завжди "2.0".
        "jsonrpc": JSONRPC_VERSION,
        # Той самий id, що в запиті: так клієнт зіставить відповідь із запитом.
        "id": request["id"],
        "result": {
            # Повертаємо ту саму версію: "я теж говорю цією мовою".
            "protocolVersion": params["protocolVersion"],
            # Що вміє СЕРВЕР: є tools. Без цього клієнт не спитає tools/list.
            "capabilities": {"tools": {}},
            # Наша візитка (аналог clientInfo).
            "serverInfo": {"name": "explain-server", "version": "1.0"},
        },
    })


def main() -> None:
    """Читати запити з stdin по одному рядку і передавати потрібному обробнику."""
    # Цикл чекає новий рядок від клієнта і завершується, коли клієнт закриє stdin.
    for line in sys.stdin:
        request = json.loads(line)
        method = request.get("method")
        log(f"Отримав: {method}")

        if method == "initialize":
            step1_initialize(request)
        # notifications/initialized не має id, тому відповідь не потрібна.


if __name__ == "__main__":
    main()
