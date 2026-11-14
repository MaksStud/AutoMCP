import json
import re
from pathlib import Path
from typing import Any

from auto_mcp.tools import Tool, ToolRegistry

HTTP_METHODS: tuple[str, ...] = ("get", "post", "put", "patch", "delete")


class OpenAPILoader:
    """Turns every operation of an OpenAPI document into a registered tool."""

    def __init__(self, registry: ToolRegistry) -> None:
        self._registry = registry

    def load(self, path: Path) -> None:
        """
        Read an OpenAPI JSON file and register a tool for each of its operations.

        :param path: Path to the ``openapi.json`` file.
        """
        spec = json.loads(path.read_text(encoding="utf-8"))

        for url, operations in spec["paths"].items():
            for method, operation in operations.items():
                if method in HTTP_METHODS:
                    self._registry.register(self._build_tool(url, method, operation))

    def _build_tool(self, url: str, method: str, operation: dict[str, Any]) -> Tool:
        name = operation.get("operationId") or re.sub(r"\W+", "_", f"{method}_{url}")
        input_schema = self._build_input_schema(operation)

        locations = {param["name"]: param["in"] for param in operation.get("parameters", [])}

        return Tool(
            name=name,
            description=operation.get("summary", ""),
            input_schema=input_schema,
            method=method,
            path=url,
            param_locations=locations,
        )

    def _build_input_schema(self, operation: dict[str, Any]) -> dict[str, Any]:
        parameters = operation.get("parameters", [])
        properties = {param["name"]: param.get("schema", {}) for param in parameters}
        required = [param["name"] for param in parameters if param.get("required")]

        request_body = operation.get("requestBody", {})
        body_schema = request_body.get("content", {}).get("application/json", {}).get("schema")
        if body_schema is not None:
            properties["body"] = body_schema
            if request_body.get("required"):
                required.append("body")

        return {"type": "object", "properties": properties, "required": required}
