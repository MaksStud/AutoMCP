import typer

from auto_mcp.cli.commands import register_commands
from auto_mcp.cli.llm_context import register_llm_context
from auto_mcp.cli.server_protocol import Server


def build_app(server: Server) -> typer.Typer:
    """
    Build the command line of a server.

    :param server: The server the commands act on.
    :returns: The Typer application; without a command it starts serving.
    """
    app = typer.Typer(add_completion=False, help="MCP server. Without a command it starts serving.", invoke_without_command=True)

    @app.callback()
    def default(context: typer.Context) -> None:
        """Start the server when no command is given."""
        if context.invoked_subcommand is None:
            server.serve()

    register_commands(app, server)
    register_llm_context(app, server)

    return app
