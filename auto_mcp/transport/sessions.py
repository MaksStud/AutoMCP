import asyncio
import json
import uuid
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from auto_mcp.constants import SESSION_EVENT_LIMIT, SSE_KEEPALIVE_SECONDS


@dataclass(frozen=True)
class SseEvent:
    """A JSON-RPC message sent as one Server-Sent Event."""

    message: dict[str, Any]
    event_id: int | None = None

    def render(self) -> str:
        """
        Format the event for the stream.

        :returns: The event text, ending with a blank line; without an ``id`` line if ``event_id`` is ``None``.
        """
        id_line = f"id: {self.event_id}\n" if self.event_id is not None else ""

        return f"{id_line}data: {json.dumps(self.message, ensure_ascii=False)}\n\n"


class Session:
    """A client session: keeps the server-to-client messages so a stream can be resumed."""

    def __init__(self) -> None:
        """Start a session with a new random id and no events."""
        self.id: str = uuid.uuid4().hex
        self._events: deque[tuple[int, dict[str, Any]]] = deque(maxlen=SESSION_EVENT_LIMIT)
        self._last_event_id: int = 0
        self._changed: asyncio.Condition = asyncio.Condition()

    async def publish(self, message: dict[str, Any]) -> None:
        """
        Queue a server-initiated message for the client's GET stream.

        :param message: The JSON-RPC message to deliver.
        """
        async with self._changed:
            self._last_event_id += 1
            self._events.append((self._last_event_id, message))
            self._changed.notify_all()

    async def stream(self, last_event_id: str | None) -> AsyncIterator[str]:
        """
        Yield the session's events as SSE text, replaying missed ones and then waiting for new ones.

        :param last_event_id: The ``Last-Event-ID`` header of a resuming client, if any.
        :returns: An endless iterator of SSE chunks, with keep-alive comments while idle.
        """
        cursor = int(last_event_id) if last_event_id and last_event_id.isdigit() else self._last_event_id

        while True:
            pending = [event for event in self._events if event[0] > cursor]
            for event_id, message in pending:
                cursor = event_id
                yield SseEvent(message, event_id).render()

            async with self._changed:
                try:
                    await asyncio.wait_for(self._changed.wait_for(lambda: self._last_event_id > cursor), SSE_KEEPALIVE_SECONDS)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
