# LLM enrichment of tool descriptions (plan item 23)

## Intent
Agents pick and call tools by their descriptions. Today a tool's description is the operation's
`summary` from OpenAPI and parameters have only their schema, so agents guess. A one-off command
lets an LLM try the generated tools against the real API and write better descriptions of the tools
and their parameters into a file. The server applies that file on top of the OpenAPI document.

## Goals
- A command that produces `overrides.json` (reviewable, committable, reusable).
- The server accepts `AutoMCP(descriptions="overrides.json")` and uses the improved text.
- Nothing LLM-related happens at server start: no network, no cost, same behavior every run.

## Non-goals
- Generating new tools (item 24), grouping/filtering (25), error explanations (26),
  response trimming (27), confirmation for dangerous tools (28).
- Changing tool names, schemas or behavior: only descriptions change.
- Calling the LLM from the running server.

## Anti-goals
- The command must never change data in the target API by accident.
- A stale overrides file (entries for tools or parameters that no longer exist) must not break the server.

## Constraints
- Provider-agnostic: the LLM is used through LangChain's chat-model interface (`langchain`), so any
  provider works. Installed as an optional extra (`pip install auto-mcp[enrich]`) plus the user's
  provider package (e.g. `langchain-anthropic`); the core library keeps working without them.
  API keys come from the provider's usual environment variable.
- Python >=3.10, async code, no global state (use `ServerContext`), conventions of the repo.

## Approaches considered
- **A. Offline command that writes `overrides.json` (chosen by the user).** Reviewable, no startup
  cost, deterministic server.
- B. Enrich at server start. Rejected: slow, costly, non-deterministic, and tools could be
  called against a production API every start.

## Design
**Command:** `python -m auto_mcp.enrich openapi.json --base-url URL [--header K=V] [--out overrides.json] [--model PROVIDER:MODEL] [--allow-method put ...] [--skip-tool NAME ...]`

**Per tool, the enricher runs a short agent loop** with a LangChain chat model with tool calling
(`--model` like `anthropic:claude-sonnet-5-5` or `openai:gpt-4o`, built with `init_chat_model`):
1. Input to the model: the tool's name, method, path, current description, `inputSchema`.
2. Safe tools (method `get`) are exposed to the model as callable: its calls go through the normal
   `ApiClient`, with a small call limit per tool (default 3) and truncated responses.
3. Tools with any other method are never called unless named with `--allow-method`; they are only
   described from the spec.
4. `--skip-tool` excludes a tool from calling even if it is a `get` (for GET endpoints that mutate
   data or cost money); it is then described from the spec only. This is the user's responsibility.
5. The model finishes by calling a `submit` tool with structured output: improved `description` for the tool and one for each
   parameter (including nested body fields as a flat dotted path).

**`overrides.json` format:**
```json
{"tools": {"getPetById": {"description": "...", "parameters": {"petId": "...", "body.name": "..."}}}}
```
Keyed by tool name. Existing entries are kept unless `--refresh` is passed, so reruns are cheap and
edits by hand survive. `--refresh` regenerates every tool and discards hand edits.

**Applying overrides:** `OpenAPILoader` (or a small step after it) sets `Tool.description` and writes
parameter descriptions into `inputSchema` properties as `description`. Entries that match no tool or
parameter, or have a non-string description, are skipped with a warning (stale file). A missing or
unparseable file, or a wrong top-level shape, is a clear startup error (fail fast).

**Code layout:** new `auto_mcp/enrich/` package (CLI, agent loop, overrides model); `AutoMCP` and the
loader only gain the `descriptions` option and the apply step.

**Packaging:** add the `[enrich]` extra and the `auto_mcp.enrich` package to `pyproject.toml`.

**Tests:** offline. The Claude client is injected, so tests use a fake; the API uses `MockTransport`.
Cover: unsafe methods and `--skip-tool` tools are not called, call limit, overrides applied, merge with existing file,
bad file handling.

## Left to the builder
Prompt wording, default model, exact CLI flag names beyond those above, how nested parameter paths
are rendered, response truncation size, logging format.
