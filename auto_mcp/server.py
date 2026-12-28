import asyncio
import json
import logging
import sys
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import typer
import uvicorn
from dotenv import load_dotenv

from auto_mcp.cli.app import ServerCommandLine
from auto_mcp.cli.server_interface import Server
from auto_mcp.constants import (
    DEFAULT_BASE_URL,
    DEFAULT_HOST,
    DEFAULT_PORT,
    ENV_FILE,
    PARSE_ERROR,
    PARSE_ERROR_MESSAGE,
    SERVER_NAME,
    TOOLS_FILE_NOT_SET,
)
from auto_mcp.descriptions.carrier import DescriptionCarrier
from auto_mcp.descriptions.enrich.service import EnrichService
from auto_mcp.llm.service import LLMService
from auto_mcp.multi_step.service import MultiStepService
from auto_mcp.multi_step.tool import MultiStepTool
from auto_mcp.multi_step.validator import RecipeValidator
from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.openapi.loader import OpenAPILoader
from auto_mcp.openapi.tools import BaseTool, Tool, ToolRegistry
from auto_mcp.prompts.prompt import Prompt
from auto_mcp.prompts.service import PromptService
from auto_mcp.prompts.validator import PromptValidator
from auto_mcp.protocol.context import ServerContext
from auto_mcp.protocol.errors import JsonRpcError
from auto_mcp.protocol.registry import Registry
from auto_mcp.protocol.steps import STEPS
from auto_mcp.tools_file.diff import ToolsDiff
from auto_mcp.tools_file.file import ToolsFile, ToolsFileError
from auto_mcp.transport.stdio import StdioTransport
from auto_mcp.transport.streamable_http import StreamableHttp

logger = logging.getLogger("auto_mcp")


class AutoMCP(Server):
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
        tools_file: str | None = None,
        forward_headers: list[str] | None = None,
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
        :param tools_file: Path to the file written by ``automcp generate``. The tools are served from it, not from
            ``openapi_file``; ``None`` to build them from ``openapi_file`` on every start.
        :param forward_headers: Headers that every MCP client must send over HTTP and that go on to the API unchanged, e.g.
            ``["Authorization"]``, so that each person uses their own token. Commands and stdio use only ``headers``.
        """
        self.name = name
        self._is_server = is_server
        self._openapi_file = Path(openapi_file)
        self._host = host
        self._port = port
        self._allow_remote_refs = allow_remote_refs
        self._tools_file = ToolsFile(Path(tools_file)) if tools_file is not None else None
        self._registry = Registry(STEPS)
        api_client = ApiClient()
        api_client.base_url = base_url
        api_client.headers = headers if headers is not None else {}
        api_client.forward_headers = forward_headers if forward_headers is not None else []
        self._context = ServerContext(name, ToolRegistry(), api_client)

    def run(self) -> None:
        """
        Run the command line: no command starts serving; see ``--help`` for the other commands.

        Variables from ``.env`` of the current folder are loaded first; those already set win.
        """
        load_dotenv(Path.cwd() / ENV_FILE)
        logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
        logging.getLogger("httpx").setLevel(logging.WARNING)

        self._cli()()

    def _cli(self) -> typer.Typer:
        """
        Build the command line of this server.

        :returns: The Typer application bound to this server.
        """
        return ServerCommandLine(self).build()

    def serve(self, is_server: bool | None = None, host: str | None = None, port: int | None = None) -> None:
        """
        Register the tools and start serving requests.

        :param is_server: ``True`` for HTTP, ``False`` for stdio; ``None`` keeps the constructor's choice.
        :param host: HTTP host; ``None`` keeps the constructor's value.
        :param port: HTTP port; ``None`` keeps the constructor's value.
        """
        self._is_server = self._is_server if is_server is None else is_server
        self._host = host or self._host
        self._port = port or self._port

        self._load_tools()
        tools_count = len(self._context.tools.list_tools())
        logger.info("Loaded %s tools and %s prompts", tools_count, len(self._context.prompts))
        logger.info("Calling API at %s", self._context.api_client.base_url)

        if self._is_server:
            self._run_http()
        else:
            self._run_stdio()

    def list_tools(self) -> list[BaseTool]:
        """
        Load the tools as the agent will see them.

        :returns: The tools.
        """
        self._load_tools()

        return self._context.tools.list_tools()

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """
        Call one tool the way an agent would, through ``tools/call``.

        :param name: The tool name.
        :param arguments: The tool arguments.
        :returns: The MCP tool result with ``content`` and ``isError``.
        """
        self._load_tools()
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
        response = asyncio.run(self._process_once(json.dumps(request)))

        return response["result"]

    async def _process_once(self, raw_message: str) -> dict[str, Any] | None:
        """
        Handle one message of a one-shot command and close the API client afterwards.

        :param raw_message: The message text.
        :returns: The response, or ``None`` for a notification.
        """
        try:
            return await self._process(raw_message)
        finally:
            await self._context.api_client.aclose()

    def check(self) -> list[str]:
        """
        Check that the spec loads and that the tools file is usable and up to date with it.

        :returns: One message per problem; empty if everything is fine.
        """
        try:
            current = self._tools_of_spec()
        except Exception as error:  # report any failure to load the spec instead of a traceback
            return [f"Cannot load {self._openapi_file}: {error}"]

        if self._tools_file is None:
            return []

        try:
            saved = self._tools_file.read_tools()
            recipes = self._tools_file.read_recipes()
            prompts = self._tools_file.read_prompts()
        except ToolsFileError as error:
            return [str(error)]

        multi_step_tools, recipe_problems = RecipeValidator(saved).validate_all(recipes)
        tool_names = {tool.name for tool in [*saved, *multi_step_tools]}
        _, prompt_problems = PromptValidator(tool_names).validate_all(prompts)

        return [*ToolsDiff().compare(saved, current), *recipe_problems, *prompt_problems]

    def generate_tools(self) -> int:
        """
        Build the tools from the OpenAPI file and save them, keeping the descriptions of described tools.

        :returns: How many tools were saved.
        :raises SystemExit: if there is no ``tools_file`` or it is unusable.
        """
        file = self._required_tools_file()
        tools = self._tools_of_spec()

        try:
            saved = file.read_tools() if file.has_tools() else []
            DescriptionCarrier().carry(saved, tools)
            file.write_tools(tools)
        except ToolsFileError as error:
            sys.exit(str(error))
        self._prompts([*tools, *self._multi_step_tools(tools)])

        return len(tools)

    def enrich(
        self, model: str, max_calls: int, allow_methods: set[str], skip_tools: set[str], refresh: bool, samples: Path | None
    ) -> None:
        """
        Let an LLM write better descriptions for the tools of the tools file.

        :param model: LangChain model as ``provider:model``.
        :param max_calls: API calls the model may make per tool.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools the model may call.
        :param skip_tools: Names of tools the model must not call.
        :param refresh: Describe every tool again, not only those without descriptions of their own.
        :param samples: JSON file with argument sets to try per tool; ``None`` for none.
        :raises SystemExit: if there is no ``tools_file`` or it is unusable.
        """
        file = self._required_tools_file()
        tools = self._api_tools()

        llm = LLMService(model)
        enrich_service = EnrichService(llm, self._context.api_client, samples)
        try:
            enrich_service.run(tools, file, max_calls, allow_methods, skip_tools, refresh)
        except ToolsFileError as error:
            sys.exit(str(error))

    def generate_multi_step_tools(
        self, model: str, allow_methods: set[str], skip_tools: set[str], refresh: bool, max_tools: int, tasks: list[str]
    ) -> int:
        """
        Let an LLM combine the tools of the tools file into multi-step ones and save them there.

        :param model: LangChain model as ``provider:model``.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools may be used in steps.
        :param skip_tools: Names of tools that must not be used.
        :param refresh: Replace the saved multi-step tools instead of adding to them.
        :param max_tools: How many new tools to save at most when there are no tasks.
        :param tasks: What the new tools must do, one tool per task; empty to let the model offer tools itself.
        :returns: How many tools were saved.
        :raises SystemExit: if there is no ``tools_file``, it is unusable, or the model gave nothing usable.
        """
        file = self._required_tools_file()
        tools = self._api_tools()
        llm = LLMService(model)

        try:
            return MultiStepService(llm, file).run(tools, allow_methods, skip_tools, refresh, max_tools, tasks)
        except ToolsFileError as error:
            sys.exit(str(error))

    def generate_prompts(
        self, model: str, allow_methods: set[str], skip_tools: set[str], refresh: bool, max_prompts: int, tasks: list[str]
    ) -> int:
        """
        Let an LLM write prompts for the tools of the tools file and save them there.

        :param model: LangChain model as ``provider:model``.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools a prompt may use.
        :param skip_tools: Names of tools that must not be used.
        :param refresh: Replace the saved prompts instead of adding to them.
        :param max_prompts: How many new prompts to save at most when there are no tasks.
        :param tasks: What the new prompts must do, one prompt per task; empty to let the model offer prompts itself.
        :returns: How many prompts were saved.
        :raises SystemExit: if there is no ``tools_file``, it is unusable, or the model gave nothing usable.
        """
        file = self._required_tools_file()
        api_tools = self._api_tools()
        tools = [*api_tools, *self._multi_step_tools(api_tools)]
        llm = LLMService(model)

        try:
            return PromptService(llm, file).run(tools, allow_methods, skip_tools, refresh, max_prompts, tasks)
        except ToolsFileError as error:
            sys.exit(str(error))

    def _required_tools_file(self) -> ToolsFile:
        """
        Give the tools file to a command that writes it.

        :returns: The file.
        :raises SystemExit: if ``AutoMCP`` was created without one.
        """
        if self._tools_file is None:
            sys.exit(TOOLS_FILE_NOT_SET)

        return self._tools_file

    def _tools_of_spec(self) -> list[Tool]:
        """
        Build the tools from the OpenAPI file.

        :returns: The tools, not registered in this server.
        """
        registry = ToolRegistry()
        OpenAPILoader(registry, self._allow_remote_refs).load(self._openapi_file)

        return registry.api_tools()

    def _api_tools(self) -> list[Tool]:
        """
        Read the tools from the tools file, or build them from the OpenAPI file if there is none.

        :returns: The tools, not registered in this server.
        :raises SystemExit: if the tools file is unusable.
        """
        if self._tools_file is None:
            return self._tools_of_spec()

        try:
            return self._tools_file.read_tools()
        except ToolsFileError as error:
            sys.exit(str(error))

    def _load_tools(self) -> None:
        """Register what this server offers: the API tools, the multi-step ones and the prompts."""
        api_tools = self._api_tools()
        tools = [*api_tools, *self._multi_step_tools(api_tools)]

        for tool in tools:
            self._context.tools.register(tool)
        self._context.prompts = {prompt.name: prompt for prompt in self._prompts(tools)}

    def _multi_step_tools(self, api_tools: list[Tool]) -> list[MultiStepTool]:
        """
        Read the multi-step tools and warn about the ones that cannot run.

        :param api_tools: The tools the steps may use.
        :returns: The tools that can run; none without a tools file.
        """
        if self._tools_file is None:
            return []

        tools, problems = RecipeValidator(api_tools).validate_all(self._tools_file.read_recipes())
        for problem in problems:
            logger.warning(problem)

        return tools

    def _prompts(self, tools: list[BaseTool]) -> list[Prompt]:
        """
        Read the prompts and warn about the ones that cannot be used.

        :param tools: The tools a prompt may use.
        :returns: The usable prompts; none without a tools file.
        """
        if self._tools_file is None:
            return []

        tool_names = {tool.name for tool in tools}
        prompts, problems = PromptValidator(tool_names).validate_all(self._tools_file.read_prompts())
        for problem in problems:
            logger.warning(problem)

        return prompts

    async def _process(self, raw_message: str, client_headers: Mapping[str, str] | None = None) -> dict[str, Any] | None:
        """
        Handle one raw JSON-RPC message.

        :param raw_message: The message text received from the client.
        :param client_headers: The headers of the HTTP request; ``None`` if the message did not come over HTTP.
        :returns: The response, or ``None`` for a notification.
        """
        try:
            request = json.loads(raw_message)
        except json.JSONDecodeError:
            return JsonRpcError(PARSE_ERROR, PARSE_ERROR_MESSAGE).response(None)
        if "id" not in request:
            return None

        api_client = self._context.api_client
        if client_headers is None or not api_client.forward_headers:
            return await self._registry.handle(request, self._context)

        personal_client = api_client.for_client(client_headers)
        try:
            return await self._registry.handle(request, replace(self._context, api_client=personal_client))
        finally:
            await personal_client.aclose()

    def _run_stdio(self) -> None:
        """Serve over stdin/stdout until stdin closes."""
        logger.info("MCP server started over stdio")
        asyncio.run(StdioTransport(self._process).serve())

    def _run_http(self) -> None:
        """Serve over Streamable HTTP until the process stops."""
        logger.info("MCP server started on http://%s:%s", self._host, self._port)
        app = StreamableHttp(self._process).app
        uvicorn.run(app, host=self._host, port=self._port, log_level="warning")
