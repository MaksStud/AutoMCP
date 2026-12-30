**English** | [Українська](README.uk.md)

# AutoMCP

Turn an OpenAPI file into an [MCP](https://modelcontextprotocol.io) server. Every API operation becomes a tool that an AI
agent, such as Claude Code, can call. You do not write the tools by hand.

On top of that, an LLM can prepare the server for agents. It runs once, when you generate, never while the server works:

- **better descriptions**, written after trying the real API;
- **multi-step tools**, which do several API calls in one;
- **prompts**, ready-made requests that people start as commands.

**Contents:** [Quick start](#quick-start) · [How it works](#how-it-works) · [Connect a client](#connect-a-client) ·
[Configure the server](#configure-the-server) · [Set up an LLM](#set-up-an-llm) · [Scenarios](#scenarios) ·
[Command reference](#command-reference) · [Tools file reference](#tools-file-reference) ·
[Troubleshooting](#troubleshooting) · [Development](#development)

## Quick start

You need Python 3.10+ and the OpenAPI 3 file of your API in JSON (not YAML). No LLM is needed here.

All examples in this README use an imaginary shop API at `https://api.example.com`. Put your own address, file and tool
names in their place.

**1. Install.** AutoMCP is not on PyPI yet, so install it from GitHub into a new folder:

```bash
mkdir shop-mcp && cd shop-mcp
python3 -m venv .venv && source .venv/bin/activate
pip install "git+https://github.com/MaksStud/AutoMCP.git"
```

**2. Put `openapi.json` into the folder.** The shop API can return an order and a customer, and create an order:

```json
{
  "openapi": "3.0.3",
  "info": {"title": "Shop", "version": "1.0"},
  "paths": {
    "/orders/{orderId}": {
      "get": {
        "operationId": "getOrder",
        "summary": "Get an order",
        "parameters": [{"name": "orderId", "in": "path", "required": true, "schema": {"type": "integer"}}],
        "responses": {"200": {"description": "OK", "content": {"application/json": {"schema": {
          "type": "object",
          "properties": {"id": {"type": "integer"}, "customerId": {"type": "integer"}, "status": {"type": "string"}}
        }}}}}
      }
    },
    "/customers/{customerId}": {
      "get": {
        "operationId": "getCustomer",
        "summary": "Get a customer",
        "parameters": [{"name": "customerId", "in": "path", "required": true, "schema": {"type": "integer"}}],
        "responses": {"200": {"description": "OK", "content": {"application/json": {"schema": {
          "type": "object",
          "properties": {"id": {"type": "integer"}, "name": {"type": "string"}}
        }}}}}
      }
    },
    "/orders": {
      "post": {
        "operationId": "createOrder",
        "summary": "Create an order",
        "requestBody": {"required": true, "content": {"application/json": {"schema": {
          "type": "object",
          "properties": {"customerId": {"type": "integer"}, "product": {"type": "string"}},
          "required": ["customerId", "product"]
        }}}},
        "responses": {"201": {"description": "Created"}}
      }
    }
  }
}
```

Each operation becomes one tool. `operationId` is its name, `summary` its description, and the parameters its arguments; the
request body is the argument `body`.

**3. Create `main.py`,** the settings of your server:

```bash
automcp init --openapi-file openapi.json --base-url https://api.example.com
```

**4. Build `tools.json`,** the file the server takes its tools from:

```bash
automcp generate tools
```

```
Generated 3 tools.
```

**5. Look at the tools:**

```bash
automcp tools
```

| Tool        | Operation                   | Access | Description     |
| ----------- | --------------------------- | ------ | --------------- |
| getOrder    | GET /orders/{orderId}       | read   | Get an order    |
| getCustomer | GET /customers/{customerId} | read   | Get a customer  |
| createOrder | POST /orders                | write  | Create an order |

**6. Try one.** This sends a real request, `GET https://api.example.com/orders/5`, and prints the answer of the API:

```bash
automcp call getOrder '{"orderId": 5}'
```

```json
{"id": 5, "customerId": 12, "status": "shipped"}
```

**7. Start the server:**

```bash
automcp serve --http
```

It listens on `http://127.0.0.1:8080`. Leave it running and [connect a client](#connect-a-client). Then ask your agent
"What is the status of order 5?", and it will call `getOrder` by itself.

## How it works

```
openapi.json ──generate──▶ tools.json ──serve──▶ MCP server ◀──▶ agent
                               ▲                     │
                  LLM (optional, only                ▼
                  during generate)                your API
```

| File             | What it is                                                                                  | Keep in git  |
| ---------------- | ------------------------------------------------------------------------------------------- | ------------ |
| `openapi.json` | Description of your API                                                                     | yes          |
| `main.py`      | Settings of the server; `automcp init` creates it                                         | yes          |
| `tools.json`   | Everything the agent sees: tools, multi-step tools, prompts. Generated, and you can edit it | yes          |
| `.env`         | LLM model and keys                                                                          | **no** |

`automcp` runs the `main.py` of the current folder, so run it from there. The commands do not need a running server: each
one does its job and exits, and only `serve` keeps running. The server reads `tools.json` when it starts, so
**restart it after every change of the file**.

## Connect a client

### HTTP: you start the server, clients connect to it

Start it with `automcp serve --http`, then for Claude Code:

```bash
claude mcp add --transport http shop http://127.0.0.1:8080
```

or in `.mcp.json` of your project:

```json
{
  "mcpServers": {
    "shop": { "type": "http", "url": "http://127.0.0.1:8080" }
  }
}
```

> **Warning:** the server does not ask clients for a login. Whoever can reach it can call your API with the `headers` you
> configured. Keep the default host `127.0.0.1`, let [everyone use their own
> token](#a-shared-server-where-everyone-has-their-own-token), or put your own authentication in front of the server.

### stdio: the client starts the server itself

Use absolute paths, because the client may start the server from another folder:

```json
{
  "mcpServers": {
    "shop": {
      "command": "/path/to/shop-mcp/.venv/bin/python",
      "args": ["/path/to/shop-mcp/main.py", "serve", "--stdio"]
    }
  }
}
```

For the same reason, make the file paths in `main.py` independent of the current folder, as shown in the
[next section](#configure-the-server).

## Configure the server

All settings are in `main.py`:

```python
from pathlib import Path

from auto_mcp import AutoMCP

FOLDER = Path(__file__).resolve().parent

if __name__ == "__main__":
    AutoMCP(
        name="Shop",
        is_server=True,
        openapi_file=str(FOLDER / "openapi.json"),
        tools_file=str(FOLDER / "tools.json"),
        base_url="https://api.example.com",
    ).run()
```

| Parameter             | Default                   | Description                                                                                                                        |
| --------------------- | ------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| `is_server`         | required                  | Default transport: `True` for HTTP, `False` for stdio                                                                          |
| `openapi_file`      | required                  | Path to the OpenAPI JSON file                                                                                                      |
| `base_url`          | `http://localhost:8000` | Address of the API that the tools call; `servers` of the OpenAPI file is not used                                                |
| `tools_file`        | `None`                  | Path to `tools.json`; the `generate` commands need it                                                                          |
| `headers`           | `None`                  | Headers sent with every API request, for example for authorization                                                                 |
| `forward_headers`   | `None`                  | Headers that each HTTP client must send and that go on to the API; see [below](#a-shared-server-where-everyone-has-their-own-token) |
| `host`, `port`    | `127.0.0.1`, `8080`   | Address of the HTTP server                                                                                                         |
| `name`              | `auto_mcp`              | Server name shown to the client                                                                                                    |
| `allow_remote_refs` | `False`                 | Allow `$ref` in the OpenAPI file to be downloaded over HTTP(S); local files always work                                          |

Without `tools_file` the tools are built from the OpenAPI file on every start, with no improved descriptions, multi-step
tools or prompts. With it, a changed OpenAPI file cannot silently change what the agent sees.

### An API that needs a token

Keep the token in `.env`, and load the file before you read the variable:

```python
import os

from dotenv import load_dotenv

from auto_mcp import AutoMCP

if __name__ == "__main__":
    load_dotenv()
    AutoMCP(
        is_server=False,
        openapi_file="openapi.json",
        tools_file="tools.json",
        base_url="https://api.example.com",
        headers={"Authorization": f"Bearer {os.environ['API_TOKEN']}"},
    ).run()
```

### A shared server where everyone has their own token

With `headers` all people use the API under one token. To let each person use their own, list the headers that the server
takes from the MCP client and passes on to the API unchanged:

```python
AutoMCP(
    is_server=True,
    openapi_file="openapi.json",
    tools_file="tools.json",
    base_url="https://api.example.com",
    forward_headers=["Authorization"],
).run()
```

Each person gives their token to the MCP client on their own computer, never in the chat. The client then sends it with
every request. In Claude Code there are two ways.

**With a command**, only for yourself:

```bash
claude mcp add --transport http shop https://mcp.example.com --header "Authorization: Bearer your-token"
```

**With `.mcp.json`**, which the whole team can keep in git, because the token itself is not in it:

```json
{
  "mcpServers": {
    "shop": {
      "type": "http",
      "url": "https://mcp.example.com",
      "headers": {"Authorization": "Bearer ${SHOP_TOKEN}"}
    }
  }
}
```

Each person sets their own `SHOP_TOKEN` before they start Claude Code:

```bash
export SHOP_TOKEN=your-token
claude
```

- Another header works the same way, for example `forward_headers=["X-API-Key"]`.
- Without the header a tool is not called, and the agent is told which header is missing. The server never falls back to
  another token.
- Anyone can still see the list of tools and prompts; only calls need the token.
- `automcp call`, `automcp generate descriptions` and stdio have no HTTP client, so they use `headers`.

> **Warning:** the tokens of all people pass through the server. Put it behind HTTPS, and run it only where people may
> trust it with their tokens. This is not the OAuth login that the MCP specification describes.

## Set up an LLM

Only `generate descriptions`, `generate multi-step-tools` and `generate prompts` need this.

1. Install AutoMCP together with your provider; the name in brackets chooses it:

   ```bash
   pip install "auto-mcp[google] @ git+https://github.com/MaksStud/AutoMCP.git"
   ```

   | Provider      | Install                 | `LLM_MODEL` starts with |
   | ------------- | ----------------------- | ------------------------- |
   | Google Gemini | `auto-mcp[google]`    | `google_genai:`         |
   | OpenAI        | `auto-mcp[openai]`    | `openai:`               |
   | Anthropic     | `auto-mcp[anthropic]` | `anthropic:`            |

   Any other provider supported by LangChain works too: install its package yourself, for example
   `pip install langchain-mistralai`.
2. Create `.env` next to `main.py`. The model is always `provider:model`:

   ```bash
   LLM_MODEL=google_genai:gemini-3.5-flash-lite
   LLM_API_KEY=your-key
   ```

`--model provider:model` replaces `LLM_MODEL` for one command. `LLM_API_KEY` is sent only to the provider named in
`LLM_MODEL`. Without it the provider's own variable is used, such as `GOOGLE_API_KEY` or `OPENAI_API_KEY`.

The LLM provider receives your tools and their schemas and, for `generate descriptions`, real responses of your API.

## Scenarios

### Prepare a server for an agent

Run the commands in this order, because each one builds on the previous:

```bash
automcp generate tools               # tools from the OpenAPI file, no LLM
automcp generate descriptions        # better descriptions
automcp generate multi-step-tools    # several API calls in one tool
automcp generate prompts             # commands for people
automcp check                        # is everything usable?
automcp serve --http
```

Only the first command is required.

### Improve the descriptions

```bash
automcp generate descriptions
```

The model tries each `GET` tool against the real API, up to 3 times, and then describes what it saw. Other tools are
described from the OpenAPI file only. Tools that are already described are skipped, so you can run the command again after
adding new ones.

```bash
# Describe getCustomer without calling it, for example because every call costs money
automcp generate descriptions --skip-tool getCustomer

# Try the tools with values that exist in your API
automcp generate descriptions --samples samples.json
```

`samples.json` has the arguments for each tool:

```json
{"getOrder": [{"orderId": 5}], "getCustomer": [{"customerId": 12}]}
```

> **Warning:** `--allow-method post` makes the command send real `POST` requests, which can change data. Use it only
> against a test API.

To write a description yourself, edit it in `tools.json` and add `"described": true` to the tool. Details of the process,
in Ukrainian: [docs/enrich.md](docs/enrich.md).

### Do several API calls in one tool

The agent calls a multi-step tool like any other, and the server runs the steps. Say what you need, one tool per `--task`:

```bash
automcp generate multi-step-tools --task "Show an order together with its customer"
```

The result is one tool with the argument `orderId`. When the agent calls it, the server gets the order, takes `customerId`
from it, gets the customer, and returns both. [Here is how it looks in the file](#multi-step-tool).

If the task cannot be done with your tools, the command says why. Without `--task` the model offers up to 5 tools itself.

By default only `GET` tools are used. To let the steps change data, allow the method; nothing is called while generating:

```bash
automcp generate multi-step-tools --task "Repeat an order for the same customer" --allow-method post
```

### Give people ready-made commands

A prompt is a request that a person starts; the agent never starts it by itself. The server puts the arguments into the
text, and the agent follows it like any other message.

```bash
automcp generate prompts --task "Write a short message to the customer about the state of their order"
```

After a restart of the server, Claude Code offers it as `/mcp__<server>__<prompt>`, for example:

```
/mcp__shop__order_message 5
```

The agent then gets the text of the prompt with `5` in it, calls `getOrder` and `getCustomer`, and writes the message.
[Here is how it looks in the file](#prompt).

`--allow-method`, `--skip-tool` and running without `--task` work as for multi-step tools.

**Multi-step tool or prompt?**

|                                | Multi-step tool                 | Prompt                        |
| ------------------------------ | ------------------------------- | ----------------------------- |
| Who starts it                  | the agent                       | a person                      |
| Who does the steps             | the server, always the same way | the agent, one call at a time |
| Conditions, loops, conclusions | no                              | yes                           |
| Saves tokens                   | yes                             | no                            |

### Hide tools from the agent

Delete them from `tools` in `tools.json`: the agent can neither see nor call what is not there. Then `automcp check`
reports them as missing, and `automcp generate tools` brings them back.

### Update after the API has changed

```bash
# Replace openapi.json with the new version, then:
automcp check             # what is different
automcp generate tools    # update the tools; written descriptions, multi-step tools and prompts stay
automcp check             # does anything use a tool that is gone?
git diff tools.json
```

`automcp check` exits with code 1 when it finds a problem, so it also works in CI.

### Control dangerous tools

Every tool tells the client what it does to the data, so that the client can ask you before a call:

| `access`      | Default for                    | MCP hints           |
| --------------- | ------------------------------ | ------------------- |
| `read`        | `GET`                        | `readOnlyHint`    |
| `write`       | `POST`                       | none                |
| `destructive` | `PUT`, `PATCH`, `DELETE` | `destructiveHint` |

`generate descriptions` also sets `access`: the model may raise the level, for example for a payment, but not lower it. You
can set any level in `tools.json`; only `--refresh` replaces it. A multi-step tool is as dangerous as its worst step.

These are only hints: the server does not block calls, and a client may ignore them. To make a call impossible,
[hide the tool](#hide-tools-from-the-agent).

## Command reference

| Command                               | What it does                                                                        | LLM | Calls your API        |
| ------------------------------------- | ----------------------------------------------------------------------------------- | --- | --------------------- |
| `automcp init`                      | Create `main.py`                                                                  | no  | no                    |
| `automcp`, `automcp serve`        | Start the server                                                                    | no  | when a tool is called |
| `automcp tools`                     | List the tools as the agent sees them                                               | no  | no                    |
| `automcp call NAME [JSON]`          | Call one tool and print the result                                                  | no  | **yes**         |
| `automcp check`                     | Compare `tools.json` with the OpenAPI file and check multi-step tools and prompts | no  | no                    |
| `automcp generate tools`            | Build `tools` from the OpenAPI file                                               | no  | no                    |
| `automcp generate descriptions`     | Improve the descriptions, set `access`                                            | yes | **yes**         |
| `automcp generate multi-step-tools` | Add multi-step tools                                                                | yes | no                    |
| `automcp generate prompts`          | Add prompts                                                                         | yes | no                    |

Every command has `--help`. `python main.py <command>` does the same as `automcp <command>`, except for `init`.

**`init`**

| Option             | Default                   | Description                          |
| ------------------ | ------------------------- | ------------------------------------ |
| `--openapi-file` | `openapi.json`          | OpenAPI file to put into `main.py` |
| `--base-url`     | `http://localhost:8000` | API address to put into `main.py`  |

**`serve`** — without options it uses the values from `main.py`

| Option                   | Description                |
| ------------------------ | -------------------------- |
| `--http` / `--stdio` | Transport                  |
| `--host`, `--port`   | Address of the HTTP server |

**`generate descriptions`, `generate multi-step-tools`, `generate prompts`**

| Option                     | Commands                          | Description                                                                                                        |
| -------------------------- | --------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `--model provider:model` | all three                         | Model to use instead of `LLM_MODEL`                                                                              |
| `--allow-method METHOD`  | all three                         | Also use tools of this method, besides `get`; repeatable. With `descriptions` it **sends real requests** |
| `--skip-tool NAME`       | all three                         | Do not use this tool (with `descriptions`: do not call it); repeatable                                           |
| `--refresh`              | all three                         | Generate from scratch: **replaces your hand edits** of that part                                             |
| `--task TEXT`            | `multi-step-tools`, `prompts` | What to make, in your words, one result per task; repeatable                                                       |
| `--max-tools N`          | `multi-step-tools`              | How many tools to add at most without `--task`; default 5                                                        |
| `--max-prompts N`        | `prompts`                       | How many prompts to add at most without `--task`; default 5                                                      |
| `--max-calls N`          | `descriptions`                  | API calls per tool; default 3                                                                                      |
| `--samples FILE`         | `descriptions`                  | JSON file with arguments to try                                                                                    |

## Tools file reference

```json
{"tools": [], "multi_step_tools": [], "prompts": []}
```

`tools` is required; `automcp generate tools` writes it. You can write and edit entries of the other two by hand. An entry
that cannot work is skipped with a warning when the server starts, and `automcp check` lists the reasons.

### Multi-step tool

```json
{
  "name": "getOrderWithCustomer",
  "description": "Get the status of an order together with its customer.",
  "inputSchema": {"type": "object", "properties": {"orderId": {"type": "integer"}}, "required": ["orderId"]},
  "steps": [
    {"id": "order", "tool": "getOrder", "arguments": {"orderId": "$input.orderId"}},
    {"id": "customer", "tool": "getCustomer", "arguments": {"customerId": "$order.customerId"}}
  ],
  "output": {"status": "$order.status", "customer": "$customer"}
}
```

For order 5 the agent gets:

```json
{"status": "shipped", "customer": {"id": 12, "name": "Anna"}}
```

- `$input.<name>` is an input, `$<step id>` a whole response, `$order.status` a part of it, and `$orders.0.id` a part of the
  first item of a list. A reference is the whole value; it
  cannot stand inside a longer text. A text that starts with `$` is written `$$...`.
- Without `output` the agent gets the response of the last step.
- The first failed step stops the run; the agent gets the reason and the finished steps. **Nothing is undone.**

### Prompt

```json
{
  "name": "order_message",
  "description": "Write a message to the customer about their order",
  "arguments": [
    {"name": "order_id", "description": "Order number", "required": true},
    {"name": "tone", "description": "For example friendly or formal", "required": false}
  ],
  "tools": ["getOrder", "getCustomer"],
  "text": "Get order {order_id} with getOrder and its customer with getCustomer. Write them a short message about the status. Tone: {tone}; if not given, friendly."
}
```

- The name has only letters, digits, `_` and `-`.
- Every argument stands in the text as `{name}`; an optional one that is left out becomes `(not given)`.
- `tools` lists the tools the text names, multi-step ones too.

## Troubleshooting

| Message or problem                                                           | What to do                                                                                                            |
| ---------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| `There is no main.py here` or `No such command`                          | Go to the folder of `main.py`, or create one with `automcp init`                                                  |
| `tools.json has no tools yet`                                              | Run `automcp generate tools`                                                                                        |
| `Pass tools_file="tools.json" to AutoMCP`                                  | Add `tools_file` to `main.py`                                                                                     |
| `Missing option '--model'`                                                 | Add `LLM_MODEL` to `.env` in the current folder                                                                   |
| `Initializing ChatVertexAI requires the langchain-google-vertexai package` | The provider is missing in `LLM_MODEL`: write `google_genai:gemini-...`, not `gemini-...`                       |
| `Initializing ... requires the ... package`                                | Install AutoMCP [with your provider](#set-up-an-llm), for example `auto-mcp[google]`                                 |
| `Option '--task' requires an argument`                                     | Put the text in quotes: `--task "Check an order"`                                                                   |
| `There are no tools to combine` or `There are no tools for prompts`      | Your API has no suitable `GET` tools: add `--allow-method post`                                                   |
| `The model gave no usable ...`                                             | Read the warnings above the message, then make the task more precise or try a stronger model                          |
| New tools or prompts do not appear in the client                             | Restart the server, then reconnect the client (`/mcp` in Claude Code)                                               |
| Tools return `401` or `403`                                              | Pass the token in [`headers`](#an-api-that-needs-a-token)                                                            |
| `Not called: the MCP client must send these headers`                       | Add [your token](#a-shared-server-where-everyone-has-their-own-token) to the settings of the client, then reconnect it |
| `API request failed`                                                       | Check `base_url` and that the API is running                                                                        |
| A tool returns `500`                                                       | The error comes from the API itself: look at its logs                                                                 |

## What is supported

- OpenAPI: `path`, `query` and `header` parameters; JSON, form and multipart bodies; local, file and optionally remote `$ref`
- MCP: `initialize`, `ping`, `tools/list`, `tools/call`, `prompts/list`, `prompts/get`
- Transports: stdio and Streamable HTTP with sessions
- Arguments are checked against the schema before the API is called; API and network errors reach the agent as `isError`

## Development

```bash
git clone https://github.com/MaksStud/AutoMCP.git && cd AutoMCP
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest                              # offline
python tests/agent_simulation.py    # plays an agent against the live Petstore API; main.py must use stdio
```

Open pull requests into `dev`; `main` accepts only `dev`.

| Path                       | What is there                                          |
| -------------------------- | ------------------------------------------------------ |
| `auto_mcp/server.py`     | `AutoMCP`: puts the parts together                   |
| `auto_mcp/cli/`          | The `automcp` commands                               |
| `auto_mcp/protocol/`     | MCP methods over JSON-RPC                              |
| `auto_mcp/transport/`    | stdio and Streamable HTTP                              |
| `auto_mcp/openapi/`      | OpenAPI loader, tools, argument validation, API client |
| `auto_mcp/tools_file/`   | Reading, writing and comparing `tools.json`          |
| `auto_mcp/llm/`          | The chat model shared by all LLM features              |
| `auto_mcp/descriptions/` | Generation of descriptions                             |
| `auto_mcp/multi_step/`   | Multi-step tools: validation, running, generation      |
| `auto_mcp/prompts/`      | Prompts: validation, rendering, generation             |

Plans are in [PLAN.md](PLAN.md) (in Ukrainian).

## License

[MIT](LICENSE)
