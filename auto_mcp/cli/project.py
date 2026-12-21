import runpy
import sys
from pathlib import Path
from typing import Annotated

import typer

from auto_mcp.constants import (
    APP_FILE,
    APP_FILE_CREATED,
    APP_FILE_EXISTS,
    BASE_URL_OPTION_HELP,
    DEFAULT_BASE_URL,
    DEFAULT_OPENAPI_FILE,
    MAIN_TEMPLATE,
    OPENAPI_FILE_OPTION_HELP,
    PROJECT_APP_HELP,
)


class ProjectCommandLine:
    """The command line used outside a server folder: only ``init``."""

    def __init__(self, script: Path) -> None:
        """
        :param script: The ``main.py`` that ``init`` creates.
        """
        self._script = script

    def build(self) -> typer.Typer:
        """
        Build the command line.

        :returns: The Typer application with the ``init`` command.
        """
        app = typer.Typer(add_completion=False, no_args_is_help=True, help=PROJECT_APP_HELP)
        app.callback()(self._default)
        app.command()(self.init)

        return app

    def init(
        self,
        openapi_file: Annotated[str, typer.Option(help=OPENAPI_FILE_OPTION_HELP)] = DEFAULT_OPENAPI_FILE,
        base_url: Annotated[str, typer.Option(help=BASE_URL_OPTION_HELP)] = DEFAULT_BASE_URL,
    ) -> None:
        """Create a main.py for a new MCP server."""
        if self._script.exists():
            typer.echo(APP_FILE_EXISTS, err=True)
            raise typer.Exit(1)

        self._script.write_text(MAIN_TEMPLATE.format(openapi_file=openapi_file, base_url=base_url), encoding="utf-8")
        typer.echo(APP_FILE_CREATED.format(path=self._script))

    def _default(self) -> None:
        """Keep ``init`` a named command."""

    @classmethod
    def main(cls) -> None:
        """Entry point of the ``automcp`` command: run ``./main.py`` with the given arguments, or offer ``init``."""
        script = Path.cwd() / APP_FILE
        if sys.argv[1:2] == ["init"] or not script.exists():
            cls(script).build()()
            return

        sys.argv = [str(script), *sys.argv[1:]]
        sys.path.insert(0, str(script.parent))
        runpy.run_path(str(script), run_name="__main__")
