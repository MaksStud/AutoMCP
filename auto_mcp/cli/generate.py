from pathlib import Path
from typing import Annotated

import typer

from auto_mcp.cli.server_interface import Server
from auto_mcp.constants import (
    ALLOW_METHOD_OPTION_HELP,
    DEFAULT_MAX_CALLS,
    GENERATE_HELP,
    MAX_CALLS_OPTION_HELP,
    MODEL_OPTION_HELP,
    REFRESH_OPTION_HELP,
    SAMPLES_OPTION_HELP,
    SKIP_TOOL_OPTION_HELP,
    TOOLS_GENERATED,
)


class GenerateCommands:
    """The ``generate`` command group of a server."""

    def __init__(self, server: Server) -> None:
        """
        :param server: The server the commands act on.
        """
        self._server = server

    def register(self, app: typer.Typer) -> None:
        """
        Add the ``generate`` group to a command line.

        :param app: The command line to extend.
        """
        group = typer.Typer(help=GENERATE_HELP)
        group.command()(self.tools)
        group.command()(self.descriptions)

        app.add_typer(group, name="generate")

    def tools(self) -> None:
        """Build the tools from the OpenAPI file and save them in ``tools_file``."""
        count = self._server.generate_tools()

        typer.echo(TOOLS_GENERATED.format(count=count))

    def descriptions(
        self,
        model: Annotated[str | None, typer.Option(help=MODEL_OPTION_HELP)] = None,
        allow_method: Annotated[list[str] | None, typer.Option(help=ALLOW_METHOD_OPTION_HELP)] = None,
        skip_tool: Annotated[list[str] | None, typer.Option(help=SKIP_TOOL_OPTION_HELP)] = None,
        refresh: Annotated[bool, typer.Option(help=REFRESH_OPTION_HELP)] = False,
        max_calls: Annotated[int, typer.Option(help=MAX_CALLS_OPTION_HELP)] = DEFAULT_MAX_CALLS,
        samples: Annotated[Path | None, typer.Option(exists=True, dir_okay=False, help=SAMPLES_OPTION_HELP)] = None,
    ) -> None:
        """Let an LLM study the tools and write better descriptions into ``tools_file``."""
        allow_methods = {method.lower() for method in allow_method or []}
        skip_tools = set(skip_tool or [])

        self._server.enrich(model, max_calls, allow_methods, skip_tools, refresh, samples)
