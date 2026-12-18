import asyncio
from pathlib import Path
from typing import Annotated

import typer
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from auto_mcp.api_client import ApiClient
from auto_mcp.constants import DEFAULT_ENRICH_MODEL
from auto_mcp.enrich.agent import Enricher
from auto_mcp.enrich.runner import run_enrich
from auto_mcp.openapi_loader import OpenAPILoader
from auto_mcp.tools import Tool, ToolRegistry

app = typer.Typer(add_completion=False, help="Improve tool descriptions with an LLM and write them to an overrides file.")


def make_model(name: str) -> BaseChatModel:
    """
    Create a LangChain chat model.

    :param name: ``provider:model``, e.g. ``anthropic:claude-sonnet-5-5``.
    :returns: The chat model.
    :raises typer.Exit: if a package needed for the provider is not installed.
    """
    try:
        return init_chat_model(name)
    except ImportError as error:
        typer.echo(f"{error}", err=True)
        raise typer.Exit(1) from error


def parse_headers(headers: list[str] | None) -> dict[str, str]:
    """
    Turn ``K=V`` strings into a header dict.

    :param headers: Values of the repeated ``--header`` option.
    :returns: Header name -> value; the value keeps any further ``=``.
    :raises typer.BadParameter: if an item has no ``=``.
    """
    parsed: dict[str, str] = {}
    items = headers or []

    for header in items:
        name, separator, value = header.partition("=")
        if not separator:
            raise typer.BadParameter(f"Expected K=V, got {header!r}")
        parsed[name] = value

    return parsed


def load_tools(openapi_file: Path, skip_tools: set[str]) -> list[Tool]:
    """
    Load the tools of an OpenAPI file and check the ``--skip-tool`` names against them.

    :param openapi_file: The OpenAPI JSON file.
    :param skip_tools: Names given to ``--skip-tool``.
    :returns: The tools in file order.
    :raises typer.BadParameter: if a skipped name is not a tool of the file.
    """
    registry = ToolRegistry()
    OpenAPILoader(registry).load(openapi_file)
    tools = registry.list_tools()

    unknown = skip_tools - {tool.name for tool in tools}
    if unknown:
        raise typer.BadParameter(f"No such tool for --skip-tool: {', '.join(sorted(unknown))}")

    return tools


def build_api_client(base_url: str, headers: list[str] | None) -> ApiClient:
    """
    Create the client the model's API calls go through.

    :param base_url: Base URL of the API.
    :param headers: Values of the repeated ``--header`` option.
    :returns: The configured client.
    """
    api_client = ApiClient()
    api_client.base_url = base_url
    api_client.headers = parse_headers(headers)

    return api_client


@app.command()
def enrich(
    openapi_file: Annotated[Path, typer.Argument(exists=True, help="OpenAPI JSON file.")],
    base_url: Annotated[str, typer.Option(help="Base URL of the API the model may call.")],
    header: Annotated[list[str] | None, typer.Option(help="Header K=V sent with every API call; repeatable.")] = None,
    out: Annotated[Path, typer.Option(help="Overrides file to create or extend.")] = Path("overrides.json"),
    model: Annotated[str, typer.Option(help="LangChain model as provider:model.")] = DEFAULT_ENRICH_MODEL,
    allow_method: Annotated[list[str] | None, typer.Option(help="Also let the model call tools of this method (besides get); repeatable.")] = None,
    skip_tool: Annotated[list[str] | None, typer.Option(help="Never call this tool, even if it is a get; repeatable.")] = None,
    refresh: Annotated[bool, typer.Option(help="Regenerate every tool and discard hand edits.")] = False,
    max_calls: Annotated[int, typer.Option(help="API calls the model may make per tool.")] = 3,
) -> None:
    """Describe every tool of OPENAPI_FILE and write the result to the overrides file."""
    tools = load_tools(openapi_file, set(skip_tool or []))
    enricher = Enricher(make_model(model), build_api_client(base_url, header), max_calls)
    allowed = allow_method or []
    methods = {method.lower() for method in allowed}

    asyncio.run(run_enrich(tools, enricher, out, methods, set(skip_tool or []), refresh))
