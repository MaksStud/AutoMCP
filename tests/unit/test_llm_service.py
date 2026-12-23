from pathlib import Path
from typing import Any

import pytest

from auto_mcp import AutoMCP, LLMService
from auto_mcp.constants import DEFAULT_LLM_MODEL
from auto_mcp.llm import service


@pytest.fixture
def created(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, Any]]]:
    """
    Clear the ``LLM_*`` variables and record the chat models that are created.

    :returns: The list that collects the model names with the keyword arguments.
    """
    # Set first, so that whatever a test loads from .env is removed afterwards too.
    for name in ("LLM_MODEL", "LLM_API_KEY"):
        monkeypatch.setenv(name, "x")
        monkeypatch.delenv(name)
    calls: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(service, "init_chat_model", lambda name, **options: calls.append((name, options)))

    return calls


@pytest.mark.parametrize(
    ("given", "variable", "expected"),
    [(None, None, DEFAULT_LLM_MODEL), (None, "", DEFAULT_LLM_MODEL), (None, "openai:gpt", "openai:gpt"), ("anthropic:claude", "openai:gpt", "anthropic:claude")],
)
def test_model_name_comes_from_code_then_environment(
    created: list[tuple[str, dict[str, Any]]], monkeypatch: pytest.MonkeyPatch, given: str | None, variable: str | None, expected: str
) -> None:
    """A model named in code wins over ``LLM_MODEL``, which wins over the default."""
    llm = LLMService(given)
    if variable is not None:
        monkeypatch.setenv("LLM_MODEL", variable)

    llm.model

    assert created == [(expected, {})]


@pytest.mark.parametrize(
    ("model", "variable", "options"),
    [
        (None, "openai:gpt", {"api_key": "secret"}),
        ("openai:other", "openai:gpt", {"api_key": "secret"}),
        ("openai:gpt", None, {"api_key": "secret"}),
        ("anthropic:claude", "openai:gpt", {}),
    ],
)
def test_key_goes_only_to_its_own_provider(
    created: list[tuple[str, dict[str, Any]]], monkeypatch: pytest.MonkeyPatch, model: str | None, variable: str | None, options: dict[str, str]
) -> None:
    """``LLM_API_KEY`` is not sent to another provider than the one ``LLM_MODEL`` names."""
    monkeypatch.setenv("LLM_API_KEY", "secret")
    if variable is not None:
        monkeypatch.setenv("LLM_MODEL", variable)

    LLMService(model).model

    assert created[0][1] == options


def test_run_reads_the_env_file(created: list[tuple[str, dict[str, Any]]], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """``.env`` of the current folder is loaded; variables that are already set win."""
    (tmp_path / ".env").write_text("LLM_MODEL=openai:from-file\nLLM_API_KEY=from-file\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LLM_API_KEY", "from-shell")
    server = AutoMCP(False, "openapi.json")
    monkeypatch.setattr(server, "_cli", lambda: lambda: server._llm.model)

    server.run()

    assert created == [("openai:from-file", {"api_key": "from-shell"})]
