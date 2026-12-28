import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from starlette.testclient import TestClient

from auto_mcp import AutoMCP
from auto_mcp.tools_file.file import ToolsFile
from auto_mcp.transport.streamable_http import StreamableHttp
from tests.unit.multi_step_helpers import RECIPE, api_tools

GET_ORDER: dict[str, Any] = {"name": "getOrder", "arguments": {"orderId": 1}}


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    """
    Replace the API with one that gives a cookie to every caller.

    :returns: The list that collects the requests.
    """
    sent: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        cookie = f"user={request.headers.get('authorization', 'nobody').split()[-1]}"
        return httpx.Response(200, json={"petId": 2, "status": "ok"}, headers={"Set-Cookie": cookie})

    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(answer), **kwargs))

    return sent


@pytest.fixture
def call(tmp_path: Path, api: list[httpx.Request]) -> Callable[..., dict[str, Any]]:
    """Return a function that calls a tool over HTTP on a server that forwards ``Authorization``."""
    file = ToolsFile(tmp_path / "tools.json")
    file.write_tools(api_tools())
    file.write_recipes([RECIPE])
    options = {"tools_file": str(tmp_path / "tools.json"), "base_url": "http://api.test", "headers": {"authorization": "Bearer server", "X-App": "mcp"}}
    server = AutoMCP(True, "openapi.json", forward_headers=["Authorization"], **options)
    server._load_tools()
    client = TestClient(StreamableHttp(server._process).app)
    initialize = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "x"}}
    session = client.post("/", json=initialize).headers["Mcp-Session-Id"]

    def send(params: dict[str, Any], **headers: str) -> dict[str, Any]:
        """
        Call a tool.

        :param params: The parameters of ``tools/call``.
        :param headers: Extra request headers.
        :returns: The tool result.
        """
        request = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": params}
        return client.post("/", json=request, headers={"Mcp-Session-Id": session, **headers}).json()["result"]

    return send


def test_each_person_calls_the_api_with_their_own_token(call: Callable[..., dict[str, Any]], api: list[httpx.Request]) -> None:
    """Even in one MCP session, tokens and cookies of one person do not reach the calls of another."""
    assert not call(GET_ORDER, Authorization="Bearer anna")["isError"]
    assert not call(GET_ORDER, authorization="Bearer bob")["isError"]

    assert [request.headers.get_list("authorization") for request in api] == [["Bearer anna"], ["Bearer bob"]]
    assert all("cookie" not in request.headers and request.headers["x-app"] == "mcp" for request in api)


@pytest.mark.parametrize("headers", [{}, {"Authorization": ""}])
def test_without_the_header_the_api_is_not_called(call: Callable[..., dict[str, Any]], api: list[httpx.Request], headers: dict[str, str]) -> None:
    """The token of the server is not used instead."""
    result = call(GET_ORDER, **headers)

    assert result["isError"] and "Authorization" in result["content"][0]["text"]
    assert api == []


def test_every_step_of_a_multi_step_tool_has_the_token(call: Callable[..., dict[str, Any]], api: list[httpx.Request]) -> None:
    """All the calls of one tool are made for the same person."""
    assert not call({"name": "getOrderWithPet", "arguments": {"orderId": 1}}, Authorization="Bearer anna")["isError"]

    assert [request.headers["authorization"] for request in api] == ["Bearer anna"] * 2


def test_an_argument_does_not_replace_the_token(tmp_path: Path, api: list[httpx.Request]) -> None:
    """A header parameter with the same name is filled by the model, so the token of the person wins."""
    parameter = {"name": "authorization", "in": "header", "schema": {"type": "string"}}
    spec = tmp_path / "openapi.json"
    spec.write_text(json.dumps({"paths": {"/a": {"get": {"operationId": "a", "parameters": [parameter]}}}}), encoding="utf-8")
    server = AutoMCP(True, str(spec), base_url="http://api.test", forward_headers=["Authorization"])
    server._load_tools()
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "a", "arguments": {"authorization": "Bearer model"}}}
    app = TestClient(StreamableHttp(server._process).app)
    session = app.post("/", json={"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "x"}}).headers["Mcp-Session-Id"]

    app.post("/", json=request, headers={"Mcp-Session-Id": session, "Authorization": "Bearer anna"})

    assert api[0].headers.get_list("authorization") == ["Bearer anna"]


def test_commands_use_the_headers_of_the_server(tmp_path: Path, api: list[httpx.Request]) -> None:
    """``automcp call`` has no HTTP client to take a token from."""
    ToolsFile(tmp_path / "tools.json").write_tools(api_tools())
    options = {"base_url": "http://api.test", "headers": {"Authorization": "Bearer server"}, "forward_headers": ["Authorization"]}

    result = AutoMCP(True, "openapi.json", tools_file=str(tmp_path / "tools.json"), **options).call_tool("getOrder", {"orderId": 1})

    assert not result["isError"] and api[0].headers["authorization"] == "Bearer server"
