import itertools
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.stdout.reconfigure(encoding="utf-8")
delay: float = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
ids = itertools.count(1)
server: subprocess.Popen[str] = subprocess.Popen(
    [sys.executable, "main.py"],
    cwd=Path(__file__).resolve().parent.parent,
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    text=True,
    encoding="utf-8",
)

PET = {"id": 777001, "name": "rex", "photoUrls": ["http://rex.jpg"], "status": "available"}
CALLS: list[tuple[str, str, dict[str, Any], bool | None]] = [
    ("Дивимось склад магазину за статусами", "getInventory", {}, False),
    ("Входимо в систему під тестовим користувачем", "loginUser", {"username": "demo", "password": "demo"}, False),
    ("Виходимо з системи", "logoutUser", {}, False),
    ("Шукаємо замовлення №1 (на публічному API його може не бути)", "getOrderById", {"orderId": 1}, None),
    ("Створюємо нову тварину rex", "addPet", {"body": PET}, False),
    ("Читаємо створену тварину за id", "getPetById", {"petId": 777001}, False),
    ("Отримуємо список доступних тварин", "findPetsByStatus", {"status": "available"}, False),
    ("Видаляємо створену тварину", "deletePet", {"petId": 777001}, False),
    ("Перевіряємо помилку: тварини вже немає", "getPetById", {"petId": 777001}, True),
    ("Перевіряємо помилку: тулу не існує", "noSuchTool", {}, True),
]


def rpc(method: str, params: dict[str, Any]) -> dict[str, Any]:
    """
    Send a request to the server, print both sides and wait ``delay`` seconds.

    :param method: The JSON-RPC method name.
    :param params: The method parameters.
    :returns: The ``result`` part of the response.
    """
    request = json.dumps({"jsonrpc": "2.0", "id": next(ids), "method": method, "params": params})
    print("->", request)
    server.stdin.write(request + "\n")
    server.stdin.flush()

    response = server.stdout.readline()
    print("<-", f"({len(response)} bytes)" if method == "tools/list" else response[:300].strip())
    time.sleep(delay)

    return json.loads(response)["result"]


rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}})

print("=== All tools ===")
for tool in rpc("tools/list", {})["tools"]:
    print(f"  {tool['name']}({', '.join(tool['inputSchema']['properties'])}) - {tool['description']}")

print("=== Calls ===")
for description, name, arguments, expect_error in CALLS:
    print()
    print(f"AGENT: {description}")
    print(f"AGENT: викликає {name} {arguments}")
    result = rpc("tools/call", {"name": name, "arguments": arguments})
    assert expect_error is None or result["isError"] == expect_error

server.stdin.close()
server.wait()
print("all checks passed")
