import typer

from auto_mcp.cli.commands import ServerCommands
from auto_mcp.cli.llm_context import LLMContextCommands
from auto_mcp.cli.server_interface import Server
from auto_mcp.constants import SERVER_APP_HELP


class ServerCommandLine:
    """The command line of a server: every command group, and serving when no command is given."""

    def __init__(self, server: Server) -> None:
        """
        :param server: The server the commands act on.
        """
        self._server = server

    def build(self) -> typer.Typer:
        """
        Build the command line.

        :returns: The Typer application; without a command it starts serving.
        """
        app = typer.Typer(add_completion=False, help=SERVER_APP_HELP, invoke_without_command=True)
        app.callback()(self._default)

        ServerCommands(self._server).register(app)
        LLMContextCommands(self._server).register(app)

        return app

    def _default(self, context: typer.Context) -> None:
        """
        Start the server when no command is given.

        :param context: The Typer context of the invocation.
        """
        if context.invoked_subcommand is None:
            self._server.serve()
