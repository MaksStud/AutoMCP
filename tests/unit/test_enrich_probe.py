from typing import Any

import httpx

from auto_mcp.constants import MAX_RESPONSE_CHARS
from auto_mcp.descriptions.enrich.probe import ApiProbe
from tests.unit.enrich_helpers import make_api_client, make_tool


def route(monkeypatch: Any, handler: Any) -> None:
    """
    Send every ``httpx.AsyncClient`` request to ``handler``.

    :param monkeypatch: Pytest's monkeypatch fixture.
    :param handler: Takes the request and returns a response or raises.
    """
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))


async def test_each_set_is_sent_and_rendered(mock_api: list[httpx.Request]) -> None:
    """Every argument set becomes one request, and the result shows the arguments and the response."""
    results = await ApiProbe(make_api_client()).probe(make_tool(), [{"petId": 5}, {"petId": 6}])

    assert [str(request.url) for request in mock_api] == ["http://api.test/pets/5", "http://api.test/pets/6"]
    assert results[0].succeeded
    assert '{"petId": 5}' in results[0].render() and '{"ok":true}' in results[0].render()


async def test_error_status_is_not_a_success(monkeypatch: Any) -> None:
    """A 404 is shown to the model but is not kept as a source of real values."""
    route(monkeypatch, lambda request: httpx.Response(404, text="not found"))

    results = await ApiProbe(make_api_client()).probe(make_tool(), [{"petId": 1}])

    assert not results[0].succeeded and "HTTP 404" in results[0].outcome


async def test_request_failure_is_reported_not_raised(monkeypatch: Any) -> None:
    """Any exception from the request, network or not, becomes the outcome text."""
    def fail(request: httpx.Request) -> httpx.Response:
        raise UnicodeEncodeError("ascii", "x", 0, 1, "bad header")

    route(monkeypatch, fail)

    results = await ApiProbe(make_api_client()).probe(make_tool(), [{"petId": 1}])

    assert "API request failed" in results[0].outcome


async def test_long_response_is_truncated(monkeypatch: Any) -> None:
    """The model never sees more than ``MAX_RESPONSE_CHARS`` of a body."""
    route(monkeypatch, lambda request: httpx.Response(200, text="x" * (MAX_RESPONSE_CHARS * 3)))

    results = await ApiProbe(make_api_client()).probe(make_tool(), [{"petId": 1}])

    assert "x" * MAX_RESPONSE_CHARS in results[0].outcome and "x" * (MAX_RESPONSE_CHARS + 1) not in results[0].outcome
