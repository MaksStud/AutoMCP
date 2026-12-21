import json

from auto_mcp.constants import (
    CALLS_HEADER,
    MAX_SETS_NOTE,
    NO_CALLS,
    NO_DESCRIPTION,
    OBSERVATIONS_HEADER,
    TOOL_BRIEF,
)
from auto_mcp.openapi.tools import Tool


class PromptBuilder:
    """Writes the texts sent to the model about a tool."""

    def planning(self, tool: Tool, observations: list[str], max_sets: int) -> str:
        """
        Ask for arguments to try a tool with.

        :param tool: The tool to call.
        :param observations: Successful responses of other tools, a source of real values.
        :param max_sets: How many argument sets the model may give.
        :returns: The request text.
        """
        parts = [self._brief(tool), MAX_SETS_NOTE.format(count=max_sets)]
        if observations:
            parts.append(self._section(OBSERVATIONS_HEADER, observations))

        return "\n\n".join(parts)

    def writing(self, tool: Tool, calls: list[str]) -> str:
        """
        Ask for the descriptions of a tool.

        :param tool: The tool to describe.
        :param calls: Its real calls with their outcomes; empty if it was not called.
        :returns: The request text.
        """
        calls_text = self._section(CALLS_HEADER, calls) if calls else NO_CALLS

        return f"{self._brief(tool)}\n\n{calls_text}"

    def _brief(self, tool: Tool) -> str:
        """
        Describe a tool.

        :param tool: The tool.
        :returns: Its name, operation, current description and input schema as text.
        """
        return TOOL_BRIEF.format(
            name=tool.name,
            method=tool.method.upper(),
            path=tool.path,
            description=tool.description or NO_DESCRIPTION,
            schema=json.dumps(tool.input_schema),
        )

    def _section(self, header: str, items: list[str]) -> str:
        """
        Join items under a header.

        :param header: The section title.
        :param items: The texts of the section.
        :returns: The section text.
        """
        body = "\n\n".join(items)

        return f"{header}\n\n{body}"
