from typing import Any

from auto_mcp.openapi.tools import Tool

ORDER_SCHEMA: dict[str, Any] = {"type": "object", "properties": {"id": {"type": "integer"}, "petId": {"type": "integer"}, "status": {"type": "string"}}}
PET_SCHEMA: dict[str, Any] = {"type": "object", "properties": {"id": {"type": "integer"}, "name": {"type": "string"}}}
RECIPE: dict[str, Any] = {
    "name": "getOrderWithPet",
    "description": "Get an order together with the pet it is for.",
    "inputSchema": {"type": "object", "properties": {"orderId": {"type": "integer"}}, "required": ["orderId"]},
    "steps": [
        {"id": "order", "tool": "getOrder", "arguments": {"orderId": "$input.orderId"}},
        {"id": "pet", "tool": "getPet", "arguments": {"petId": "$order.petId"}},
    ],
    "output": {"status": "$order.status", "pet": "$pet"},
}


def by_id(name: str, parameter: str, path: str, response: dict[str, Any], method: str = "get") -> Tool:
    """
    Build a tool with one required integer in its path.

    :param name: The tool name.
    :param parameter: The parameter name.
    :param path: The URL path.
    :param response: The response schema.
    :param method: The HTTP method.
    :returns: The tool.
    """
    schema = {"type": "object", "properties": {parameter: {"type": "integer"}}, "required": [parameter]}

    return Tool(name=name, input_schema=schema, method=method, path=path, param_locations={parameter: "path"}, response_schema=response)


def api_tools() -> list[Tool]:
    """
    Build the tools the recipes use.

    :returns: ``getOrder``, ``getPet``, ``listOrders``, ``placeOrder`` (a ``post`` with a body) and ``deletePet``.
    """
    body = {"type": "object", "properties": {"petId": {"type": "integer"}, "quantity": {"type": "integer", "description": "How many"}}, "required": ["petId"]}
    body_input = {"type": "object", "properties": {"body": body}, "required": ["body"]}
    no_input = {"type": "object", "properties": {}, "required": []}
    orders = {"type": "array", "items": ORDER_SCHEMA}

    return [
        by_id("getOrder", "orderId", "/orders/{orderId}", ORDER_SCHEMA),
        by_id("getPet", "petId", "/pets/{petId}", PET_SCHEMA),
        Tool(name="listOrders", input_schema=no_input, method="get", path="/orders", param_locations={}, response_schema=orders),
        Tool(name="placeOrder", input_schema=body_input, method="post", path="/orders", param_locations={}, response_schema=ORDER_SCHEMA),
        by_id("deletePet", "petId", "/pets/{petId}", {}, "delete"),
    ]
