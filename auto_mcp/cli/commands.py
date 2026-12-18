import json
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.table import Table

from auto_mcp.cli.server_protocol import Server
from auto_mcp.openapi.tools import Tool


def register_commands(app: typer.Typer, server: Server) -> None:
    """
    Add the ``serve``, ``tools``, ``call`` and ``check`` commands.

    :param app: The command line to extend.
    :param server: The server the commands act on.
    """

    @app.command()
    def serve(
        http: Annotated[bool | None, typer.Option("--http/--stdio", help="Transport; default from AutoMCP(is_server=...).")] = None,
        host: Annotated[str | None, typer.Option(help="Host for HTTP; default from AutoMCP.")] = None,
        port: Annotated[int | None, typer.Option(help="Port for HTTP; default from AutoMCP.")] = None,
    ) -> None:
        """Start the server."""
        server.serve(http, host, port)

    @app.command()
    def tools() -> None:
        """List the tools with the descriptions the agent will see."""
        print_tools(server.list_tools())

    @app.command()
    def call(
        name: Annotated[str, typer.Argument(help="Tool name.")],
        arguments: Annotated[str, typer.Argument(help="Arguments as a JSON object.")] = "{}",
    ) -> None:
        """Call one tool against the API and print the result."""
        result = server.call_tool(name, parse_arguments(arguments))
        texts = [item["text"] for item in result["content"]]

        typer.echo("\n".join(texts))
        if result["isError"]:
            raise typer.Exit(1)

    @app.command()
    def check() -> None:
        """Check the spec and the descriptions file without starting the server."""
        problems = server.check()
        for problem in problems:
            typer.echo(problem)

        if problems:
            raise typer.Exit(1)
        typer.echo("No problems found.")


def print_tools(tools: list[Tool]) -> None:
    """
    Print tools as a table.

    :param tools: The tools to show.
    """
    table = Table("Tool", "Operation", "Description")
    for tool in tools:
        table.add_row(tool.name, f"{tool.method.upper()} {tool.path}", tool.description)

    Console(width=200).print(table)


def parse_arguments(text: str) -> dict[str, Any]:
    """
    Read the tool arguments given on the command line.

    :param text: A JSON object.
    :returns: The arguments.
    :raises typer.BadParameter: if the text is not a JSON object.
    """
    try:
        arguments = json.loads(text)
    except json.JSONDecodeError as error:
        raise typer.BadParameter(f"Arguments must be a JSON object: {error}") from error
    if not isinstance(arguments, dict):
        raise typer.BadParameter("Arguments must be a JSON object")

    return arguments
