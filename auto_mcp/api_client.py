from typing import Any

import httpx

from auto_mcp.tools import Tool


class ApiClient:
    """Sends the HTTP request that a tool stands for."""

    def __init__(self) -> None:
        self.base_url: str = ""
        self.headers: dict[str, str] = {}

    async def call(self, tool: Tool, arguments: dict[str, Any]) -> httpx.Response:
        """
        Perform the API request described by a tool.

        :param tool: The tool whose operation is called.
        :param arguments: Argument values given by the LLM, keyed by parameter name.
        :returns: The API response.
        """
        path_params = self._pick(tool, arguments, "path")
        query_params = self._pick(tool, arguments, "query")
        header_params = self._pick(tool, arguments, "header")
        headers = {**self.headers, **{name: str(value) for name, value in header_params.items()}}
        url = f"{self.base_url}{tool.path.format(**path_params)}"

        async with httpx.AsyncClient() as client:
            return await client.request(
                tool.method, url, params=query_params, headers=headers, json=arguments.get("body")
            )

    def _pick(self, tool: Tool, arguments: dict[str, Any], location: str) -> dict[str, Any]:
        return {
            name: value
            for name, value in arguments.items()
            if tool.param_locations.get(name) == location
        }


api_client = ApiClient()
