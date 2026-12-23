import logging
from collections.abc import Callable
from typing import Any

import pytest

from auto_mcp import AutoMCP
from auto_mcp.descriptions.overrides import DescriptionOverrides
from auto_mcp.openapi.tools import Tool

BODY = {"type": "object", "properties": {"name": {"type": "string"}}}
SPEC = {"paths": {"/pets/{petId}": {"put": {
    "operationId": "updatePet",
    "summary": "old",
    "parameters": [{"name": "petId", "in": "path", "required": True, "schema": {"type": "integer"}}],
    "requestBody": {"required": True, "content": {"application/json": {"schema": BODY}}},
}}}}


def tool_of(server: AutoMCP) -> Tool:
    """
    Return the only tool of a server.

    :param server: The server under test.
    :returns: Its single tool.
    """
    return server._context.tools.api_tools()[0]


def test_description_replaces_tool_description(make_server: Callable[..., AutoMCP]) -> None:
    """A tool description from the file replaces the one from the spec."""
    server = make_server(SPEC)

    DescriptionOverrides().apply(tool_of(server), {"description": "new"})

    assert tool_of(server).description == "new"


def test_parameter_description_is_set_on_property(make_server: Callable[..., AutoMCP]) -> None:
    """A parameter description lands in the property of ``inputSchema``."""
    server = make_server(SPEC)

    DescriptionOverrides().apply(tool_of(server), {"parameters": {"petId": "Pet to update"}})

    assert tool_of(server).input_schema["properties"]["petId"]["description"] == "Pet to update"


def test_nested_path_reaches_body_property(make_server: Callable[..., AutoMCP]) -> None:
    """``body.name`` addresses a property inside the request body schema."""
    server = make_server(SPEC)

    DescriptionOverrides().apply(tool_of(server), {"parameters": {"body.name": "Pet name"}})

    body = tool_of(server).input_schema["properties"]["body"]
    assert body["properties"]["name"]["description"] == "Pet name"


def test_stale_entries_are_skipped_with_warning(make_server: Callable[..., AutoMCP], caplog: pytest.LogCaptureFixture) -> None:
    """Unknown paths and non-string descriptions are skipped; valid entries still apply."""
    server = make_server(SPEC)
    entry = {"description": 5, "parameters": {"petId": "ok", "nope": "x", "body.nope.deeper": "x", "body.name": 7}}

    with caplog.at_level(logging.WARNING, logger="auto_mcp"):
        DescriptionOverrides().apply(tool_of(server), entry)

    schema = tool_of(server).input_schema
    assert tool_of(server).description == "old"
    assert schema["properties"]["petId"]["description"] == "ok"
    assert "description" not in schema["properties"]["body"]["properties"]["name"]
    assert sum("override" in record.message.lower() for record in caplog.records) == 4


def test_validation_still_works_after_applying(make_server: Callable[..., AutoMCP]) -> None:
    """Descriptions do not change what the schema accepts."""
    server = make_server(SPEC)
    DescriptionOverrides().apply(tool_of(server), {"parameters": {"petId": "x", "body.name": "y"}})

    assert tool_of(server).validate_arguments({"petId": "bad", "body": {"name": "n"}}) != []
    assert tool_of(server).validate_arguments({"petId": 1, "body": {"name": "n"}}) == []


@pytest.mark.parametrize("parameters", ["text", None, ["a"], 5])
def test_malformed_parameters_value_is_skipped_not_fatal(make_server: Callable[..., AutoMCP], parameters: Any) -> None:
    """A ``parameters`` value that is not an object is ignored with the rest of the entry applied."""
    server = make_server(SPEC)

    DescriptionOverrides().apply(tool_of(server), {"description": "new", "parameters": parameters})

    assert tool_of(server).description == "new"


@pytest.mark.parametrize("description", ["", "   "])
def test_blank_description_keeps_the_original(make_server: Callable[..., AutoMCP], description: str) -> None:
    """An empty description does not wipe the one from the spec."""
    server = make_server(SPEC)

    DescriptionOverrides().apply(tool_of(server), {"description": description})

    assert tool_of(server).description == "old"


def test_boolean_schema_on_the_path_is_skipped(make_server: Callable[..., AutoMCP]) -> None:
    """A JSON Schema ``true`` on the way does not crash the walk."""
    spec = {"paths": {"/a": {"get": {"operationId": "op", "parameters": [{"name": "q", "in": "query", "schema": {"type": "object", "properties": {"x": True}}}]}}}}
    server = make_server(spec)

    DescriptionOverrides().apply(tool_of(server), {"parameters": {"q.x.y": "text"}})

    assert tool_of(server).input_schema["properties"]["q"]["properties"]["x"] is True


def test_path_descends_into_array_items(make_server: Callable[..., AutoMCP]) -> None:
    """For an array body, ``body.name`` addresses the property of the array items."""
    spec = {"paths": {"/a": {"post": {"operationId": "op", "requestBody": {"content": {"application/json": {"schema": {"type": "array", "items": BODY}}}}}}}}
    server = make_server(spec)

    DescriptionOverrides().apply(tool_of(server), {"parameters": {"body.name": "Item name"}})

    items = tool_of(server).input_schema["properties"]["body"]["items"]
    assert items["properties"]["name"]["description"] == "Item name"


def test_path_may_name_array_items_explicitly(make_server: Callable[..., AutoMCP]) -> None:
    """``body.items.name`` works as well as ``body.name`` for an array body."""
    spec = {"paths": {"/a": {"post": {"operationId": "op", "requestBody": {"content": {"application/json": {"schema": {"type": "array", "items": BODY}}}}}}}}
    server = make_server(spec)

    DescriptionOverrides().apply(tool_of(server), {"parameters": {"body.items.name": "Item name"}})

    items = tool_of(server).input_schema["properties"]["body"]["items"]
    assert items["properties"]["name"]["description"] == "Item name"
