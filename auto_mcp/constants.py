SERVER_NAME: str = "auto_mcp"
VERSION: str = "0.1.0"

DEFAULT_BASE_URL: str = "http://localhost:8000"
DEFAULT_HOST: str = "127.0.0.1"
DEFAULT_PORT: int = 8080

REMOTE_REF_TIMEOUT: float = 10.0

SESSION_HEADER: str = "Mcp-Session-Id"
SESSION_EVENT_LIMIT: int = 100
SSE_KEEPALIVE_SECONDS: float = 15.0

JSON_CONTENT_TYPE: str = "application/json"
FORM_CONTENT_TYPE: str = "application/x-www-form-urlencoded"
MULTIPART_CONTENT_TYPE: str = "multipart/form-data"
# In order of preference: the first one an operation offers is used for its request body.
BODY_CONTENT_TYPES: tuple[str, ...] = (JSON_CONTENT_TYPE, FORM_CONTENT_TYPE, MULTIPART_CONTENT_TYPE)

DEFAULT_LLM_MODEL: str = "google_genai:gemini-3.5-flash-lite"
LLM_EXTRA_MISSING: str = 'LLM features need: pip install "auto-mcp[llm]"'
MAX_RESPONSE_CHARS: int = 2000
MAX_AGENT_TURNS: int = 8

INSTRUCTIONS: str = (
    "You write documentation for an API tool that an AI agent will call. Study the tool and, if the call_api tool "
    "is available, try it a few times to see real responses. Then call submit with a clear description of what the "
    "tool does and when to use it, and a description for each parameter. Use a dotted path (e.g. body.name) for "
    "fields inside the request body. Always finish by calling submit."
)
REMINDER: str = "Call the submit tool with your final descriptions."
SUBMIT_REJECTED: str = "submit needs a non-empty description; call submit again."
CALL_API_UNAVAILABLE: str = "call_api is not available for this tool; call submit."
CALL_LIMIT_REACHED: str = "Call limit reached; call submit now."
SUBMIT_TOOL_NAME: str = "submit"
APP_FILE: str = "main.py"
DEFAULT_OPENAPI_FILE: str = "openapi.json"
MAIN_TEMPLATE: str = """from auto_mcp import AutoMCP

if __name__ == "__main__":
    AutoMCP(
        is_server=False,
        openapi_file="{openapi_file}",
        base_url="{base_url}",
        descriptions="overrides.json",
    ).run()
"""

UNKNOWN_SKIP_TOOL: str = "No such tool for --skip-tool: {names}"
DESCRIPTIONS_FILE_MISSING: str = 'Pass descriptions="overrides.json" to AutoMCP to choose the file that enrich writes.'
