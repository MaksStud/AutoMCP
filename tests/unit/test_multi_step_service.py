import json
import logging
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner, Result

from auto_mcp import AutoMCP, LLMService
from auto_mcp.multi_step.drafts import RecipeAssembler, RecipeDraft, RecipeDrafts, TaskAnswer
from auto_mcp.openapi.tools import Tool
from auto_mcp.tools_file.file import ToolsFile
from tests.unit.fakes import FakeModel
from tests.unit.multi_step_helpers import RECIPE, api_tools


def draft(name: str = "getOrderWithPet", **fields: Any) -> RecipeDraft:
    """
    Build the answer a model gives for the usual recipe.

    :param name: The recipe name.
    :param fields: Fields to replace.
    :returns: The draft.
    """
    usual = {
        "name": name,
        "description": RECIPE["description"],
        "inputs": [{"name": "orderId", "tool": "getOrder", "argument": "orderId", "required": True}],
        "steps": [
            {"id": "order", "tool": "getOrder", "arguments": [{"path": "orderId", "value": "$input.orderId"}]},
            {"id": "pet", "tool": "getPet", "arguments": [{"path": "petId", "value": "$order.petId"}]},
        ],
        "output": [{"name": "status", "value": "$order.status"}, {"name": "pet", "value": "$pet"}],
    }

    return RecipeDraft.model_validate({**usual, **fields})


def generate(tmp_path: Path, model: FakeModel, *args: str, recipes: list[Any] | None = None, tools: list[Tool] | None = None) -> Result:
    """
    Run ``generate multi-step-tools`` on a file with the usual API tools.

    :param tmp_path: The folder of the tools file.
    :param model: The fake model.
    :param args: Arguments of the command.
    :param recipes: What ``multi_step_tools`` has before the run.
    :param tools: The API tools; ``None`` for the usual ones.
    :returns: The ``CliRunner`` result.
    """
    file = ToolsFile(tmp_path / "tools.json")
    file.write_tools(api_tools() if tools is None else tools)
    file.write_recipes(recipes or [])
    server = AutoMCP(False, "openapi.json", tools_file=str(tmp_path / "tools.json"), llm=LLMService("fake:model", model=model))

    return CliRunner().invoke(server._cli(), ["generate", "multi-step-tools", *args])


def saved(tmp_path: Path) -> list[Any]:
    """
    Read the recipes of the tools file.

    :param tmp_path: The folder of the file.
    :returns: The entries of ``multi_step_tools``.
    """
    return ToolsFile(tmp_path / "tools.json").read_recipes()


def test_draft_becomes_the_recipe_of_the_design() -> None:
    """The flat answer of the model is turned into the format of the file."""
    assert RecipeAssembler(api_tools()).assemble(draft()) == RECIPE


def test_nested_paths_and_literals() -> None:
    """Dotted paths build one body, and literals get the type the argument needs."""
    note = {"type": "object", "properties": {"note": {"type": "string"}}}
    tools = [*api_tools(), Tool(name="find", input_schema=note, method="get", path="/find", param_locations={"note": "query"})]
    steps = [
        {"id": "a", "tool": "placeOrder", "arguments": [{"path": "body.petId", "value": "5"}, {"path": "body.quantity", "value": "$input.count"}]},
        {"id": "b", "tool": "find", "arguments": [{"path": "note", "value": "5"}]},
        {"id": "c", "tool": "find", "arguments": [{"path": "note", "value": '"quoted"'}]},
        {"id": "d", "tool": "other", "arguments": [{"path": "flag", "value": "true"}, {"path": "status", "value": "available"}]},
    ]
    inputs = [{"name": "count", "tool": "placeOrder", "argument": "body.quantity", "required": False}]

    recipe = RecipeAssembler(tools).assemble(draft(steps=steps, inputs=inputs, output=[]))

    assert [step["arguments"] for step in recipe["steps"]] == [
        {"body": {"petId": 5, "quantity": "$input.count"}}, {"note": "5"}, {"note": "quoted"}, {"flag": True, "status": "available"},
    ]
    assert recipe["inputSchema"] == {"type": "object", "properties": {"count": {"type": "integer", "description": "How many"}}, "required": []}
    assert "output" not in recipe


@pytest.mark.parametrize(
    "fields",
    [
        {"inputs": [{"name": "x", "tool": "gone", "argument": "x", "required": True}]},
        {"inputs": [{"name": "x", "tool": "getOrder", "argument": "gone", "required": True}]},
        {"steps": [{"id": "a", "tool": "placeOrder", "arguments": [{"path": "body", "value": "5"}, {"path": "body.petId", "value": "5"}]}]},
    ],
)
def test_draft_that_cannot_be_assembled_is_an_error(fields: dict[str, Any]) -> None:
    """An input copied from nowhere, or a path through a plain value, is refused."""
    with pytest.raises(ValueError):
        RecipeAssembler(api_tools()).assemble(draft(**fields))


def test_command_saves_the_recipe(tmp_path: Path) -> None:
    """A valid answer ends up in the file, and the tools stay."""
    result = generate(tmp_path, FakeModel([RecipeDrafts(tools=[draft()])]))

    assert result.exit_code == 0, result.output
    assert saved(tmp_path) == [RECIPE]
    assert len(ToolsFile(tmp_path / "tools.json").read_tools()) == len(api_tools())


def test_model_sees_only_allowed_tools(tmp_path: Path) -> None:
    """``get`` tools by default, others with ``--allow-method``, none named in ``--skip-tool``."""
    default, allowed = FakeModel([RecipeDrafts(tools=[draft()])]), FakeModel([RecipeDrafts(tools=[draft()])])

    generate(tmp_path, default)
    generate(tmp_path, allowed, "--allow-method", "POST", "--skip-tool", "listOrders")

    assert "getOrder" in default.prompt() and "listOrders" in default.prompt()
    assert "placeOrder" not in default.prompt() and "deletePet" not in default.prompt()
    assert "placeOrder" in allowed.prompt() and "listOrders" not in allowed.prompt() and "deletePet" not in allowed.prompt()


def test_prompt_has_response_schemas_and_existing_names(tmp_path: Path) -> None:
    """The model needs the response fields to link steps, and the names it must not repeat."""
    tools = api_tools()
    tools[1].response_schema = None
    model = FakeModel([RecipeDrafts(tools=[draft("other")])])

    generate(tmp_path, model, recipes=[RECIPE], tools=tools)

    assert '"status"' in model.prompt() and "Response schema: unknown" in model.prompt()
    assert "getOrderWithPet" in model.prompt()


@pytest.mark.parametrize(
    "bad",
    [
        draft("bad", steps=[{"id": "o", "tool": "getOrder", "arguments": [{"path": "orderId", "value": "$input.orderId"}]},
                            {"id": "d", "tool": "deletePet", "arguments": [{"path": "petId", "value": "$o.petId"}]}], output=[]),
        draft("bad", steps=[{"id": "o", "tool": "getOrder", "arguments": [{"path": "orderId", "value": "$input.orderId"}]}], output=[]),
        draft("bad", output=[{"name": "x", "value": "$nope"}]),
        draft("bad", inputs=[{"name": "orderId", "tool": "gone", "argument": "orderId", "required": True}]),
        draft("deletePet"),
    ],
    ids=["hidden tool", "one step", "bad reference", "bad input", "name of a hidden tool"],
)
def test_bad_recipe_is_dropped_and_the_good_one_saved(tmp_path: Path, caplog: pytest.LogCaptureFixture, bad: RecipeDraft) -> None:
    """The model cannot bring in a tool it was not shown, nor a recipe that would not run."""
    with caplog.at_level(logging.WARNING, logger="auto_mcp"):
        result = generate(tmp_path, FakeModel([RecipeDrafts(tools=[bad, draft()])]))

    assert result.exit_code == 0, result.output
    assert saved(tmp_path) == [RECIPE]
    assert any(bad.name in record.message for record in caplog.records)


def test_existing_entries_are_kept_as_they_are(tmp_path: Path) -> None:
    """Hand-written recipes survive, even broken ones, and their names are not reused."""
    broken = {"name": "mine", "steps": "todo"}
    model = FakeModel([RecipeDrafts(tools=[draft("mine"), draft("new")])])

    generate(tmp_path, model, recipes=[broken, "text"])

    assert saved(tmp_path) == [broken, "text", {**RECIPE, "name": "new"}]


def test_max_tools_limits_the_new_ones(tmp_path: Path) -> None:
    """Only the first ``--max-tools`` recipes are saved."""
    model = FakeModel([RecipeDrafts(tools=[draft("a"), draft("b"), draft("c")])])

    result = generate(tmp_path, model, "--max-tools", "2")

    assert [entry["name"] for entry in saved(tmp_path)] == ["a", "b"]
    assert "2" in result.output


def test_refresh_replaces_everything(tmp_path: Path) -> None:
    """``--refresh`` drops the old recipes, whose names are free again."""
    old = {**RECIPE, "description": "old"}

    generate(tmp_path, FakeModel([RecipeDrafts(tools=[draft()])]), "--refresh", recipes=[old, {"name": "x"}])

    assert saved(tmp_path) == [RECIPE]


@pytest.mark.parametrize("answer", [None, RecipeDrafts(tools=[]), RecipeDrafts(tools=[draft(output=[{"name": "x", "value": "$nope"}])])])
def test_refresh_without_a_usable_answer_keeps_the_file(tmp_path: Path, answer: RecipeDrafts | None) -> None:
    """A useless answer does not wipe the recipes and fails the command."""
    result = generate(tmp_path, FakeModel([answer]), "--refresh", recipes=[RECIPE])

    assert result.exit_code == 1
    assert saved(tmp_path) == [RECIPE]


def test_wrong_setups_stop_before_the_model_is_asked(tmp_path: Path) -> None:
    """Unknown ``--skip-tool``, nothing to combine, no tools yet and no ``tools_file`` are explained."""
    model = FakeModel([])
    only_delete = [tool for tool in api_tools() if tool.method == "delete"]

    unknown = generate(tmp_path, model, "--skip-tool", "nope")
    nothing = generate(tmp_path, model, tools=only_delete)
    (tmp_path / "tools.json").write_text(json.dumps({"multi_step_tools": []}), encoding="utf-8")
    not_generated = CliRunner().invoke(AutoMCP(False, "x.json", tools_file=str(tmp_path / "tools.json"))._cli(), ["generate", "multi-step-tools"])
    not_set = CliRunner().invoke(AutoMCP(False, "x.json")._cli(), ["generate", "multi-step-tools"])

    assert [result.exit_code for result in (unknown, nothing, not_generated, not_set)] == [1, 1, 1, 1]
    assert "nope" in unknown.output and "--allow-method" in nothing.output
    assert "automcp generate tools" in not_generated.output and "tools_file=" in not_set.output
    assert model.calls == []


def test_each_task_gives_one_tool(tmp_path: Path) -> None:
    """Every ``--task`` is asked for on its own; a later one sees the names already used."""
    model = FakeModel([TaskAnswer(tool=draft("a")), TaskAnswer(tool=draft("b"))])

    result = generate(tmp_path, model, "--task", "Show an order", "--task", "Show a pet", "--max-tools", "1")

    assert result.exit_code == 0, result.output
    assert [entry["name"] for entry in saved(tmp_path)] == ["a", "b"]
    assert "Show an order" in model.prompt(0) and "Show a pet" not in model.prompt(0)
    assert "Show a pet" in model.prompt(1) and "already exist, do not repeat them: a" in model.prompt(1)


def test_task_adds_to_the_saved_tools(tmp_path: Path) -> None:
    """Without ``--refresh`` the tools that are there stay."""
    generate(tmp_path, FakeModel([TaskAnswer(tool=draft("new"))]), "--task", "Show an order", recipes=[RECIPE])

    assert [entry["name"] for entry in saved(tmp_path)] == ["getOrderWithPet", "new"]


def test_impossible_task_is_reported_and_the_others_saved(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """The reason of the model is shown, and nothing is made up instead."""
    model = FakeModel([TaskAnswer(reason="there is no invoice tool"), TaskAnswer(tool=draft())])

    with caplog.at_level(logging.WARNING, logger="auto_mcp"):
        result = generate(tmp_path, model, "--task", "Send an invoice", "--task", "Show an order")

    assert result.exit_code == 0, result.output
    assert saved(tmp_path) == [RECIPE]
    assert "Send an invoice" in caplog.text and "there is no invoice tool" in caplog.text


@pytest.mark.parametrize("answer", [None, TaskAnswer(), TaskAnswer(tool=draft(output=[{"name": "x", "value": "$nope"}]))])
def test_task_without_a_usable_tool_fails_and_keeps_the_file(tmp_path: Path, caplog: pytest.LogCaptureFixture, answer: TaskAnswer | None) -> None:
    """No answer, an empty one or a recipe that cannot run leave the file as it was."""
    with caplog.at_level(logging.WARNING, logger="auto_mcp"):
        result = generate(tmp_path, FakeModel([answer]), "--task", "Show an order", "--refresh", recipes=[RECIPE])

    assert result.exit_code == 1
    assert saved(tmp_path) == [RECIPE]
    assert "Show an order" in caplog.text


def test_task_that_needs_a_hidden_tool_names_the_option(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """The model may say that it needs a tool it must not use; the user learns which option allows it."""
    model = FakeModel([TaskAnswer(reason="an order must be placed", needs=["placeOrder", "madeUp"])])

    with caplog.at_level(logging.WARNING, logger="auto_mcp"):
        generate(tmp_path, model, "--task", "Order a pet", "--skip-tool", "deletePet")

    assert "placeOrder (POST)" in model.prompt() and "deletePet" not in model.prompt()
    assert "--allow-method post" in caplog.text and "madeUp" not in caplog.text


def test_task_cannot_use_a_hidden_tool(tmp_path: Path) -> None:
    """Knowing the name of a hidden tool does not let the model use it."""
    steps = [
        {"id": "o", "tool": "getOrder", "arguments": [{"path": "orderId", "value": "$input.orderId"}]},
        {"id": "d", "tool": "deletePet", "arguments": [{"path": "petId", "value": "$o.petId"}]},
    ]

    result = generate(tmp_path, FakeModel([TaskAnswer(tool=draft(steps=steps, output=[]))]), "--task", "Delete the pet of an order")

    assert result.exit_code == 1 and saved(tmp_path) == []


def test_blank_task_is_refused(tmp_path: Path) -> None:
    """An empty ``--task`` is a mistake, not a request to guess."""
    model = FakeModel([])

    assert generate(tmp_path, model, "--task", "  ").exit_code == 1
    assert model.calls == []
