import json
import logging
from pathlib import Path
from typing import Any

from auto_mcp.descriptions.enrich.agent import Enricher
from auto_mcp.descriptions.overrides import ToolOverrides, load_overrides
from auto_mcp.openapi.tools import Tool

logger = logging.getLogger("auto_mcp")


async def run_enrich(
    tools: list[Tool], enricher: Enricher, out: Path, allow_methods: set[str], skip_tools: set[str], refresh: bool
) -> None:
    """
    Enrich the tools one by one and keep the overrides file up to date after each of them.

    :param tools: The tools to describe.
    :param enricher: Runs the model for one tool.
    :param out: The overrides file; read first if it exists, rewritten after every tool.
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
        _write(out, results)


def _write(out: Path, results: ToolOverrides) -> None:
    """
    Save the overrides file.

    :param out: The file to write.
    :param results: Tool name -> override entry.
    """
    document: dict[str, Any] = {"tools": results}
    out.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
