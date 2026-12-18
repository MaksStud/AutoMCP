import asyncio
import json
import uuid
from collections import deque
from collections.abc import AsyncIterator
from typing import Any

from auto_mcp.constants import SESSION_EVENT_LIMIT, SSE_KEEPALIVE_SECONDS


def format_event(message: dict[str, Any], event_id: int | None = None) -> str:
    """
    Format a JSON-RPC message as one Server-Sent Event.

    :param message: The JSON-RPC message to send.
    :param event_id: The event id the client can resume from; omitted if ``None``.
    :returns: The event text, ending with a blank line.
    """
    id_line = f"id: {event_id}\n" if event_id is not None else ""

    return f"{id_line}data: {json.dumps(message, ensure_ascii=False)}\n\n"


class Session:
    """A client session: keeps the server-to-client messages so a stream can be resumed."""

    def __init__(self) -> None:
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
                yield format_event(message, event_id)

            async with self._changed:
                try:
                    await asyncio.wait_for(self._changed.wait_for(lambda: self._last_event_id > cursor), SSE_KEEPALIVE_SECONDS)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
