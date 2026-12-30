import json
import logging
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner, Result

from auto_mcp import AutoMCP
from auto_mcp.prompts.prompt import Prompt
from auto_mcp.prompts.service import PromptsAnswer
from auto_mcp.prompts.validator import PromptValidator
from auto_mcp.tools_file.file import ToolsFile, ToolsFileError
from tests.unit.fakes import FakeModel, fake_llm
from tests.unit.multi_step_helpers import RECIPE, api_tools

PROMPT: dict[str, Any] = {
    "name": "check_order",
    "description": "Check the status of an order",
    "arguments": [
        {"name": "order_id", "description": "Order number", "required": True},
        {"name": "language", "description": "Language of the answer", "required": False},
    ],
    "tools": ["getOrder"],
    "text": 'Get order {order_id} with getOrder. Answer in {language} as {"status": ""}.',
}


def answer(*entries: dict[str, Any], reason: str = "") -> PromptsAnswer:
    """
    Build an answer of the model.

    :param entries: The prompts in it.
    :param reason: Why there are none.
    :returns: The answer.
    """
    return PromptsAnswer(prompts=[Prompt.model_validate(entry) for entry in entries], reason=reason)


def make_file(tmp_path: Path, prompts: list[Any], recipes: list[Any] | None = None) -> ToolsFile:
    """
    Write a tools file with the usual API tools.

    :param tmp_path: Its folder.
    :param prompts: What ``prompts`` has.
    :param recipes: What ``multi_step_tools`` has; ``None`` for nothing.
    :returns: The file.
    """
    file = ToolsFile(tmp_path / "tools.json")
    file.write_tools(api_tools())
    file.write_recipes(recipes or [])
    file.write_prompts(prompts)

    return file


def make_server(tmp_path: Path) -> AutoMCP:
    """
    Create a server on the tools file.

    :param tmp_path: The folder of the file.
    :returns: The server; nothing is loaded yet.
    """
    return AutoMCP(False, "openapi.json", tools_file=str(tmp_path / "tools.json"))


def generate(tmp_path: Path, model: FakeModel, *args: str) -> Result:
    """
    Run ``generate prompts``.

    :param tmp_path: The folder of the tools file.
    :param model: The fake model.
    :param args: Arguments of the command.
    :returns: The ``CliRunner`` result.
    """
    with fake_llm(model):
        return CliRunner().invoke(make_server(tmp_path)._cli(), ["generate", "prompts", *args])


async def call(server: AutoMCP, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """
    Send one request through the server.

    :param server: The server.
    :param method: The JSON-RPC method.
    :param params: The request parameters.
    :returns: The JSON-RPC response.
    """
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}

    return await server._process(json.dumps(request))


async def test_server_lists_and_renders_prompts(tmp_path: Path) -> None:
    """The client sees the public fields; the values go into the text and other braces stay."""
    make_file(tmp_path, [PROMPT])
    server = make_server(tmp_path)
    server._load_tools()

    initialized = (await call(server, "initialize", {"protocolVersion": "2025-03-26"}))["result"]
    listed = (await call(server, "prompts/list"))["result"]
    result = (await call(server, "prompts/get", {"name": "check_order", "arguments": {"order_id": "{language}"}}))["result"]

    assert "prompts" in initialized["capabilities"]
    assert listed == {"prompts": [{key: PROMPT[key] for key in ("name", "description", "arguments")}]}
    text = 'Get order {language} with getOrder. Answer in (not given) as {"status": ""}.'
    assert result == {"description": PROMPT["description"], "messages": [{"role": "user", "content": {"type": "text", "text": text}}]}


@pytest.mark.parametrize(
    ("params", "message"),
    [
        ({"name": "nope"}, "nope"),
        ({}, "Unknown prompt"),
        ({"name": ["check_order"]}, "Unknown prompt"),
        ({"name": "check_order"}, "order_id"),
        ({"name": "check_order", "arguments": {"order_id": ""}}, "order_id"),
        ({"name": "check_order", "arguments": {"order_id": 5}}, "text values"),
        ({"name": "check_order", "arguments": [1]}, "text values"),
    ],
)
async def test_bad_request_is_an_invalid_params_error(tmp_path: Path, params: dict[str, Any], message: str) -> None:
    """An unknown prompt and unusable arguments get ``-32602`` with the reason."""
    make_file(tmp_path, [PROMPT])
    server = make_server(tmp_path)
    server._load_tools()

    error = (await call(server, "prompts/get", params))["error"]

    assert error["code"] == -32602 and message in error["message"]


async def test_without_a_tools_file_there_are_no_prompts() -> None:
    """The list is empty rather than an error."""
    assert (await call(AutoMCP(False, "openapi.json"), "prompts/list"))["result"] == {"prompts": []}


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ("text", "Prompt None"),
        ({"name": "x"}, "text"),
        ({**PROMPT, "name": "check order"}, "letters"),
        ({**PROMPT, "text": " ", "arguments": []}, "blank"),
        ({**PROMPT, "tools": ["gone"]}, "gone"),
        ({**PROMPT, "arguments": PROMPT["arguments"][:1]}, "{language}"),
        ({**PROMPT, "text": "Get {order_id}"}, "language is not used"),
        ({**PROMPT, "arguments": [*PROMPT["arguments"], PROMPT["arguments"][0]]}, "more than once"),
    ],
)
def test_unusable_prompt_is_refused(entry: Any, message: str) -> None:
    """Each rule has a message, and the good prompt next to the bad one stays."""
    prompts, problems = PromptValidator({"getOrder"}).validate_all([entry, {**PROMPT, "name": "good"}])

    assert [prompt.name for prompt in prompts] == ["good"]
    assert len(problems) == 1 and message in problems[0]


def test_repeated_name_is_refused() -> None:
    """The first prompt with a name wins."""
    prompts, problems = PromptValidator({"getOrder"}).validate_all([PROMPT, PROMPT])

    assert len(prompts) == 1 and "already has this name" in problems[0]


def test_check_reports_prompts(tmp_path: Path) -> None:
    """``check`` lists the problems of prompts, and a multi-step tool is a known tool."""
    (tmp_path / "openapi.json").write_text('{"paths": {}}', encoding="utf-8")
    make_file(tmp_path, [{**PROMPT, "tools": ["getOrderWithPet"]}, {**PROMPT, "name": "bad", "tools": ["gone"]}], [RECIPE])
    server = AutoMCP(False, str(tmp_path / "openapi.json"), tools_file=str(tmp_path / "tools.json"))

    problems = [problem for problem in server.check() if problem.startswith("Prompt")]

    assert problems == ["Prompt bad: it uses unknown tool gone"]


def test_other_writers_keep_the_prompts(tmp_path: Path) -> None:
    """Regenerating tools and recipes does not drop the prompts, and the other way round."""
    file = make_file(tmp_path, [PROMPT], [RECIPE])
    file.write_tools(api_tools()[:1])
    file.write_recipes([])

    assert file.read_prompts() == [PROMPT] and len(file.read_tools()) == 1


def test_prompts_of_a_wrong_shape_are_an_error(tmp_path: Path) -> None:
    """``prompts`` must be a list."""
    path = tmp_path / "tools.json"
    path.write_text('{"tools": [], "prompts": {}}', encoding="utf-8")

    with pytest.raises(ToolsFileError, match="must look like"):
        ToolsFile(path).read_prompts()


def test_command_adds_usable_prompts(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Hand-written entries stay, broken and repeated answers are dropped with a warning, the limit holds."""
    file = make_file(tmp_path, [PROMPT, "broken"])
    new = [{**PROMPT, "name": name} for name in ("check_order", "a", "b", "c")]
    new[1]["tools"] = ["deletePet"]

    with caplog.at_level(logging.WARNING, logger="auto_mcp"):
        result = generate(tmp_path, FakeModel([answer(*new, {**PROMPT, "name": "d"})]), "--max-prompts", "2")

    assert result.exit_code == 0 and "Generated 2 prompts." in result.output
    assert file.read_prompts() == [PROMPT, "broken", new[2], new[3]]
    assert "deletePet" in caplog.text and "already has this name" in caplog.text


def test_model_sees_only_allowed_tools(tmp_path: Path) -> None:
    """``get`` tools by default; a multi-step tool only if all of its steps are allowed."""
    writing = {**RECIPE, "name": "getAndDelete", "output": None, "steps": [
        RECIPE["steps"][0], {"id": "gone", "tool": "deletePet", "arguments": {"petId": "$order.petId"}},
    ]}
    make_file(tmp_path, [], [RECIPE, writing])
    default, allowed, skipped = (FakeModel([answer(PROMPT)]) for _ in range(3))

    generate(tmp_path, default, "--refresh")
    generate(tmp_path, allowed, "--refresh", "--allow-method", "DELETE")
    generate(tmp_path, skipped, "--refresh", "--skip-tool", "getPet")

    assert "getOrderWithPet" in default.prompt() and "getAndDelete" not in default.prompt() and "placeOrder" not in default.prompt()
    assert "getAndDelete" in allowed.prompt() and "Tool: deletePet" in allowed.prompt()
    assert "Tool: getPet" not in skipped.prompt() and "getOrderWithPet" not in skipped.prompt()


def test_each_task_gives_one_prompt(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """A task is asked for on its own; one that cannot be done is reported with the reason."""
    file = make_file(tmp_path, [])
    first, second = {**PROMPT, "name": "a"}, {**PROMPT, "name": "b"}
    model = FakeModel([answer(first, second), answer(reason="no invoices here"), None, answer(second)])

    with caplog.at_level(logging.WARNING, logger="auto_mcp"):
        result = generate(tmp_path, model, "--task", "One", "--task", "Two", "--task", "Three", "--task", "Four")

    assert result.exit_code == 0, result.output
    assert file.read_prompts() == [first, second]
    assert "Two" in caplog.text and "no invoices here" in caplog.text and "Three" in caplog.text
    assert model.prompt(3).endswith("do not repeat them: a")


@pytest.mark.parametrize("reply", [None, answer(), answer({**PROMPT, "tools": ["gone"]})])
def test_refresh_without_a_usable_answer_keeps_the_file(tmp_path: Path, reply: PromptsAnswer | None) -> None:
    """A useless answer does not wipe the prompts and fails the command."""
    file = make_file(tmp_path, [PROMPT])

    assert generate(tmp_path, FakeModel([reply]), "--refresh").exit_code == 1
    assert file.read_prompts() == [PROMPT]


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--task", " "], "--task"),
        (["--skip-tool", "nope"], "nope"),
        (["--skip-tool", "getOrder", "--skip-tool", "getPet", "--skip-tool", "listOrders"], "--allow-method"),
    ],
)
def test_wrong_options_stop_before_the_model_is_asked(tmp_path: Path, args: list[str], message: str) -> None:
    """The reason is shown and nothing is requested."""
    make_file(tmp_path, [])
    model = FakeModel([])

    result = generate(tmp_path, model, *args)

    assert result.exit_code == 1 and message in result.output
    assert model.calls == []


def test_generating_needs_a_tools_file() -> None:
    """Without ``tools_file`` there is nowhere to write."""
    result = CliRunner().invoke(AutoMCP(False, "x.json")._cli(), ["generate", "prompts"])

    assert result.exit_code == 1 and "tools_file=" in result.output
