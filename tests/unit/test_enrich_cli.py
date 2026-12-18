import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from auto_mcp.enrich import cli
from tests.unit.fakes import FakeModel, call

PARAMETER = {"name": "petId", "in": "path", "required": True, "schema": {"type": "integer"}}
SPEC = {"paths": {
    "/pets/{petId}": {"get": {"operationId": "getPet", "parameters": [PARAMETER]}},
    "/others/{petId}": {"get": {"operationId": "getOther", "parameters": [PARAMETER]}},
}}
SUBMIT = {"description": "Better", "parameters": {"petId": "Pet id"}}


def run_cli(model: FakeModel, monkeypatch: pytest.MonkeyPatch, args: list[str]) -> Any:
    """
    Invoke the command with ``make_model`` replaced by a fake.

    :param model: The fake model to use.
    :param monkeypatch: Pytest's monkeypatch fixture.
    :param args: Command line arguments.
    :returns: The ``CliRunner`` result.
    """
    monkeypatch.setattr(cli, "make_model", lambda name: model)

    return CliRunner().invoke(cli.app, args)


def test_cli_writes_overrides_file(monkeypatch: pytest.MonkeyPatch, write_json: Callable[[str, dict[str, Any]], Path], tmp_path: Path) -> None:
    """The command enriches every tool and writes the file."""
    spec, out = write_json("spec.json", SPEC), tmp_path / "overrides.json"
    model = FakeModel([call("submit", SUBMIT), call("submit", SUBMIT)])

    result = run_cli(model, monkeypatch, [str(spec), "--base-url", "http://api.test", "--out", str(out), "--skip-tool", "getPet", "--skip-tool", "getOther"])

    assert result.exit_code == 0, result.output
    assert json.loads(out.read_text())["tools"] == {"getPet": SUBMIT, "getOther": SUBMIT}


def test_cli_parses_header_and_repeated_options(
    monkeypatch: pytest.MonkeyPatch, write_json: Callable[[str, dict[str, Any]], Path], tmp_path: Path, mock_api: list[httpx.Request]
) -> None:
    """``--header K=V`` reaches API calls and ``--skip-tool`` stops calls for that tool."""
    spec, out = write_json("spec.json", SPEC), tmp_path / "overrides.json"
    model = FakeModel([call("call_api", {"petId": 1}), call("submit", SUBMIT), call("submit", SUBMIT)])

    result = run_cli(model, monkeypatch, [str(spec), "--base-url", "http://api.test", "--out", str(out), "--header", "X-Key=a=b", "--skip-tool", "getOther"])

    assert result.exit_code == 0, result.output
    assert len(mock_api) == 1 and mock_api[0].headers["x-key"] == "a=b"
