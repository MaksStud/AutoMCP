import json
import logging
from typing import Any

from langchain_core.exceptions import OutputParserException
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field, ValidationError

from auto_mcp.constants import ARGUMENT_SETS_HELP, PLANNER_INSTRUCTIONS, SPEC_VALUE_KEYS
from auto_mcp.descriptions.enrich.prompts import PromptBuilder
from auto_mcp.llm.service import LLMService
from auto_mcp.openapi.tools import Tool

logger = logging.getLogger("auto_mcp")


class ArgumentSets(BaseModel):
    """Argument sets the model proposes for trying a tool."""

    # JSON text instead of objects: free-form objects are not supported in the structured output of every provider.
    sets: list[str] = Field(description=ARGUMENT_SETS_HELP)


class ArgumentPlanner:
    """Chooses the arguments a tool is tried with: user samples, then the spec, then the model."""

    def __init__(self, llm: LLMService, samples: dict[str, list[dict[str, Any]]], prompts: PromptBuilder) -> None:
        """
        :param llm: The chat model asked when neither samples nor the spec give arguments.
        :param samples: Tool name -> argument sets given by the user.
        :param prompts: Writes the request to the model.
        """
        self._llm = llm
        self._samples = samples
        self._prompts = prompts

    def needs_model(self, tool: Tool) -> bool:
        """
        Tell whether the model has to choose the arguments.

        :param tool: The tool to call.
        :returns: ``True`` if neither the samples nor the spec give arguments.
        """
        return tool.name not in self._samples and self._from_spec(tool) is None

    async def plan(self, tool: Tool, observations: list[str], max_calls: int) -> list[dict[str, Any]]:
        """
        Choose the argument sets to try.

        :param tool: The tool to call.
        :param observations: Successful responses of other tools, shown to the model as a source of real values.
        :param max_calls: How many sets to return at most.
        :returns: Argument sets; empty if the model gave none that fit the input schema.
        """
        if tool.name in self._samples:
            return self._samples[tool.name][:max_calls]

        from_spec = self._from_spec(tool)
        if from_spec is not None:
            return [from_spec]

        proposed = await self._ask_model(tool, observations, max_calls)

        return proposed[:max_calls]

    def _from_spec(self, tool: Tool) -> dict[str, Any] | None:
        """
        Build arguments from the values the spec gives for the required parameters.

        :param tool: The tool to call.
        :returns: The arguments, or ``None`` if a required parameter has no value in the spec.
        """
        properties = tool.input_schema.get("properties", {})
        required = tool.input_schema.get("required", [])
        arguments = {}

        for name in required:
            value = self._spec_value(properties.get(name, {}))
            if value is None:
                return None
            arguments[name] = value

        return arguments

    def _spec_value(self, schema: dict[str, Any]) -> Any:
        """
        Find a valid value for one parameter in its schema.

        :param schema: The parameter's schema.
        :returns: The first value given by ``SPEC_VALUE_KEYS``, or ``None``.
        """
        for key in SPEC_VALUE_KEYS:
            value = schema.get(key)
            if isinstance(value, list):
                value = value[0] if value else None
            if value is not None:
                return value

        return None

    async def _ask_model(self, tool: Tool, observations: list[str], max_calls: int) -> list[dict[str, Any]]:
        """
        Let the model propose argument sets.

        :param tool: The tool to call.
        :param observations: Successful responses of other tools.
        :param max_calls: How many sets to ask for.
        :returns: The proposed sets that fit the input schema.
        """
        structured = self._llm.model.with_structured_output(ArgumentSets)
        messages = [SystemMessage(PLANNER_INSTRUCTIONS), HumanMessage(self._prompts.planning(tool, observations, max_calls))]

        try:
            answer = await structured.ainvoke(messages)
        except (OutputParserException, ValidationError) as error:
            logger.warning("No arguments proposed for %s: %s", tool.name, error)
            return []
        if answer is None:
            return []

        parsed = [self._parse(text) for text in answer.sets]

        return [arguments for arguments in parsed if arguments is not None and not tool.validate_arguments(arguments)]

    def _parse(self, text: str) -> dict[str, Any] | None:
        """
        Read one proposed argument set.

        :param text: A JSON object.
        :returns: The arguments, or ``None`` if the text is not a JSON object.
        """
        try:
            arguments = json.loads(text)
        except json.JSONDecodeError:
            return None

        return arguments if isinstance(arguments, dict) else None
