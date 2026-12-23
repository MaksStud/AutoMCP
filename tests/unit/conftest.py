import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from auto_mcp import AutoMCP

Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def write_json(tmp_path: Path) -> Callable[[str, dict[str, Any]], Path]:
    """Return a helper that writes a JSON document into the temporary directory."""

    def write(name: str, document: dict[str, Any]) -> Path:
        """
        Write ``document`` to ``tmp_path / name``, creating missing directories.

        :param name: File path relative to the temporary directory.
        :param document: The JSON document.
        :returns: The path of the written file.
        """
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document), encoding="utf-8")

        return path

    return write


@pytest.fixture
def mock_api(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    """
    Route every ``httpx.AsyncClient`` request to a canned reply and record the requests.

    :returns: The list that collects the requests sent by the code under test.
    """
    sent: list[httpx.Request] = []
    handler: Handler = lambda request: (sent.append(request), httpx.Response(200, json={"ok": True}))[1]
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))

    return sent


@pytest.fixture
def make_server(write_json: Callable[[str, dict[str, Any]], Path]) -> Callable[..., AutoMCP]:
    """Return a factory that builds a stdio ``AutoMCP`` with its tools loaded from a spec."""

    def build(spec: dict[str, Any], **options: Any) -> AutoMCP:
        """
        Create a server for ``spec`` and register its tools without starting a transport.

        :param spec: The OpenAPI document.
        :param options: Extra ``AutoMCP`` constructor arguments.
        :returns: The server with loaded tools.
        """
        server = AutoMCP(False, str(write_json("openapi.json", spec)), **options)
        server._load_tools()

        return server

    return build


@pytest.fixture(autouse=True)
def llm_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give every test the same ``LLM_*`` variables, whatever the developer's shell has."""
    monkeypatch.setenv("LLM_MODEL", "fake:model")
    monkeypatch.setenv("LLM_API_KEY", "")
