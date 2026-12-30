import json
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from typing import Any
from urllib.parse import urlparse

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from auto_mcp.constants import INVALID_REQUEST, SESSION_HEADER, SSE_NOT_ACCEPTED_MESSAGE, SSE_TYPE
from auto_mcp.protocol.errors import JsonRpcError
from auto_mcp.transport.sessions import Session, SseEvent

Process = Callable[[str, Mapping[str, str]], Awaitable[dict[str, Any] | None]]


class StreamableHttp:
    """MCP Streamable HTTP transport: one endpoint with POST, GET (SSE stream) and DELETE."""

    def __init__(self, process: Process) -> None:
        """
        :param process: Coroutine that handles one raw JSON-RPC message, given with the request headers, and returns the response, if any.
        """
        self._process = process
        self._sessions: dict[str, Session] = {}
        self.app = Starlette(routes=[Route("/", self._endpoint, methods=["POST", "GET", "DELETE"])])

    async def _endpoint(self, request: Request) -> Response:
        """
        Dispatch a request to the handler of its HTTP method.

        :param request: The incoming request.
        :returns: The response to send.
        """
        if not self._is_same_origin(request):
            return Response("Forbidden origin", status_code=403)
        if request.method == "POST":
            return await self._post(request)

        session_or_error = self._find_session(request)
        if isinstance(session_or_error, Response):
            return session_or_error
        if request.method == "DELETE":
            del self._sessions[session_or_error.id]
            return Response(status_code=200)

        return self._open_stream(request, session_or_error)

    def _is_same_origin(self, request: Request) -> bool:
        """
        Reject cross-site requests (DNS rebinding): ``Origin``, when sent, must match ``Host``.

        :param request: The incoming request.
        :returns: ``True`` if there is no ``Origin`` header or it points to the same host.
        """
        origin = request.headers.get("origin")

        return origin is None or urlparse(origin).netloc == request.headers.get("host")

    def _find_session(self, request: Request) -> Session | Response:
        """
        Look up the session named by the request header.

        :param request: The incoming request.
        :returns: The session, or an error response if the header is missing or unknown.
        """
        session_id = request.headers.get(SESSION_HEADER)
        if session_id is None:
            return Response(f"Missing {SESSION_HEADER} header", status_code=400)

        session = self._sessions.get(session_id)

        return session if session is not None else Response("Unknown session", status_code=404)

    async def _post(self, request: Request) -> Response:
        """
        Handle one client message; initialize also opens a new session.

        :param request: The incoming POST request.
        :returns: ``202`` for notifications, otherwise the response as JSON or as a one-event SSE stream.
        """
        raw = (await request.body()).decode("utf-8")
        is_initialize = self._method_of(raw) == "initialize"
        if not is_initialize:
            session_or_error = self._find_session(request)
            if isinstance(session_or_error, Response):
                return session_or_error

        message = await self._process(raw, request.headers)
        if message is None:
            return Response(status_code=202)

        headers = self._new_session_headers() if is_initialize and "result" in message else {}

        return self._reply(request, message, headers)

    def _method_of(self, raw: str) -> str | None:
        """
        Read the ``method`` of a raw JSON-RPC message.

        :param raw: The raw message text.
        :returns: The method name, or ``None`` if the text is not a JSON-RPC request object.
        """
        try:
            message = json.loads(raw)
        except json.JSONDecodeError:
            return None

        return message.get("method") if isinstance(message, dict) else None

    def _new_session_headers(self) -> dict[str, str]:
        """
        Create a session.

        :returns: The response headers that tell the client its session id.
        """
        session = Session()
        self._sessions[session.id] = session

        return {SESSION_HEADER: session.id}

    def _reply(self, request: Request, message: dict[str, Any], headers: dict[str, str]) -> Response:
        """
        Send a message as an SSE stream if the client accepts it, otherwise as JSON.

        :param request: The request being answered.
        :param message: The JSON-RPC response.
        :param headers: Extra response headers.
        :returns: The HTTP response.
        """
        if SSE_TYPE in request.headers.get("accept", ""):
            body = self._single_event(message)
            return StreamingResponse(body, media_type=SSE_TYPE, headers=headers)

        return JSONResponse(message, headers=headers)

    async def _single_event(self, message: dict[str, Any]) -> AsyncIterator[str]:
        """
        Yield one SSE event carrying ``message``, then end the stream.

        :param message: The JSON-RPC response.
        :returns: An iterator with a single SSE chunk.
        """
        yield SseEvent(message).render()

    def _open_stream(self, request: Request, session: Session) -> Response:
        """
        Open the long-lived server-to-client SSE stream of a session.

        :param request: The incoming GET request.
        :param session: The session whose events are streamed.
        :returns: The streaming response, or ``406`` if the client does not accept SSE.
        """
        if SSE_TYPE not in request.headers.get("accept", ""):
            return JSONResponse(JsonRpcError(INVALID_REQUEST, SSE_NOT_ACCEPTED_MESSAGE.format(sse_type=SSE_TYPE)).response(None), status_code=406)

        events = session.stream(request.headers.get("last-event-id"))

        return StreamingResponse(events, media_type=SSE_TYPE)
