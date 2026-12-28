import re

SERVER_NAME: str = "auto_mcp"
VERSION: str = "0.3.0"

# Standard JSON-RPC 2.0 error codes.
PARSE_ERROR: int = -32700
INVALID_REQUEST: int = -32600
METHOD_NOT_FOUND: int = -32601
INVALID_PARAMS: int = -32602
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

LLM_MODEL_VARIABLE: str = "LLM_MODEL"
LLM_API_KEY_VARIABLE: str = "LLM_API_KEY"
ENV_FILE: str = ".env"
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
    "the request body. Also say what the tool does to the data, from its method, path and meaning: read if it only "
    "reads, write if it adds something that can be undone, destructive if it deletes or overwrites data, spends "
    "money or cannot be undone. A GET that changes data is not read."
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
MISSING_CLIENT_HEADERS: str = "Not called: the MCP client must send these headers: {names}. Add them to the settings of this server in the client."
TOOL_CRASHED: str = "Tool {name} failed: {error!r}"
UNKNOWN_TOOL: str = "Unknown tool: {name}"
BLANK_DESCRIPTION: str = "description is blank"
SUBMIT_DESCRIPTION_HELP: str = "What the tool does and when to use it."
SUBMIT_ACCESS_HELP: str = "What the tool does to the data: read, write or destructive."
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
MODEL_OPTION_HELP: str = "LangChain model as provider:model."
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
TOOLS_TABLE_COLUMNS: tuple[str, ...] = ("Tool", "Operation", "Access", "Description")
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
TOOLS_FILE_NOT_SAVED: str = "Cannot save tools file {path}, it was not changed: {error}"
TOOLS_FILE_WRONG_SHAPE: str = 'Tools file {path} must look like {{"tools": [...], "multi_step_tools": [...], "prompts": [...]}}'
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
RECIPE_INPUT_NOT_OBJECT: str = "inputSchema must have type object"
RECIPE_BAD_SCHEMA_REF: str = "inputSchema has a $ref that leads nowhere: {ref}"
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

DEFAULT_MAX_MULTI_STEP_TOOLS: int = 5
MULTI_STEP_INSTRUCTIONS: str = (
    "You combine the tools of an API into higher-level tools for an AI agent. Each new tool runs two or more of the "
    "given tools one after another, so that the agent reaches a common goal with one call. Offer only combinations "
    "that are really useful and where a later step needs a value from an earlier one or the results belong together. "
    "Use only the given tools.\n"
    "Values are references or literals. $input.<name> is an input of the new tool, $<step id> is the whole response "
    "of an earlier step and $<step id>.<path> is a part of it, with numbers for list items, for example $pets.0.id. "
    "A reference is the whole value; it cannot be put inside a longer text. Refer only to response fields that the "
    "response schema has; if a response schema is unknown, do not refer to its fields. Pass every required argument; "
    "an input that fills a required argument must be required. Step ids have only letters, digits and _.\n"
    "The agent sees only the output. Without output it gets just the response of the last step, and everything from "
    "earlier steps is lost. So whenever the goal or the description mentions data of an earlier step, list every such "
    "field in output.\n"
    "When a step creates something, look at the optional arguments too: if the new object can be given an id or another "
    "value the agent may need later, make it an optional input instead of leaving it out silently."
)
MULTI_STEP_REQUEST: str = "Offer at most {count} new tools.\n\nThe tools you may use:\n\n{tools}\n\nMulti-step tools that already exist, do not repeat them: {names}"
TASK_REQUEST: str = (
    "Make exactly one new tool that does this task, and nothing else:\n{task}\n\n"
    "If the given tools cannot do it, leave tool empty and say why in reason; do not offer something else.\n\n"
    "The tools you may use:\n\n{tools}\n\n"
    "Tools you must not use; if the task needs one of them, leave tool empty and name it in needs:\n{hidden}\n\n"
    "Multi-step tools that already exist, do not repeat them: {names}"
)
HIDDEN_TOOL_BRIEF: str = "{name} ({method}): {description}"
TASK_FAILED: str = "No tool for the task '{task}': {reason}"
TASK_NO_ANSWER: str = "the model gave no usable answer"
TASK_NEEDS_METHOD: str = "it needs {names}; allow it with {options}"
BLANK_TASK: str = "--task must not be empty."
TASK_NEEDS_HELP: str = "Names of the tools you must not use but the task needs."
TASK_REASON_HELP: str = "Why the task cannot be done; empty if there is a tool."
TASK_OPTION_HELP: str = "What a new tool must do, in your words; one tool is made per task; repeatable. Without it the model offers tools itself."
MULTI_STEP_TOOL_BRIEF: str = (
    "Tool: {name}\nOperation: {method} {path}\nDescription: {description}\nInput schema: {schema}\nResponse schema: {response}"
)
UNKNOWN_RESPONSE: str = "unknown"
DRAFT_INPUT_ARGUMENT_HELP: str = "The argument of that tool whose schema this input has; a dotted path for fields inside body, e.g. body.quantity."
DRAFT_ARGUMENT_HELP: str = "The argument of the tool; a dotted path for fields inside body, e.g. body.petId."
DRAFT_VALUE_HELP: str = "A reference such as $input.orderId or $order.petId, or a literal."
DRAFT_OUTPUT_HELP: str = "Every field the agent needs, from any step; leave empty only if the response of the last step alone is the whole answer."
DRAFT_UNKNOWN_INPUT: str = "input {name} is copied from unknown argument {argument} of {tool}"
DRAFT_BAD_PATH: str = "step {id} has a path through a plain value: {path}"
RECIPE_TOO_SHORT: str = "it must have at least two steps"
NO_TOOLS_TO_COMBINE: str = "There are no tools to combine: only get tools are used unless --allow-method is given."
NO_MULTI_STEP_TOOLS: str = "The model gave no usable multi-step tools; the tools file was not changed."
MULTI_STEP_TOOLS_GENERATED: str = "Generated {count} multi-step tools."
MULTI_STEP_ALLOW_METHOD_HELP: str = "Also use tools of this method (besides get) in steps; repeatable."
MULTI_STEP_SKIP_TOOL_HELP: str = "Never use this tool in steps; repeatable."
MAX_TOOLS_OPTION_HELP: str = "How many new multi-step tools to save at most; not used with --task."

# {order_id} in the text of a prompt; other braces, such as JSON, are plain text.
PROMPT_PLACEHOLDER: re.Pattern[str] = re.compile(r"\{(\w+)\}")
# Clients turn the name into a command, so it cannot have spaces.
PROMPT_NAME_PATTERN: re.Pattern[str] = re.compile(r"[A-Za-z0-9_-]+")
PROMPT_ARGUMENT_NOT_GIVEN: str = "(not given)"
UNKNOWN_PROMPT: str = "Unknown prompt: {name}"
PROMPT_ARGUMENTS_NOT_TEXT: str = "Arguments must be an object with text values"
PROMPT_MISSING_ARGUMENTS: str = "Missing required arguments: {names}"
PROMPT_PROBLEM: str = "Prompt {name}: {problem}"
PROMPT_BAD_NAME: str = "its name must have only letters, digits, _ and -"
PROMPT_NAME_TAKEN: str = "another prompt already has this name"
PROMPT_BLANK_TEXT: str = "its text is blank"
PROMPT_UNKNOWN_TOOL: str = "it uses unknown tool {tool}"
PROMPT_REPEATED_ARGUMENT: str = "argument {name} is listed more than once"
PROMPT_UNKNOWN_PLACEHOLDER: str = "the text has {{{name}}}, but there is no such argument"
PROMPT_UNUSED_ARGUMENT: str = "argument {name} is not used in the text"

DEFAULT_MAX_PROMPTS: int = 5
PROMPTS_INSTRUCTIONS: str = (
    "You write ready-made prompts for the users of an AI agent that can call the given API tools. A user starts a prompt "
    "as a command and fills in its arguments; the agent then gets the text as a request of the user. Write prompts for "
    "goals that need several calls, a choice between them or a conclusion from the data, not for a single plain call.\n"
    "The text tells the agent what to do step by step, which tools to call by their exact names, what to do when "
    "something is not found, and what to answer. Use only the given tools and list all of them that the text names in "
    "tools. Put {name} in the text where the value of an argument goes; every argument must be used this way, and braces "
    "are for nothing else. An optional argument that the user leaves out becomes (not given), so say what to do then. "
    "Ask only for what the user knows, never for something a tool can find."
)
PROMPT_OFFER: str = "Offer at most {count} new prompts."
PROMPT_TASK: str = (
    "Write exactly one new prompt that does this task, and nothing else:\n{task}\n\n"
    "If the given tools cannot do it, leave prompts empty and say why in reason; do not offer something else."
)
PROMPT_REQUEST: str = "{goal}\n\nThe tools you may use:\n\n{tools}\n\nPrompts that already exist, do not repeat them: {names}"
PROMPT_TOOL_BRIEF: str = "Tool: {name}\nDescription: {description}\nInput schema: {schema}"
PROMPT_NAME_HELP: str = "Short name of the command: letters, digits, _ and -, e.g. check_order."
PROMPT_DESCRIPTION_HELP: str = "What the prompt does, for the user who chooses it."
PROMPT_ARGUMENTS_HELP: str = "The values the user fills in."
PROMPT_TOOLS_HELP: str = "Exact names of the tools the text tells the agent to call."
PROMPT_TEXT_HELP: str = "The request to the agent, with {name} for every argument."
PROMPT_REASON_HELP: str = "Why there are no prompts; empty if there are."
PROMPT_TASK_FAILED: str = "No prompt for the task '{task}': {reason} (tools that change data are used only with --allow-method)"
NO_TOOLS_FOR_PROMPTS: str = "There are no tools for prompts: only get tools are used unless --allow-method is given."
NO_PROMPTS: str = "The model gave no usable prompts; the tools file was not changed."
PROMPTS_GENERATED: str = "Generated {count} prompts."
PROMPT_TASK_OPTION_HELP: str = "What a new prompt must do, in your words; one prompt is made per task; repeatable. Without it the model offers prompts itself."
PROMPT_ALLOW_METHOD_HELP: str = "Also use tools of this method (besides get) in prompts; repeatable."
PROMPT_SKIP_TOOL_HELP: str = "Never use this tool in prompts; repeatable."
MAX_PROMPTS_OPTION_HELP: str = "How many new prompts to save at most; not used with --task."
