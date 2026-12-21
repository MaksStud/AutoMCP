from typing import Any

from auto_mcp.constants import (
    API_REQUEST_FAILED,
    CALL_API_DESCRIPTION,
    CALL_API_TOOL_NAME,
    CALL_API_UNAVAILABLE,
    CALL_LIMIT_REACHED,
    INVALID_ARGUMENTS,
    MAX_RESPONSE_CHARS,
)
from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.openapi.tools import Tool


class ApiCallTool:
    """The ``call_api`` tool: lets the model call the API operation of the tool it describes, within a budget."""

    def __init__(self, tool: Tool, api_client: ApiClient, allowed: bool, max_calls: int) -> None:
        """
        :param tool: The tool being described; its operation is what ``call_api`` runs.
        :param api_client: Client that sends the requests.
        :param allowed: Whether the model may call the API at all.
        :param max_calls: How many requests the model may make.
        """
        self.allowed = allowed
        self._tool = tool
        self._api_client = api_client
        self._calls_left = max_calls

    def definition(self) -> dict[str, Any]:
        """
        Describe ``call_api`` as a tool the model can call.

        :returns: The tool's name, description and the input schema of the described tool as its parameters.
        """
        description = CALL_API_DESCRIPTION.format(method=self._tool.method.upper(), path=self._tool.path)

        return {"name": CALL_API_TOOL_NAME, "description": description, "parameters": self._tool.input_schema}

    async def answer(self, arguments: dict[str, Any]) -> str:
        """
        Run one request of the model.

        :param arguments: Arguments chosen by the model.
        :returns: The text to show the model: the response, or the reason nothing was sent.
        """
        if not self.allowed:
            return CALL_API_UNAVAILABLE
        if self._calls_left <= 0:
            return CALL_LIMIT_REACHED
        self._calls_left -= 1

        problems = self._tool.validate_arguments(arguments)
        if problems:
            details = "\n".join(problems)
            return f"{INVALID_ARGUMENTS}\n{details}"

        return await self._send(arguments)

    async def _send(self, arguments: dict[str, Any]) -> str:
        """
        Call the API and render the outcome for the model.

        :param arguments: Validated arguments.
        :returns: The status and the truncated body, or the error text if the request failed.
        """
        try:
            response = await self._api_client.call(self._tool, arguments)
        except Exception as error:  # the model picks arbitrary arguments, so any failure must go back to it
            return f"{API_REQUEST_FAILED} {error!r}"

        return f"HTTP {response.status_code}\n{response.text[:MAX_RESPONSE_CHARS]}"
