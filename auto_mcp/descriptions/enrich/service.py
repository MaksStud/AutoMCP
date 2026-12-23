import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any

from auto_mcp.constants import INVALID_SAMPLES, MAX_OBSERVATIONS, UNKNOWN_SKIP_TOOL
from auto_mcp.descriptions.enrich.arguments import ArgumentPlanner
from auto_mcp.descriptions.enrich.probe import ApiProbe
from auto_mcp.descriptions.enrich.prompts import PromptBuilder
from auto_mcp.descriptions.enrich.writer import DescriptionWriter
from auto_mcp.descriptions.overrides import DescriptionOverrides
from auto_mcp.llm.service import LLMService
from auto_mcp.openapi.access import Access
from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.openapi.tools import Tool
from auto_mcp.tools_file.file import ToolsFile

logger = logging.getLogger("auto_mcp")


class EnrichService:
    """Writes better tool descriptions with an LLM, from the spec and real calls, into the tools file."""

    def __init__(self, llm: LLMService, api_client: ApiClient, samples_file: Path | None = None) -> None:
        """
        :param llm: The chat model the descriptions are written with.
        :param api_client: Client that calls the API.
        :param samples_file: JSON file with argument sets to try per tool; ``None`` for none.
        :raises SystemExit: if the samples file is not a mapping of tool names to argument sets.
        """
        self._api_client = api_client
        prompts = PromptBuilder()
        samples = self._load_samples(samples_file) if samples_file is not None else {}

        self._planner = ArgumentPlanner(llm, samples, prompts)
        self._probe = ApiProbe(api_client)
        self._writer = DescriptionWriter(llm, prompts)

    def run(self, tools: list[Tool], file: ToolsFile, max_calls: int, allow_methods: set[str], skip_tools: set[str], refresh: bool) -> None:
        """
        Describe the tools and save them in the tools file.

        :param tools: The tools to describe.
        :param file: The tools file to save them in.
        :param max_calls: API calls per tool.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools may be called.
        :param skip_tools: Names of tools that must not be called.
        :param refresh: Describe every tool again, not only those without descriptions of their own.
        :raises SystemExit: if ``skip_tools`` names a tool that does not exist.
        """
        known = {tool.name for tool in tools}
        unknown = skip_tools - known
        if unknown:
            sys.exit(UNKNOWN_SKIP_TOOL.format(names=", ".join(sorted(unknown))))

        asyncio.run(self._enrich_all_and_close(tools, file, max_calls, allow_methods, skip_tools, refresh))

    async def _enrich_all_and_close(
        self, tools: list[Tool], file: ToolsFile, max_calls: int, allow_methods: set[str], skip_tools: set[str], refresh: bool
    ) -> None:
        """
        Run ``enrich_all`` and close the API client afterwards.

        :param tools: The tools to describe.
        :param file: The tools file to save them in.
        :param max_calls: API calls per tool.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools may be called.
        :param skip_tools: Names of tools that must not be called.
        :param refresh: Describe every tool again, not only those without descriptions of their own.
        """
        try:
            await self.enrich_all(tools, file, max_calls, allow_methods, skip_tools, refresh)
        finally:
            await self._api_client.aclose()

    async def enrich_all(
        self, tools: list[Tool], file: ToolsFile, max_calls: int, allow_methods: set[str], skip_tools: set[str], refresh: bool
    ) -> None:
        """
        Describe the tools one by one, set their access level and keep the tools file up to date after each of them.

        A described tool that has no level yet gets only the level, without API calls.

        Tools that can be called without the model go first, so that their responses give real values to the others.

        :param tools: The tools to describe.
        :param file: The tools file, rewritten after every tool.
        :param max_calls: API calls per tool.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools may be called.
        :param skip_tools: Names of tools that must not be called.
        :param refresh: Describe every tool again, not only those without descriptions of their own.
        """
        overrides = DescriptionOverrides()
        observations: list[str] = []
        ordered = sorted(tools, key=self._planner.needs_model)

        for tool in ordered:
            needs_texts = refresh or not tool.described
            if not needs_texts and tool.access is not None:
                continue

            may_call = needs_texts and tool.name not in skip_tools and (tool.method == "get" or tool.method in allow_methods)
            calls = await self._calls(tool, observations, max_calls) if may_call else []
            submission = await self._writer.write(tool, calls)
            if submission is None:
                logger.warning("Skipped %s: no descriptions were produced", tool.name)
                continue

            if needs_texts:
                overrides.apply(tool, submission.model_dump())
                tool.described = True
            tool.access = Access.strictest([submission.access, Access.of_method(tool.method)])
            file.write_tools(tools)

    async def _calls(self, tool: Tool, observations: list[str], max_calls: int) -> list[str]:
        """
        Try a tool against the API and remember its successful responses.

        :param tool: The tool to call.
        :param observations: Successful responses of earlier tools; this tool's are added, keeping the last ``MAX_OBSERVATIONS``.
        :param max_calls: How many calls to make at most.
        :returns: The calls with their outcomes, as text for the model.
        """
        argument_sets = await self._planner.plan(tool, observations, max_calls)
        results = await self._probe.probe(tool, argument_sets)
        rendered = [result.render() for result in results]

        succeeded = [text for text, result in zip(rendered, results) if result.succeeded]
        observations.extend(succeeded)
        del observations[:-MAX_OBSERVATIONS]

        return rendered

    def _load_samples(self, path: Path) -> dict[str, list[dict[str, Any]]]:
        """
        Read the argument sets the user gave per tool.

        :param path: JSON file mapping a tool name to an arguments object or a list of them.
        :returns: Tool name -> argument sets.
        :raises SystemExit: if the file does not have that shape.
        """
        document = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(document, dict):
            sys.exit(INVALID_SAMPLES.format(path=path))

        samples = {}
        entries = document.items()

        for name, value in entries:
            argument_sets = value if isinstance(value, list) else [value]
            if not all(isinstance(arguments, dict) for arguments in argument_sets):
                sys.exit(INVALID_SAMPLES.format(path=path))
            samples[name] = argument_sets

        return samples
