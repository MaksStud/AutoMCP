import asyncio
import json
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

import httpx

from auto_mcp import constants
from auto_mcp.openapi.tools import Tool


class ApiClient:
    """Sends the HTTP request that a tool stands for."""

    def __init__(self) -> None:
        """Start without a base URL, default headers or an open HTTP client."""
        self.base_url: str = ""
        self.headers: dict[str, str] = {}
        self.forward_headers: list[str] = []
        self.missing_headers: list[str] = []
        self._client_headers: dict[str, str] = {}
        self._client: httpx.AsyncClient | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def for_client(self, client_headers: Mapping[str, str]) -> "ApiClient":
        """
        Make a client that calls the API on behalf of one MCP client.

        It shares no HTTP client with the others, because cookies of the API would pass from one person to another.

        :param client_headers: The headers of the MCP client's request; names are looked up as this mapping does.
        :returns: The new client; its ``missing_headers`` names the ``forward_headers`` that the MCP client did not send.
        """
        client = ApiClient()
        client.base_url = self.base_url
        client.headers = self.headers
        client._client_headers = {name: client_headers[name] for name in self.forward_headers if client_headers.get(name)}
        client.missing_headers = [name for name in self.forward_headers if name not in client._client_headers]

        return client

    async def call(self, tool: Tool, arguments: dict[str, Any]) -> httpx.Response:
        """
        Perform the API request described by a tool.

        :param tool: The tool whose operation is called.
        :param arguments: Argument values given by the LLM, keyed by parameter name.
        :returns: The API response.
        """
        params = self._group_by_location(tool, arguments)
        path_params = {name: quote(str(value), safe="") for name, value in params["path"].items()}
        headers = httpx.Headers(self.headers)
        headers.update({name: str(value) for name, value in params["header"].items()})
        # Last, so that neither the server's own token nor an argument of the model replaces the person's token.
        headers.update(self._client_headers)
        url = f"{self.base_url}{tool.path.format(**path_params)}"

        body = self._encode_body(tool.body_content_type, arguments.get("body"))
        client = self._current_client()

        return await client.request(tool.method, url, params=params["query"], headers=headers, **body)

    async def aclose(self) -> None:
        """Close the shared HTTP client, if one is open."""
        if self._client is None:
            return

        await self._client.aclose()
        self._client = None
        self._loop = None

    def _current_client(self) -> httpx.AsyncClient:
        """
        Give the HTTP client shared by the calls of the running event loop.

        An ``httpx.AsyncClient`` cannot be used across event loops, and each one-shot command runs its own,
        so a new loop gets a new client.

        :returns: The client.
        """
        loop = asyncio.get_running_loop()
        if self._client is None or self._loop is not loop:
            self._client = httpx.AsyncClient()
            self._loop = loop

        return self._client

    def _encode_body(self, content_type: str, body: Any) -> dict[str, Any]:
        """
        Turn the ``body`` argument into the ``httpx`` request keywords for the tool's content type.

        :param content_type: The content type the operation expects.
        :param body: The ``body`` argument value, or ``None`` if the call has no body.
        :returns: Keyword arguments for ``httpx`` that carry the body; empty if there is none.
        """
        if body is None:
            return {}

        match content_type:
            case constants.FORM_CONTENT_TYPE:
                return {"data": body}
            case constants.MULTIPART_CONTENT_TYPE:
                return {"files": {name: (None, self._form_text(value)) for name, value in body.items()}}
            case _:
                return {"json": body}

    def _form_text(self, value: Any) -> str:
        """
        Render a multipart field value as text.

        :param value: A field value from the call arguments.
        :returns: The value as text; objects and arrays as JSON.
        """
        return json.dumps(value) if isinstance(value, (dict, list)) else str(value)

    def _group_by_location(self, tool: Tool, arguments: dict[str, Any]) -> dict[str, dict[str, Any]]:
        """
        Split the arguments by where the operation expects them, in one pass.

        :param tool: The tool whose parameter locations are used.
        :param arguments: Argument values keyed by parameter name.
        :returns: ``path``, ``query`` and ``header`` -> name -> value; other arguments, such as ``body``, are left out.
        """
        groups: dict[str, dict[str, Any]] = {"path": {}, "query": {}, "header": {}}
        entries = arguments.items()

        for name, value in entries:
            location = tool.param_locations.get(name)
            if location in groups:
                groups[location][name] = value

        return groups
