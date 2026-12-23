import re

SERVER_NAME: str = "auto_mcp"
VERSION: str = "0.1.0"

# Standard JSON-RPC 2.0 error codes.
PARSE_ERROR: int = -32700
INVALID_REQUEST: int = -32600
METHOD_NOT_FOUND: int = -32601
PARSE_ERROR_MESSAGE: str = "Parse error"
METHOD_NOT_FOUND_MESSAGE: str = "Method not found: {method}"
SSE_NOT_ACCEPTED_MESSAGE: str = "Accept must include {sse_type}"

DEFAULT_BASE_URL: str = "http://localhost:8000"
DEFAULT_HOST: str = "127.0.0.1"
DEFAULT_PORT: int = 8080

REMOTE_REF_TIMEOUT: float = 10.0
# The operations of an OpenAPI path item that become tools.
HTTP_METHODS: tuple[str, ...] = ("get", "post", "put", "patch", "delete")

SESSION_HEADER: str = "Mcp-Session-Id"
SSE_TYPE: str = "text/event-stream"
SESSION_EVENT_LIMIT: int = 100
SSE_KEEPALIVE_SECONDS: float = 15.0

JSON_CONTENT_TYPE: str = "application/json"
FORM_CONTENT_TYPE: str = "application/x-www-form-urlencoded"
MULTIPART_CONTENT_TYPE: str = "multipart/form-data"
# In order of preference: the first one an operation offers is used for its request body.
BODY_CONTENT_TYPES: tuple[str, ...] = (JSON_CONTENT_TYPE, FORM_CONTENT_TYPE, MULTIPART_CONTENT_TYPE)

DEFAULT_LLM_MODEL: str = "google_genai:gemini-3.5-flash-lite"
DEFAULT_MAX_CALLS: int = 3
MAX_RESPONSE_CHARS: int = 2000
# Schema keys that hold a value valid for a parameter, in order of preference.
SPEC_VALUE_KEYS: tuple[str, ...] = ("example", "examples", "default", "enum")
# The last successful responses of earlier tools shown to the model as a source of real values.
MAX_OBSERVATIONS: int = 5

WRITER_INSTRUCTIONS: str = (
    "You write documentation for an API tool that an AI agent will call. You get the tool, its input schema and, "
    "when available, real calls of it with their responses. Write a clear description of what the tool does and "
    "when to use it, and a description for each parameter. Use a dotted path (e.g. body.name) for fields inside "
    "the request body."
)
PLANNER_INSTRUCTIONS: str = (
    "You choose arguments to try an API tool against the real API, so that its responses can be documented. Use "
    "real values from the API responses you are shown (for example ids from a list) and valid values from the input "
    "schema. Give each set of arguments as a JSON object."
)
TOOL_BRIEF: str = "Tool: {name}\nOperation: {method} {path}\nCurrent description: {description}\nInput schema: {schema}"
NO_DESCRIPTION: str = "(none)"
CALLS_HEADER: str = "Real calls of this tool:"
NO_CALLS: str = "The tool was not called; describe it from the schema."
OBSERVATIONS_HEADER: str = "Responses of other tools of this API:"
MAX_SETS_NOTE: str = "Give at most {count} sets of arguments."
CALL_RESULT: str = "Arguments: {arguments}\n{outcome}"
API_REQUEST_FAILED: str = "API request failed:"
INVALID_ARGUMENTS: str = "Invalid arguments:"
UNKNOWN_TOOL: str = "Unknown tool: {name}"
BLANK_DESCRIPTION: str = "description is blank"
SUBMIT_DESCRIPTION_HELP: str = "What the tool does and when to use it."
SUBMIT_PARAMETERS_HELP: str = "Parameter path -> description."
ARGUMENT_SETS_HELP: str = "Each item is one set of arguments as a JSON object."
INVALID_SAMPLES: str = "{path} must map tool names to an arguments object or a list of them"
SAMPLES_OPTION_HELP: str = 'JSON file with arguments to try per tool, e.g. {"getPetById": [{"petId": 10}]}.'
APP_FILE: str = "main.py"
DEFAULT_OPENAPI_FILE: str = "openapi.json"
MAIN_TEMPLATE: str = """from auto_mcp import AutoMCP

if __name__ == "__main__":
    AutoMCP(
        is_server=False,
        openapi_file="{openapi_file}",
        base_url="{base_url}",
        tools_file="tools.json",
    ).run()
"""

GENERATE_HELP: str = "Generate the files the server reads."
MODEL_OPTION_HELP: str = "LangChain model as provider:model; default from AutoMCP(llm=...)."
ALLOW_METHOD_OPTION_HELP: str = "Also call tools of this method (besides get); repeatable."
SKIP_TOOL_OPTION_HELP: str = "Never call this tool, even if it is a get; repeatable."
REFRESH_OPTION_HELP: str = "Regenerate everything and discard hand edits."
MAX_CALLS_OPTION_HELP: str = "API calls per tool."
UNKNOWN_SKIP_TOOL: str = "No such tool for --skip-tool: {names}"

SERVER_APP_HELP: str = "MCP server. Without a command it starts serving."
HTTP_OPTION_HELP: str = "Transport; default from AutoMCP(is_server=...)."
HOST_OPTION_HELP: str = "Host for HTTP; default from AutoMCP."
PORT_OPTION_HELP: str = "Port for HTTP; default from AutoMCP."
TOOL_NAME_HELP: str = "Tool name."
TOOL_ARGUMENTS_HELP: str = "Arguments as a JSON object."
ARGUMENTS_NOT_OBJECT: str = "Arguments must be a JSON object"
NO_PROBLEMS_FOUND: str = "No problems found."
TOOLS_TABLE_COLUMNS: tuple[str, ...] = ("Tool", "Operation", "Description")
# Wide enough that long descriptions are not wrapped into many short lines.
TOOLS_TABLE_WIDTH: int = 200

PROJECT_APP_HELP: str = (
    f"automcp runs the {APP_FILE} of the current folder. There is no {APP_FILE} here: create one with `automcp init`."
)
OPENAPI_FILE_OPTION_HELP: str = "OpenAPI JSON file of the API."
BASE_URL_OPTION_HELP: str = "Base URL of the API."
APP_FILE_EXISTS: str = f"{APP_FILE} already exists"
APP_FILE_CREATED: str = "Created {path}. Next: run `automcp generate tools`."

TOOLS_FILE_NOT_SET: str = 'Pass tools_file="tools.json" to AutoMCP to choose the file that `automcp generate` writes.'
TOOLS_FILE_NO_TOOLS: str = "{path} has no tools yet: run `automcp generate tools`"
TOOLS_FILE_UNREADABLE: str = "Cannot read tools file {path}: {error}"
TOOLS_FILE_WRONG_SHAPE: str = 'Tools file {path} must look like {{"tools": [...], "multi_step_tools": [...]}}'
TOOLS_FILE_BAD_TOOL: str = "Tools file {path} has an unusable tool: {error}"
TOOLS_FILE_DUPLICATE: str = "Tools file {path} has tools with the same name more than once: {names}"
TOOL_NOT_IN_FILE: str = "Tool {name} is in the spec but not in the tools file"
TOOL_NOT_IN_SPEC: str = "Tool {name} is in the tools file but not in the spec"
TOOL_DIFFERS: str = "Tool {name} differs from the spec: {fields}"
TOOLS_GENERATED: str = "Generated {count} tools."

OVERRIDE_DESCRIPTION_NOT_TEXT: str = "Override for {name} description skipped: it must be a non-empty string"
OVERRIDE_PARAMETERS_NOT_OBJECT: str = "Override parameters of {name} skipped: they must be an object"
OVERRIDE_NO_SUCH_PROPERTY: str = "Override for {label} skipped: no such property"
OVERRIDE_NOT_TEXT: str = "Override for {label} skipped: it must be a non-empty string"

# What a reference such as $order.petId can name.
STEP_ID_PATTERN: re.Pattern[str] = re.compile(r"[A-Za-z0-9_]+")
INVALID_STEP_ID: str = "step id {id} must have only letters, digits and _, and must not be input"
NO_VALUE: str = "there is no value at {reference}"
RECIPE_PROBLEM: str = "Multi-step tool {name}: {problem}"
RECIPE_NOT_OBJECT: str = "it must be an object"
RECIPE_NAME_TAKEN: str = "another tool already has this name"
RECIPE_REPEATED_STEP: str = "step id {id} is used more than once"
RECIPE_UNKNOWN_TOOL: str = "step {id} uses unknown tool {tool}"
RECIPE_UNKNOWN_ARGUMENT: str = "step {id} passes unknown argument {argument}"
RECIPE_MISSING_ARGUMENT: str = "step {id} does not pass required argument {argument}"
RECIPE_ARGUMENT_MAY_BE_MISSING: str = "step {id} fills required argument {argument} from an optional input"
RECIPE_BAD_REFERENCE: str = "{reference} points to nothing"

STEP_FAILED: str = "Step {id} ({tool}) failed: {reason}"
STEP_HTTP_ERROR: str = "HTTP {status}: {text}"
OUTPUT_FAILED: str = "Building the output failed: {reason}"
COMPLETED_STEPS: str = "Completed steps:"
NO_COMPLETED_STEPS: str = "(none)"
