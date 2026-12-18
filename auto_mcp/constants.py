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

DEFAULT_ENRICH_MODEL: str = "anthropic:claude-sonnet-5-5"
MAX_RESPONSE_CHARS: int = 2000
MAX_AGENT_TURNS: int = 8
