import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from auto_mcp import AutoMCP

PET_ID = {"name": "petId", "in": "path", "required": True, "schema": {"type": "integer"}}
SPEC = {"paths": {"/pets/{petId}": {"get": {"operationId": "getPet", "summary": "Get a pet", "parameters": [PET_ID]}}}}
Factory = Callable[..., AutoMCP]


async def call(server: AutoMCP, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """
    Send one request through the server and return its response.

    :param server: The server under test.
    :param method: The JSON-RPC method.
    :param params: The request parameters.
    :returns: The JSON-RPC response.
    """
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    response = await server._process(json.dumps(request))
    assert response is not None

    return response


async def test_initialize_reports_the_server_name(make_server: Factory) -> None:
    """``serverInfo.name`` is the name given to ``AutoMCP``."""
    response = await call(make_server(SPEC, name="demo"), "initialize", {"protocolVersion": "2025-03-26"})

    assert response["result"]["serverInfo"]["name"] == "demo"
    assert response["result"]["protocolVersion"] == "2025-03-26"


async def test_ping_returns_empty_result(make_server: Factory) -> None:
    """Ping answers with an empty result."""
    assert (await call(make_server(SPEC), "ping"))["result"] == {}


async def test_tools_list_exposes_name_description_and_schema(make_server: Factory) -> None:
    """Listed tools carry ``inputSchema`` and hide the internal fields."""
    tool = (await call(make_server(SPEC), "tools/list"))["result"]["tools"][0]

    assert tool["name"] == "getPet"
    assert tool["description"] == "Get a pet"
    assert tool["inputSchema"]["required"] == ["petId"]
    assert "method" not in tool and "path" not in tool


async def test_unknown_method_is_an_error(make_server: Factory) -> None:
    """An unregistered method gets ``-32601``."""
    assert (await call(make_server(SPEC), "nope"))["error"]["code"] == -32601


async def test_unparsable_message_is_a_parse_error(make_server: Factory) -> None:
    """Broken JSON gets ``-32700`` with a null id."""
    response = await make_server(SPEC)._process("{bad")

    assert response["error"]["code"] == -32700 and response["id"] is None


async def test_notification_gets_no_response(make_server: Factory) -> None:
    """A message without ``id`` is a notification and is not answered."""
    assert await make_server(SPEC)._process('{"jsonrpc":"2.0","method":"notifications/initialized"}') is None


async def test_tool_call_returns_api_body(make_server: Factory, mock_api: list[httpx.Request]) -> None:
    """A valid call hits the API and returns its body as text."""
    result = (await call(make_server(SPEC, base_url="http://api.test"), "tools/call", {"name": "getPet", "arguments": {"petId": 5}}))["result"]

    assert result == {"content": [{"type": "text", "text": '{"ok":true}'}], "isError": False}
    assert str(mock_api[0].url) == "http://api.test/pets/5"


async def test_unknown_tool_is_an_error_result(make_server: Factory) -> None:
    """An unknown tool name gives ``isError`` instead of a protocol error."""
    result = (await call(make_server(SPEC), "tools/call", {"name": "nope"}))["result"]

    assert result["isError"] and "Unknown tool: nope" in result["content"][0]["text"]


async def test_invalid_arguments_do_not_reach_the_api(make_server: Factory, mock_api: list[httpx.Request]) -> None:
    """Arguments that break the schema are rejected before any request."""
    result = (await call(make_server(SPEC), "tools/call", {"name": "getPet", "arguments": {"petId": "x"}}))["result"]

    assert result["isError"] and "petId" in result["content"][0]["text"]
    assert mock_api == []


@pytest.mark.parametrize("status", [404, 500])
async def test_error_status_sets_is_error(make_server: Factory, monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    """HTTP status >= 400 marks the tool result as an error and keeps the body."""
    original = httpx.AsyncClient
    transport = httpx.MockTransport(lambda request: httpx.Response(status, text="boom"))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=transport, **kwargs))

    result = (await call(make_server(SPEC), "tools/call", {"name": "getPet", "arguments": {"petId": 1}}))["result"]

    assert result == {"content": [{"type": "text", "text": "boom"}], "isError": True}


async def test_network_failure_sets_is_error(make_server: Factory, monkeypatch: pytest.MonkeyPatch) -> None:
    """A network exception becomes an error result instead of crashing the server."""
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(fail), **kwargs))

    result = (await call(make_server(SPEC), "tools/call", {"name": "getPet", "arguments": {"petId": 1}}))["result"]

    assert result["isError"] and "API request failed" in result["content"][0]["text"]


async def test_two_servers_do_not_share_state(make_server: Factory) -> None:
    """Names, tools and API settings belong to one ``AutoMCP`` instance."""
    first = make_server(SPEC, name="first", base_url="http://one")
    second = make_server({"paths": {}}, name="second", base_url="http://two")

    assert len(first._context.tools.list_tools()) == 1
    assert second._context.tools.list_tools() == []
    assert (first._context.api_client.base_url, second._context.api_client.base_url) == ("http://one", "http://two")
    assert (await call(second, "initialize", {"protocolVersion": "x"}))["result"]["serverInfo"]["name"] == "second"


async def test_crash_inside_a_tool_call_does_not_stop_the_server(make_server: Factory) -> None:
    """A schema that cannot be evaluated gives an error result, and the server goes on."""
    broken = {"paths": {"/a": {"get": {"operationId": "op", "parameters": [{"name": "q", "in": "query", "schema": {"type": "integer"}}]}}}}
    server = make_server(broken)
    server._context.tools.get("op").input_schema["properties"]["q"] = {"$ref": "#/$defs/nope"}

    result = (await call(server, "tools/call", {"name": "op", "arguments": {"q": 1}}))["result"]

    assert result["isError"] and "op" in result["content"][0]["text"]
    assert (await call(server, "ping"))["result"] == {}
