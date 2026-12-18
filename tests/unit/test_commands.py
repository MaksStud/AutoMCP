import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from auto_mcp import AutoMCP
from auto_mcp.cli.project import main
from tests.unit.fakes import FakeModel, call

PARAMETER = {"name": "petId", "in": "path", "required": True, "schema": {"type": "integer"}}
SPEC = {"paths": {
    "/pets/{petId}": {"get": {"operationId": "getPet", "parameters": [PARAMETER]}},
    "/others/{petId}": {"get": {"operationId": "getOther", "parameters": [PARAMETER]}},
}}
SUBMIT = {"description": "Better", "parameters": {"petId": "Pet id"}}


def run_llm_context(
    model: FakeModel, monkeypatch: pytest.MonkeyPatch, write_json: Callable[[str, dict[str, Any]], Path], args: list[str], descriptions: Path | None
) -> Any:
    """
    Run ``llm-context run`` on a server for ``SPEC`` with ``make_model`` replaced by a fake.

    :param model: The fake model.
    :param monkeypatch: Pytest's monkeypatch fixture.
    :param write_json: Helper that writes the spec.
    :param args: Arguments after the ``llm-context run`` command.
    :param descriptions: The ``descriptions`` file given to ``AutoMCP``, or ``None``.
    :returns: The ``CliRunner`` result.
    """
    monkeypatch.setattr("auto_mcp.server.make_model", lambda name: model)
    spec = write_json("spec.json", SPEC)
    server = AutoMCP(False, str(spec), base_url="http://api.test", headers={"X-Key": "a=b"}, descriptions=str(descriptions) if descriptions else None)

    return CliRunner().invoke(server._cli(), ["llm-context", "run", *args])


def test_llm_context_run_writes_the_descriptions_file(monkeypatch: pytest.MonkeyPatch, write_json: Callable[[str, dict[str, Any]], Path], tmp_path: Path) -> None:
    """``llm-context run`` describes every tool and writes the file given as ``descriptions``."""
    out = tmp_path / "overrides.json"
    model = FakeModel([call("submit", SUBMIT), call("submit", SUBMIT)])

    result = run_llm_context(model, monkeypatch, write_json, ["--skip-tool", "getPet", "--skip-tool", "getOther"], out)

    assert result.exit_code == 0, result.output
    assert json.loads(out.read_text())["tools"] == {"getPet": SUBMIT, "getOther": SUBMIT}


def test_llm_context_run_uses_server_headers_and_skips_named_tools(
    monkeypatch: pytest.MonkeyPatch, write_json: Callable[[str, dict[str, Any]], Path], tmp_path: Path, mock_api: list[httpx.Request]
) -> None:
    """The model's API calls carry the headers given to ``AutoMCP``; a skipped tool is not called."""
    model = FakeModel([call("call_api", {"petId": 1}), call("submit", SUBMIT), call("submit", SUBMIT)])

    result = run_llm_context(model, monkeypatch, write_json, ["--skip-tool", "getOther"], tmp_path / "o.json")

    assert result.exit_code == 0, result.output
    assert len(mock_api) == 1 and mock_api[0].headers["x-key"] == "a=b"


def test_llm_context_run_rejects_unknown_skip_tool_name(monkeypatch: pytest.MonkeyPatch, write_json: Callable[[str, dict[str, Any]], Path], tmp_path: Path) -> None:
    """A mistyped ``--skip-tool`` stops the run before any call is made."""
    out = tmp_path / "o.json"

    result = run_llm_context(FakeModel([]), monkeypatch, write_json, ["--skip-tool", "getpet"], out)

    assert result.exit_code != 0
    assert "getpet" in str(result.exception) + result.output
    assert not out.exists()


def test_llm_context_run_needs_a_descriptions_file(monkeypatch: pytest.MonkeyPatch, write_json: Callable[[str, dict[str, Any]], Path]) -> None:
    """Without ``descriptions=...`` there is nowhere to write, and the command says so."""
    result = run_llm_context(FakeModel([]), monkeypatch, write_json, [], None)

    assert result.exit_code != 0
    assert "descriptions" in str(result.exception) + result.output


def test_automcp_runs_main_py_of_the_current_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """``automcp <args>`` runs ``./main.py`` as ``__main__`` with those arguments."""
    (tmp_path / "main.py").write_text("import sys\nprint(__name__, sys.argv[1:])\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["automcp", "llm-context", "run"])

    main()

    assert capsys.readouterr().out.strip() == "__main__ ['llm-context', 'run']"


def test_automcp_without_main_py_only_knows_init(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Outside a server folder server commands are refused; only ``init`` is there."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["automcp", "tools"])

    with pytest.raises(SystemExit) as exit_info:
        main()

    assert exit_info.value.code != 0
