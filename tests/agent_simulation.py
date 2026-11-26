import json
import logging
import subprocess
import sys
from pathlib import Path
from typing import Any

logger = logging.getLogger("agent")


class McpClient:
    """Talks to an MCP server started as a subprocess over stdin/stdout."""

    def __init__(self, command: list[str], cwd: Path) -> None:
        self._process = subprocess.Popen(
            command,
            cwd=cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        self._next_id = 1

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """
        Send a request and wait for its response.

        :param method: The JSON-RPC method name.
        :param params: The method parameters, if any.
        :returns: The full JSON-RPC response.
        """
        message: dict[str, Any] = {"jsonrpc": "2.0", "id": self._next_id, "method": method}
        if params is not None:
            message["params"] = params
        self._next_id += 1

        self._send(message)

        return self._receive()

    def notify(self, method: str) -> None:
        """
        Send a notification, which gets no response.

        :param method: The JSON-RPC method name.
        """
        self._send({"jsonrpc": "2.0", "method": method})

    def close(self) -> None:
        """Close the server's stdin and wait for it to exit."""
        self._process.stdin.close()
        self._process.wait(timeout=5)

    def _send(self, message: dict[str, Any]) -> None:
        logger.info("-> %s", json.dumps(message, ensure_ascii=False))
        self._process.stdin.write(json.dumps(message) + "\n")
        self._process.stdin.flush()

    def _receive(self) -> dict[str, Any]:
        line = self._process.stdout.readline()
        logger.info("<- %s", line.strip())

        return json.loads(line)


class AgentSimulation:
    """Plays the role of an LLM agent that discovers and uses the server's tools."""

    def __init__(self, client: McpClient) -> None:
        self._client = client

    def run(self) -> None:
        """Run the whole scenario, failing on the first unexpected result."""
        self._handshake()
        self._discover_tools()
        self._scenario()
        logger.info("AGENT: all checks passed")

    def _handshake(self) -> None:
        logger.info("=== 1. Handshake ===")
        params = {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "agent-simulation", "version": "0.1.0"},
        }
        response = self._client.request("initialize", params)
        server_info = response["result"]["serverInfo"]
        logger.info("AGENT: connected to %s %s", server_info["name"], server_info["version"])

        self._client.notify("notifications/initialized")

    def _discover_tools(self) -> None:
        logger.info("=== 2. Tool discovery ===")
        tools = self._client.request("tools/list")["result"]["tools"]
        logger.info("AGENT: server offers %s tools", len(tools))

        for tool in tools:
            schema = tool["inputSchema"]
            params = [
                f"{name}{'*' if name in schema['required'] else ''}"
                for name in schema["properties"]
            ]
            logger.info("AGENT:   %s(%s) - %s", tool["name"], ", ".join(params), tool["description"])

    def _scenario(self) -> None:
        logger.info("=== 3. Task: create a pet, read it, list pets, delete it ===")
        pet = {"id": 777001, "name": "rex", "photoUrls": ["http://rex.jpg"], "status": "available"}

        text, is_error = self._call_tool("addPet", {"body": pet})
        assert not is_error and json.loads(text)["name"] == "rex"

        text, is_error = self._call_tool("getPetById", {"petId": 777001})
        assert not is_error and json.loads(text)["id"] == 777001

        text, is_error = self._call_tool("findPetsByStatus", {"status": "available"})
        assert not is_error and isinstance(json.loads(text), list)

        _, is_error = self._call_tool("deletePet", {"petId": 777001})
        assert not is_error

        logger.info("=== 4. Error handling ===")
        _, is_error = self._call_tool("getPetById", {"petId": 777001})
        assert is_error

        _, is_error = self._call_tool("noSuchTool", {})
        assert is_error

    def _call_tool(self, name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        logger.info("AGENT: decides to call '%s' with %s", name, arguments)
        response = self._client.request("tools/call", {"name": name, "arguments": arguments})
        result = response["result"]
        text = result["content"][0]["text"]
        logger.info("AGENT: tool returned %s: %s", "ERROR" if result["isError"] else "OK", text)

        return text, result["isError"]


def main() -> None:
    """Start the server from ``main.py`` and run the simulated agent against it."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s.%(msecs)03d %(message)s", datefmt="%H:%M:%S")
    root = Path(__file__).resolve().parent.parent
    client = McpClient([sys.executable, "main.py"], cwd=root)
    try:
        AgentSimulation(client).run()
    finally:
        client.close()


if __name__ == "__main__":
    main()
