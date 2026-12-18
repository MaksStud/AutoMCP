# AutoMCP

A library that spins up an [MCP](https://modelcontextprotocol.io) server from an OpenAPI file. Every API operation becomes an MCP tool that an LLM agent can call.

## Features

- Tool generation from `openapi.json`: `path`/`query`/`header` parameters, `requestBody`, `operationId`
- Local `$ref` resolution (with cycle protection)
- MCP methods: `initialize`, `ping`, `tools/list`, `tools/call`
- Transports: HTTP (`POST /`) and stdio
- Authorization via custom headers
- API and network errors are returned as `isError: true`; the server doesn't crash

## Installation

```bash
pip install -e .
```

Requires Python 3.10+.

## Usage

```python
from auto_mcp import AutoMCP

mcp = AutoMCP(
    is_server=True,                      # True — HTTP, False — stdio
    openapi_file="petstore.json",
    base_url="https://petstore3.swagger.io/api/v3",
    host="127.0.0.1",
    port=8080,
    headers={"Authorization": "Bearer <token>"},  # optional
)
mcp.run()
```

`AutoMCP` parameters:

| Parameter | Description |
|---|---|
| `is_server` | `True` — HTTP server, `False` — stdio |
| `openapi_file` | Path to `openapi.json` |
| `base_url` | Base URL of the API the tools call |
| `host`, `port` | HTTP server address |
| `headers` | Headers sent with every API request |

Run the example: `python main.py`.

## Connecting a client

Example `.mcp.json` for HTTP mode:

```json
{
  "mcpServers": {
    "auto-mcp-http": { "type": "http", "url": "http://127.0.0.1:8080" }
  }
}
```

## Improved descriptions

`AutoMCP(..., descriptions="overrides.json")` replaces tool and parameter descriptions with the ones from a file:

```json
{"tools": {"getPetById": {"description": "Fetch one pet by id.", "parameters": {"petId": "Numeric pet id", "body.name": "Nested fields use dots"}}}}
```

Generate the file with an LLM (any provider supported by LangChain):

```bash
pip install "auto-mcp[enrich]" langchain-anthropic   # plus the package of your provider
export ANTHROPIC_API_KEY=...
python -m auto_mcp.enrich openapi.json --base-url https://api.example.com --out overrides.json \
    --model anthropic:claude-sonnet-5-5 --header "Authorization=Bearer ..." --skip-tool exportAll
```

The model tries each `get` tool against the real API (up to `--max-calls` times) and describes it. Tools of other methods are
only described from the spec, unless you allow them with `--allow-method post`. Use `--skip-tool NAME` for `get` endpoints that
change data or cost money. Existing entries in the output file are kept (and your hand edits survive); `--refresh` regenerates all.

A missing or malformed file stops the server with an error; entries for tools or parameters that no longer exist are skipped with a warning.

## Testing

Unit tests run offline:

```bash
pip install -e ".[dev]"
pytest
```

The agent simulation drives the server over stdio against the live Petstore API:

```bash
python tests/agent_simulation.py
```

## Project structure

- `auto_mcp/server.py` — `AutoMCP` class, transports
- `auto_mcp/openapi_loader.py` — OpenAPI → tools
- `auto_mcp/api_client.py` — API calls
- `auto_mcp/lifecycle.py`, `registry.py`, `tools.py` — MCP steps and registries

## Roadmap

See [PLAN.md](PLAN.md): argument validation, external `$ref`, Streamable HTTP, pytest, LLM-based improvements of tool descriptions, PyPI publishing.
