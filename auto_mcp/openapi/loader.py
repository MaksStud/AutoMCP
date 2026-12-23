import json
import re
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.request import url2pathname

import httpx
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012
from referencing.retrieval import to_cached_resource

from auto_mcp.constants import BODY_CONTENT_TYPES, HTTP_METHODS, JSON_CONTENT_TYPE, REMOTE_REF_TIMEOUT
from auto_mcp.openapi.tools import Tool, ToolRegistry


class OpenAPILoader:
    """Turns every operation of an OpenAPI document into a registered tool."""

    def __init__(self, registry: ToolRegistry, allow_remote_refs: bool = False) -> None:
        """
        :param registry: Registry that receives the tools built from the document.
        :param allow_remote_refs: Whether ``$ref`` may be fetched over HTTP(S). Local files are always allowed.
        """
        self._registry = registry
        self._allow_remote_refs = allow_remote_refs
        self._spec: dict[str, Any] = {}
        self._resolver: Any = None

    def load(self, path: Path) -> None:
        """
        Read an OpenAPI JSON file and register a tool for each of its operations.

        :param path: Path to the ``openapi.json`` file.
        """
        self._spec = json.loads(path.read_text(encoding="utf-8"))
        self._resolver = self._build_resolver(path)

        path_items = self._spec["paths"].items()

        for url, path_item in path_items:
            path_parameters = path_item.get("parameters", [])
            operations = path_item.items()

            for method, operation in operations:
                if method in HTTP_METHODS:
                    parameters = [*path_parameters, *operation.get("parameters", [])]
                    tool = self._build_tool(url, method, {**operation, "parameters": parameters})
                    self._registry.register(tool)

    def _build_resolver(self, path: Path) -> Any:
        """
        Create a resolver that understands local, file and (optionally) HTTP(S) references.

        :param path: Path to the main OpenAPI file; relative references are resolved against it.
        :returns: A resolver positioned at the main document.
        """
        from_contents = partial(Resource.from_contents, default_specification=DRAFT202012)
        retrieve = to_cached_resource(from_contents=from_contents)(self._read_source)
        base_uri = path.resolve().as_uri()
        main_resource = from_contents(self._spec)
        registry = Registry(retrieve=retrieve).with_resource(base_uri, main_resource)

        return registry.resolver(base_uri)

    def _read_source(self, uri: str) -> str:
        """
        Read the text of a referenced document.

        :param uri: Absolute ``file``, ``http`` or ``https`` URI of the document.
        :returns: The raw document text.
        :raises ValueError: if the scheme is unsupported or remote references are disabled.
        """
        scheme = urlparse(uri).scheme
        if scheme == "file":
            return Path(url2pathname(urlparse(uri).path)).read_text(encoding="utf-8")
        if scheme not in ("http", "https"):
            raise ValueError(f"Unsupported $ref scheme: {uri}")
        if not self._allow_remote_refs:
            raise ValueError(f"Remote $ref {uri} is not allowed; pass allow_remote_refs=True")

        response = httpx.get(uri, timeout=REMOTE_REF_TIMEOUT, follow_redirects=True)
        response.raise_for_status()

        return response.text

    def _resolve_refs(self, node: Any, resolver: Any = None, seen: tuple[int, ...] = ()) -> Any:
        """
        Inline every ``$ref`` in ``node``, following references across documents.

        :param node: The part of the document to expand.
        :param resolver: Resolver positioned at the document that contains ``node``.
        :param seen: Identities of the targets being expanded, used to cut reference cycles.
        :returns: A copy of ``node`` without ``$ref``; a cyclic reference becomes an empty schema.
        """
        resolver = resolver or self._resolver
        if isinstance(node, list):
            return [self._resolve_refs(item, resolver, seen) for item in node]
        if not isinstance(node, dict):
            return node

        ref = node.get("$ref")
        if ref is None:
            return {key: self._resolve_refs(value, resolver, seen) for key, value in node.items()}

        resolved = resolver.lookup(ref)
        target_id = id(resolved.contents)
        if target_id in seen:
            return {}

        return self._resolve_refs(resolved.contents, resolved.resolver, (*seen, target_id))

    def _build_tool(self, url: str, method: str, operation: dict[str, Any]) -> Tool:
        """
        Build the tool for one operation.

        :param url: The path of the operation, e.g. ``/pets/{petId}``.
        :param method: The lower-case HTTP method.
        :param operation: The operation object, with the path-level parameters already merged in.
        :returns: The tool; named by ``operationId``, or by the method and path if there is none.
        """
        operation = self._resolve_refs(operation)
        name = operation.get("operationId") or re.sub(r"\W+", "_", f"{method}_{url}")
        input_schema = self._build_input_schema(operation)

        locations = {param["name"]: param["in"] for param in operation.get("parameters", [])}
        body_content_type, _ = self._pick_body(operation.get("requestBody", {}))

        return Tool(
            name=name,
            description=operation.get("summary", ""),
            input_schema=input_schema,
            method=method,
            path=url,
            param_locations=locations,
            body_content_type=body_content_type,
            response_schema=self._pick_response_schema(operation.get("responses", {})),
        )

    def _build_input_schema(self, operation: dict[str, Any]) -> dict[str, Any]:
        """
        Build the JSON Schema of a tool's arguments.

        :param operation: The resolved operation object.
        :returns: An object schema with one property per parameter, plus ``body`` for the request body.
        """
        parameters = operation.get("parameters", [])
        properties = {param["name"]: param.get("schema", {}) for param in parameters}
        required = [param["name"] for param in parameters if param.get("required")]

        request_body = operation.get("requestBody", {})
        _, body_schema = self._pick_body(request_body)
        if body_schema is not None:
            properties["body"] = body_schema
            if request_body.get("required"):
                required.append("body")

        return {"type": "object", "properties": properties, "required": required}

    def _pick_body(self, request_body: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
        """
        Choose the content type the tool sends its body in.

        :param request_body: The resolved ``requestBody`` object of an operation.
        :returns: The first supported content type of the operation with its schema, or JSON with ``None``
            if the operation has no supported body.
        """
        content = request_body.get("content", {})
        for content_type in BODY_CONTENT_TYPES:
            if content_type in content:
                return content_type, content[content_type].get("schema")

        return JSON_CONTENT_TYPE, None

    def _pick_response_schema(self, responses: dict[str, Any]) -> dict[str, Any] | None:
        """
        Choose the schema of a successful answer.

        :param responses: The resolved ``responses`` object of an operation.
        :returns: The JSON schema of the first ``2xx`` response that has one, else of ``default``;
            ``None`` if the spec does not describe a JSON answer.
        """
        success = [status for status in responses if str(status).startswith("2")]
        candidates = [*success, "default"]

        for status in candidates:
            schema = responses.get(status, {}).get("content", {}).get(JSON_CONTENT_TYPE, {}).get("schema")
            if isinstance(schema, dict):
                return schema

        return None
