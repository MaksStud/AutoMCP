import json
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.table import Table

from auto_mcp.cli.server_interface import Server
from auto_mcp.constants import (
    ARGUMENTS_NOT_OBJECT,
    HOST_OPTION_HELP,
    HTTP_OPTION_HELP,
    NO_PROBLEMS_FOUND,
    PORT_OPTION_HELP,
    TOOL_ARGUMENTS_HELP,
    TOOL_NAME_HELP,
    TOOLS_TABLE_COLUMNS,
    TOOLS_TABLE_WIDTH,
)
from auto_mcp.multi_step.tool import MultiStepTool
from auto_mcp.openapi.tools import BaseTool


class ServerCommands:
    """The ``serve``, ``tools``, ``call`` and ``check`` commands of a server."""

    def __init__(self, server: Server) -> None:
        """
        :param server: The server the commands act on.
        """
        self._server = server

    def register(self, app: typer.Typer) -> None:
        """
        Add the commands to a command line.

        :param app: The command line to extend.
        """
        app.command()(self.serve)
        app.command()(self.tools)
        app.command()(self.call)
        app.command()(self.check)

    def serve(
        self,
        http: Annotated[bool | None, typer.Option("--http/--stdio", help=HTTP_OPTION_HELP)] = None,
        host: Annotated[str | None, typer.Option(help=HOST_OPTION_HELP)] = None,
        port: Annotated[int | None, typer.Option(help=PORT_OPTION_HELP)] = None,
    ) -> None:
        """Start the server."""
        self._server.serve(http, host, port)

    def tools(self) -> None:
        """List the tools with the descriptions the agent will see."""
        tools = self._server.list_tools()

        self._print_tools(tools)

    def call(
        self,
        name: Annotated[str, typer.Argument(help=TOOL_NAME_HELP)],
        arguments: Annotated[str, typer.Argument(help=TOOL_ARGUMENTS_HELP)] = "{}",
    ) -> None:
        """Call one tool against the API and print the result."""
        parsed = self._parse_arguments(arguments)
        result = self._server.call_tool(name, parsed)
        texts = [item["text"] for item in result["content"]]

        typer.echo("\n".join(texts))
        if result["isError"]:
            raise typer.Exit(1)

    def check(self) -> None:
        """Check the spec and the tools file without starting the server."""
        problems = self._server.check()
        for problem in problems:
            typer.echo(problem)

        if problems:
            raise typer.Exit(1)
        typer.echo(NO_PROBLEMS_FOUND)

    def _print_tools(self, tools: list[BaseTool]) -> None:
        """
        Print tools as a table.

        :param tools: The tools to show.
        """
        table = Table(*TOOLS_TABLE_COLUMNS)
        for tool in tools:
            table.add_row(tool.name, self._operation(tool), tool.level.value, tool.description)

        Console(width=TOOLS_TABLE_WIDTH).print(table)

    def _operation(self, tool: BaseTool) -> str:
        """
        Say what a tool calls.

        :param tool: The tool.
        :returns: The method and path of an API tool, or the tools that a multi-step tool runs.
        """
        if isinstance(tool, MultiStepTool):
            return " → ".join(step.tool for step in tool.steps)

        return f"{tool.method.upper()} {tool.path}"

    def _parse_arguments(self, text: str) -> dict[str, Any]:
        """
        Read the tool arguments given on the command line.

        :param text: A JSON object.
        :returns: The arguments.
        :raises typer.BadParameter: if the text is not a JSON object.
        """
        try:
            arguments = json.loads(text)
        except json.JSONDecodeError as error:
            raise typer.BadParameter(f"{ARGUMENTS_NOT_OBJECT}: {error}") from error
        if not isinstance(arguments, dict):
            raise typer.BadParameter(ARGUMENTS_NOT_OBJECT)

        return arguments
