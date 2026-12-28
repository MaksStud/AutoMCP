from pathlib import Path
from typing import Annotated

import typer

from auto_mcp.cli.server_interface import Server
from auto_mcp.constants import (
    ALLOW_METHOD_OPTION_HELP,
    DEFAULT_MAX_CALLS,
    DEFAULT_MAX_MULTI_STEP_TOOLS,
    DEFAULT_MAX_PROMPTS,
    GENERATE_HELP,
    LLM_MODEL_VARIABLE,
    MAX_CALLS_OPTION_HELP,
    MAX_PROMPTS_OPTION_HELP,
    MAX_TOOLS_OPTION_HELP,
    MODEL_OPTION_HELP,
    MULTI_STEP_ALLOW_METHOD_HELP,
    MULTI_STEP_SKIP_TOOL_HELP,
    MULTI_STEP_TOOLS_GENERATED,
    PROMPT_ALLOW_METHOD_HELP,
    PROMPT_SKIP_TOOL_HELP,
    PROMPT_TASK_OPTION_HELP,
    PROMPTS_GENERATED,
    REFRESH_OPTION_HELP,
    SAMPLES_OPTION_HELP,
    SKIP_TOOL_OPTION_HELP,
    TASK_OPTION_HELP,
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
        group.command()(self.multi_step_tools)
        group.command()(self.prompts)

        app.add_typer(group, name="generate")

    def tools(self) -> None:
        """Build the tools from the OpenAPI file and save them in ``tools_file``."""
        count = self._server.generate_tools()

        typer.echo(TOOLS_GENERATED.format(count=count))

    def descriptions(
        self,
        model: Annotated[str, typer.Option(help=MODEL_OPTION_HELP, envvar=LLM_MODEL_VARIABLE)],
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

    def multi_step_tools(
        self,
        model: Annotated[str, typer.Option(help=MODEL_OPTION_HELP, envvar=LLM_MODEL_VARIABLE)],
        task: Annotated[list[str] | None, typer.Option(help=TASK_OPTION_HELP)] = None,
        allow_method: Annotated[list[str] | None, typer.Option(help=MULTI_STEP_ALLOW_METHOD_HELP)] = None,
        skip_tool: Annotated[list[str] | None, typer.Option(help=MULTI_STEP_SKIP_TOOL_HELP)] = None,
        refresh: Annotated[bool, typer.Option(help=REFRESH_OPTION_HELP)] = False,
        max_tools: Annotated[int, typer.Option(min=1, help=MAX_TOOLS_OPTION_HELP)] = DEFAULT_MAX_MULTI_STEP_TOOLS,
    ) -> None:
        """Let an LLM combine the tools into multi-step ones and save them in ``tools_file``."""
        allow_methods = {method.lower() for method in allow_method or []}
        skip_tools = set(skip_tool or [])
        count = self._server.generate_multi_step_tools(model, allow_methods, skip_tools, refresh, max_tools, task or [])

        typer.echo(MULTI_STEP_TOOLS_GENERATED.format(count=count))

    def prompts(
        self,
        model: Annotated[str, typer.Option(help=MODEL_OPTION_HELP, envvar=LLM_MODEL_VARIABLE)],
        task: Annotated[list[str] | None, typer.Option(help=PROMPT_TASK_OPTION_HELP)] = None,
        allow_method: Annotated[list[str] | None, typer.Option(help=PROMPT_ALLOW_METHOD_HELP)] = None,
        skip_tool: Annotated[list[str] | None, typer.Option(help=PROMPT_SKIP_TOOL_HELP)] = None,
        refresh: Annotated[bool, typer.Option(help=REFRESH_OPTION_HELP)] = False,
        max_prompts: Annotated[int, typer.Option(min=1, help=MAX_PROMPTS_OPTION_HELP)] = DEFAULT_MAX_PROMPTS,
    ) -> None:
        """Let an LLM write prompts that a person starts as commands and save them in ``tools_file``."""
        allow_methods = {method.lower() for method in allow_method or []}
        skip_tools = set(skip_tool or [])
        count = self._server.generate_prompts(model, allow_methods, skip_tools, refresh, max_prompts, task or [])

        typer.echo(PROMPTS_GENERATED.format(count=count))
