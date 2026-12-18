import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any

import typer
import uvicorn

from auto_mcp.api_client import ApiClient
from auto_mcp.cli import build_app
from auto_mcp.constants import DEFAULT_BASE_URL, DEFAULT_ENRICH_MODEL, DEFAULT_HOST, DEFAULT_PORT, SERVER_NAME
from auto_mcp.context import ServerContext
from auto_mcp.enrich.agent import Enricher
from auto_mcp.enrich.models import make_model
from auto_mcp.enrich.runner import run_enrich
from auto_mcp.errors import PARSE_ERROR, build_error
from auto_mcp.lifecycle import STEPS
from auto_mcp.openapi_loader import OpenAPILoader
from auto_mcp.overrides import apply_overrides, load_overrides
from auto_mcp.registry import Registry
from auto_mcp.streamable_http import StreamableHttp
from auto_mcp.tools import ToolRegistry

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
        name: str = SERVER_NAME,
        descriptions: str | None = None,
        enrich_model: str = DEFAULT_ENRICH_MODEL,
    ) -> None:
        """
        :param is_server: ``True`` to serve over HTTP, ``False`` to talk over stdin/stdout.
        :param openapi_file: Path to the ``openapi.json`` file.
        :param base_url: Base URL of the API that the tools call.
        :param host: Host to listen on in HTTP mode.
        :param port: Port to listen on in HTTP mode.
        :param headers: Headers sent with every API request, e.g. for authorization.
        :param allow_remote_refs: Whether ``$ref`` in the OpenAPI file may be fetched over HTTP(S).
        :param name: Server name reported to the client in ``initialize``.
        :param descriptions: Path to the file with improved tool descriptions: applied on start, written by ``enrich``.
        :param enrich_model: LangChain model (``provider:model``) used by the ``enrich`` command.
        """
        self.name = name
        self._is_server = is_server
        self._openapi_file = Path(openapi_file)
        self._host = host
        self._port = port
        self._allow_remote_refs = allow_remote_refs
        self._descriptions = Path(descriptions) if descriptions is not None else None
        self._enrich_model = enrich_model
        self._registry = Registry(STEPS)
        api_client = ApiClient()
        api_client.base_url = base_url
        api_client.headers = headers if headers is not None else {}
        self._context = ServerContext(name, ToolRegistry(), api_client)

    def run(self) -> None:
        """Run the command line: no command starts serving, ``enrich`` generates tool descriptions."""
        logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
        logging.getLogger("httpx").setLevel(logging.WARNING)

        self._cli()()

    def _cli(self) -> typer.Typer:
        """
        Build the command line of this server.

        :returns: The Typer application bound to this server.
        """
        return build_app(self._serve, self._enrich)

    def _serve(self) -> None:
        """Register the tools from the OpenAPI file and start serving requests."""
        self._load_tools()
        tools_count = len(self._context.tools.list_tools())
        logger.info("Loaded %s tools from %s", tools_count, self._openapi_file)
        logger.info("Calling API at %s", self._context.api_client.base_url)

        if self._is_server:
            self._run_http()
        else:
            self._run_stdio()

    def _enrich(self, model: str | None, max_calls: int, allow_methods: set[str], skip_tools: set[str], refresh: bool) -> None:
        """
        Let an LLM write better descriptions for the tools into the ``descriptions`` file.

        :param model: LangChain model as ``provider:model``; ``None`` for the one given to ``AutoMCP``.
        :param max_calls: API calls the model may make per tool.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools the model may call.
        :param skip_tools: Names of tools the model must not call.
        :param refresh: Regenerate every tool and discard what the file already has.
        """
        if self._descriptions is None:
            sys.exit("Pass descriptions=\"overrides.json\" to AutoMCP to choose the file that enrich writes.")

        OpenAPILoader(self._context.tools, self._allow_remote_refs).load(self._openapi_file)
        tools = self._context.tools.list_tools()
        unknown = skip_tools - {tool.name for tool in tools}
        if unknown:
            sys.exit(f"No such tool for --skip-tool: {', '.join(sorted(unknown))}")

        enricher = Enricher(make_model(model or self._enrich_model), self._context.api_client, max_calls)
        asyncio.run(run_enrich(tools, enricher, self._descriptions, allow_methods, skip_tools, refresh))

    def _load_tools(self) -> None:
        """Register the tools from the OpenAPI file and apply the description overrides, if any."""
        OpenAPILoader(self._context.tools, self._allow_remote_refs).load(self._openapi_file)
        if self._descriptions is not None:
            apply_overrides(self._context.tools, load_overrides(self._descriptions))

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

        return await self._registry.handle(request, self._context)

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
