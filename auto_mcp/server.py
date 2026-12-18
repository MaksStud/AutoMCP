import json
import logging
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import auto_mcp.lifecycle
from auto_mcp.lifecycle import Initialize
from auto_mcp.api_client import api_client
from auto_mcp.constants import DEFAULT_BASE_URL, DEFAULT_HOST, DEFAULT_PORT
from auto_mcp.errors import PARSE_ERROR, build_error
from auto_mcp.openapi_loader import OpenAPILoader
from auto_mcp.registry import registry
from auto_mcp.tools import tool_registry

logger = logging.getLogger("auto_mcp")


class AutoMCP:
    """MCP server that exposes every operation of an OpenAPI file as a tool."""

    def __init__(
        self,
        is_server: bool,
        openapi_file: str,
        base_url: str = DEFAULT_BASE_URL,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        headers: dict[str, str] | None = None,
        allow_remote_refs: bool = False,
    ) -> None:
        """
        :param is_server: ``True`` to serve over HTTP, ``False`` to talk over stdin/stdout.
        :param openapi_file: Path to the ``openapi.json`` file.
        :param base_url: Base URL of the API that the tools call.
        :param host: Host to listen on in HTTP mode.
        :param port: Port to listen on in HTTP mode.
        :param headers: Headers sent with every API request, e.g. for authorization.
        :param allow_remote_refs: Whether ``$ref`` in the OpenAPI file may be fetched over HTTP(S).
        """
        self.name = "auto_mcp"
        Initialize.server_name = self.name
        self._is_server = is_server
        self._openapi_file = Path(openapi_file)
        self._host = host
        self._port = port
        self._allow_remote_refs = allow_remote_refs
        api_client.base_url = base_url
        api_client.headers = headers if headers is not None else {}

    def run(self) -> None:
        """Register the tools from the OpenAPI file and start serving requests."""
        logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
        logging.getLogger("httpx").setLevel(logging.WARNING)
        OpenAPILoader(tool_registry, self._allow_remote_refs).load(self._openapi_file)
        tools_count = len(tool_registry.list_tools())
        logger.info("Loaded %s tools from %s", tools_count, self._openapi_file)
        logger.info("Calling API at %s", api_client.base_url)

        if self._is_server:
            self._run_http()
        else:
            self._run_stdio()

    def _process(self, raw_message: str) -> dict[str, Any] | None:
        try:
            request = json.loads(raw_message)
        except json.JSONDecodeError:
            return build_error(None, PARSE_ERROR, "Parse error")
        if "id" not in request:
            return None

        return registry.handle(request)

    def _run_stdio(self) -> None:
        logger.info("MCP server started over stdio")
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")

        for line in sys.stdin:
            response = self._process(line)
            if response is not None:
                sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                sys.stdout.flush()

    def _run_http(self) -> None:
        server = ThreadingHTTPServer((self._host, self._port), self._build_handler())
        logger.info("MCP server started on http://%s:%s", self._host, self._port)
        server.serve_forever()

    def _build_handler(self) -> type[BaseHTTPRequestHandler]:
        process = self._process

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", 0))
                response = process(self.rfile.read(length).decode("utf-8"))

                if response is None:
                    self.send_response(202)
                    self.end_headers()
                    return

                body = json.dumps(response, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        return Handler
