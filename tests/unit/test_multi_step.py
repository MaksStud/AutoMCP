import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from auto_mcp import AutoMCP, LLMService
from auto_mcp.descriptions.enrich.submission import Submission
from auto_mcp.tools_file.file import ToolsFile
from tests.unit.fakes import FakeModel
from tests.unit.multi_step_helpers import RECIPE, api_tools

ORDER = {"id": 1, "petId": 5, "status": "placed"}
PET = {"id": 5, "name": "Rex"}
Replies = dict[str, httpx.Response | Exception]


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Callable[[Replies], list[str]]:
    """Return a helper that serves scripted replies by URL path and gives the list of requested paths."""

    def serve(replies: Replies) -> list[str]:
        """
        Route the API requests to ``replies``.

        :param replies: URL path -> the response, or the exception to raise.
        :returns: The list that collects the requested paths.
        """
        sent: list[str] = []

        def handle(request: httpx.Request) -> httpx.Response:
            """
            Answer one request.

            :param request: The request.
            :returns: The scripted response.
            :raises Exception: if an exception is scripted.
            """
            sent.append(request.url.path)
            reply = replies[request.url.path]
            if isinstance(reply, Exception):
                raise reply

            return reply

        original = httpx.AsyncClient
        monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs))

        return sent

    return serve


def make_server(tmp_path: Path, *recipes: Any, **options: Any) -> AutoMCP:
    """
    Create a server whose tools file has the usual API tools and the given recipes.

    :param tmp_path: The folder of the tools file.
    :param recipes: The entries of ``multi_step_tools``.
    :param options: Extra ``AutoMCP`` arguments.
    :returns: The server.
    """
    path = tmp_path / "tools.json"
    file = ToolsFile(path)
    file.write_tools(api_tools())
    file.write_recipes(list(recipes))

    return AutoMCP(False, str(tmp_path / "openapi.json"), base_url="http://api.test", tools_file=str(path), **options)


def recipe(**fields: Any) -> dict[str, Any]:
    """
    Copy the usual recipe with some fields replaced.

    :param fields: The new values.
    :returns: The entry.
    """
    return {**RECIPE, **fields}


def test_steps_pass_values_on_and_output_is_built(tmp_path: Path, api: Callable[[Replies], list[str]]) -> None:
    """The second call uses the first response, and the agent gets only the output."""
    sent = api({"/orders/1": httpx.Response(200, json=ORDER), "/pets/5": httpx.Response(200, json=PET)})

    result = make_server(tmp_path, RECIPE).call_tool("getOrderWithPet", {"orderId": 1})

    assert not result["isError"]
    assert json.loads(result["content"][0]["text"]) == {"status": "placed", "pet": PET}
    assert sent == ["/orders/1", "/pets/5"]


@pytest.mark.parametrize("text", ['{"id": 5}', "plain text", ""])
def test_without_output_the_last_response_is_returned(tmp_path: Path, api: Callable[[Replies], list[str]], text: str) -> None:
    """The response of the last step is passed on as it came, JSON or not."""
    api({"/orders/1": httpx.Response(200, json=ORDER), "/pets/5": httpx.Response(200, text=text)})

    result = make_server(tmp_path, recipe(output=None)).call_tool("getOrderWithPet", {"orderId": 1})

    assert result == {"content": [{"type": "text", "text": text}], "isError": False}


def test_body_is_built_from_references(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A step may send a request body with values of earlier steps inside; an input that was not given is left out."""
    bodies: list[Any] = []
    original = httpx.AsyncClient

    def handle(request: httpx.Request) -> httpx.Response:
        """
        Record the body of the order and answer both calls.

        :param request: The request.
        :returns: The pet or the order.
        """
        if request.method == "POST":
            bodies.append(json.loads(request.content))

        return httpx.Response(200, json=PET if request.method == "GET" else ORDER)

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs))
    schema = {"type": "object", "properties": {"petId": {"type": "integer"}, "quantity": {"type": "integer"}}, "required": ["petId"]}
    steps = [
        {"id": "pet", "tool": "getPet", "arguments": {"petId": "$input.petId"}},
        {"id": "order", "tool": "placeOrder", "arguments": {"body": {"petId": "$pet.id", "quantity": "$input.quantity"}}},
    ]

    result = make_server(tmp_path, recipe(inputSchema=schema, steps=steps, output=None)).call_tool("getOrderWithPet", {"petId": 5})

    assert not result["isError"], result
    assert bodies == [{"petId": 5}]


def test_invalid_arguments_make_no_request(tmp_path: Path, api: Callable[[Replies], list[str]]) -> None:
    """The arguments of a multi-step tool are checked against its own schema first."""
    sent = api({})

    result = make_server(tmp_path, RECIPE).call_tool("getOrderWithPet", {"orderId": "x"})

    assert result["isError"] and "orderId" in result["content"][0]["text"]
    assert sent == []


def test_failed_step_stops_the_run_and_lists_finished_steps(tmp_path: Path, api: Callable[[Replies], list[str]]) -> None:
    """The agent learns which step failed, why, and what was already done; later steps do not run."""
    order = {"petId": 5}
    sent = api({"/orders/1": httpx.Response(200, json=order), "/pets/5": httpx.Response(404, text="Pet not found")})
    steps = [*RECIPE["steps"], {"id": "all", "tool": "listOrders"}]

    result = make_server(tmp_path, recipe(steps=steps)).call_tool("getOrderWithPet", {"orderId": 1})

    assert result["isError"]
    assert result["content"][0]["text"] == 'Step pet (getPet) failed: HTTP 404: Pet not found\nCompleted steps:\norder: {"petId": 5}'
    assert sent == ["/orders/1", "/pets/5"]


@pytest.mark.parametrize(
    ("first", "reason"),
    [
        (httpx.ConnectError("down"), "API request failed"),
        (httpx.Response(500, text="boom"), "HTTP 500: boom"),
    ],
)
def test_failure_of_the_first_step(tmp_path: Path, api: Callable[[Replies], list[str]], first: httpx.Response | Exception, reason: str) -> None:
    """With nothing done yet the list of finished steps is empty."""
    sent = api({"/orders/1": first})

    text = make_server(tmp_path, RECIPE).call_tool("getOrderWithPet", {"orderId": 1})["content"][0]["text"]

    assert text.startswith("Step order (getOrder) failed: ") and reason in text
    assert text.endswith("Completed steps:\n(none)")
    assert sent == ["/orders/1"]


@pytest.mark.parametrize("response", [{"petId": None}, {"petId": "x"}, {}, []])
def test_unusable_value_from_a_step_stops_before_the_next_request(
    tmp_path: Path, api: Callable[[Replies], list[str]], response: Any
) -> None:
    """A missing or wrongly typed value fails the step that needs it, without calling the API."""
    sent = api({"/orders/1": httpx.Response(200, json=response)})

    result = make_server(tmp_path, RECIPE).call_tool("getOrderWithPet", {"orderId": 1})

    assert result["isError"] and "Step pet (getPet) failed" in result["content"][0]["text"]
    assert sent == ["/orders/1"]


def test_empty_list_stops_before_the_next_request(tmp_path: Path, api: Callable[[Replies], list[str]]) -> None:
    """``$orders.0.petId`` of an empty list names the step and the reference."""
    sent = api({"/orders": httpx.Response(200, json=[])})
    steps = [{"id": "orders", "tool": "listOrders"}, {"id": "pet", "tool": "getPet", "arguments": {"petId": "$orders.0.petId"}}]

    result = make_server(tmp_path, recipe(steps=steps, output=None)).call_tool("getOrderWithPet", {"orderId": 1})

    text = result["content"][0]["text"]
    assert result["isError"] and "Step pet (getPet) failed" in text and "$orders.0.petId" in text
    assert sent == ["/orders"]


def test_missing_output_value_reports_every_step_as_done(tmp_path: Path, api: Callable[[Replies], list[str]]) -> None:
    """If only the output cannot be built, the agent still sees that all calls were made."""
    api({"/orders/1": httpx.Response(200, json={"petId": 5}), "/pets/5": httpx.Response(200, json=PET)})

    result = make_server(tmp_path, RECIPE).call_tool("getOrderWithPet", {"orderId": 1})

    text = result["content"][0]["text"]
    assert result["isError"] and text.startswith("Building the output failed: ") and "$order.status" in text
    assert "\norder: " in text and "\npet: " in text


async def test_multi_step_tools_are_listed_after_the_others(tmp_path: Path) -> None:
    """The client sees a multi-step tool like any other tool."""
    server = make_server(tmp_path, RECIPE)
    server._load_tools()

    response = await server._process(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}))

    tools = response["result"]["tools"]
    assert [tool["name"] for tool in tools] == [*[tool.name for tool in api_tools()], "getOrderWithPet"]
    assert tools[-1] == {
        **{name: RECIPE[name] for name in ("name", "description", "inputSchema")}, "annotations": {"readOnlyHint": True, "destructiveHint": False},
    }


def test_invalid_recipe_is_skipped_with_a_warning(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """One broken recipe does not take the server or the other recipes down."""
    server = make_server(tmp_path, recipe(name="broken", steps=[]), RECIPE, RECIPE)

    with caplog.at_level(logging.WARNING, logger="auto_mcp"):
        names = [tool.name for tool in server.list_tools()]

    assert "broken" not in names and names.count("getOrderWithPet") == 1
    assert len(caplog.records) == 2 and "broken" in caplog.records[0].message


def test_tools_shows_the_steps(tmp_path: Path) -> None:
    """``automcp tools`` shows which tools a multi-step tool calls."""
    result = CliRunner().invoke(make_server(tmp_path, RECIPE)._cli(), ["tools"])

    assert result.exit_code == 0, result.output
    assert "getOrder → getPet" in result.output


def test_check_reports_invalid_recipes(write_json: Callable[[str, dict[str, Any]], Path], tmp_path: Path) -> None:
    """``check`` fails on a recipe that the server would skip."""
    spec = write_json("openapi.json", {"paths": {"/a": {"get": {"operationId": "a"}}}})
    server = AutoMCP(False, str(spec), tools_file=str(tmp_path / "tools.json"))
    server.generate_tools()
    clean = CliRunner().invoke(server._cli(), ["check"])
    ToolsFile(tmp_path / "tools.json").write_recipes([RECIPE])

    result = CliRunner().invoke(server._cli(), ["check"])

    assert clean.exit_code == 0, clean.output
    assert result.exit_code == 1 and "getOrderWithPet" in result.output and "unknown tool getOrder" in result.output


def test_generate_tools_warns_about_recipes_it_broke(
    write_json: Callable[[str, dict[str, Any]], Path], tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """When a tool disappears from the spec, the recipe that used it is reported and kept."""
    server = make_server(tmp_path, RECIPE)
    write_json("openapi.json", {"paths": {}})

    with caplog.at_level(logging.WARNING, logger="auto_mcp"):
        server.generate_tools()

    assert any("unknown tool getOrder" in record.message for record in caplog.records)
    assert ToolsFile(tmp_path / "tools.json").read_recipes() == [RECIPE]


def test_generate_descriptions_leaves_multi_step_tools_alone(tmp_path: Path) -> None:
    """Only API tools are described; the recipes stay as they are."""
    model = FakeModel([Submission(description="Better", access="read") for _ in api_tools()])
    server = make_server(tmp_path, RECIPE, llm=LLMService("fake:model", model=model))
    skipped = [argument for tool in api_tools() for argument in ("--skip-tool", tool.name)]

    result = CliRunner().invoke(server._cli(), ["generate", "descriptions", *skipped])

    assert result.exit_code == 0, result.output
    assert len(model.calls) == len(api_tools())
    assert ToolsFile(tmp_path / "tools.json").read_recipes() == [RECIPE]


def test_unexpected_failure_of_a_step_still_reports_finished_steps(
    tmp_path: Path, api: Callable[[Replies], list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whatever breaks a later step, the agent must learn what was already done."""
    api({"/orders/1": httpx.Response(200, json=ORDER)})
    server = make_server(tmp_path, RECIPE)
    original = server._context.api_client.call

    async def call(tool: Any, arguments: dict[str, Any]) -> httpx.Response:
        """
        Break the second step.

        :param tool: The called tool.
        :param arguments: Its arguments.
        :returns: The response of the first step.
        :raises KeyError: for ``getPet``.
        """
        if tool.name == "getPet":
            raise KeyError("petId")

        return await original(tool, arguments)

    monkeypatch.setattr(server._context.api_client, "call", call)

    text = server.call_tool("getOrderWithPet", {"orderId": 1})["content"][0]["text"]

    assert "Step pet (getPet) failed" in text and "order: {" in text


def test_multi_step_tool_is_as_dangerous_as_its_worst_step(tmp_path: Path) -> None:
    """One deleting step makes the whole tool destructive, whatever the recipe claims; the table shows the level."""
    steps = [RECIPE["steps"][0], {"id": "gone", "tool": "deletePet", "arguments": {"petId": "$order.petId"}}]
    server = make_server(tmp_path, recipe(steps=steps, output=None, access="read"))

    tool = server.list_tools()[-1]
    table = CliRunner().invoke(server._cli(), ["tools"]).output

    assert tool.model_dump(by_alias=True)["annotations"] == {"readOnlyHint": False, "destructiveHint": True}
    assert "destructive" in next(line for line in table.splitlines() if "getOrderWithPet" in line)
