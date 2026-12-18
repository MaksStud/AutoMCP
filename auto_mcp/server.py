import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any

import uvicorn

import auto_mcp.lifecycle
from auto_mcp.lifecycle import Initialize
from auto_mcp.api_client import api_client
from auto_mcp.constants import DEFAULT_BASE_URL, DEFAULT_HOST, DEFAULT_PORT
from auto_mcp.errors import PARSE_ERROR, build_error
from auto_mcp.openapi_loader import OpenAPILoader
from auto_mcp.registry import registry
from auto_mcp.streamable_http import StreamableHttp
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

    async def _process(self, raw_message: str) -> dict[str, Any] | None:
        """
        Handle one raw JSON-RPC message.

        :param raw_message: The message text received from the client.
        :returns: The response, or ``None`` for a notification.
        """
        try:
            request = json.loads(raw_message)
        except json.JSONDecodeError:
            return build_error(None, PARSE_ERROR, "Parse error")
        if "id" not in request:
            return None

        return await registry.handle(request)

    def _run_stdio(self) -> None:
        logger.info("MCP server started over stdio")
        asyncio.run(self._serve_stdio())

    async def _serve_stdio(self) -> None:
        """Read requests line by line from stdin and write the responses to stdout."""
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
        loop = asyncio.get_running_loop()

        while line := await loop.run_in_executor(None, sys.stdin.readline):
            response = await self._process(line)
            if response is not None:
                sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                sys.stdout.flush()

    def _run_http(self) -> None:
        logger.info("MCP server started on http://%s:%s", self._host, self._port)
        app = StreamableHttp(self._process).app
        uvicorn.run(app, host=self._host, port=self._port, log_level="warning")
