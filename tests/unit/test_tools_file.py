import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner, Result

from auto_mcp import AutoMCP, LLMService
from auto_mcp.descriptions.enrich.submission import Submission
from auto_mcp.openapi.access import Access
from auto_mcp.openapi.tools import Tool
from auto_mcp.tools_file.diff import ToolsDiff
from auto_mcp.tools_file.file import ToolsFile, ToolsFileError
from tests.unit.enrich_helpers import make_tool
from tests.unit.fakes import FakeModel

WriteJson = Callable[[str, dict[str, Any]], Path]
RECIPE = {"name": "combo", "steps": []}
ENTRY = {"name": "a", "inputSchema": {"type": "object"}, "method": "get", "path": "/a", "paramLocations": {}}


def make_spec(summary: str = "Get a pet", parameters: list[str] | None = None, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """
    Build a spec with one ``getPet`` operation.

    :param summary: The summary of the operation.
    :param parameters: Names of extra query parameters, each described as ``from spec``.
    :param body: The JSON schema of the request body; ``None`` for no body.
    :returns: The OpenAPI document.
    """
    pet_id = {"name": "petId", "in": "path", "required": True, "schema": {"type": "integer"}}
    extra = [{"name": name, "in": "query", "schema": {"type": "string", "description": "from spec"}} for name in parameters or []]
    operation: dict[str, Any] = {"operationId": "getPet", "summary": summary, "parameters": [pet_id, *extra]}
    if body is not None:
        operation["requestBody"] = {"content": {"application/json": {"schema": body}}}

    return {"paths": {"/pets/{petId}": {"get": operation}}}


def make_server(write_json: WriteJson, tmp_path: Path, spec: dict[str, Any] | None = None, **options: Any) -> AutoMCP:
    """
    Create a server that uses ``tools.json``, without generating it.

    :param write_json: Helper that writes the spec.
    :param tmp_path: The folder of the files.
    :param spec: The OpenAPI document; ``None`` for ``make_spec()``.
    :param options: Extra ``AutoMCP`` arguments.
    :returns: The server.
    """
    path = write_json("openapi.json", spec or make_spec())

    return AutoMCP(False, str(path), base_url="http://api.test", tools_file=str(tmp_path / "tools.json"), **options)


def invoke(server: AutoMCP, *args: str) -> Result:
    """
    Run the server's command line.

    :param server: The server.
    :param args: Command line arguments.
    :returns: The ``CliRunner`` result.
    """
    return CliRunner().invoke(server._cli(), list(args))


def test_tools_survive_a_round_trip(tmp_path: Path) -> None:
    """Every field needed to call and describe a tool is saved."""
    file = ToolsFile(tmp_path / "tools.json")
    tool = Tool(
        name="upload", description="Upload", input_schema={"type": "object"}, method="post", path="/u/{id}", param_locations={"id": "path"},
        body_content_type="multipart/form-data", response_schema={"type": "string"}, described=True,
    )

    file.write_tools([tool, make_tool()])
    loaded = file.read_tools()

    assert [ToolsFile.entry(item) for item in loaded] == [ToolsFile.entry(tool), ToolsFile.entry(make_tool())]
    assert loaded[0].described and not loaded[1].described
    assert loaded[0].body_content_type == "multipart/form-data" and loaded[0].response_schema == {"type": "string"}


def test_each_writer_keeps_the_other_key(tmp_path: Path) -> None:
    """Writing tools keeps the recipes, and the other way round."""
    file = ToolsFile(tmp_path / "tools.json")
    file.write_tools([make_tool("a")])
    file.write_recipes([RECIPE])
    file.write_tools([make_tool("b")])

    assert file.read_recipes() == [RECIPE]
    assert [tool.name for tool in file.read_tools()] == ["b"]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (None, "automcp generate tools"),
        ('{"multi_step_tools": []}', "automcp generate tools"),
        ("{bad", "Cannot read"),
        ("[]", "must look like"),
        ('{"tools": {}}', "must look like"),
        ('{"tools": [], "multi_step_tools": {}}', "must look like"),
        ('{"tools": [{"description": "no name"}]}', "name"),
        (json.dumps({"tools": [{**ENTRY, "inputSchema": {"type": "nope"}}]}), "nope"),
        (json.dumps({"tools": [ENTRY, ENTRY]}), "more than once"),
    ],
)
def test_unusable_file_is_an_error(tmp_path: Path, content: str | None, message: str) -> None:
    """A missing, broken or wrongly shaped file is refused with the reason."""
    path = tmp_path / "tools.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")

    with pytest.raises(ToolsFileError, match=message):
        ToolsFile(path).read_tools()


def test_generate_tools_does_not_overwrite_a_broken_file(write_json: WriteJson, tmp_path: Path) -> None:
    """A file that cannot be parsed may still hold recipes, so it is left alone."""
    path = tmp_path / "tools.json"
    path.write_text('{"multi_step_tools": [1,', encoding="utf-8")

    result = invoke(make_server(write_json, tmp_path), "generate", "tools")

    assert result.exit_code == 1 and "Cannot read" in result.output
    assert path.read_text(encoding="utf-8") == '{"multi_step_tools": [1,'


def test_generate_tools_fills_a_file_that_has_only_recipes(write_json: WriteJson, tmp_path: Path) -> None:
    """A file without ``tools`` gets them and keeps its recipes."""
    write_json("tools.json", {"multi_step_tools": [RECIPE]})

    result = invoke(make_server(write_json, tmp_path), "generate", "tools")

    assert result.exit_code == 0, result.output
    assert ToolsFile(tmp_path / "tools.json").read_recipes() == [RECIPE]


def test_generate_tools_needs_a_tools_file(write_json: WriteJson) -> None:
    """Without ``tools_file`` there is nowhere to write."""
    result = invoke(AutoMCP(False, str(write_json("openapi.json", make_spec()))), "generate", "tools")

    assert result.exit_code == 1 and "tools_file=" in result.output


def test_server_works_without_the_spec(write_json: WriteJson, tmp_path: Path, mock_api: list[httpx.Request]) -> None:
    """Once generated, the tools come only from the file."""
    server = make_server(write_json, tmp_path)
    assert invoke(server, "generate", "tools").exit_code == 0
    (tmp_path / "openapi.json").unlink()

    listed = invoke(server, "tools")
    called = invoke(server, "call", "getPet", '{"petId": 5}')

    assert "getPet" in listed.output
    assert called.exit_code == 0 and str(mock_api[0].url) == "http://api.test/pets/5"


def test_changed_spec_reaches_the_agent_only_after_generate(write_json: WriteJson, tmp_path: Path) -> None:
    """Editing the spec does not change the tools until the command is run."""
    server = make_server(write_json, tmp_path)
    invoke(server, "generate", "tools")
    write_json("openapi.json", make_spec("Replaced"))

    before = invoke(server, "tools").output
    invoke(server, "generate", "tools")
    after = invoke(server, "tools").output

    assert "Get a pet" in before and "Replaced" not in before
    assert "Replaced" in after


def test_server_does_not_start_without_the_file(write_json: WriteJson, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing tools file stops the start and names the command that creates it."""
    server = make_server(write_json, tmp_path)
    started: list[bool] = []
    monkeypatch.setattr(server, "_run_stdio", lambda: started.append(True))

    result = invoke(server, "serve")

    assert result.exit_code == 1 and "automcp generate tools" in result.output
    assert started == []


def test_generate_tools_keeps_descriptions_of_described_tools(write_json: WriteJson, tmp_path: Path) -> None:
    """A described tool keeps its texts, nested ones too; a new parameter gets the text of the spec."""
    body = {"type": "object", "properties": {"name": {"type": "string"}}}
    server = make_server(write_json, tmp_path, make_spec(body=body))
    invoke(server, "generate", "tools")
    file = ToolsFile(tmp_path / "tools.json")
    tool = file.read_tools()[0]
    tool.description, tool.described = "By hand", True
    tool.input_schema["properties"]["petId"]["description"] = "Pet id"
    tool.input_schema["properties"]["body"]["properties"]["name"]["description"] = "Pet name"
    file.write_tools([tool])
    write_json("openapi.json", make_spec("Replaced", ["status"], body))

    invoke(server, "generate", "tools")

    updated = file.read_tools()[0]
    properties = updated.input_schema["properties"]
    assert updated.described and updated.description == "By hand"
    assert properties["petId"]["description"] == "Pet id"
    assert properties["body"]["properties"]["name"]["description"] == "Pet name"
    assert properties["status"]["description"] == "from spec"


def test_generate_descriptions_works_from_the_file(write_json: WriteJson, tmp_path: Path) -> None:
    """The model describes the saved tools; the spec is not read."""
    model = FakeModel([Submission(description="Better", access="read", parameters={"petId": "Pet id"})])
    server = make_server(write_json, tmp_path, llm=LLMService("fake:model", model=model))
    invoke(server, "generate", "tools")
    (tmp_path / "openapi.json").unlink()

    result = invoke(server, "generate", "descriptions", "--skip-tool", "getPet")

    assert result.exit_code == 0, result.output
    assert "Better" in invoke(server, "tools").output


def test_diff_names_new_gone_and_changed_tools() -> None:
    """Each difference gives one line; equal tools give none."""
    pet = make_tool("getPet")
    moved = make_tool("getPet", path="/animals/{petId}")

    assert ToolsDiff().compare([pet], [make_tool("getPet")]) == []
    assert ToolsDiff().compare([pet, make_tool("getGone")], [moved, make_tool("getNew")]) == [
        "Tool getNew is in the spec but not in the tools file",
        "Tool getGone is in the tools file but not in the spec",
        "Tool getPet differs from the spec: path",
    ]


def test_diff_ignores_texts_of_described_tools_only() -> None:
    """Improved descriptions are expected to differ; for other tools a changed text is reported."""
    saved = make_tool(schema={"type": "object", "properties": {"petId": {"type": "integer", "description": "Pet id"}}})
    current = make_tool(schema={"type": "object", "properties": {"petId": {"type": "integer"}}})
    saved.description = "By hand"

    undescribed = ToolsDiff().compare([saved], [current])
    saved.described = True

    assert undescribed == ["Tool getPet differs from the spec: description, inputSchema"]
    assert ToolsDiff().compare([saved], [current]) == []
    assert current.description == "old"


def test_diff_sees_a_schema_change_of_a_described_tool() -> None:
    """A described tool whose parameter type changed is still reported."""
    saved = make_tool(schema={"type": "object", "properties": {"petId": {"type": "integer", "description": "Pet id"}}})
    current = make_tool(schema={"type": "object", "properties": {"petId": {"type": "string"}}})
    saved.described = True

    assert ToolsDiff().compare([saved], [current]) == ["Tool getPet differs from the spec: inputSchema"]


def test_check_reports_a_stale_or_missing_file(write_json: WriteJson, tmp_path: Path) -> None:
    """``check`` fails until the tools are generated, and again once the spec moves on."""
    server = make_server(write_json, tmp_path)

    missing = invoke(server, "check")
    invoke(server, "generate", "tools")
    fresh = invoke(server, "check")
    write_json("openapi.json", make_spec("Replaced"))
    stale = invoke(server, "check")

    assert missing.exit_code == 1 and "automcp generate tools" in missing.output
    assert fresh.exit_code == 0, fresh.output
    assert stale.exit_code == 1 and "getPet differs from the spec: description" in stale.output


def test_failed_save_keeps_the_old_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Neither text that cannot be encoded nor a broken write may cost the user the file."""
    path = tmp_path / "tools.json"
    file = ToolsFile(path)
    file.write_tools([make_tool("a")])
    before = path.read_text(encoding="utf-8")

    with pytest.raises(ToolsFileError, match="Cannot save"):
        file.write_recipes([{"name": "\ud83d"}])
    assert path.read_text(encoding="utf-8") == before

    def fail(self: Path, data: bytes) -> int:
        """
        Write half of the data and fail, like a full disk.

        :param data: The data to write.
        :raises OSError: always.
        """
        with open(self, "wb") as target:
            target.write(data[: len(data) // 2])
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_bytes", fail)
    with pytest.raises(ToolsFileError, match="disk full"):
        file.write_tools([make_tool("b")])
    assert path.read_text(encoding="utf-8") == before


def test_save_leaves_no_other_files(tmp_path: Path) -> None:
    """Only the tools file is left in the folder."""
    ToolsFile(tmp_path / "tools.json").write_tools([make_tool("a")])

    assert [path.name for path in tmp_path.iterdir()] == ["tools.json"]


def test_access_set_by_hand_survives_generate_tools(write_json: WriteJson, tmp_path: Path) -> None:
    """The mark stays even on a tool that is not described, and ``check`` accepts it."""
    server = make_server(write_json, tmp_path)
    invoke(server, "generate", "tools")
    file = ToolsFile(tmp_path / "tools.json")
    tool = file.read_tools()[0]
    tool.access = Access.DESTRUCTIVE
    file.write_tools([tool])

    invoke(server, "generate", "tools")

    assert file.read_tools()[0].access is Access.DESTRUCTIVE
    assert invoke(server, "check").exit_code == 0


def test_access_is_dropped_when_the_method_changes(write_json: WriteJson, tmp_path: Path) -> None:
    """A tool that became ``DELETE`` must not keep the mark it had as ``GET``."""
    server = make_server(write_json, tmp_path)
    invoke(server, "generate", "tools")
    file = ToolsFile(tmp_path / "tools.json")
    tool = file.read_tools()[0]
    tool.access = Access.READ
    file.write_tools([tool])
    operation = make_spec()["paths"]["/pets/{petId}"]["get"]
    write_json("openapi.json", {"paths": {"/pets/{petId}": {"delete": operation}}})

    invoke(server, "generate", "tools")

    assert file.read_tools()[0].level is Access.DESTRUCTIVE


def test_unknown_access_is_an_error(tmp_path: Path) -> None:
    """A mistyped level is not silently ignored."""
    path = tmp_path / "tools.json"
    path.write_text(json.dumps({"tools": [{**ENTRY, "access": "safe"}]}), encoding="utf-8")

    with pytest.raises(ToolsFileError, match="access"):
        ToolsFile(path).read_tools()
