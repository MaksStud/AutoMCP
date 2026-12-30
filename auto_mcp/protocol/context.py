from dataclasses import dataclass, field

from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.openapi.tools import ToolRegistry
from auto_mcp.prompts.prompt import Prompt


@dataclass
class ServerContext:
    """Everything that belongs to one ``AutoMCP`` instance and is needed to answer its requests."""

    name: str
    tools: ToolRegistry
    api_client: ApiClient
    prompts: dict[str, Prompt] = field(default_factory=dict)
