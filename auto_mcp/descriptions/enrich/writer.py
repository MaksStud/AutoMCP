import logging

from langchain_core.exceptions import OutputParserException
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import ValidationError

from auto_mcp.constants import WRITER_INSTRUCTIONS
from auto_mcp.descriptions.enrich.prompts import PromptBuilder
from auto_mcp.descriptions.enrich.submission import Submission
from auto_mcp.llm.service import LLMService
from auto_mcp.openapi.tools import Tool

logger = logging.getLogger("auto_mcp")


class DescriptionWriter:
    """Asks the model for the descriptions of a tool in one structured request."""

    def __init__(self, llm: LLMService, prompts: PromptBuilder) -> None:
        """
        :param llm: The chat model that writes the descriptions.
        :param prompts: Writes the request to the model.
        """
        self._llm = llm
        self._prompts = prompts

    async def write(self, tool: Tool, calls: list[str]) -> Submission | None:
        """
        Describe a tool.

        :param tool: The tool to describe.
        :param calls: Its real calls with their outcomes; empty if it was not called.
        :returns: The descriptions, or ``None`` if the model gave no valid answer.
        """
        structured = self._llm.model.with_structured_output(Submission)
        messages = [SystemMessage(WRITER_INSTRUCTIONS), HumanMessage(self._prompts.writing(tool, calls))]

        try:
            return await structured.ainvoke(messages)
        except (OutputParserException, ValidationError) as error:
            logger.warning("No valid descriptions for %s: %s", tool.name, error)
            return None
