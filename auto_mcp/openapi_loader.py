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
        self._spec: dict[str, Any] = {}

    def load(self, path: Path) -> None:
        """
        Read an OpenAPI JSON file and register a tool for each of its operations.

        :param path: Path to the ``openapi.json`` file.
        """
        self._spec = json.loads(path.read_text(encoding="utf-8"))

        for url, path_item in self._spec["paths"].items():
            path_parameters = path_item.get("parameters", [])
            for method, operation in path_item.items():
                if method in HTTP_METHODS:
                    parameters = [*path_parameters, *operation.get("parameters", [])]
                    tool = self._build_tool(url, method, {**operation, "parameters": parameters})
                    self._registry.register(tool)

    def _resolve_refs(self, node: Any, seen: tuple[str, ...] = ()) -> Any:
        if isinstance(node, list):
            return [self._resolve_refs(item, seen) for item in node]
        if not isinstance(node, dict):
            return node

        ref = node.get("$ref")
        if ref is None:
            return {key: self._resolve_refs(value, seen) for key, value in node.items()}
        if ref in seen:
            return {}

        return self._resolve_refs(self._lookup(ref), (*seen, ref))

    def _lookup(self, ref: str) -> Any:
        target = self._spec
        for part in ref.removeprefix("#/").split("/"):
            target = target[part]

        return target

    def _build_tool(self, url: str, method: str, operation: dict[str, Any]) -> Tool:
        operation = self._resolve_refs(operation)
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
