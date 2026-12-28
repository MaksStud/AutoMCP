import asyncio
import json
from collections.abc import Mapping
from typing import Any

import pytest
from starlette.testclient import TestClient

from auto_mcp.transport.sessions import Session
from auto_mcp.transport.streamable_http import StreamableHttp

HEADERS = {"Content-Type": "application/json"}
SESSION = "Mcp-Session-Id"
SSE = "text/event-stream"


async def fake_process(raw: str, headers: Mapping[str, str]) -> dict[str, Any] | None:
    """
    Answer requests like the server would, without any tools.

    :param raw: The raw JSON-RPC message.
    :param headers: The headers of the request; not used.
    :returns: A result echoing the method, or ``None`` for a notification.
    """
    message = json.loads(raw)

    return {"jsonrpc": "2.0", "id": message["id"], "result": {"method": message["method"]}} if "id" in message else None


@pytest.fixture
def client() -> TestClient:
    """Return a test client for a transport backed by ``fake_process``."""
    return TestClient(StreamableHttp(fake_process).app)


def rpc(method: str, request_id: int = 1) -> str:
    """
    Build a JSON-RPC request.

    :param method: The method name.
    :param request_id: The request id.
    :returns: The serialized request.
    """
    return json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method})


def start_session(client: TestClient) -> dict[str, str]:
    """
    Run ``initialize`` and return the headers that carry the new session id.

    :param client: The test client.
    :returns: Request headers with the session id.
    """
    response = client.post("/", content=rpc("initialize"), headers=HEADERS)

    return {**HEADERS, SESSION: response.headers[SESSION]}


def test_initialize_creates_a_session(client: TestClient) -> None:
    """``initialize`` answers in JSON and hands out a session id."""
    response = client.post("/", content=rpc("initialize"), headers=HEADERS)

    assert response.status_code == 200
    assert response.json()["result"] == {"method": "initialize"}
    assert response.headers[SESSION]


def test_request_without_session_is_rejected(client: TestClient) -> None:
    """After initialize, a request needs the session header."""
    assert client.post("/", content=rpc("ping"), headers=HEADERS).status_code == 400


def test_request_with_unknown_session_is_not_found(client: TestClient) -> None:
    """An unknown session id gets 404."""
    assert client.post("/", content=rpc("ping"), headers={**HEADERS, SESSION: "zzz"}).status_code == 404


def test_request_in_session_returns_json(client: TestClient) -> None:
    """With a session and no SSE in ``Accept`` the answer is plain JSON."""
    response = client.post("/", content=rpc("ping"), headers=start_session(client))

    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["result"] == {"method": "ping"}


def test_request_is_answered_as_sse_when_accepted(client: TestClient) -> None:
    """If the client accepts SSE, the answer is a one-event stream."""
    headers = {**start_session(client), "Accept": f"application/json, {SSE}"}

    response = client.post("/", content=rpc("ping"), headers=headers)

    assert response.headers["content-type"].startswith(SSE)
    assert response.text == 'data: {"jsonrpc": "2.0", "id": 1, "result": {"method": "ping"}}\n\n'


def test_notification_is_accepted_without_body(client: TestClient) -> None:
    """A notification gets 202 and no content."""
    body = json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})

    response = client.post("/", content=body, headers=start_session(client))

    assert (response.status_code, response.content) == (202, b"")


def test_foreign_origin_is_forbidden(client: TestClient) -> None:
    """An ``Origin`` that differs from ``Host`` is refused; the same origin is allowed."""
    headers = start_session(client)

    assert client.post("/", content=rpc("ping"), headers={**headers, "Origin": "http://evil.test"}).status_code == 403
    assert client.post("/", content=rpc("ping"), headers={**headers, "Origin": "http://testserver"}).status_code == 200


def test_get_requires_sse_accept(client: TestClient) -> None:
    """Opening the stream without ``Accept: text/event-stream`` gets 406."""
    assert client.get("/", headers=start_session(client)).status_code == 406


def test_delete_ends_the_session(client: TestClient) -> None:
    """After ``DELETE`` the session id is unknown."""
    headers = start_session(client)

    assert client.delete("/", headers=headers).status_code == 200
    assert client.post("/", content=rpc("ping"), headers=headers).status_code == 404


async def test_session_replays_events_after_last_event_id() -> None:
    """A resuming stream gets only the events after ``Last-Event-ID``."""
    session = Session()
    for number in range(3):
        await session.publish({"n": number})

    stream = session.stream("1")
    chunks = [await anext(stream), await anext(stream)]

    assert chunks == ['id: 2\ndata: {"n": 1}\n\n', 'id: 3\ndata: {"n": 2}\n\n']


async def test_session_stream_delivers_new_events_and_keepalives(monkeypatch: pytest.MonkeyPatch) -> None:
    """A waiting stream wakes up for a published event and emits a keep-alive when idle."""
    monkeypatch.setattr("auto_mcp.transport.sessions.SSE_KEEPALIVE_SECONDS", 0.05)
    session = Session()
    stream = session.stream(None)

    assert await anext(stream) == ": keep-alive\n\n"

    asyncio.get_running_loop().call_later(0.01, lambda: asyncio.ensure_future(session.publish({"n": 1})))

    assert await anext(stream) == 'id: 1\ndata: {"n": 1}\n\n'
