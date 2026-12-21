from auto_mcp.constants import WRITER_INSTRUCTIONS
from auto_mcp.descriptions.enrich.prompts import PromptBuilder
from auto_mcp.descriptions.enrich.submission import Submission
from auto_mcp.llm.service import LLMService
from auto_mcp.openapi.tools import Tool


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
        prompt = self._prompts.writing(tool, calls)

        return await self._llm.ask(Submission, WRITER_INSTRUCTIONS, prompt)
