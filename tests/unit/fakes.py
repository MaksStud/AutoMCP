from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from langchain_core.messages import BaseMessage
from pydantic import BaseModel

from auto_mcp.llm.service import LLMService


class FakeModel:
    """Chat model stand-in that replays scripted structured answers and records what it was asked."""

    def __init__(self, replies: list[BaseModel | Exception | None]) -> None:
        """
        :param replies: The answers to return, one per request; an exception is raised instead of returned.
        """
        self.replies = list(replies)
        self.calls: list[list[BaseMessage]] = []
        self.schemas: list[type[BaseModel]] = []
        self._schema: type[BaseModel] | None = None

    def with_structured_output(self, schema: type[BaseModel]) -> "FakeModel":
        """
        Remember which answer shape was asked for.

        :param schema: The Pydantic model of the answer.
        :returns: This model.
        """
        self._schema = schema

        return self

    async def ainvoke(self, messages: list[BaseMessage]) -> Any:
        """
        Record the request and return the next scripted answer.

        :param messages: The request.
        :returns: The next scripted answer.
        :raises Exception: if the next scripted answer is an exception.
        """
        self.calls.append(list(messages))
        self.schemas.append(self._schema)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply

        return reply

    def prompt(self, index: int = -1) -> str:
        """
        Return the text of the last message of one request.

        :param index: Which request, ``-1`` for the last one.
        :returns: The content of that request's last message.
        """
        return self.calls[index][-1].content


@contextmanager
def fake_llm(model: FakeModel) -> Iterator[None]:
    """
    Make the ``generate`` commands talk to a fake model.

    :param model: The fake model.
    """
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("auto_mcp.server.LLMService", lambda name: LLMService(name, model=model))
        yield
