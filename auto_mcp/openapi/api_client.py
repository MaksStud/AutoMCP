import json
from typing import Any
from urllib.parse import quote

import httpx

from auto_mcp import constants
from auto_mcp.openapi.tools import Tool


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
        raw_path_params = self._pick(tool, arguments, "path")
        path_params = {name: quote(str(value), safe="") for name, value in raw_path_params.items()}
        query_params = self._pick(tool, arguments, "query")
        header_params = self._pick(tool, arguments, "header")
        headers = {**self.headers, **{name: str(value) for name, value in header_params.items()}}
        url = f"{self.base_url}{tool.path.format(**path_params)}"

        body = self._encode_body(tool.body_content_type, arguments.get("body"))

        async with httpx.AsyncClient() as client:
            return await client.request(tool.method, url, params=query_params, headers=headers, **body)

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

    def _pick(self, tool: Tool, arguments: dict[str, Any], location: str) -> dict[str, Any]:
        return {
            name: value
            for name, value in arguments.items()
            if tool.param_locations.get(name) == location
        }
