import httpx

from auto_mcp.openapi.api_client import ApiClient
from auto_mcp.openapi.tools import Tool


def make_tool(locations: dict[str, str], path: str = "/pets/{petId}", content_type: str = "application/json") -> Tool:
    """
    Build a tool with the given parameter locations.

    :param locations: Parameter name -> ``path``/``query``/``header``.
    :param path: The URL template.
    :param content_type: The body content type.
    :returns: The tool.
    """
    return Tool(name="op", inputSchema={"type": "object"}, method="post", path=path, param_locations=locations, body_content_type=content_type)


def make_client() -> ApiClient:
    """Create a client with a base URL and a default header."""
    client = ApiClient()
    client.base_url = "http://api.test"
    client.headers = {"Authorization": "Bearer t"}

    return client


async def test_parameters_go_to_path_query_and_headers(mock_api: list[httpx.Request]) -> None:
    """Each argument is sent where the spec says; default headers are kept."""
    tool = make_tool({"petId": "path", "limit": "query", "api_key": "header"})

    await make_client().call(tool, {"petId": 7, "limit": 3, "api_key": "k"})

    request = mock_api[0]
    assert (request.method, str(request.url)) == ("POST", "http://api.test/pets/7?limit=3")
    assert request.headers["authorization"] == "Bearer t"
    assert request.headers["api_key"] == "k"


async def test_json_body(mock_api: list[httpx.Request]) -> None:
    """A JSON tool sends the ``body`` argument as JSON."""
    await make_client().call(make_tool({}, "/a"), {"body": {"a": [1]}})

    assert mock_api[0].headers["content-type"] == "application/json"
    assert mock_api[0].content == b'{"a":[1]}'


async def test_form_body(mock_api: list[httpx.Request]) -> None:
    """A form tool sends urlencoded fields, repeating the key for lists."""
    tool = make_tool({}, "/a", "application/x-www-form-urlencoded")

    await make_client().call(tool, {"body": {"a": "x", "l": ["p", "q"]}})

    assert mock_api[0].headers["content-type"] == "application/x-www-form-urlencoded"
    assert mock_api[0].content == b"a=x&l=p&l=q"


async def test_multipart_body(mock_api: list[httpx.Request]) -> None:
    """A multipart tool sends every field as a part; objects and arrays become JSON text."""
    tool = make_tool({}, "/a", "multipart/form-data")

    await make_client().call(tool, {"body": {"n": 5, "l": [1]}})

    assert mock_api[0].headers["content-type"].startswith("multipart/form-data")
    assert b'name="n"\r\n\r\n5' in mock_api[0].content
    assert b'name="l"\r\n\r\n[1]' in mock_api[0].content


async def test_no_body_argument_sends_no_body(mock_api: list[httpx.Request]) -> None:
    """Without a ``body`` argument the request has no content."""
    await make_client().call(make_tool({}, "/a"), {})

    assert mock_api[0].content == b""


async def test_path_values_are_percent_encoded(mock_api: list[httpx.Request]) -> None:
    """A path value cannot climb to another endpoint or add a query string."""
    tool = make_tool({"petId": "path"})

    await make_client().call(tool, {"petId": "../user/logout?x=1"})

    request = mock_api[0]
    assert request.url.raw_path == b"/pets/..%2Fuser%2Flogout%3Fx%3D1"


async def test_calls_in_one_event_loop_share_one_http_client(mock_api: list[httpx.Request]) -> None:
    """Connections are reused within a loop; ``aclose`` drops the client so the next call opens a new one."""
    client = make_client()
    tool = make_tool({"petId": "path"})

    await client.call(tool, {"petId": 1})
    first = client._client
    await client.call(tool, {"petId": 2})

    assert client._client is first
    await client.aclose()
    assert client._client is None
