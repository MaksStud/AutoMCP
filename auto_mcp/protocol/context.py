from dataclasses import dataclass

from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.openapi.tools import ToolRegistry


@dataclass
class ServerContext:
    """Everything that belongs to one ``AutoMCP`` instance and is needed to answer its requests."""

    name: str
    tools: ToolRegistry
    api_client: ApiClient
