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

## Commands

Run from the folder of `main.py` (`automcp` runs it, like Django's `manage.py`):

| Command | What it does |
|---|---|
| `automcp init` | Create `main.py` (`--openapi-file`, `--base-url`) |
| `automcp` / `automcp serve` | Start the server (`--http/--stdio`, `--host`, `--port` override `AutoMCP`) |
| `automcp tools` | List tools with the descriptions the agent sees |
| `automcp call getPetById '{"petId": 1}'` | Call one tool and print the result |
| `automcp check` | Check the spec and the descriptions file |
| `automcp llm-context run` | Generate better descriptions with an LLM |

Every command has `--help`.

## Improved descriptions

`AutoMCP(..., descriptions="overrides.json")` replaces tool and parameter descriptions with the ones from a file:

```json
{"tools": {"getPetById": {"description": "Fetch one pet by id.", "parameters": {"petId": "Numeric pet id", "body.name": "Nested fields use dots"}}}}
```

Generate the file with an LLM (any provider supported by LangChain). Set `descriptions` and `llm` in `main.py`:

```python
from auto_mcp import AutoMCP, LLMService

AutoMCP(is_server=False, openapi_file="petstore.json", base_url="https://petstore3.swagger.io/api/v3",
        descriptions="overrides.json", llm=LLMService("google_genai:gemini-3.5-flash-lite"))
```

then, from the folder of `main.py`:

```bash
pip install "auto-mcp[llm]" langchain-google-genai      # LLM support and the package of your provider
export GOOGLE_API_KEY=...
automcp llm-context run
```

`automcp` runs `./main.py`, so everything comes from your `AutoMCP(...)`: spec, `base_url`, headers, the output file. Options:
`--model provider:model`, `--skip-tool NAME`, `--allow-method post`, `--refresh`, `--max-calls N`, `--samples FILE`.

Each `get` tool is tried against the real API (up to `--max-calls` times) before it is described. Arguments come from
`--samples` (`{"getPetById": [{"petId": 10}]}`), then from `example`/`default`/`enum` in the spec, and only then from the
model, which sees the responses of the tools called before. Then the model writes the descriptions in one request.
That is one or two model requests per tool, no agent loop; see [docs/enrich.md](docs/enrich.md). Tools of other methods
are only described from the spec, unless you allow them with `--allow-method`. Use `--skip-tool` for `get` endpoints that
change data or cost money. Existing entries in the file are kept (your hand edits survive); `--refresh` regenerates all.
Without a command, `automcp` (or `python main.py`) starts the server.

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

- `auto_mcp/server.py` — `AutoMCP`: puts the parts together
- `auto_mcp/cli/` — `automcp` commands (`project.py`: `init` and entry point, `commands.py`, `llm_context.py`)
- `auto_mcp/protocol/` — MCP over JSON-RPC: steps, registry, errors, per-server context
- `auto_mcp/transport/` — stdio and Streamable HTTP (sessions, SSE)
- `auto_mcp/openapi/` — spec loader, tools, argument validation, API client
- `auto_mcp/llm/` — `LLMService`: the chat model shared by every LLM feature
- `auto_mcp/descriptions/` — description overrides and their LLM generation (`enrich/`: `EnrichService`, `ArgumentPlanner`, `ApiProbe`, `DescriptionWriter`)

## Roadmap

See [PLAN.md](PLAN.md): argument validation, external `$ref`, Streamable HTTP, pytest, LLM-based improvements of tool descriptions, PyPI publishing.
