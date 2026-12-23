import json
import logging
from typing import Any

import httpx

from auto_mcp.constants import (
    API_REQUEST_FAILED,
    COMPLETED_STEPS,
    INVALID_ARGUMENTS,
    NO_COMPLETED_STEPS,
    OUTPUT_FAILED,
    STEP_FAILED,
    STEP_HTTP_ERROR,
)
from auto_mcp.multi_step.references import INPUT, MissingValueError, References
from auto_mcp.multi_step.tool import MultiStepTool, Step
from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.openapi.tools import Tool, ToolRegistry

logger = logging.getLogger("auto_mcp")


class StepError(Exception):
    """A step could not be done; the message says why."""


class MultiStepExecutor:
    """Runs the steps of a multi-step tool one after another."""

    def __init__(self, tools: ToolRegistry, api_client: ApiClient) -> None:
        """
        :param tools: The registry with the tools that the steps use.
        :param api_client: Client that calls the API.
        """
        self._tools = tools
        self._api_client = api_client
        self._references = References()

    async def run(self, tool: MultiStepTool, arguments: dict[str, Any]) -> tuple[str, bool]:
        """
        Run a multi-step tool; the first failure stops it, and nothing is undone.

        :param tool: The tool.
        :param arguments: Already validated argument values.
        :returns: The text for the agent, and whether it describes a failure.
        """
        responses: dict[str, Any] = {}

        for step in tool.steps:
            try:
                responses[step.id] = await self._run_step(step, {INPUT: arguments, **responses})
            except Exception as error:  # whatever breaks a step, the agent must learn what was already done
                logger.warning("Step %s of %s failed: %s", step.id, tool.name, error)
                return self._failure(STEP_FAILED.format(id=step.id, tool=step.tool, reason=error), responses), True

        if tool.output is None:
            return self._as_text(responses[tool.steps[-1].id]), False

        try:
            output = self._references.resolve(tool.output, {INPUT: arguments, **responses})
        except MissingValueError as error:
            return self._failure(OUTPUT_FAILED.format(reason=error), responses), True

        return self._as_text(output), False

    async def _run_step(self, step: Step, values: dict[str, Any]) -> Any:
        """
        Make the API call of one step.

        :param step: The step.
        :param values: ``input`` and the ids of the finished steps -> their value.
        :returns: The parsed JSON response, or its text if it is not JSON.
        :raises MissingValueError: if an earlier response lacks a value the step needs.
        :raises StepError: if the arguments are invalid, the request failed or the API answered with an error status.
        """
        tool: Tool = self._tools.get(step.tool)
        arguments = self._references.resolve(step.arguments, values)
        problems = tool.validate_arguments(arguments)
        if problems:
            raise StepError(f"{INVALID_ARGUMENTS} {'; '.join(problems)}")

        try:
            response = await self._api_client.call(tool, arguments)
        except httpx.HTTPError as error:
            raise StepError(f"{API_REQUEST_FAILED} {error!r}") from error

        logger.info("Step %s (%s) returned HTTP %s", step.id, tool.name, response.status_code)
        if response.is_error:
            raise StepError(STEP_HTTP_ERROR.format(status=response.status_code, text=response.text))

        return self._parse(response.text)

    def _parse(self, text: str) -> Any:
        """
        Read a response body.

        :param text: The body.
        :returns: The JSON value, or the text itself if it is not JSON.
        """
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text

    def _failure(self, reason: str, responses: dict[str, Any]) -> str:
        """
        Describe a failed run.

        :param reason: What failed and why.
        :param responses: The ids of the finished steps -> their responses.
        :returns: The text for the agent, with everything that was already done.
        """
        completed = [f"{step_id}: {self._as_text(response)}" for step_id, response in responses.items()]

        return "\n".join([reason, COMPLETED_STEPS, *(completed or [NO_COMPLETED_STEPS])])

    def _as_text(self, value: Any) -> str:
        """
        Write a value for the agent.

        :param value: A response or the output.
        :returns: A string as it is, anything else as JSON.
        """
        return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
