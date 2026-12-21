from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner, Result

from auto_mcp import AutoMCP
from auto_mcp.cli.project import ProjectCommandLine
from auto_mcp.constants import APP_FILE
from auto_mcp.descriptions.overrides import DescriptionOverrides

WriteJson = Callable[[str, dict[str, Any]], Path]
PARAMETER = {"name": "petId", "in": "path", "required": True, "schema": {"type": "integer"}}
SPEC = {"paths": {"/pets/{petId}": {"get": {"operationId": "getPet", "summary": "Get a pet", "parameters": [PARAMETER]}}}}


def make(write_json: WriteJson, **options: Any) -> AutoMCP:
    """
    Create a server for ``SPEC`` without loading anything.

    :param write_json: Helper that writes the spec.
    :param options: Extra ``AutoMCP`` arguments.
    :returns: The server.
    """
    return AutoMCP(False, str(write_json("spec.json", SPEC)), base_url="http://api.test", **options)


def invoke(server: AutoMCP, args: list[str]) -> Result:
    """
    Run the server's command line.

    :param server: The server.
    :param args: Command line arguments.
    :returns: The ``CliRunner`` result.
    """
    return CliRunner().invoke(server._cli(), args)


def test_tools_lists_names_operations_and_descriptions(write_json: WriteJson) -> None:
    """``tools`` shows every tool with its operation and the description the agent will see."""
    overrides = write_json("o.json", {"tools": {"getPet": {"description": "Fetch one pet"}}})

    result = invoke(make(write_json, descriptions=str(overrides)), ["tools"])

    assert result.exit_code == 0, result.output
    assert "getPet" in result.output and "GET /pets/{petId}" in result.output and "Fetch one pet" in result.output


def test_call_prints_the_api_result(write_json: WriteJson, mock_api: list[httpx.Request]) -> None:
    """``call`` runs one tool and prints what the agent would get."""
    result = invoke(make(write_json), ["call", "getPet", '{"petId": 5}'])

    assert result.exit_code == 0, result.output
    assert '{"ok":true}' in result.output
    assert str(mock_api[0].url) == "http://api.test/pets/5"


@pytest.mark.parametrize("args", [["call", "getPet", '{"petId": "x"}'], ["call", "nope", "{}"], ["call", "getPet", "{bad"]])
def test_call_failures_exit_with_error(write_json: WriteJson, mock_api: list[httpx.Request], args: list[str]) -> None:
    """Invalid arguments, an unknown tool or broken JSON exit non-zero without calling the API."""
    result = invoke(make(write_json), args)

    assert result.exit_code != 0
    assert mock_api == []


def test_check_passes_for_a_clean_setup(write_json: WriteJson) -> None:
    """``check`` exits 0 when the spec loads and the descriptions file matches."""
    overrides = write_json("o.json", {"tools": {"getPet": {"description": "d", "parameters": {"petId": "id"}}}})

    result = invoke(make(write_json, descriptions=str(overrides)), ["check"])

    assert result.exit_code == 0, result.output


def test_check_reports_stale_descriptions(write_json: WriteJson) -> None:
    """Entries for tools or parameters that no longer exist are listed and fail the check."""
    overrides = write_json("o.json", {"tools": {"gone": {"description": "d"}, "getPet": {"parameters": {"nope": "x"}}}})

    result = invoke(make(write_json, descriptions=str(overrides)), ["check"])

    assert result.exit_code == 1
    assert "gone" in result.output and "getPet parameter nope" in result.output


def test_check_reports_a_broken_spec(tmp_path: Path) -> None:
    """A spec that cannot be loaded fails the check with the reason."""
    spec = tmp_path / "spec.json"
    spec.write_text("{bad", encoding="utf-8")

    result = invoke(AutoMCP(False, str(spec)), ["check"])

    assert result.exit_code == 1
    assert "spec.json" in result.output


@pytest.mark.parametrize(
    ("args", "expected"),
    [([], ("stdio", "127.0.0.1", 8080)), (["serve"], ("stdio", "127.0.0.1", 8080)), (["serve", "--http", "--host", "0.0.0.0", "--port", "9000"], ("http", "0.0.0.0", 9000))],
)
def test_serve_uses_constructor_settings_unless_overridden(write_json: WriteJson, monkeypatch: pytest.MonkeyPatch, args: list[str], expected: tuple[str, str, int]) -> None:
    """No command and ``serve`` start the server; ``--http/--stdio``, ``--host`` and ``--port`` override ``AutoMCP``."""
    server = make(write_json)
    started: list[tuple[str, str, int]] = []
    monkeypatch.setattr(server, "_run_stdio", lambda: started.append(("stdio", server._host, server._port)))
    monkeypatch.setattr(server, "_run_http", lambda: started.append(("http", server._host, server._port)))

    result = invoke(server, args)

    assert result.exit_code == 0, result.output
    assert started == [expected]


def test_serve_starts_before_the_descriptions_file_exists(write_json: WriteJson, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A ``descriptions`` file that is not generated yet does not stop the server."""
    server = make(write_json, descriptions=str(tmp_path / "not-yet.json"))
    monkeypatch.setattr(server, "_run_stdio", lambda: None)

    assert invoke(server, ["serve"]).exit_code == 0


def test_init_creates_main_py(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``automcp init`` writes a runnable ``main.py`` with the given spec and API."""
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(ProjectCommandLine(tmp_path / APP_FILE).build(), ["init", "--openapi-file", "api.json", "--base-url", "https://api.example.com"])

    assert result.exit_code == 0, result.output
    text = (tmp_path / "main.py").read_text(encoding="utf-8")
    assert 'openapi_file="api.json"' in text and 'base_url="https://api.example.com"' in text
    compile(text, "main.py", "exec")


def test_init_does_not_overwrite_main_py(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An existing ``main.py`` is left alone."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "main.py").write_text("mine", encoding="utf-8")

    result = CliRunner().invoke(ProjectCommandLine(tmp_path / APP_FILE).build(), ["init"])

    assert result.exit_code != 0
    assert (tmp_path / "main.py").read_text(encoding="utf-8") == "mine"


def test_commands_without_main_py_point_to_init(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Outside a server folder the help says to run ``automcp init``."""
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(ProjectCommandLine(tmp_path / APP_FILE).build(), ["--help"])

    assert "init" in result.output


def test_overrides_problems_are_returned(write_json: WriteJson) -> None:
    """``DescriptionOverrides.apply`` reports what it skipped so ``check`` can show it."""
    server = make(write_json)
    server._load_tools()

    problems = DescriptionOverrides().apply(server._context.tools, {"gone": {}})

    assert problems == ["Override for unknown tool gone skipped"]
