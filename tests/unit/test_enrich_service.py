import json
from pathlib import Path
from typing import Any

import pytest

from auto_mcp.descriptions.enrich.service import EnrichService
from auto_mcp.llm.service import LLMService
from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.openapi.tools import Tool


def make_tool(name: str, method: str = "get") -> Tool:
    """
    Build a minimal tool.

    :param name: The tool name.
    :param method: The HTTP method.
    :returns: The tool.
    """
    return Tool(name=name, inputSchema={"type": "object"}, method=method, path=f"/{name}", param_locations={})


class StubEnricher:
    """Enricher stand-in that records the calls and returns a canned result per tool."""

    def __init__(self, fail_on: str | None = None, silent: set[str] | None = None) -> None:
        """
        :param fail_on: Name of a tool for which ``enrich`` raises.
        :param silent: Names of tools for which the model "never submits" (``None`` result).
        """
        self.may_call: dict[str, bool] = {}
        self._fail_on = fail_on
        self._silent = silent or set()

    async def enrich(self, tool: Tool, may_call: bool) -> dict[str, Any] | None:
        """
        Record the permission and return the canned result.

        :param tool: The tool being enriched.
        :param may_call: Whether calling the API was allowed.
        :returns: A description naming the tool, or ``None`` for silent tools.
        """
        self.may_call[tool.name] = may_call
        if tool.name == self._fail_on:
            raise RuntimeError("boom")

        return None if tool.name in self._silent else {"description": f"new {tool.name}", "parameters": {}}


async def enrich_all(tools: list[Tool], enricher: StubEnricher, out: Path, allow_methods: set[str], skip_tools: set[str], refresh: bool) -> None:
    """
    Run ``EnrichService.enrich_all`` with the stub enricher.

    :param tools: The tools to describe.
    :param enricher: The stub enricher.
    :param out: The descriptions file.
    :param allow_methods: Methods, besides ``get``, whose tools may call the API.
    :param skip_tools: Tools that must not call the API.
    :param refresh: Discard what the file already has.
    """
    service = EnrichService(LLMService("unused:model"), ApiClient())

    await service.enrich_all(tools, enricher, out, allow_methods, skip_tools, refresh)


def written(path: Path) -> dict[str, Any]:
    """
    Read the tools mapping of an overrides file.

    :param path: The overrides file.
    :returns: Its ``tools`` mapping.
    """
    return json.loads(path.read_text(encoding="utf-8"))["tools"]


async def test_get_tools_are_callable_others_are_not(tmp_path: Path) -> None:
    """Only ``get`` tools may call the API by default."""
    enricher = StubEnricher()

    await enrich_all([make_tool("a"), make_tool("b", "post")], enricher, tmp_path / "o.json", set(), set(), False)

    assert enricher.may_call == {"a": True, "b": False}


async def test_allow_method_enables_calls(tmp_path: Path) -> None:
    """``--allow-method`` lets other methods call the API."""
    enricher = StubEnricher()

    await enrich_all([make_tool("b", "post")], enricher, tmp_path / "o.json", {"post"}, set(), False)

    assert enricher.may_call == {"b": True}


async def test_skip_tool_disables_calls_even_for_get(tmp_path: Path) -> None:
    """A skipped tool is described from the spec only."""
    enricher = StubEnricher()

    await enrich_all([make_tool("a")], enricher, tmp_path / "o.json", set(), {"a"}, False)

    assert enricher.may_call == {"a": False}


async def test_existing_entries_are_kept_unless_refresh(tmp_path: Path) -> None:
    """Tools already in the file are not enriched again and keep hand edits."""
    out = tmp_path / "o.json"
    out.write_text(json.dumps({"tools": {"a": {"description": "by hand"}}}), encoding="utf-8")
    enricher = StubEnricher()

    await enrich_all([make_tool("a"), make_tool("b")], enricher, out, set(), set(), False)

    assert list(enricher.may_call) == ["b"]
    assert written(out) == {"a": {"description": "by hand"}, "b": {"description": "new b", "parameters": {}}}


async def test_refresh_regenerates_everything(tmp_path: Path) -> None:
    """``--refresh`` enriches every tool and discards hand edits."""
    out = tmp_path / "o.json"
    out.write_text(json.dumps({"tools": {"a": {"description": "by hand"}}}), encoding="utf-8")

    await enrich_all([make_tool("a")], StubEnricher(), out, set(), set(), True)

    assert written(out)["a"]["description"] == "new a"


async def test_earlier_results_are_on_disk_when_a_later_tool_raises(tmp_path: Path) -> None:
    """The file is written after each tool, so a crash keeps the finished ones."""
    out = tmp_path / "o.json"

    with pytest.raises(RuntimeError):
        await enrich_all([make_tool("a"), make_tool("b")], StubEnricher(fail_on="b"), out, set(), set(), False)

    assert list(written(out)) == ["a"]


async def test_tool_without_submission_is_skipped_and_run_continues(tmp_path: Path) -> None:
    """A tool the model never submitted is left out; the others are still written."""
    out = tmp_path / "o.json"

    await enrich_all([make_tool("a"), make_tool("b")], StubEnricher(silent={"a"}), out, set(), set(), False)

    assert list(written(out)) == ["b"]
