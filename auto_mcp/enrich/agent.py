import json
import logging
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage

from auto_mcp.api_client import ApiClient
from auto_mcp.constants import MAX_AGENT_TURNS, MAX_RESPONSE_CHARS
from auto_mcp.tools import Tool

logger = logging.getLogger("auto_mcp")

INSTRUCTIONS = (
    "You write documentation for an API tool that an AI agent will call. Study the tool and, if the call_api tool "
    "is available, try it a few times to see real responses. Then call submit with a clear description of what the "
    "tool does and when to use it, and a description for each parameter. Use a dotted path (e.g. body.name) for "
    "fields inside the request body. Always finish by calling submit."
)
REMINDER = "Call the submit tool with your final descriptions."
SUBMIT_REJECTED = "submit needs a non-empty description; call submit again."
SUBMIT_TOOL: dict[str, Any] = {
    "name": "submit",
    "description": "Submit the final descriptions. Ends the task.",
    "parameters": {
        "type": "object",
        "properties": {
            "description": {"type": "string", "description": "What the tool does and when to use it."},
            "parameters": {"type": "object", "additionalProperties": {"type": "string"}, "description": "Parameter path -> description."},
        },
        "required": ["description"],
    },
}


class Enricher:
    """Lets a chat model study one tool, optionally by calling the real API, and write its descriptions."""

    def __init__(self, model: BaseChatModel, api_client: ApiClient, max_calls: int = 3) -> None:
        """
        :param model: A LangChain chat model that supports tool calling.
        :param api_client: Client used to run the API calls the model asks for.
        :param max_calls: How many API calls the model may make per tool.
        """
        self._model = model
        self._api_client = api_client
        self._max_calls = max_calls

    async def enrich(self, tool: Tool, may_call: bool) -> dict[str, Any] | None:
        """
        Run the agent loop for one tool.

        :param tool: The tool to describe.
        :param may_call: Whether the model may call the tool's API operation.
        :returns: ``{"description": str, "parameters": {path: str}}``, or ``None`` if the model never submitted.
        """
        bound = self._model.bind_tools(self._offered_tools(tool, may_call))
        messages: list[BaseMessage] = [SystemMessage(INSTRUCTIONS), HumanMessage(self._brief(tool))]
        calls_made = 0

        for _ in range(MAX_AGENT_TURNS):
            reply: AIMessage = await bound.ainvoke(messages)
            messages.append(reply)
            if not reply.tool_calls:
                messages.append(HumanMessage(REMINDER))
                continue

            for requested in reply.tool_calls:
                if requested["name"] == "submit":
                    submission = self._parse_submission(requested["args"])
                    if submission is not None:
                        return submission
                    messages.append(ToolMessage(content=SUBMIT_REJECTED, tool_call_id=requested["id"]))
                    continue
                over_limit = calls_made >= self._max_calls
                calls_made += 1
                text = await self._answer_call(tool, requested["args"], may_call, over_limit)
                messages.append(ToolMessage(content=text, tool_call_id=requested["id"]))

        logger.warning("Model did not submit descriptions for %s", tool.name)

        return None

    def _offered_tools(self, tool: Tool, may_call: bool) -> list[dict[str, Any]]:
        """
        Build the tool definitions the model may use.

        :param tool: The tool being described; its ``inputSchema`` is the schema of ``call_api``.
        :param may_call: Whether ``call_api`` is offered at all.
        :returns: ``submit``, plus ``call_api`` if allowed.
        """
        call_api = {"name": "call_api", "description": f"Call {tool.method.upper()} {tool.path} with these arguments.", "parameters": tool.input_schema}

        return [SUBMIT_TOOL, call_api] if may_call else [SUBMIT_TOOL]

    def _brief(self, tool: Tool) -> str:
        """
        Describe the tool to the model.

        :param tool: The tool being described.
        :returns: Its name, operation, current description and input schema as text.
        """
        return (
            f"Tool: {tool.name}\nOperation: {tool.method.upper()} {tool.path}\n"
            f"Current description: {tool.description or '(none)'}\nInput schema: {json.dumps(tool.input_schema)}"
        )

    def _parse_submission(self, args: dict[str, Any]) -> dict[str, Any] | None:
        """
        Check and normalise the arguments of ``submit``.

        :param args: What the model passed to ``submit``.
        :returns: ``{"description": str, "parameters": {path: str}}``, or ``None`` if the description is missing or blank.
        """
        description = args.get("description")
        if not isinstance(description, str) or not description.strip():
            return None

        return {"description": description, "parameters": self._clean_parameters(args.get("parameters"))}

    def _clean_parameters(self, raw: Any) -> dict[str, str]:
        """
        Keep only usable parameter descriptions.

        :param raw: The ``parameters`` argument: an object, or JSON text of one, as some providers send it.
        :returns: Path -> text; values given as ``{"description": text}`` are unwrapped, anything else is dropped.
        """
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                return {}
        if not isinstance(raw, dict):
            return {}

        unwrapped = {path: value.get("description") if isinstance(value, dict) else value for path, value in raw.items()}

        return {path: text for path, text in unwrapped.items() if isinstance(text, str) and text.strip()}

    async def _answer_call(self, tool: Tool, arguments: dict[str, Any], may_call: bool, over_limit: bool) -> str:
        """
        Run one ``call_api`` request of the model.

        :param tool: The tool whose operation is called.
        :param arguments: Arguments chosen by the model.
        :param may_call: Whether calling is allowed.
        :param over_limit: Whether the per-tool call limit is already used up.
        :returns: The text to show the model: the response, or the reason nothing was sent.
        """
        if not may_call:
            return "call_api is not available for this tool; call submit."
        if over_limit:
            return "Call limit reached; call submit now."

        problems = tool.validate_arguments(arguments)
        if problems:
            return "Invalid arguments:\n" + "\n".join(problems)

        try:
            response = await self._api_client.call(tool, arguments)
        except Exception as error:  # the model picks arbitrary arguments, so any failure must go back to it
            return f"API request failed: {error!r}"

        return f"HTTP {response.status_code}\n{response.text[:MAX_RESPONSE_CHARS]}"
