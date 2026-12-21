from typing import Annotated

import typer

from auto_mcp.cli.server_protocol import Server
from auto_mcp.constants import (
    ALLOW_METHOD_OPTION_HELP,
    DEFAULT_MAX_CALLS,
    LLM_CONTEXT_HELP,
    MAX_CALLS_OPTION_HELP,
    MODEL_OPTION_HELP,
    REFRESH_OPTION_HELP,
    SKIP_TOOL_OPTION_HELP,
)


def register_llm_context(app: typer.Typer, server: Server) -> None:
    """
    Add the ``llm-context`` command group.

    :param app: The command line to extend.
    :param server: The server the commands act on.
    """
    llm_context = typer.Typer(help=LLM_CONTEXT_HELP)
    app.add_typer(llm_context, name="llm-context")

    @llm_context.command(name="run")
    def run(
        model: Annotated[str | None, typer.Option(help=MODEL_OPTION_HELP)] = None,
        allow_method: Annotated[list[str] | None, typer.Option(help=ALLOW_METHOD_OPTION_HELP)] = None,
        skip_tool: Annotated[list[str] | None, typer.Option(help=SKIP_TOOL_OPTION_HELP)] = None,
        refresh: Annotated[bool, typer.Option(help=REFRESH_OPTION_HELP)] = False,
        max_calls: Annotated[int, typer.Option(help=MAX_CALLS_OPTION_HELP)] = DEFAULT_MAX_CALLS,
    ) -> None:
        """Let an LLM study the tools and write better descriptions into the file set as ``descriptions``."""
        allowed = allow_method or []
        server.enrich(model, max_calls, {method.lower() for method in allowed}, set(skip_tool or []), refresh)
