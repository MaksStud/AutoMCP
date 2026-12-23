from auto_mcp.constants import TOOL_DIFFERS, TOOL_NOT_IN_FILE, TOOL_NOT_IN_SPEC
from auto_mcp.descriptions.carrier import DescriptionCarrier
from auto_mcp.openapi.tools import Tool
from auto_mcp.tools_file.file import ToolsFile


class ToolsDiff:
    """Finds how the saved tools differ from the ones the spec gives now."""

    def compare(self, saved: list[Tool], current: list[Tool]) -> list[str]:
        """
        Compare two lists of tools by name.

        :param saved: The tools of the tools file.
        :param current: The tools built from the spec.
        :returns: One message per difference; the texts of described tools do not count.
        """
        expected = [tool.model_copy(deep=True) for tool in current]
        DescriptionCarrier().carry(saved, expected)
        saved_by_name = {tool.name: tool for tool in saved}
        expected_by_name = {tool.name: tool for tool in expected}

        added = [TOOL_NOT_IN_FILE.format(name=name) for name in expected_by_name if name not in saved_by_name]
        removed = [TOOL_NOT_IN_SPEC.format(name=name) for name in saved_by_name if name not in expected_by_name]
        pairs = [(tool, expected_by_name[name]) for name, tool in saved_by_name.items() if name in expected_by_name]
        changed = [TOOL_DIFFERS.format(name=tool.name, fields=fields) for tool, other in pairs if (fields := self._changed_fields(tool, other))]

        return [*added, *removed, *changed]

    def _changed_fields(self, saved: Tool, expected: Tool) -> str:
        """
        Name the fields in which two versions of a tool differ.

        :param saved: The tool of the tools file.
        :param expected: The same tool built from the spec.
        :returns: The field names joined by commas; empty if the tools are equal.
        """
        old = ToolsFile.entry(saved)
        new = ToolsFile.entry(expected)

        return ", ".join(name for name in new if old.get(name) != new[name])
