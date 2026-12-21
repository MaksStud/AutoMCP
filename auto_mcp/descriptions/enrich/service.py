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
from auto_mcp.descriptions.overrides import DescriptionOverrides, ToolOverrides
from auto_mcp.llm.service import LLMService
from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.openapi.tools import Tool

logger = logging.getLogger("auto_mcp")


class EnrichService:
    """Writes better tool descriptions with an LLM, from the spec and real calls, into the descriptions file."""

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

    def run(self, tools: list[Tool], out: Path, max_calls: int, allow_methods: set[str], skip_tools: set[str], refresh: bool) -> None:
        """
        Describe the tools and write the results into ``out``.

        :param tools: The tools to describe.
        :param out: The descriptions file.
        :param max_calls: API calls per tool.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools may be called.
        :param skip_tools: Names of tools that must not be called.
        :param refresh: Regenerate every tool and discard what the file already has.
        :raises SystemExit: if ``skip_tools`` names a tool that does not exist.
        """
        known = {tool.name for tool in tools}
        unknown = skip_tools - known
        if unknown:
            sys.exit(UNKNOWN_SKIP_TOOL.format(names=", ".join(sorted(unknown))))

        asyncio.run(self._enrich_all_and_close(tools, out, max_calls, allow_methods, skip_tools, refresh))

    async def _enrich_all_and_close(
        self, tools: list[Tool], out: Path, max_calls: int, allow_methods: set[str], skip_tools: set[str], refresh: bool
    ) -> None:
        """
        Run ``enrich_all`` and close the API client afterwards.

        :param tools: The tools to describe.
        :param out: The descriptions file.
        :param max_calls: API calls per tool.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools may be called.
        :param skip_tools: Names of tools that must not be called.
        :param refresh: Describe every tool again, discarding entries already in the file.
        """
        try:
            await self.enrich_all(tools, out, max_calls, allow_methods, skip_tools, refresh)
        finally:
            await self._api_client.aclose()

    async def enrich_all(
        self, tools: list[Tool], out: Path, max_calls: int, allow_methods: set[str], skip_tools: set[str], refresh: bool
    ) -> None:
        """
        Describe the tools one by one and keep the descriptions file up to date after each of them.

        Tools that can be called without the model go first, so that their responses give real values to the others.

        :param tools: The tools to describe.
        :param out: The descriptions file; read first if it exists, rewritten after every tool.
        :param max_calls: API calls per tool.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools may be called.
        :param skip_tools: Names of tools that must not be called.
        :param refresh: Describe every tool again, discarding entries already in the file.
        """
        results: ToolOverrides = DescriptionOverrides().load(out) if out.exists() and not refresh else {}
        observations: list[str] = []
        ordered = sorted(tools, key=self._planner.needs_model)

        for tool in ordered:
            if tool.name in results:
                continue

            may_call = tool.name not in skip_tools and (tool.method == "get" or tool.method in allow_methods)
            calls = await self._calls(tool, observations, max_calls) if may_call else []
            submission = await self._writer.write(tool, calls)
            if submission is None:
                logger.warning("Skipped %s: no descriptions were produced", tool.name)
                continue

            results[tool.name] = submission.model_dump()
            self._write(out, results)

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

    def _write(self, out: Path, results: ToolOverrides) -> None:
        """
        Save the descriptions file.

        :param out: The file to write.
        :param results: Tool name -> override entry.
        """
        document: dict[str, Any] = {"tools": results}
        out.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
