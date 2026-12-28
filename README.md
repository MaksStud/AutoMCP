# AutoMCP

A library that spins up an [MCP](https://modelcontextprotocol.io) server from an OpenAPI file. Every API operation becomes an MCP tool that an LLM agent can call.

## Features

- Tool generation from `openapi.json`: `path`/`query`/`header` parameters, `requestBody`, `operationId`
- Local `$ref` resolution (with cycle protection)
- MCP methods: `initialize`, `ping`, `tools/list`, `tools/call`, `prompts/list`, `prompts/get`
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
| `tools_file` | File with the generated tools; see [Tools file](#tools-file) |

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
| `automcp check` | Check the spec and the tools file |
| `automcp generate tools` | Build `tools_file` from the OpenAPI file |
| `automcp generate descriptions` | Improve the descriptions in `tools_file` with an LLM |
| `automcp generate multi-step-tools` | Combine tools into multi-step ones with an LLM |
| `automcp generate prompts` | Write prompts that people start as commands with an LLM |

Every command has `--help`.

## Tools file

With `tools_file` the server takes its tools only from that file, so a changed spec or remote `$ref` cannot silently
change what the agent sees. Four commands write it; keep it in git to review the changes.

```python
from auto_mcp import AutoMCP

AutoMCP(is_server=False, openapi_file="petstore.json", base_url="https://petstore3.swagger.io/api/v3",
        tools_file="tools.json").run()
```

```bash
automcp generate tools                  # from the OpenAPI file, no LLM
automcp generate descriptions           # better descriptions, written into the tools
automcp generate multi-step-tools       # tools that combine several API calls
automcp generate prompts                # ready-made requests that people start as commands
```

```json
{"tools": [], "multi_step_tools": [], "prompts": []}
```

The server does not start until `tools` is generated. `automcp check` shows how the file differs from the spec. Without
`tools_file` the tools are built from the spec on every start, without improved descriptions, multi-step tools and prompts.

### LLM provider

Any provider supported by LangChain works. Install its package (`langchain-google-genai`, `langchain-openai`, ...), copy
`.env.example` to `.env` and fill it in; `automcp` reads `.env` of the current folder:

```bash
LLM_MODEL=google_genai:gemini-3.5-flash-lite
LLM_API_KEY=...
```

`--model provider:model` overrides `LLM_MODEL`; without either the command stops with an error. Without `LLM_API_KEY`
the provider's own variable is used, such as `GOOGLE_API_KEY` or `OPENAI_API_KEY`. `LLM_API_KEY` goes only to the provider
named in `LLM_MODEL`.

### Descriptions

`generate descriptions` marks a tool with `"described": true`; `generate tools` then keeps its texts and updates the rest.
Set the mark yourself if you edit a description by hand. Options: `--model provider:model`, `--skip-tool NAME`,
`--allow-method post`, `--refresh`, `--max-calls N`, `--samples FILE`.

Each `get` tool is tried against the real API (up to `--max-calls` times) before it is described. Arguments come from
`--samples` (`{"getPetById": [{"petId": 10}]}`), then from `example`/`default`/`enum` in the spec, and only then from the
model, which sees the responses of the tools called before. Then the model writes the descriptions in one request.
That is one or two model requests per tool, no agent loop; see [docs/enrich.md](docs/enrich.md). Tools of other methods
are only described from the spec, unless you allow them with `--allow-method`. Use `--skip-tool` for `get` endpoints that
change data or cost money. Described tools are skipped (your hand edits survive); `--refresh` describes all again.

### Dangerous tools

Every tool tells the client what it does to the data, so that the client can ask you before a call:

| `access` | Default for | MCP hints |
|---|---|---|
| `read` | `GET` | `readOnlyHint` |
| `write` | `POST` | none |
| `destructive` | `PUT`, `PATCH`, `DELETE` | `destructiveHint` |

`generate descriptions` also writes `access` into each tool: the model may raise the level, for example for a payment, but
not lower it. You can set any level by hand; only `--refresh` replaces it. A multi-step tool is as dangerous as its worst step. These are only hints:
the server does not block calls, and a client may ignore them.

### Multi-step tools

A multi-step tool runs several API tools one after another. The model writes the recipe once; no LLM runs when the agent
calls it. You can also write or edit recipes by hand:

```json
{
  "name": "getOrderWithPet",
  "description": "Get an order together with the pet it is for.",
  "inputSchema": {"type": "object", "properties": {"orderId": {"type": "integer"}}, "required": ["orderId"]},
  "steps": [
    {"id": "order", "tool": "getOrderById", "arguments": {"orderId": "$input.orderId"}},
    {"id": "pet", "tool": "getPetById", "arguments": {"petId": "$order.petId"}}
  ],
  "output": {"status": "$order.status", "pet": "$pet"}
}
```

- `$input.<name>` is an input, `$<step id>` a whole response, `$pets.0.id` a part of it. A text that starts with `$` is written `$$...`.
- Without `output` the agent gets the response of the last step.
- The first failed step stops the run; the agent gets the reason and the finished steps. Nothing is undone.
- A recipe that cannot run is skipped with a warning; `automcp check` lists the reasons.

Say what you need with `--task`; the model then makes one tool per task and nothing else, or explains why it cannot:

```bash
automcp generate multi-step-tools --task "Show an order together with its pet" --task "Find the first available pet"
```

Without `--task` the model offers up to `--max-tools` combinations itself.

Options: `--task TEXT`, `--model`, `--skip-tool NAME`, `--refresh`, `--max-tools N`, and `--allow-method post` to let the model use tools that
change data; by default it only sees `get` tools.

### Prompts

A prompt is a ready-made request that a person starts, for example as `/mcp__petstore__check_order 5` in Claude Code. The
server only puts the arguments into the text; the agent then follows it like any other message. Use it for goals with
conditions and conclusions that a multi-step tool cannot express. You can also write or edit prompts by hand:

```json
{
  "name": "check_order",
  "description": "Check the status of an order",
  "arguments": [{"name": "order_id", "description": "Order number", "required": true}],
  "tools": ["getOrderById"],
  "text": "Get order {order_id} with getOrderById and describe its status briefly."
}
```

- Every argument stands in the text as `{name}`; an optional one that is left out becomes `(not given)`.
- `tools` lists the tools the text names, multi-step ones too. A prompt with a missing tool is skipped with a warning;
  `automcp check` lists the reasons.

```bash
automcp generate prompts --task "Check an order and its pet"
```

Options: `--task TEXT`, `--model`, `--skip-tool NAME`, `--refresh`, `--max-prompts N`, and `--allow-method post` to let
prompts use tools that change data; by default the model only sees `get` tools.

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
- `auto_mcp/cli/` — `automcp` commands (`project.py`: `init` and entry point, `commands.py`, `generate.py`)
- `auto_mcp/protocol/` — MCP over JSON-RPC: steps, registry, errors, per-server context
- `auto_mcp/transport/` — stdio and Streamable HTTP (sessions, SSE)
- `auto_mcp/openapi/` — spec loader, tools, argument validation, API client
- `auto_mcp/llm/` — `LLMService`: the chat model shared by every LLM feature
- `auto_mcp/tools_file/` — `ToolsFile` and its comparison with the spec
- `auto_mcp/multi_step/` — multi-step tools: recipe, references, validator, executor, LLM generation
- `auto_mcp/prompts/` — prompts: model, validator, LLM generation
- `auto_mcp/descriptions/` — improved descriptions and their LLM generation (`enrich/`: `EnrichService`, `ArgumentPlanner`, `ApiProbe`, `DescriptionWriter`)

## Roadmap

See [PLAN.md](PLAN.md): argument validation, external `$ref`, Streamable HTTP, pytest, LLM-based improvements of tool descriptions, PyPI publishing.
