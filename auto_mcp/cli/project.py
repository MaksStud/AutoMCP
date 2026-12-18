import runpy
import sys
from pathlib import Path
from typing import Annotated

import typer

from auto_mcp.constants import APP_FILE, DEFAULT_BASE_URL, DEFAULT_OPENAPI_FILE, MAIN_TEMPLATE


def project_app() -> typer.Typer:
    """
    Build the command line used outside a server folder.

    :returns: The Typer application with the ``init`` command.
    """
    app = typer.Typer(add_completion=False, no_args_is_help=True, help=f"No {APP_FILE} here: create one with `automcp init`.")

    @app.callback()
    def default() -> None:
        """Keep ``init`` a named command."""

    @app.command()
    def init(
        openapi_file: Annotated[str, typer.Option(help="OpenAPI JSON file of the API.")] = DEFAULT_OPENAPI_FILE,
        base_url: Annotated[str, typer.Option(help="Base URL of the API.")] = DEFAULT_BASE_URL,
    ) -> None:
        """Create a main.py for a new MCP server."""
        script = Path.cwd() / APP_FILE
        if script.exists():
            typer.echo(f"{APP_FILE} already exists", err=True)
            raise typer.Exit(1)

        script.write_text(MAIN_TEMPLATE.format(openapi_file=openapi_file, base_url=base_url), encoding="utf-8")
        typer.echo(f"Created {script}")

    return app


def main() -> None:
    """Entry point of the ``automcp`` command: run ``./main.py`` with the given arguments, or offer ``init``."""
    script = Path.cwd() / APP_FILE
    if sys.argv[1:2] == ["init"] or not script.exists():
        project_app()()
        return

    sys.argv = [str(script), *sys.argv[1:]]
    sys.path.insert(0, str(script.parent))
    runpy.run_path(str(script), run_name="__main__")
