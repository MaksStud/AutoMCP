from typing import Any

from langchain_core.messages import AIMessage, BaseMessage


class FakeModel:
    """Chat model stand-in that replays scripted replies and records what it was sent."""

    def __init__(self, replies: list[AIMessage]) -> None:
        """
        :param replies: The messages to return, one per ``ainvoke``.
        """
        self.replies = list(replies)
        self.calls: list[list[BaseMessage]] = []
        self.bound_names: list[str] = []

    def bind_tools(self, tools: list[dict[str, Any]]) -> "FakeModel":
        """
        Remember which tools were offered.

        :param tools: Tool definitions as dicts with a ``name``.
        :returns: This model.
        """
        self.bound_names = [tool["name"] for tool in tools]

        return self

    async def ainvoke(self, messages: list[BaseMessage]) -> AIMessage:
        """
        Record the conversation and return the next scripted reply.

        :param messages: The conversation so far.
        :returns: The next scripted reply.
        """
        self.calls.append(list(messages))

        return self.replies.pop(0)


def call(name: str, args: dict[str, Any], call_id: str = "1") -> AIMessage:
    """
    Build a model reply that calls one tool.

    :param name: The tool name.
    :param args: The tool arguments.
    :param call_id: The tool call id.
    :returns: The reply message.
    """
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])
