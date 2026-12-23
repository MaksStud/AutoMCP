import json
from pathlib import Path

import httpx
import pytest

from auto_mcp.descriptions.enrich.arguments import ArgumentSets
from auto_mcp.descriptions.enrich.service import EnrichService
from auto_mcp.openapi.access import Access
from auto_mcp.openapi.tools import Tool
from auto_mcp.tools_file.file import ToolsFile
from tests.unit.enrich_helpers import NO_PARAMETERS, make_api_client, make_llm, make_tool, submission
from tests.unit.fakes import FakeModel


async def enrich(
    model: FakeModel,
    tools: list[Tool],
    out: Path,
    allow_methods: set[str] | None = None,
    skip_tools: set[str] | None = None,
    refresh: bool = False,
    samples_file: Path | None = None,
) -> None:
    """
    Run ``EnrichService.enrich_all`` on a fake model.

    :param model: The fake model.
    :param tools: The tools to describe.
    :param out: The tools file.
    :param allow_methods: Methods, besides ``get``, whose tools may be called.
    :param skip_tools: Tools that must not be called.
    :param refresh: Discard what the file already has.
    :param samples_file: The user's argument samples.
    """
    service = EnrichService(make_llm(model), make_api_client(), samples_file)

    await service.enrich_all(tools, ToolsFile(out), 3, allow_methods or set(), skip_tools or set(), refresh)


def written(path: Path) -> dict[str, str]:
    """
    Read the generated descriptions of a tools file.

    :param path: The tools file.
    :returns: Tool name -> description, for the tools marked as described.
    """
    tools = json.loads(path.read_text(encoding="utf-8"))["tools"]

    return {tool["name"]: tool["description"] for tool in tools if tool.get("described")}


def by_hand(name: str) -> Tool:
    """
    Build a tool that already has a description of its own.

    :param name: The tool name.
    :returns: The tool, marked as described.
    """
    tool = make_tool(name, "post", schema=NO_PARAMETERS)
    tool.description = "by hand"
    tool.described = True
    tool.access = Access.WRITE

    return tool


async def test_get_tools_are_called_others_are_not(tmp_path: Path, mock_api: list[httpx.Request]) -> None:
    """Only ``get`` tools are called by default; a tool without spec values needs no model to plan it."""
    model = FakeModel([submission("a"), submission("b")])
    tools = [make_tool("a", schema=NO_PARAMETERS), make_tool("b", "post", schema=NO_PARAMETERS)]

    await enrich(model, tools, tmp_path / "o.json")

    assert [str(request.url) for request in mock_api] == ["http://api.test/a"]
    assert "HTTP 200" in model.prompt(0) and "not called" in model.prompt(1)
    assert written(tmp_path / "o.json")["a"] == "a"


async def test_allow_method_enables_calls(tmp_path: Path, mock_api: list[httpx.Request]) -> None:
    """``--allow-method`` lets other methods be called."""
    await enrich(FakeModel([submission()]), [make_tool("b", "post", schema=NO_PARAMETERS)], tmp_path / "o.json", allow_methods={"post"})

    assert len(mock_api) == 1


async def test_skip_tool_disables_calls_even_for_get(tmp_path: Path, mock_api: list[httpx.Request]) -> None:
    """A skipped tool is described from the spec only, in one request."""
    model = FakeModel([submission()])

    await enrich(model, [make_tool()], tmp_path / "o.json", skip_tools={"getPet"})

    assert mock_api == []
    assert len(model.calls) == 1


async def test_tools_without_the_model_go_first_and_feed_the_others(tmp_path: Path, mock_api: list[httpx.Request]) -> None:
    """A list tool is called first; its response reaches the model that picks arguments for ``getPet``."""
    model = FakeModel([submission("list"), ArgumentSets(sets=['{"petId": 7}']), submission("get")])
    tools = [make_tool(), make_tool("listPets", schema=NO_PARAMETERS)]

    await enrich(model, tools, tmp_path / "o.json")

    assert [str(request.url) for request in mock_api] == ["http://api.test/listPets", "http://api.test/pets/7"]
    assert model.schemas[1] is ArgumentSets and '{"ok":true}' in model.prompt(1)


async def test_user_samples_replace_the_planning_request(tmp_path: Path, mock_api: list[httpx.Request]) -> None:
    """With a samples file the model is asked only for the descriptions."""
    samples = tmp_path / "samples.json"
    samples.write_text(json.dumps({"getPet": {"petId": 3}}), encoding="utf-8")
    model = FakeModel([submission()])

    await enrich(model, [make_tool()], tmp_path / "o.json", samples_file=samples)

    assert str(mock_api[0].url) == "http://api.test/pets/3"
    assert len(model.calls) == 1


def test_samples_file_of_the_wrong_shape_stops_the_run(tmp_path: Path) -> None:
    """A samples entry that is not an arguments object is refused with a message."""
    samples = tmp_path / "samples.json"
    samples.write_text(json.dumps({"getPet": [1]}), encoding="utf-8")

    with pytest.raises(SystemExit):
        EnrichService(make_llm(FakeModel([])), make_api_client(), samples)


async def test_described_tools_are_kept_unless_refresh(tmp_path: Path) -> None:
    """Tools already described are not described again and keep hand edits."""
    out = tmp_path / "o.json"
    model = FakeModel([submission("new b")])

    await enrich(model, [by_hand("a"), make_tool("b", "post", schema=NO_PARAMETERS)], out)

    assert written(out) == {"a": "by hand", "b": "new b"}


async def test_refresh_regenerates_everything(tmp_path: Path) -> None:
    """``--refresh`` describes every tool again and discards hand edits."""
    out = tmp_path / "o.json"

    await enrich(FakeModel([submission("new a")]), [by_hand("a")], out, refresh=True)

    assert written(out)["a"] == "new a"


async def test_earlier_results_are_on_disk_when_a_later_tool_raises(tmp_path: Path) -> None:
    """The file is written after each tool, so a crash keeps the finished ones."""
    out = tmp_path / "o.json"
    tools = [make_tool("a", "post", schema=NO_PARAMETERS), make_tool("b", "post", schema=NO_PARAMETERS)]

    with pytest.raises(RuntimeError):
        await enrich(FakeModel([submission(), RuntimeError("boom")]), tools, out)

    assert list(written(out)) == ["a"]


async def test_tool_without_descriptions_is_skipped_and_run_continues(tmp_path: Path) -> None:
    """A tool the model gave no answer for is left out; the others are still written."""
    out = tmp_path / "o.json"
    tools = [make_tool("a", "post", schema=NO_PARAMETERS), make_tool("b", "post", schema=NO_PARAMETERS)]

    await enrich(FakeModel([None, submission()]), tools, out)

    assert list(written(out)) == ["b"]


@pytest.mark.parametrize(
    ("method", "answer", "expected"),
    [
        ("get", Access.READ, Access.READ),
        ("get", Access.DESTRUCTIVE, Access.DESTRUCTIVE),
        ("post", Access.DESTRUCTIVE, Access.DESTRUCTIVE),
        ("post", Access.READ, Access.WRITE),
        ("delete", Access.READ, Access.DESTRUCTIVE),
    ],
)
async def test_model_may_raise_the_access_level_but_not_lower_it(
    tmp_path: Path, mock_api: list[httpx.Request], method: str, answer: Access, expected: Access
) -> None:
    """The level is saved together with the description; the method is the least it can be."""
    file = ToolsFile(tmp_path / "o.json")

    await enrich(FakeModel([submission(access=answer)]), [make_tool("a", method, schema=NO_PARAMETERS)], tmp_path / "o.json")

    assert file.read_tools()[0].access is expected


async def test_described_tool_without_a_level_gets_only_the_level(tmp_path: Path, mock_api: list[httpx.Request]) -> None:
    """Tools described earlier are marked without ``--refresh``: one request, no API calls, texts untouched."""
    tool = make_tool()
    tool.description, tool.described = "by hand", True
    model = FakeModel([submission("new", Access.WRITE)])

    await enrich(model, [tool], tmp_path / "o.json")

    saved = ToolsFile(tmp_path / "o.json").read_tools()[0]
    assert (saved.description, saved.access) == ("by hand", Access.WRITE)
    assert "description" not in saved.input_schema["properties"]["petId"]
    assert mock_api == [] and len(model.calls) == 1
