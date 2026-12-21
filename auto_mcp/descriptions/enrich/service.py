import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any

from auto_mcp.constants import UNKNOWN_SKIP_TOOL
from auto_mcp.descriptions.enrich.agent import Enricher
from auto_mcp.descriptions.overrides import ToolOverrides, load_overrides
from auto_mcp.llm.service import LLMService
from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.openapi.tools import Tool

logger = logging.getLogger("auto_mcp")


class EnrichService:
    """Writes better tool descriptions with an LLM into the descriptions file."""

    def __init__(self, llm: LLMService, api_client: ApiClient) -> None:
        """
        :param llm: The chat model the descriptions are written with.
        :param api_client: Client used to run the API calls the model asks for.
        """
        self._llm = llm
        self._api_client = api_client

    def run(self, tools: list[Tool], out: Path, max_calls: int, allow_methods: set[str], skip_tools: set[str], refresh: bool) -> None:
        """
        Describe the tools and write the results into ``out``.

        :param tools: The tools to describe.
        :param out: The descriptions file.
        :param max_calls: API calls the model may make per tool.
        :param allow_methods: Lower-case methods, besides ``get``, whose tools the model may call.
        :param skip_tools: Names of tools the model must not call.
        :param refresh: Regenerate every tool and discard what the file already has.
        :raises SystemExit: if ``skip_tools`` names a tool that does not exist.
        """
        known = {tool.name for tool in tools}
        unknown = skip_tools - known
        if unknown:
            sys.exit(UNKNOWN_SKIP_TOOL.format(names=", ".join(sorted(unknown))))

        enricher = Enricher(self._llm.model, self._api_client, max_calls)
        asyncio.run(self.enrich_all(tools, enricher, out, allow_methods, skip_tools, refresh))

    async def enrich_all(
        self, tools: list[Tool], enricher: Enricher, out: Path, allow_methods: set[str], skip_tools: set[str], refresh: bool
    ) -> None:
        """
        Enrich the tools one by one and keep the descriptions file up to date after each of them.

        :param tools: The tools to describe.
        :param enricher: Runs the model for one tool.
        :param out: The descriptions file; read first if it exists, rewritten after every tool.
        :param allow_methods: Lower-case HTTP methods, besides ``get``, whose tools the model may call.
        :param skip_tools: Names of tools the model must not call even if they are ``get``.
        :param refresh: Enrich every tool again, discarding entries already in the file.
        """
        results: ToolOverrides = load_overrides(out) if out.exists() and not refresh else {}

        for tool in tools:
            if tool.name in results:
                continue

            may_call = tool.name not in skip_tools and (tool.method == "get" or tool.method in allow_methods)
            entry = await enricher.enrich(tool, may_call)
            if entry is None:
                logger.warning("Skipped %s: no descriptions were produced", tool.name)
                continue

            results[tool.name] = entry
            self._write(out, results)

    def _write(self, out: Path, results: ToolOverrides) -> None:
        """
        Save the descriptions file.

        :param out: The file to write.
        :param results: Tool name -> override entry.
        """
        document: dict[str, Any] = {"tools": results}
        out.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
