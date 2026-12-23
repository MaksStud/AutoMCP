import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from auto_mcp import AutoMCP, LLMService
from auto_mcp.cli.project import ProjectCommandLine
from auto_mcp.descriptions.enrich.arguments import ArgumentSets
from auto_mcp.descriptions.enrich.submission import Submission
from tests.unit.fakes import FakeModel

PARAMETER = {"name": "petId", "in": "path", "required": True, "schema": {"type": "integer"}}
SPEC = {"paths": {
    "/pets/{petId}": {"get": {"operationId": "getPet", "parameters": [PARAMETER]}},
    "/others/{petId}": {"get": {"operationId": "getOther", "parameters": [PARAMETER]}},
}}
SUBMIT = {"description": "Better", "access": "read", "parameters": {"petId": "Pet id"}}


def run_generate_descriptions(
    model: FakeModel, write_json: Callable[[str, dict[str, Any]], Path], args: list[str], tools_file: Path | None
) -> Any:
    """
    Run ``generate descriptions`` on a server for ``SPEC`` with a fake chat model.

    :param model: The fake model.
    :param write_json: Helper that writes the spec.
    :param args: Arguments after the ``generate descriptions`` command.
    :param tools_file: The ``tools_file`` given to ``AutoMCP``, generated first; or ``None``.
    :returns: The ``CliRunner`` result.
    """
    spec = write_json("spec.json", SPEC)
    llm = LLMService("fake:model", model=model)
    server = AutoMCP(False, str(spec), base_url="http://api.test", headers={"X-Key": "a=b"}, tools_file=str(tools_file) if tools_file else None, llm=llm)
    if tools_file is not None:
        server.generate_tools()

    return CliRunner().invoke(server._cli(), ["generate", "descriptions", *args])


def test_generate_descriptions_writes_into_the_tools_file(write_json: Callable[[str, dict[str, Any]], Path], tmp_path: Path) -> None:
    """``generate descriptions`` describes every tool and writes the texts into the tools of ``tools_file``."""
    out = tmp_path / "tools.json"
    model = FakeModel([Submission(**SUBMIT), Submission(**SUBMIT)])

    result = run_generate_descriptions(model, write_json, ["--skip-tool", "getPet", "--skip-tool", "getOther"], out)

    assert result.exit_code == 0, result.output
    tools = json.loads(out.read_text())["tools"]
    assert [(tool["name"], tool["description"], tool["described"]) for tool in tools] == [("getPet", "Better", True), ("getOther", "Better", True)]
    assert tools[0]["inputSchema"]["properties"]["petId"]["description"] == "Pet id"


def test_generate_descriptions_uses_server_headers_and_skips_named_tools(
    write_json: Callable[[str, dict[str, Any]], Path], tmp_path: Path, mock_api: list[httpx.Request]
) -> None:
    """The API calls carry the headers given to ``AutoMCP``; a skipped tool is not called."""
    model = FakeModel([ArgumentSets(sets=['{"petId": 1}']), Submission(**SUBMIT), Submission(**SUBMIT)])

    result = run_generate_descriptions(model, write_json, ["--skip-tool", "getOther"], tmp_path / "o.json")

    assert result.exit_code == 0, result.output
    assert len(mock_api) == 1 and mock_api[0].headers["x-key"] == "a=b"


def test_generate_descriptions_rejects_unknown_skip_tool_name(write_json: Callable[[str, dict[str, Any]], Path], tmp_path: Path) -> None:
    """A mistyped ``--skip-tool`` stops the run before any call is made."""
    out = tmp_path / "o.json"

    result = run_generate_descriptions(FakeModel([]), write_json, ["--skip-tool", "getpet"], out)

    assert result.exit_code != 0
    assert "getpet" in str(result.exception) + result.output
    assert "described" not in out.read_text()


def test_generate_descriptions_needs_a_tools_file(write_json: Callable[[str, dict[str, Any]], Path]) -> None:
    """Without ``tools_file=...`` there is nowhere to write, and the command says so."""
    result = run_generate_descriptions(FakeModel([]), write_json, [], None)

    assert result.exit_code != 0
    assert "tools_file=" in str(result.exception) + result.output


def test_automcp_runs_main_py_of_the_current_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """``automcp <args>`` runs ``./main.py`` as ``__main__`` with those arguments."""
    (tmp_path / "main.py").write_text("import sys\nprint(__name__, sys.argv[1:])\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["automcp", "generate", "descriptions"])

    ProjectCommandLine.main()

    assert capsys.readouterr().out.strip() == "__main__ ['generate', 'descriptions']"


def test_automcp_without_main_py_only_knows_init(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Outside a server folder server commands are refused; only ``init`` is there."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["automcp", "tools"])

    with pytest.raises(SystemExit) as exit_info:
        ProjectCommandLine.main()

    assert exit_info.value.code != 0


def test_llm_context_command_is_gone() -> None:
    """The old command name is not kept as an alias."""
    assert CliRunner().invoke(AutoMCP(False, "x.json")._cli(), ["llm-context", "run"]).exit_code == 2
