from typing import Any, Protocol

from auto_mcp.openapi.tools import Tool


class Server(Protocol):
    """What the command line needs from ``AutoMCP``."""

    def serve(self, is_server: bool | None = None, host: str | None = None, port: int | None = None) -> None:
        """Start serving, optionally overriding the transport, host and port."""

    def enrich(self, model: str | None, max_calls: int, allow_methods: set[str], skip_tools: set[str], refresh: bool) -> None:
        """Generate better tool descriptions with an LLM."""

    def list_tools(self) -> list[Tool]:
        """Return the tools as the agent sees them."""

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Call one tool and return the MCP tool result."""

    def check(self) -> list[str]:
        """Return the problems of the spec and the descriptions file."""
