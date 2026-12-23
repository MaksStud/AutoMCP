import copy
from typing import Any

from auto_mcp.descriptions.enrich.submission import Submission
from auto_mcp.llm.service import LLMService
from auto_mcp.openapi.access import Access
from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.openapi.tools import Tool
from tests.unit.fakes import FakeModel

PET_ID_SCHEMA: dict[str, Any] = {"type": "object", "properties": {"petId": {"type": "integer"}}, "required": ["petId"]}
NO_PARAMETERS: dict[str, Any] = {"type": "object", "properties": {}, "required": []}


def make_tool(name: str = "getPet", method: str = "get", schema: dict[str, Any] | None = None, path: str | None = None) -> Tool:
    """
    Build a tool.

    :param name: The tool name.
    :param method: The HTTP method.
    :param schema: The input schema; ``None`` for one required ``petId`` in the path.
    :param path: The URL path; ``None`` for ``/pets/{petId}`` with a ``petId``, else ``/<name>``.
    :returns: The tool.
    """
    input_schema = copy.deepcopy(schema if schema is not None else PET_ID_SCHEMA)
    has_pet_id = "petId" in input_schema["properties"]
    url = path or ("/pets/{petId}" if has_pet_id else f"/{name}")
    locations = {"petId": "path"} if has_pet_id else {}

    return Tool(name=name, description="old", inputSchema=input_schema, method=method, path=url, param_locations=locations)


def make_api_client() -> ApiClient:
    """
    Create a client for ``http://api.test``.

    :returns: The client.
    """
    api_client = ApiClient()
    api_client.base_url = "http://api.test"

    return api_client


def make_llm(model: FakeModel) -> LLMService:
    """
    Wrap a fake model into an ``LLMService``.

    :param model: The fake model.
    :returns: The service.
    """
    return LLMService("fake:model", model=model)


def submission(text: str = "Better", access: Access = Access.READ) -> Submission:
    """
    Build the descriptions a model might write.

    :param text: The tool description.
    :param access: The access level.
    :returns: The descriptions.
    """
    return Submission(description=text, parameters={"petId": "Pet id"}, access=access)
