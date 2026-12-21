import json
from dataclasses import dataclass
from typing import Any

from auto_mcp.constants import API_REQUEST_FAILED, CALL_RESULT, MAX_RESPONSE_CHARS
from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.openapi.tools import Tool


@dataclass
class ProbeResult:
    """One call of a tool and what came back."""

    arguments: dict[str, Any]
    outcome: str
    succeeded: bool

    def render(self) -> str:
        """
        Show the call to the model.

        :returns: The arguments and the outcome as text.
        """
        return CALL_RESULT.format(arguments=json.dumps(self.arguments), outcome=self.outcome)


class ApiProbe:
    """Calls the API operation of a tool with chosen arguments."""

    def __init__(self, api_client: ApiClient) -> None:
        """
        :param api_client: Client that sends the requests.
        """
        self._api_client = api_client

    async def probe(self, tool: Tool, argument_sets: list[dict[str, Any]]) -> list[ProbeResult]:
        """
        Call the tool once per argument set.

        :param tool: The tool whose operation is called.
        :param argument_sets: The arguments to try.
        :returns: One result per set, in order.
        """
        results = []

        for arguments in argument_sets:
            result = await self._call(tool, arguments)
            results.append(result)

        return results

    async def _call(self, tool: Tool, arguments: dict[str, Any]) -> ProbeResult:
        """
        Make one call.

        :param tool: The tool whose operation is called.
        :param arguments: The arguments to send.
        :returns: The result; a failed request becomes its outcome text.
        """
        try:
            response = await self._api_client.call(tool, arguments)
        except Exception as error:  # arguments may come from the model, so any failure is reported, not raised
            return ProbeResult(arguments, f"{API_REQUEST_FAILED} {error!r}", False)

        outcome = f"HTTP {response.status_code}\n{response.text[:MAX_RESPONSE_CHARS]}"

        return ProbeResult(arguments, outcome, response.is_success)
