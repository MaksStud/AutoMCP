# LLM Enrichment of Tool Descriptions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A `python -m auto_mcp.enrich` command that lets Claude try safe tools and writes better descriptions to `overrides.json`, which `AutoMCP(descriptions=...)` applies.

**Architecture:** `auto_mcp/overrides.py` loads and applies the file (core, no LLM deps). `auto_mcp/enrich/` holds the agent loop (`Enricher`), the orchestration (`run_enrich`) and a Typer CLI. The LLM is any LangChain `BaseChatModel`, injected so tests use a fake; the API is hit through `ApiClient` with `httpx.MockTransport` (`mock_api` fixture in `tests/unit/conftest.py`).

**Tech Stack:** Python >=3.10, `langchain` (`init_chat_model`, `langchain_core` messages and `bind_tools`), `typer`, existing pytest + pytest-asyncio.

**Spec:** `docs/superpowers/specs/2026-12-18-enrich-descriptions-design.md`

## Global Constraints

- `langchain` and `typer` are only in the `[enrich]` extra; importing `auto_mcp` must work without them. Provider packages (`langchain-anthropic`, ...) are the user's to install; the code names no provider except in the default model string.
- Only descriptions change: never tool names, schemas' types or behavior.
- Nothing LLM-related at server start. API keys come from the provider's own environment variable.
- Safe = method `get`; other methods are called only if listed in `--allow-method`; `--skip-tool` tools are never called.
- Missing/unparseable overrides file or wrong top-level shape: startup error. Stale or malformed entries: skipped with a warning.
- Repo conventions: no global state, full type annotations, reST docstrings, absolute imports, constants in `auto_mcp/constants.py`, atomic commits ending with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

- Model never calls the submit tool (or runs past the turn limit): the tool is skipped with a warning, the run continues. (Task 2)
- API call made by the model fails (network error, 4xx): the error text goes back to the model, nothing crashes. (Task 2)
- Huge API response: truncated to `MAX_RESPONSE_CHARS` before it reaches the model. (Task 2)
- One tool fails mid-run: results of earlier tools are already on disk. (Task 3)
- Overrides name a nested path like `body.name` or a path that does not exist: set when present, warned and skipped otherwise. (Task 1)

---

### Task 1: Load and apply overrides

**Files:**
- Create: `auto_mcp/overrides.py`, `tests/unit/test_overrides.py`
- Modify: `auto_mcp/server.py`, `README.md`

**Interfaces:**
- Produces: `class OverridesError(ValueError)`; `load_overrides(path: Path) -> dict[str, dict[str, Any]]` (the `tools` mapping; raises `OverridesError` for a missing/unparseable file or a top level that is not `{"tools": {<name>: <object>}}`); `apply_overrides(registry: ToolRegistry, overrides: dict[str, dict[str, Any]]) -> None`.
- Produces: `AutoMCP(..., descriptions: str | None = None)`; when set, `run()` loads and applies the file right after `OpenAPILoader.load`.

File format: `{"tools": {"getPetById": {"description": "...", "parameters": {"petId": "...", "body.name": "..."}}}}`.

- [ ] **Step 1: Write failing tests** in `tests/unit/test_overrides.py` (use `write_json`, `make_server` fixtures):
  - `test_description_replaces_tool_description`
  - `test_parameter_description_is_set_on_property` (`petId` → `inputSchema.properties.petId.description`)
  - `test_nested_path_reaches_body_property` (`body.name` → `properties.body.properties.name.description`)
  - `test_stale_entries_are_skipped_with_warning` (unknown tool, unknown parameter path, non-string description; use `caplog`; other entries still applied)
  - `test_load_fails_on_missing_unparseable_or_wrongly_shaped_file` (parametrized; expects `OverridesError`)
  - `test_validation_still_works_after_applying` (a bad argument is still rejected)
  - `test_server_applies_descriptions_file` (`make_server(spec, descriptions=path)` then `tools/list` shows the new description; note `make_server` builds without `run()`, so extend it to call the same apply step, or call `apply_overrides` on `server._context.tools` in the test)
- [ ] **Step 2: Run** `pytest tests/unit/test_overrides.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `auto_mcp/overrides.py` as signed above. Parameter paths are dotted; walk `inputSchema["properties"][part]["properties"][...]`, mutating in place so the compiled validator keeps working.
- [ ] **Step 4: Wire** the `descriptions` argument and docstring into `AutoMCP.__init__` and `run()` in `auto_mcp/server.py`; add a short README section describing the file format.
- [ ] **Step 5: Run** `pytest -q` and `flake8 auto_mcp tests`. Expected: all pass, no warnings.
- [ ] **Step 6: Commit** `Apply description overrides from a file`.

### Task 2: Enricher agent loop

**Files:**
- Create: `auto_mcp/enrich/__init__.py` (empty), `auto_mcp/enrich/agent.py`, `tests/unit/test_enrich_agent.py`
- Modify: `auto_mcp/constants.py`, `pyproject.toml`

**Interfaces:**
- Consumes: `Tool`, `ApiClient.call(tool, arguments) -> httpx.Response`.
- Produces:
  - constants: `DEFAULT_ENRICH_MODEL: str = "anthropic:claude-sonnet-5-5"`, `MAX_RESPONSE_CHARS: int = 2000`, `MAX_AGENT_TURNS: int = 8`.
  - `class Enricher` with `__init__(self, model: BaseChatModel, api_client: ApiClient, max_calls: int = 3)`; it calls `model.bind_tools([...])` and `await bound.ainvoke(messages)` with `HumanMessage`/`ToolMessage`, and reads `response.tool_calls` (dicts with `name`, `args`, `id`).
  - `async def enrich(self, tool: Tool, may_call: bool) -> dict[str, Any] | None` returning `{"description": str, "parameters": {path: str}}`, or `None` if the model never submitted.
- `pyproject.toml`: add `[project.optional-dependencies] enrich = ["langchain>=1.0", "typer>=0.12"]` (keep `dev`), add `auto_mcp.enrich` to `[tool.setuptools] packages`.

Model-facing tools: `call_api` (input = the tool's own `inputSchema`; only offered when `may_call`; at most `max_calls` per tool, then a "limit reached" tool result) and `submit` (input schema: `description: str`, `parameters: object` of path→string; the loop ends when `submit` is called; a reply with no tool call gets one reminder to call `submit`, then counts toward `MAX_AGENT_TURNS`). The user message contains the tool's name, method, path, current description and `inputSchema` as JSON.

- [ ] **Step 1: Write failing tests** with a `FakeChatModel` (subclass of `BaseChatModel` or a duck-typed class with `bind_tools(tools) -> self` and async `ainvoke(messages)`) that returns scripted `AIMessage(content="", tool_calls=[{"name": ..., "args": ..., "id": ...}])`; keep the received messages for assertions:
  - `test_submit_returns_descriptions`
  - `test_call_api_goes_through_api_client_and_result_is_returned_to_model` (`mock_api`; assert the next request's messages contain the response text)
  - `test_tool_is_not_called_when_may_call_is_false` (`call_api` absent from the tools sent; `mock_api` empty)
  - `test_call_limit_is_enforced` (4th call gets a limit message, no 4th request)
  - `test_api_failure_is_fed_back_not_raised` (`httpx.ConnectError`)
  - `test_long_response_is_truncated_to_max_response_chars`
  - `test_returns_none_when_model_never_submits` (turn limit `MAX_AGENT_TURNS`)
- [ ] **Step 2: Run** `pytest tests/unit/test_enrich_agent.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `Enricher` in `auto_mcp/enrich/agent.py`; split into small methods (build request, run one `call_api`, run loop). Install extras locally: `pip install -e ".[enrich,dev]"` (no provider package needed: tests use the fake).
- [ ] **Step 4: Run** `pytest -q`; `flake8`. Expected: pass.
- [ ] **Step 5: Commit** `Add Enricher agent loop` (constants + pyproject in the same commit).

### Task 3: Orchestration and Typer CLI

**Files:**
- Create: `auto_mcp/enrich/runner.py`, `auto_mcp/enrich/cli.py`, `auto_mcp/enrich/__main__.py`, `tests/unit/test_enrich_runner.py`, `tests/unit/test_enrich_cli.py`

**Interfaces:**
- Consumes: `Enricher.enrich`, `load_overrides`, `OpenAPILoader`, `ApiClient`.
- Produces:
  - `async def run_enrich(tools: list[Tool], enricher: Enricher, out: Path, allow_methods: set[str], skip_tools: set[str], refresh: bool) -> None`. Starts from the existing `out` file if present (via `load_overrides`); skips tools already present unless `refresh`; `may_call = tool.method == "get" or tool.method in allow_methods`, and `False` if the name is in `skip_tools`; writes `out` after every tool (partial progress survives); logs a warning and continues when `enrich` returns `None`.
  - `cli.py`: `app = typer.Typer()`; one command `enrich(openapi_file: Path, base_url: str, header: list[str] | None, out: Path = Path("overrides.json"), model: str = DEFAULT_ENRICH_MODEL (format `provider:model`), allow_method: list[str] | None, skip_tool: list[str] | None, refresh: bool = False, max_calls: int = 3)` (`--header K=V`). It builds the `ApiClient`, loads tools with `OpenAPILoader`, creates the chat model through a module-level function `make_model(name: str) -> BaseChatModel` (calls `init_chat_model(name)`; patched in tests), and runs `asyncio.run(run_enrich(...))`. A missing `langchain`/`typer` import prints a hint to install `auto-mcp[enrich]`; a missing provider package prints a hint to install the matching `langchain-<provider>`.
  - `__main__.py` calls `app()`.

- [ ] **Step 1: Write failing tests:**
  - runner: `test_get_tools_are_callable_others_are_not`, `test_allow_method_enables_calls`, `test_skip_tool_disables_calls_even_for_get`, `test_existing_entries_are_kept_unless_refresh`, `test_refresh_regenerates_everything`, `test_earlier_results_are_on_disk_when_a_later_tool_raises`, `test_tool_without_submission_is_skipped_and_run_continues` (use a stub `Enricher` object with an async `enrich`).
  - CLI via `typer.testing.CliRunner` with `make_model` monkeypatched to a fake: `test_cli_writes_overrides_file` and `test_cli_parses_header_and_repeated_options`.
- [ ] **Step 2: Run** the two files. Expected: FAIL.
- [ ] **Step 3: Implement** `runner.py`, `cli.py`, `__main__.py`.
- [ ] **Step 4: Manual smoke check** (needs a provider package and its API key, e.g. `langchain-anthropic` and `ANTHROPIC_API_KEY`): `python -m auto_mcp.enrich petstore.json --base-url https://petstore3.swagger.io/api/v3 --out /tmp/overrides.json --skip-tool logoutUser`; open the file; then `AutoMCP(..., descriptions="/tmp/overrides.json")` and check `tools/list`. Skip and say so if no key.
- [ ] **Step 5: Run** `pytest -q`; `flake8`. Expected: pass.
- [ ] **Step 6: Commit** `Add enrich command` (runner + CLI), second commit for tests if split.

### Task 4: Docs and plan

**Files:** Modify `README.md`, `PLAN.md`.

- [ ] **Step 1:** README: how to install `auto-mcp[enrich]` plus a provider package, the `--model provider:model` format, the command with its flags, the safety rules (GET only, `--allow-method`, `--skip-tool`), and `AutoMCP(descriptions=...)`.
- [ ] **Step 2:** Mark item 23 `[X]` in `PLAN.md`.
- [ ] **Step 3: Commit** `Document description enrichment`.
