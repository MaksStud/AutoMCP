from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from auto_mcp.openapi.tools import BaseTool


class Server(ABC):
    """What the command line needs from ``AutoMCP``."""

    @abstractmethod
    def serve(self, is_server: bool | None = None, host: str | None = None, port: int | None = None) -> None:
        """
        Start serving, optionally overriding the transport, host and port.

        :param is_server: ``True`` for HTTP, ``False`` for stdio; ``None`` keeps the configured one.
        :param host: HTTP host; ``None`` keeps the configured one.
        :param port: HTTP port; ``None`` keeps the configured one.
        """

    @abstractmethod
    def generate_tools(self) -> int:
        """
        Build the tools from the OpenAPI file and save them in the tools file.

        :returns: How many tools were saved.
        """

    @abstractmethod
    def enrich(
        self, model: str, max_calls: int, allow_methods: set[str], skip_tools: set[str], refresh: bool, samples: Path | None
    ) -> None:
        """
        Generate better tool descriptions with an LLM.

        :param model: LangChain model as ``provider:model``.
        :param max_calls: API calls the model may make per tool.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools the model may call.
        :param skip_tools: Names of tools the model must not call.
        :param refresh: Describe every tool again, not only those without descriptions of their own.
        :param samples: JSON file with argument sets to try per tool; ``None`` for none.
        """

    @abstractmethod
    def generate_multi_step_tools(
        self, model: str, allow_methods: set[str], skip_tools: set[str], refresh: bool, max_tools: int, tasks: list[str]
    ) -> int:
        """
        Generate multi-step tools with an LLM and save them in the tools file.

        :param model: LangChain model as ``provider:model``.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools may be used in steps.
        :param skip_tools: Names of tools that must not be used.
        :param refresh: Replace the saved multi-step tools instead of adding to them.
        :param max_tools: How many new tools to save at most when there are no tasks.
        :param tasks: What the new tools must do, one tool per task; empty to let the model offer tools itself.
        :returns: How many tools were saved.
        """

    @abstractmethod
    def generate_prompts(
        self, model: str, allow_methods: set[str], skip_tools: set[str], refresh: bool, max_prompts: int, tasks: list[str]
    ) -> int:
        """
        Generate prompts with an LLM and save them in the tools file.

        :param model: LangChain model as ``provider:model``.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools a prompt may use.
        :param skip_tools: Names of tools that must not be used.
        :param refresh: Replace the saved prompts instead of adding to them.
        :param max_prompts: How many new prompts to save at most when there are no tasks.
        :param tasks: What the new prompts must do, one prompt per task; empty to let the model offer prompts itself.
        :returns: How many prompts were saved.
        """

    @abstractmethod
    def list_tools(self) -> list[BaseTool]:
        """
        Load the tools as the agent sees them.

        :returns: The tools.
        """

    @abstractmethod
    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """
        Call one tool the way an agent would.

        :param name: The tool name.
        :param arguments: The tool arguments.
        :returns: The MCP tool result with ``content`` and ``isError``.
        """

    @abstractmethod
    def check(self) -> list[str]:
        """
        Check that the spec loads and that the tools file is usable and up to date with it.

        :returns: One message per problem; empty if everything is fine.
        """
