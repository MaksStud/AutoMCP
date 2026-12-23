import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from referencing.exceptions import Unresolvable

from auto_mcp.openapi.loader import OpenAPILoader
from auto_mcp.openapi.tools import Tool, ToolRegistry

WriteJson = Callable[[str, dict[str, Any]], Path]
OBJECT = {"type": "object", "properties": {"a": {"type": "string"}}}


def load(path: Path, allow_remote_refs: bool = False) -> dict[str, Tool]:
    """
    Load a spec and index its tools by name.

    :param path: The OpenAPI file.
    :param allow_remote_refs: Passed to the loader.
    :returns: The registered tools keyed by name.
    """
    registry = ToolRegistry()
    OpenAPILoader(registry, allow_remote_refs).load(path)

    return {tool.name: tool for tool in registry.list_tools()}


def test_operation_becomes_tool_with_schema_and_locations(write_json: WriteJson) -> None:
    """Parameters, their locations, the description and a required body end up on the tool."""
    spec = {"paths": {"/pets/{petId}": {"put": {
        "operationId": "updatePet",
        "summary": "Update a pet",
        "parameters": [
            {"name": "petId", "in": "path", "required": True, "schema": {"type": "integer"}},
            {"name": "verbose", "in": "query", "schema": {"type": "boolean"}},
        ],
        "requestBody": {"required": True, "content": {"application/json": {"schema": OBJECT}}},
    }}}}

    tool = load(write_json("spec.json", spec))["updatePet"]

    assert tool.description == "Update a pet"
    assert (tool.method, tool.path) == ("put", "/pets/{petId}")
    assert tool.param_locations == {"petId": "path", "verbose": "query"}
    assert tool.input_schema["required"] == ["petId", "body"]
    assert tool.input_schema["properties"]["body"] == OBJECT


def test_name_falls_back_to_method_and_path(write_json: WriteJson) -> None:
    """Without ``operationId`` the name is built from the method and the path."""
    spec = {"paths": {"/pets/{petId}": {"get": {}}}}

    assert list(load(write_json("spec.json", spec))) == ["get__pets_petId_"]


def test_path_level_parameters_are_inherited(write_json: WriteJson) -> None:
    """Parameters declared on the path item apply to each of its operations."""
    spec = {"paths": {"/a": {
        "parameters": [{"name": "id", "in": "query", "schema": {"type": "string"}}],
        "get": {"operationId": "one"},
        "delete": {"operationId": "two"},
    }}}

    tools = load(write_json("spec.json", spec))

    assert tools["one"].param_locations == tools["two"].param_locations == {"id": "query"}


def test_local_refs_are_inlined_and_cycles_are_cut(write_json: WriteJson) -> None:
    """``#/components`` references are expanded; a self-reference becomes an empty schema."""
    spec = {
        "paths": {"/a": {"post": {"operationId": "op", "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Node"}}}}}}},
        "components": {"schemas": {"Node": {"type": "object", "properties": {"next": {"$ref": "#/components/schemas/Node"}}}}},
    }

    body = load(write_json("spec.json", spec))["op"].input_schema["properties"]["body"]

    assert body == {"type": "object", "properties": {"next": {}}}


def test_external_file_refs_resolve_relative_to_each_file(write_json: WriteJson) -> None:
    """A ref into another file works, and refs inside that file resolve against it, cycles included."""
    write_json("schemas/pet.json", {"Pet": {"type": "object", "properties": {
        "tag": {"$ref": "tag.json#/Tag"},
        "owner": {"$ref": "../owner.json#/Owner"},
    }}})
    write_json("schemas/tag.json", {"Tag": {"type": "string"}})
    write_json("owner.json", {"Owner": {"type": "object", "properties": {"pet": {"$ref": "schemas/pet.json#/Pet"}}}})
    spec = {"paths": {"/a": {"post": {"operationId": "op", "requestBody": {"content": {"application/json": {"schema": {"$ref": "schemas/pet.json#/Pet"}}}}}}}}

    body = load(write_json("spec.json", spec))["op"].input_schema["properties"]["body"]

    assert body["properties"]["tag"] == {"type": "string"}
    assert body["properties"]["owner"]["properties"]["pet"] == {}


@pytest.fixture
def remote_spec(write_json: WriteJson, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a spec that refers to an HTTP document, with ``httpx.get`` stubbed to serve it."""
    monkeypatch.setattr(httpx, "get", lambda url, **kwargs: httpx.Response(200, text=json.dumps({"type": "integer"}), request=httpx.Request("GET", url)))
    parameter = {"name": "x", "in": "query", "schema": {"$ref": "http://example.test/x.json"}}

    return write_json("spec.json", {"paths": {"/a": {"get": {"operationId": "op", "parameters": [parameter]}}}})


def test_remote_refs_are_refused_by_default(remote_spec: Path) -> None:
    """HTTP references fail unless ``allow_remote_refs`` is set."""
    with pytest.raises(Unresolvable):
        load(remote_spec)


def test_remote_refs_are_fetched_when_allowed(remote_spec: Path) -> None:
    """With ``allow_remote_refs`` the remote document is inlined."""
    tool = load(remote_spec, allow_remote_refs=True)["op"]

    assert tool.input_schema["properties"]["x"] == {"type": "integer"}


@pytest.mark.parametrize(
    ("offered", "expected"),
    [
        (["application/xml", "application/json", "application/x-www-form-urlencoded"], "application/json"),
        (["application/xml", "application/x-www-form-urlencoded"], "application/x-www-form-urlencoded"),
        (["multipart/form-data"], "multipart/form-data"),
    ],
)
def test_body_content_type_follows_preference(write_json: WriteJson, offered: list[str], expected: str) -> None:
    """JSON beats form, form beats multipart, and unsupported types are skipped."""
    content = {content_type: {"schema": OBJECT} for content_type in offered}
    spec = {"paths": {"/a": {"post": {"operationId": "op", "requestBody": {"content": content}}}}}

    tool = load(write_json("spec.json", spec))["op"]

    assert tool.body_content_type == expected
    assert tool.input_schema["properties"]["body"] == OBJECT


def test_unsupported_body_is_left_out(write_json: WriteJson) -> None:
    """An operation that only accepts XML gets no ``body`` property."""
    content = {"application/xml": {"schema": OBJECT}}
    spec = {"paths": {"/a": {"post": {"operationId": "op", "requestBody": {"content": content}}}}}

    assert "body" not in load(write_json("spec.json", spec))["op"].input_schema["properties"]


def json_response(schema: dict[str, Any]) -> dict[str, Any]:
    """
    Build an OpenAPI response with a JSON body.

    :param schema: The schema of the body.
    :returns: The response object.
    """
    return {"content": {"application/json": {"schema": schema}}}


@pytest.mark.parametrize(
    ("responses", "expected"),
    [
        ({"200": json_response({"$ref": "#/components/schemas/Pet"})}, OBJECT),
        ({"404": json_response({"type": "string"}), "201": json_response(OBJECT)}, OBJECT),
        ({"2XX": json_response(OBJECT)}, OBJECT),
        ({"default": json_response(OBJECT)}, OBJECT),
        ({"200": {"content": {"application/xml": {"schema": OBJECT}}}}, None),
        (None, None),
    ],
)
def test_response_schema_comes_from_the_success_response(
    write_json: WriteJson, responses: dict[str, Any] | None, expected: dict[str, Any] | None
) -> None:
    """The first JSON ``2xx`` response describes the answer, then ``default``; otherwise it is unknown."""
    operation = {"operationId": "op"} if responses is None else {"operationId": "op", "responses": responses}
    spec = {"paths": {"/a": {"get": operation}}, "components": {"schemas": {"Pet": OBJECT}}}

    assert load(write_json("spec.json", spec))["op"].response_schema == expected


def test_client_does_not_see_internal_fields(write_json: WriteJson) -> None:
    """Only the MCP fields of a tool are shown in ``tools/list``."""
    spec = {"paths": {"/a": {"get": {"operationId": "op", "responses": {"200": json_response(OBJECT)}}}}}

    tool = load(write_json("spec.json", spec))["op"]

    assert set(tool.model_dump(by_alias=True)) == {"name", "description", "inputSchema", "annotations"}


def test_boolean_response_schema_is_unknown(write_json: WriteJson) -> None:
    """``"schema": true`` is valid in OpenAPI 3.1 and tells nothing about the answer."""
    spec = {"paths": {"/a": {"get": {"operationId": "op", "responses": {"200": {"content": {"application/json": {"schema": True}}}}}}}}

    assert load(write_json("spec.json", spec))["op"].response_schema is None
