from typing import Any

import httpx
from langchain_core.messages import AIMessage, ToolMessage

from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.constants import MAX_AGENT_TURNS, MAX_RESPONSE_CHARS
from auto_mcp.descriptions.enrich.agent import Enricher
from auto_mcp.openapi.tools import Tool
from tests.unit.fakes import FakeModel, call

SCHEMA = {"type": "object", "properties": {"petId": {"type": "integer"}}, "required": ["petId"]}
SUBMIT_ARGS = {"description": "Fetch a pet", "parameters": {"petId": "Pet id"}}


def make_enricher(model: FakeModel, max_calls: int = 3) -> Enricher:
    """
    Create an enricher on top of a fake model and a client for ``http://api.test``.

    :param model: The fake model.
    :param max_calls: The API call limit per tool.
    :returns: The enricher.
    """
    api_client = ApiClient()
    api_client.base_url = "http://api.test"

    return Enricher(model, api_client, max_calls=max_calls)


def make_tool() -> Tool:
    """Build a ``GET /pets/{petId}`` tool."""
    return Tool(name="getPet", description="old", inputSchema=SCHEMA, method="get", path="/pets/{petId}", param_locations={"petId": "path"})


def tool_messages(model: FakeModel) -> list[str]:
    """
    Collect the tool results the model was shown in its last request.

    :param model: The fake model.
    :returns: The contents of the ``ToolMessage`` items, in order.
    """
    return [message.content for message in model.calls[-1] if isinstance(message, ToolMessage)]


async def test_submit_returns_descriptions() -> None:
    """The result is what the model passed to ``submit``."""
    model = FakeModel([call("submit", SUBMIT_ARGS)])

    result = await make_enricher(model).enrich(make_tool(), may_call=False)

    assert result == SUBMIT_ARGS


async def test_call_api_goes_through_api_client_and_result_is_returned_to_model(mock_api: list[httpx.Request]) -> None:
    """A ``call_api`` request hits the API and its response text reaches the model."""
    model = FakeModel([call("call_api", {"petId": 5}), call("submit", SUBMIT_ARGS)])

    await make_enricher(model).enrich(make_tool(), may_call=True)

    assert str(mock_api[0].url) == "http://api.test/pets/5"
    assert '{"ok":true}' in tool_messages(model)[0]


async def test_tool_is_not_called_when_may_call_is_false(mock_api: list[httpx.Request]) -> None:
    """Without permission ``call_api`` is not offered and a request for it is refused."""
    model = FakeModel([call("call_api", {"petId": 5}), call("submit", SUBMIT_ARGS)])

    await make_enricher(model).enrich(make_tool(), may_call=False)

    assert "call_api" not in model.bound_names
    assert mock_api == []
    assert "not available" in tool_messages(model)[0]


async def test_call_limit_is_enforced(mock_api: list[httpx.Request]) -> None:
    """After ``max_calls`` the model gets a limit message instead of another request."""
    replies = [call("call_api", {"petId": number}, str(number)) for number in range(1, 5)] + [call("submit", SUBMIT_ARGS)]
    model = FakeModel(replies)

    await make_enricher(model, max_calls=3).enrich(make_tool(), may_call=True)

    assert len(mock_api) == 3
    assert "limit" in tool_messages(model)[-1].lower()


async def test_invalid_arguments_are_fed_back(mock_api: list[httpx.Request]) -> None:
    """Arguments that break the schema are reported to the model without a request."""
    model = FakeModel([call("call_api", {"petId": "x"}), call("submit", SUBMIT_ARGS)])

    await make_enricher(model).enrich(make_tool(), may_call=True)

    assert mock_api == []
    assert "petId" in tool_messages(model)[0]


async def test_api_failure_is_fed_back_not_raised(monkeypatch: Any) -> None:
    """A network error becomes a message for the model."""
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(fail), **kwargs))
    model = FakeModel([call("call_api", {"petId": 1}), call("submit", SUBMIT_ARGS)])

    result = await make_enricher(model).enrich(make_tool(), may_call=True)

    assert result == SUBMIT_ARGS
    assert "API request failed" in tool_messages(model)[0]


async def test_long_response_is_truncated_to_max_response_chars(monkeypatch: Any) -> None:
    """The model never sees more than ``MAX_RESPONSE_CHARS`` of a response body."""
    original = httpx.AsyncClient
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text="x" * (MAX_RESPONSE_CHARS * 3)))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=transport, **kwargs))
    model = FakeModel([call("call_api", {"petId": 1}), call("submit", SUBMIT_ARGS)])

    await make_enricher(model).enrich(make_tool(), may_call=True)

    content = tool_messages(model)[0]
    assert "x" * MAX_RESPONSE_CHARS in content and "x" * (MAX_RESPONSE_CHARS + 1) not in content


async def test_returns_none_when_model_never_submits() -> None:
    """A model that only chats is stopped after ``MAX_AGENT_TURNS`` and the tool is skipped."""
    model = FakeModel([AIMessage(content="thinking")] * MAX_AGENT_TURNS)

    assert await make_enricher(model).enrich(make_tool(), may_call=False) is None
    assert len(model.calls) == MAX_AGENT_TURNS


async def test_parameter_values_given_as_objects_are_normalised() -> None:
    """Some models wrap a parameter text as ``{"description": ...}``; the text is unwrapped."""
    args = {"description": "d", "parameters": {"petId": {"description": "Pet id"}, "x": 5}}
    model = FakeModel([call("submit", args)])

    result = await make_enricher(model).enrich(make_tool(), may_call=False)

    assert result == {"description": "d", "parameters": {"petId": "Pet id"}}


async def test_parameters_sent_as_json_text_are_parsed() -> None:
    """Providers that send nested arguments as a JSON string still work."""
    model = FakeModel([call("submit", {"description": "d", "parameters": '{"petId": "Pet id"}'})])

    result = await make_enricher(model).enrich(make_tool(), may_call=False)

    assert result == {"description": "d", "parameters": {"petId": "Pet id"}}


async def test_submission_without_description_is_sent_back_for_a_retry() -> None:
    """A ``submit`` without a description is refused and the model may submit again."""
    model = FakeModel([call("submit", {"parameters": {}}), call("submit", SUBMIT_ARGS)])

    result = await make_enricher(model).enrich(make_tool(), may_call=False)

    assert result == SUBMIT_ARGS
    assert "description" in tool_messages(model)[0]


async def test_unexpected_exception_from_the_call_is_fed_back(monkeypatch: Any) -> None:
    """Errors that are not ``httpx.HTTPError`` (e.g. bad header encoding) do not abort the run."""
    def fail(request: httpx.Request) -> httpx.Response:
        raise UnicodeEncodeError("ascii", "x", 0, 1, "bad header")

    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(fail), **kwargs))
    model = FakeModel([call("call_api", {"petId": 1}), call("submit", SUBMIT_ARGS)])

    result = await make_enricher(model).enrich(make_tool(), may_call=True)

    assert result == SUBMIT_ARGS
    assert "API request failed" in tool_messages(model)[0]
