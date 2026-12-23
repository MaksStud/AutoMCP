from typing import Any

from auto_mcp.openapi.tools import Tool


class DescriptionCarrier:
    """Moves improved descriptions from the saved tools to freshly built ones."""

    def carry(self, old: list[Tool], new: list[Tool]) -> None:
        """
        Copy the texts of every described tool to the new tool with the same name.

        :param old: The tools saved earlier.
        :param new: The tools to update in place.
        """
        described = {tool.name: tool for tool in old if tool.described}

        for tool in new:
            source = described.get(tool.name)
            if source is not None:
                tool.description = source.description
                tool.described = True
                self._copy(source.input_schema, tool.input_schema)

    def _copy(self, source: Any, target: Any) -> None:
        """
        Copy the descriptions of the properties that both schemas have, at any depth.

        :param source: The schema to take the texts from.
        :param target: The schema to update in place.
        """
        if not isinstance(source, dict) or not isinstance(target, dict):
            return
        if "description" in source:
            target["description"] = source["description"]

        self._copy(source.get("items"), target.get("items"))
        source_properties = source.get("properties", {})
        target_properties = target.get("properties", {})
        shared = source_properties.keys() & target_properties.keys()

        for name in shared:
            self._copy(source_properties[name], target_properties[name])
