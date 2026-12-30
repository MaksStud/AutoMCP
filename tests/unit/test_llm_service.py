from pathlib import Path
from typing import Any

import click
import pytest
from typer.testing import CliRunner

from auto_mcp import AutoMCP, LLMService
from auto_mcp.llm import service

Created = list[tuple[str, dict[str, Any]]]


@pytest.fixture
def created(monkeypatch: pytest.MonkeyPatch) -> Created:
    """
    Record the chat models that are created.

    :returns: The list that collects the model names with the keyword arguments.
    """
    calls: Created = []
    monkeypatch.setattr(service, "init_chat_model", lambda name, **options: calls.append((name, options)))

    return calls


@pytest.mark.parametrize(
    ("model", "variable", "options"),
    [
        ("openai:gpt", "openai:gpt", {"api_key": "secret"}),
        ("openai:other", "openai:gpt", {"api_key": "secret"}),
        ("openai:gpt", None, {"api_key": "secret"}),
        ("anthropic:claude", "openai:gpt", {}),
    ],
)
def test_key_goes_only_to_its_own_provider(
    created: Created, monkeypatch: pytest.MonkeyPatch, model: str, variable: str | None, options: dict[str, str]
) -> None:
    """``LLM_API_KEY`` is not sent to another provider than the one ``LLM_MODEL`` names."""
    monkeypatch.setenv("LLM_API_KEY", "secret")
    monkeypatch.delenv("LLM_MODEL")
    if variable is not None:
        monkeypatch.setenv("LLM_MODEL", variable)

    LLMService(model).model

    assert created == [(model, options)]


def test_empty_key_is_not_sent(created: Created) -> None:
    """With ``LLM_API_KEY=`` left empty the provider's package looks for its own variable."""
    LLMService("fake:model").model

    assert created == [("fake:model", {})]


@pytest.mark.parametrize("command", ["descriptions", "multi-step-tools", "prompts"])
@pytest.mark.parametrize(("args", "expected"), [([], "fake:model"), (["--model", "openai:gpt"], "openai:gpt")])
def test_model_comes_from_the_option_then_the_variable(
    monkeypatch: pytest.MonkeyPatch, command: str, args: list[str], expected: str
) -> None:
    """``--model`` wins over ``LLM_MODEL``."""
    server = AutoMCP(False, "openapi.json")
    used: list[str] = []
    monkeypatch.setattr(server, "enrich", lambda model, *rest: used.append(model))
    monkeypatch.setattr(server, "generate_multi_step_tools", lambda model, *rest: used.append(model) or 1)
    monkeypatch.setattr(server, "generate_prompts", lambda model, *rest: used.append(model) or 1)

    result = CliRunner().invoke(server._cli(), ["generate", command, *args])

    assert result.exit_code == 0, result.output
    assert used == [expected]


@pytest.mark.parametrize("command", ["descriptions", "multi-step-tools", "prompts"])
def test_missing_model_is_an_error(monkeypatch: pytest.MonkeyPatch, command: str) -> None:
    """Without a model the command stops and names the option and the variable."""
    monkeypatch.delenv("LLM_MODEL")

    result = CliRunner().invoke(AutoMCP(False, "openapi.json")._cli(), ["generate", command])

    # On GitHub Actions the message is coloured, and the codes split the name of the option.
    output = click.unstyle(result.output)
    assert result.exit_code == 2
    assert "--model" in output and "LLM_MODEL" in output


def test_run_reads_the_env_file(created: Created, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """``.env`` of the current folder is loaded; variables that are already set win."""
    (tmp_path / ".env").write_text("LLM_MODEL=openai:from-file\nLLM_API_KEY=from-file\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LLM_MODEL")
    monkeypatch.setenv("LLM_API_KEY", "from-shell")
    server = AutoMCP(False, "openapi.json")
    monkeypatch.setattr(server, "_cli", lambda: lambda: LLMService(service.os.environ["LLM_MODEL"]).model)

    server.run()

    assert created == [("openai:from-file", {"api_key": "from-shell"})]
