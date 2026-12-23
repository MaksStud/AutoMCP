import copy
from typing import Any

import pytest

from auto_mcp.multi_step.validator import RecipeValidator
from auto_mcp.openapi.tools import Tool
from tests.unit.enrich_helpers import make_tool
from tests.unit.multi_step_helpers import ORDER_SCHEMA, RECIPE, api_tools


def changed(**fields: Any) -> dict[str, Any]:
    """
    Copy the valid recipe with some fields replaced.

    :param fields: The new values; ``None`` removes the field.
    :returns: The recipe entry.
    """
    entry = {**copy.deepcopy(RECIPE), **fields}

    return {name: value for name, value in entry.items() if value is not None}


def with_steps(order: dict[str, Any] | None = None, pet: dict[str, Any] | None = None) -> dict[str, Any]:
    """
    Copy the valid recipe with fields of its two steps replaced and no output.

    :param order: New fields of the first step.
    :param pet: New fields of the second step.
    :returns: The recipe entry.
    """
    first, second = RECIPE["steps"]

    return changed(steps=[{**first, **(order or {})}, {**second, **(pet or {})}], output=None)


def problems_of(entry: Any, taken: set[str] | None = None, tools: list[Tool] | None = None) -> list[str]:
    """
    Validate an entry.

    :param entry: The recipe entry.
    :param taken: Names of recipes accepted before.
    :param tools: The API tools; ``None`` for the usual ones.
    :returns: The problems.
    """
    tool, problems = RecipeValidator(tools or api_tools()).validate(entry, taken or set())
    assert (tool is None) == bool(problems)

    return problems


OPTIONAL_INPUT = {"type": "object", "properties": {"orderId": {"type": "integer"}}}


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ("text", "object"),
        (changed(steps=None), "steps"),
        (changed(steps=[]), "steps"),
        (changed(inputSchema={"type": "nope"}), "nope"),
        (changed(name="getPet"), "already"),
        (with_steps(pet={"id": "order"}), "order"),
        (with_steps(order={"id": "input"}, pet={"arguments": {"petId": 1}}), "input"),
        (with_steps(pet={"id": "my-pet"}), "my-pet"),
        (with_steps(pet={"tool": "gone"}), "gone"),
        (with_steps(pet={"arguments": {"petId": "$nope.id"}}), "$nope.id"),
        (with_steps(order={"arguments": {"orderId": "$pet.id"}}), "$pet.id"),
        (with_steps(order={"arguments": {"orderId": "$input.nope"}}), "$input.nope"),
        (with_steps(order={"arguments": {"orderId": "$input"}}), "$input"),
        (with_steps(pet={"arguments": {}}), "petId"),
        (with_steps(pet={"arguments": {"petId": 1, "extra": 2}}), "extra"),
        (changed(inputSchema=OPTIONAL_INPUT), "orderId"),
        (with_steps(pet={"arguments": {"petId": "$order.nope"}}), "$order.nope"),
        (with_steps(order={"id": "o", "tool": "listOrders", "arguments": {}}, pet={"arguments": {"petId": "$o.petId"}}), "$o.petId"),
        (changed(output={"x": "$gone"}), "$gone"),
    ],
)
def test_one_mistake_gives_one_problem(entry: Any, message: str) -> None:
    """Every rule names what is wrong, and only that."""
    problems = problems_of(entry)

    assert len(problems) == 1, problems
    assert message in problems[0]


def test_problem_names_the_recipe() -> None:
    """With several recipes in the file it is clear which one is wrong."""
    assert "getOrderWithPet" in problems_of(changed(steps=[]))[0]


def test_repeated_recipe_name_is_refused() -> None:
    """The second recipe with a name is not accepted."""
    assert len(problems_of(RECIPE, taken={"getOrderWithPet"})) == 1


@pytest.mark.parametrize("output", [None, {"pet": "$pet"}, {"name": "$pet.name"}, {"all": {"id": "$input.orderId", "note": "text"}}])
def test_valid_recipe_is_accepted(output: dict[str, Any] | None) -> None:
    """The recipe of the design passes, with any sound output."""
    assert problems_of(changed(output=output)) == []


@pytest.mark.parametrize(
    "schema",
    [
        None,
        {},
        {"properties": {"petId": {}, "status": {}}},
        {"allOf": [ORDER_SCHEMA]},
        {"anyOf": [ORDER_SCHEMA], "properties": {"other": {}}},
        {"oneOf": [ORDER_SCHEMA]},
        {"type": ["array", "object"]},
        {"type": "object", "additionalProperties": {"type": "integer"}, "properties": {"other": {}}},
    ],
)
def test_path_that_cannot_be_checked_is_accepted(schema: dict[str, Any] | None) -> None:
    """Without a full schema of the response the path is left for the real call."""
    tools = api_tools()
    tools[0].response_schema = schema

    assert problems_of(RECIPE, tools=tools) == []


def test_list_item_path_is_checked_through_items() -> None:
    """``$orders.0.petId`` is looked up in the schema of the items."""
    order = {"id": "orders", "tool": "listOrders", "arguments": {}}

    assert problems_of(with_steps(order=order, pet={"arguments": {"petId": "$orders.0.petId"}})) == []
    assert len(problems_of(with_steps(order=order, pet={"arguments": {"petId": "$orders.0.nope"}}))) == 1


def test_optional_input_may_fill_an_optional_argument() -> None:
    """Only a required argument needs a required input."""
    schema = {"type": "object", "properties": {"limit": {"type": "integer"}}, "required": []}
    entry = {"name": "x", "description": "d", "inputSchema": schema, "steps": [{"id": "a", "tool": "list", "arguments": {"limit": "$input.limit"}}]}

    assert problems_of(entry, tools=[make_tool("list", schema=schema)]) == []


@pytest.mark.parametrize("schema", [{"properties": ["id"]}, {"type": "object", "properties": None}, {"type": "array", "items": 5}])
def test_malformed_response_schema_is_treated_as_unknown(schema: dict[str, Any]) -> None:
    """A damaged response schema must not crash the check, which runs when the server starts."""
    tools = api_tools()
    tools[0].response_schema = schema
    path = "$order.0.petId" if schema.get("type") == "array" else "$order.petId"

    assert problems_of(with_steps(pet={"arguments": {"petId": path}}), tools=tools) == []


@pytest.mark.parametrize("schema", [{}, {"type": "array"}, {"properties": {"orderId": {"type": "integer"}}, "required": ["orderId"]}])
def test_input_schema_must_be_an_object(schema: dict[str, Any]) -> None:
    """MCP clients expect ``type: object`` and may refuse the whole list otherwise."""
    entry = with_steps(order={"arguments": {"orderId": 1}})
    entry["inputSchema"] = schema

    problems = problems_of(entry)

    assert len(problems) == 1 and "inputSchema" in problems[0]


def test_unresolvable_ref_is_refused() -> None:
    """A ``$ref`` that leads nowhere would fail every call."""
    schema = {"type": "object", "properties": {"orderId": {"$ref": "#/$defs/nope"}}, "required": ["orderId"]}

    problems = problems_of(changed(inputSchema=schema))

    assert len(problems) == 1 and "#/$defs/nope" in problems[0]


def test_local_ref_is_accepted() -> None:
    """A ``$ref`` inside the schema works."""
    schema = {"type": "object", "properties": {"orderId": {"$ref": "#/$defs/id"}}, "required": ["orderId"], "$defs": {"id": {"type": "integer"}}}

    assert problems_of(changed(inputSchema=schema)) == []


def order_recipe(body: Any, properties: dict[str, Any] | None = None, required: list[str] | None = None) -> dict[str, Any]:
    """
    Build a recipe whose only step places an order.

    :param body: The request body of the step.
    :param properties: The inputs of the recipe.
    :param required: The required inputs.
    :returns: The recipe entry.
    """
    schema = {"type": "object", "properties": properties or {}, "required": required or []}

    return {"name": "x", "description": "d", "inputSchema": schema, "steps": [{"id": "a", "tool": "placeOrder", "arguments": {"body": body}}]}


NUMBER = {"type": "integer"}
FILTER = {"type": "object", "properties": {"p": NUMBER}}


@pytest.mark.parametrize(
    "entry",
    [
        order_recipe({}),
        order_recipe({"quantity": 1}),
        order_recipe({"petId": "$input.p"}, {"p": NUMBER}),
        order_recipe({"petId": "$input.f.p"}, {"f": FILTER}, ["f"]),
    ],
    ids=["empty body", "no petId", "optional input", "optional field of a required input"],
)
def test_required_body_field_must_always_be_there(entry: dict[str, Any]) -> None:
    """A required field inside the body is checked like a required argument."""
    problems = problems_of(entry)

    assert len(problems) == 1 and "body.petId" in problems[0]


@pytest.mark.parametrize(
    "entry",
    [
        order_recipe({"petId": "$input.p", "quantity": "$input.q"}, {"p": NUMBER, "q": NUMBER}, ["p"]),
        order_recipe({"petId": "$input.f.p"}, {"f": {**FILTER, "required": ["p"]}}, ["f"]),
        order_recipe("$input.b", {"b": {"type": "object"}}, ["b"]),
    ],
)
def test_complete_body_is_accepted(entry: dict[str, Any]) -> None:
    """Optional inputs may fill optional fields, and a whole body may come from an input."""
    assert problems_of(entry) == []


def test_required_fields_of_list_items_are_checked() -> None:
    """Every object of a literal list needs its required fields."""
    item = {"type": "object", "properties": {"id": NUMBER}, "required": ["id"]}
    schema = {"type": "object", "properties": {"body": {"type": "array", "items": item}}, "required": ["body"]}
    entry = {**order_recipe([{"id": 1}, {}]), "steps": [{"id": "a", "tool": "many", "arguments": {"body": [{"id": 1}, {}]}}]}

    problems = problems_of(entry, tools=[make_tool("many", "post", schema=schema)])

    assert len(problems) == 1 and "body.1.id" in problems[0]
