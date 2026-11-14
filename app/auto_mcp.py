import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import app.lifecycle  # noqa: F401 — the import only registers the steps
from app.errors import PARSE_ERROR, build_error
from app.openapi_loader import OpenAPILoader
from app.registry import registry
from app.tools import tool_registry
from core.config import settings


class AutoMCP:
    """MCP server that exposes every operation of an OpenAPI file as a tool."""

    def __init__(self, is_server: bool, openapi_file: str) -> None:
        """
        :param is_server: ``True`` to serve over HTTP, ``False`` to talk over stdin/stdout.
        :param openapi_file: Path to the ``openapi.json`` file.
        """
        self._is_server = is_server
        self._openapi_file = Path(openapi_file)

    def run(self) -> None:
        """Register the tools from the OpenAPI file and start serving requests."""
        OpenAPILoader(tool_registry).load(self._openapi_file)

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
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")

        for line in sys.stdin:
            response = self._process(line)
            if response is not None:
                sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                sys.stdout.flush()

    def _run_http(self) -> None:
        server = ThreadingHTTPServer((settings.host, settings.port), self._build_handler())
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
