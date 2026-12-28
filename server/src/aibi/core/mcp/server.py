"""The MCP server and its transport (SPEC §11.1, §11.2, §14, D278, D279).

``McpTransport`` is the ASGI application the server serves at ``/mcp``, behind request
protection like every route (D255): the official MCP Python SDK's low-level server over its
streamable HTTP transport, **stateless** and answering in JSON, so that no session outlives its
request and a client holds nothing on the server between calls. The SDK's own DNS-rebinding
check is off, since request protection has made it already; its body limit is the server's
``request_bytes``, which request protection enforces first.

Before the SDK reads a body, the transport reads it as the operator router reads its own (§7.1,
D260), on the event loop when it has at most ``INLINE_BYTES`` (an ``initialize``, a ``ping``, a
notification or a list takes about a millisecond), so that small messages never wait behind tool
calls, and otherwise on the tools' own threads, as a call of the client's (``Calls.run``): UTF-8, no
duplicate keys, no non-finite numbers, lone surrogates or nesting past 64, at most 200,000 JSON
values (``PARSE_ERROR``, -32700); then as one JSON-RPC message (``_envelope``): an object whose
``jsonrpc`` is ``"2.0"``, whose ``id``, if it has one, is an integer or a string, and whose
``method`` is a string (``INVALID_REQUEST``, -32600), one this server answers (``METHOD_NOT_FOUND``,
-32601), with ``params`` an object shaped as its method takes them (``INVALID_PARAMS``, -32602); and
no string or member name anywhere in it holds a token's or a handle's shape standing alone, or the
configured curator token anywhere (-32600, or -32602 within ``params``). Each is answered 400 with a
JSON-RPC error whose ``data`` holds the refusal, blanked, and whose ``id`` is the message's when
that is one and holds no secret, ``null`` otherwise, quoting nothing else of it. A request whose
``params`` the SDK's own model of its method refuses (``_protocol``) is answered as the protocol
answers one it takes, 200 with the error (``INVALID_PARAMS``), which a client's session goes on
after. A request or a notification, ``initialize`` apart, whose ``MCP-Protocol-Version`` header
names no version the SDK speaks is refused here too (``INVALID_REQUEST``, 400), in the server's own
words, which do not repeat the header. The body is received within its deadlines
(``Calls.deadlines``, D266, D278): a client that sends it slowly, or half of it, is answered 408
(``LIMIT_EXCEEDED`` naming ``tool_body_idle_seconds`` or ``upload_seconds``) rather than holding its
connection. Once it is received, the message has one ``tool_seconds``, which its reading and the
call or the resource read it makes share. A body that is not ``application/json``, or a client that
does not accept JSON, is refused first (415, 406), in the same shape, before anything is read.

**The event loop**, which every request shares, reads, writes and logs nothing whose size a message
can choose (D478). The SDK works on it, and logs what it does not take, so it is never given what
the client wrote: it is given a message of the transport's own (``_least``), which has the request's
method and ``id`` and the least params that method takes, with a head of the server's own
(``_HEAD``), so that nothing the client wrote but the ``id`` gets there; and the handlers read the
request from the transport (``_Asked``, in the request's scope), whose one reading of the body is
the only one. What a message says beside its method, its ``id`` and its params is checked for
secrets and otherwise passed over, and so is all of a notification but its method, since the server
acts on none. The refusal of a body of more than ``INLINE_BYTES`` is written where the body was
read, and an ``id``, which every answer repeats, has at most ``MAX_ID`` characters. What a tool or a
resource answers, its refusals included, is written in the call's worker thread, while it holds its
place, as the whole JSON-RPC message (``_message``, the bytes the SDK would send); the SDK is given
an empty result, and the transport sends the written one in its place (``_sending``). So with the
tools' list, by far the longest answer of the server's own, which is written once, with the server,
and sent with the request's ``id`` put in. The SDK writes the rest itself: the templates, and the
one refusal of a call that was not run.

The server lists exactly the tools of ``catalog.tools`` (``TOOLS``), with schemas generated from
their models and the descriptions that carry §11.1's rules, and never an operator operation
(§11.2): the transport never mounts the operator router, and imports none of its modules. A
call's arguments are written back as JSON, in the call's thread, and read by the tool's model
(``load_request``); its output is the tool result's structured content, and the same JSON its text;
a refusal is a tool error (``isError``) whose structured content is ``{"refusals": […]}``, blanked
of token and handle shapes (D265). No handler raises: the SDK would quote an exception's message.
The read-only tools are idempotent; ``propose_descriptor`` is not, since a proposal accepted or
rejected meanwhile is made again, and neither are ``count_cohort`` and ``run_analysis``, which
record new issuances every time (D300, D318).

**Resources** (D279): every descriptor is a resource, ``aibi://dataset/<id>@<n | sha256:hex |
draft>/<descriptor id>``, ``aibi://concept/<id>``, ``aibi://analysis/<id>@<version>`` (the
registry's entries, D316) and ``aibi://model/<id>``, read as its RFC 8785 JSON; the list names
each dataset's descriptor in its latest release, the concepts, the analyses and the model cards,
and the templates name the rest. A resource that cannot be read is a JSON-RPC error
(``RESOURCE_NOT_FOUND``, -32002; ``SERVER_ERROR``, -32000, for a ``LIMIT_EXCEEDED`` refusal: no
place freed, or the call ran past ``tool_seconds``; or ``INTERNAL_ERROR``) with its refusals as
data.
"""

import json
from collections.abc import AsyncGenerator, AsyncIterator, Callable, Iterable, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import Any, cast

import mcp.types as types
from mcp.server.lowlevel import Server
from mcp.server.lowlevel.helper_types import ReadResourceContents
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.exceptions import McpError
from mcp.shared.version import SUPPORTED_PROTOCOL_VERSIONS
from pydantic import AnyUrl, BaseModel, JsonValue, ValidationError
from starlette.requests import Request
from starlette.types import Message, Receive, Scope, Send

import aibi
from aibi.core.bodies import declared_length
from aibi.core.catalog.service import RESOURCE_TEMPLATES, refusals_of
from aibi.core.catalog.tools import BY_NAME, INSTRUCTIONS, TOOLS, Tool
from aibi.core.mcp.calls import Calls, failed
from aibi.core.schema.export import output_schema, request_schema
from aibi.core.schema.jsonio import JsonError, parse_json, pointer
from aibi.core.schema.limits import MAX_BODY_BYTES
from aibi.core.schema.operator import Refusals
from aibi.core.schema.output import Output, TextSegment, text
from aibi.core.schema.refusals import (
    SECRET_BLANK,
    Limit,
    Refusal,
    RefusalCode,
    blank_secrets,
    holds_secret,
    holds_token_of,
)
from aibi.core.store.store import StoreRefused

RESOURCE_NOT_FOUND = -32002
"""The JSON-RPC code of a resource that is not there (MCP)."""
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
SERVER_ERROR = -32000
"""A limit the server reached: no place for a call freed in time, or a call past ``tool_seconds``
(JSON-RPC's server errors; the SDKs name -32000 a closed connection, which a client that branches
on it retries, as it should a busy server)."""
JSON = "application/json"
INLINE_BYTES = 4 * 1024
"""Bodies of at most this many bytes are read on the event loop, not as a call (module
docstring)."""
MAX_ID = 1_024
"""The characters of a request's ``id``, which its answer repeats."""
ASKED = "aibi.asked"
"""The member of a request's ASGI scope that holds its ``_Asked``."""
REQUESTS = frozenset(
    {
        "initialize",
        "ping",
        "tools/list",
        "tools/call",
        "resources/list",
        "resources/templates/list",
        "resources/read",
    }
)
"""The requests the server answers."""
NOTIFICATIONS = frozenset(
    {
        "notifications/initialized",
        "notifications/cancelled",
        "notifications/progress",
        "notifications/roots/list_changed",
    }
)
"""The notifications the server takes."""


def _schema(found: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in found.items() if key != "$id"}


def _definition(tool: Tool) -> types.Tool:
    stem = tool.name.replace("_", "-")
    return types.Tool(
        name=tool.name,
        description=tool.description,
        inputSchema=_schema(request_schema(tool.request, f"tool.{stem}.request.schema.json")),
        outputSchema=_schema(output_schema(tool.output, f"tool.{stem}.output.schema.json")),
        annotations=types.ToolAnnotations(
            readOnlyHint=tool.read_only,
            destructiveHint=False,
            idempotentHint=tool.read_only,
            openWorldHint=False,
        ),
    )


def _refusals(refusals: Iterable[Refusal]) -> str:
    return Refusals(refusals=[blank_secrets(refusal) for refusal in refusals]).model_dump_json()


def _result(found: Output | list[Refusal]) -> types.CallToolResult:
    written = _refusals(found) if isinstance(found, list) else found.model_dump_json()
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=written)],
        structuredContent=cast(dict[str, Any], json.loads(written)),
        isError=isinstance(found, list),
    )


def _unknown_tool() -> Refusal:
    return Refusal(
        code=RefusalCode.NOT_FOUND,
        path=None,
        message=[text("No tool has that name; these are the tools")],
        alternatives=[text(tool.name) for tool in TOOLS],
    )


def _arguments(arguments: object) -> bytes | Refusal:
    try:
        return json.dumps(arguments, ensure_ascii=False, allow_nan=False).encode(
            "utf-8", "surrogatepass"
        )
    except (TypeError, ValueError):
        return Refusal(
            code=RefusalCode.INVALID_JSON,
            path=None,
            message=[text("The arguments are not JSON text carries unchanged")],
        )


def _error(refusals: Iterable[Refusal]) -> types.ErrorData:
    listed = [blank_secrets(refusal) for refusal in refusals]
    code = RESOURCE_NOT_FOUND
    if any(refusal.code == RefusalCode.INTERNAL_ERROR for refusal in listed):
        code = types.INTERNAL_ERROR
    elif any(refusal.code == RefusalCode.LIMIT_EXCEEDED for refusal in listed):
        # A busy server is not a missing resource: a client that read -32002 might not retry (#105).
        code = SERVER_ERROR
    written = cast(dict[str, Any], json.loads(Refusals(refusals=listed).model_dump_json()))
    message = " ".join(
        segment.text for segment in listed[0].message if isinstance(segment, TextSegment)
    )
    return types.ErrorData(code=code, message=message or "Refused", data=written)


def _message(id: types.RequestId, response: BaseModel | types.ErrorData) -> bytes:
    """The JSON-RPC message that answers the request ``id`` with ``response``, as the SDK writes
    it (``BaseSession._send_response``, then the transport's JSON response)."""
    answer: types.JSONRPCError | types.JSONRPCResponse
    if isinstance(response, types.ErrorData):
        answer = types.JSONRPCError(jsonrpc="2.0", id=id, error=response)
    else:
        result = response.model_dump(by_alias=True, mode="json", exclude_none=True)
        answer = types.JSONRPCResponse(jsonrpc="2.0", id=id, result=result)
    written = types.JSONRPCMessage(answer).model_dump_json(by_alias=True, exclude_none=True)
    return written.encode("utf-8")


def _opened(id: types.RequestId) -> bytes:
    """The start of the message that answers the request ``id``, up to its result."""
    return _message(id, types.EmptyResult()).removesuffix(b"{}}")


@dataclass
class _Asked:
    """A request as the transport read it, for the handler that answers it: the SDK, which is given
    a message of the transport's own (``_least``), hands over nothing of it. ``ends`` is when it
    must be answered, and ``answer`` the message written for it, by a worker thread or, for the
    tools' list, with the server, which the transport sends in place of the SDK's: ``None`` until
    the call has ended in time, and for a request the SDK answers itself."""

    client: str
    ends: float
    method: str
    id: types.RequestId
    params: Mapping[str, JsonValue]
    answer: bytes | None = None


def _asked(server: Server[Any, Any]) -> _Asked:
    """The request the server is answering, as the streamable HTTP transport gives the handlers
    its scope."""
    request = cast(Request, server.request_context.request)
    return cast(_Asked, request.scope[ASKED])


def mcp_server(calls: Calls) -> Server[Any, Any]:
    """The MCP server over ``calls``' catalogue (module docstring)."""
    server: Server[Any, Any] = Server("aibi", version=aibi.__version__, instructions=INSTRUCTIONS)
    definitions = [_definition(tool) for tool in TOOLS]
    listed = _message(0, types.ListToolsResult(tools=definitions)).removeprefix(_opened(0))

    @server.list_tools()
    async def list_tools() -> list[types.Tool]:
        asked = _asked(server)
        if asked.method != "tools/list":  # the SDK looks up the tool of a call
            return list(definitions)
        asked.answer = _opened(asked.id) + listed
        return []

    @server.call_tool(validate_input=False)
    async def call_tool(_name: str, _none: dict[str, Any]) -> types.CallToolResult:
        asked = _asked(server)
        tool = BY_NAME.get(cast(str, asked.params["name"]))
        if tool is None:
            return _result([_unknown_tool()])
        made = await calls.tool(
            tool,
            partial(_arguments, asked.params.get("arguments", {})),
            asked.client,
            lambda found: _message(asked.id, _result(found)),
            ends=asked.ends,
        )
        if isinstance(made, list):
            return _result(made)
        asked.answer = made
        return types.CallToolResult(content=[])

    async def resource(answer: Callable[[_Asked], BaseModel]) -> None:
        """Have ``answer`` made and written in a worker thread."""
        asked = _asked(server)
        made = await calls.run(
            lambda: _message(asked.id, answer(asked)), client=asked.client, ends=asked.ends
        )
        if isinstance(made, list):
            raise McpError(_error(made))
        asked.answer = made

    @server.list_resources()
    async def list_resources() -> list[types.Resource]:
        await resource(lambda _: _resources(calls))
        return []

    @server.list_resource_templates()
    async def list_resource_templates() -> list[types.ResourceTemplate]:
        return [
            types.ResourceTemplate(uriTemplate=template, name=name, mimeType=JSON)
            for template, name in RESOURCE_TEMPLATES
        ]

    @server.read_resource()
    async def read_resource(_uri: AnyUrl) -> Iterable[ReadResourceContents]:
        await resource(lambda asked: _read(calls, AnyUrl(cast(str, asked.params["uri"]))))
        return []

    return server


def _resources(calls: Calls) -> types.ListResourcesResult:
    return types.ListResourcesResult(
        resources=[
            types.Resource(uri=AnyUrl(uri), name=name, mimeType=JSON)
            for uri, name in calls.catalog.resources()
        ]
    )


def _read(calls: Calls, uri: AnyUrl) -> types.ReadResourceResult | types.ErrorData:
    try:
        found = calls.catalog.read_resource(str(uri))
    except Exception as error:
        refusals = refusals_of(error)
        if refusals is None:
            raise
        return _error(refusals)
    content = types.TextResourceContents(uri=uri, text=found, mimeType=JSON)
    return types.ReadResourceResult(contents=[content])


@dataclass(frozen=True)
class _Refused:
    """A message refused before the SDK is asked: its JSON-RPC error code, the ``id`` to answer
    with, the refusal, and the answer's status."""

    code: int
    id: int | str | None
    refusal: Refusal
    status: int = 400


def _rpc_error(code: int, refusal: Refusal, id: int | str | None = None) -> bytes:
    written = cast(
        dict[str, Any], json.loads(Refusals(refusals=[blank_secrets(refusal)]).model_dump_json())
    )
    error = {"code": code, "message": "The request is refused", "data": written}
    return json.dumps({"jsonrpc": "2.0", "id": id, "error": error}).encode("utf-8")


def _refusal(
    code: RefusalCode, path: str | None, message: str, *, available: Iterable[str] = ()
) -> Refusal:
    return Refusal(
        code=code,
        path=path,
        message=[text(message)],
        alternatives=[text(item) for item in available],
    )


def _secret(value: JsonValue, at: list[str | int], digest: bytes | None) -> str | None:
    """The pointer of the first string or member name in ``value`` that holds a secret."""

    def held(found: str) -> bool:
        return holds_secret(found) or (digest is not None and holds_token_of(found, digest))

    if isinstance(value, str):
        return pointer(at) if held(value) else None
    if isinstance(value, list):
        for index, member in enumerate(value):
            if (found := _secret(member, [*at, index], digest)) is not None:
                return found
    elif isinstance(value, dict):
        for key, member in value.items():
            if held(key):
                return pointer([*at, SECRET_BLANK])
            if (found := _secret(member, [*at, key], digest)) is not None:
                return found
    return None


_PARAMS: Mapping[str, tuple[tuple[str, type, bool], ...]] = {
    "initialize": (
        ("protocolVersion", str, True),
        ("capabilities", dict, True),
        ("clientInfo", dict, True),
    ),
    "tools/call": (("name", str, True), ("arguments", dict, False)),
    "resources/read": (("uri", str, True),),
    "tools/list": (("cursor", str, False),),
    "resources/list": (("cursor", str, False),),
    "resources/templates/list": (("cursor", str, False),),
}
"""The members of each method's ``params`` that the transport checks: name, type, required."""


def _envelope(
    value: JsonValue, digest: bytes | None, version: str | None = None
) -> _Refused | None:
    """The refusal of a message that is not one JSON-RPC request or notification this server
    takes, that holds a secret, or whose request says it speaks a ``version`` of the protocol that
    the server does not (module docstring)."""
    if not isinstance(value, dict):
        message = "A request body is one JSON-RPC message, an object"
        return _Refused(INVALID_REQUEST, None, _refusal(RefusalCode.WRONG_TYPE, "", message))
    secret = _secret(value, [], digest)
    if secret is not None:
        code = INVALID_PARAMS if secret.startswith("/params/") else INVALID_REQUEST
        message = "A message holds no token's or session handle's shape"
        return _Refused(code, None, _refusal(RefusalCode.INVALID_VALUE, secret, message))
    given = value.get("id")
    has_id = "id" in value
    id: int | str | None = None
    if isinstance(given, str) or (isinstance(given, int) and not isinstance(given, bool)):
        id = given
    if value.get("jsonrpc") != "2.0":
        message = 'A JSON-RPC message has "jsonrpc": "2.0"'
        return _Refused(
            INVALID_REQUEST, id, _refusal(RefusalCode.INVALID_VALUE, "/jsonrpc", message)
        )
    if has_id and id is None:
        message = "A request's id is an integer or a string"
        return _Refused(INVALID_REQUEST, None, _refusal(RefusalCode.WRONG_TYPE, "/id", message))
    if isinstance(id, str) and len(id) > MAX_ID:
        message = f"A request's id has at most {MAX_ID} characters"
        return _Refused(INVALID_REQUEST, None, _refusal(RefusalCode.INVALID_VALUE, "/id", message))
    method = value.get("method")
    if not isinstance(method, str):
        message = "The server takes requests and notifications, whose method is a string"
        return _Refused(INVALID_REQUEST, id, _refusal(RefusalCode.WRONG_TYPE, "/method", message))
    known = REQUESTS if has_id else NOTIFICATIONS
    if method not in known:
        message = "The server does not answer that method; these are the ones it answers"
        refusal = _refusal(RefusalCode.NOT_FOUND, "/method", message, available=sorted(known))
        return _Refused(METHOD_NOT_FOUND, id, refusal)
    params = value.get("params", {})
    if not isinstance(params, dict):
        message = "A message's params are an object"
        return _Refused(INVALID_PARAMS, id, _refusal(RefusalCode.WRONG_TYPE, "/params", message))
    for name, kind, required in _PARAMS.get(method, ()):
        at = f"/params/{name}"
        if name not in params:
            if required:
                message = f"The method's params have {name}"
                return _Refused(
                    INVALID_PARAMS, id, _refusal(RefusalCode.MISSING_MEMBER, at, message)
                )
            continue
        member = params[name]
        if not isinstance(member, kind):
            message = f"The method's {name} is {'a string' if kind is str else 'an object'}"
            return _Refused(INVALID_PARAMS, id, _refusal(RefusalCode.WRONG_TYPE, at, message))
    if method != "initialize" and version not in (None, *SUPPORTED_PROTOCOL_VERSIONS):
        message = (
            "The MCP-Protocol-Version header names a version of the protocol the server speaks"
        )
        refusal = _refusal(
            RefusalCode.INVALID_VALUE, None, message, available=SUPPORTED_PROTOCOL_VERSIONS
        )
        return _Refused(INVALID_REQUEST, id, refusal)
    if has_id and not _protocol(method, params):
        uri = method == "resources/read" and not _is_uri(params["uri"])
        at = "/params/uri" if uri else "/params"
        message = "The method's params are not what the protocol says they are"
        refusal = _refusal(RefusalCode.INVALID_VALUE, at, message)
        return _Refused(INVALID_PARAMS, id, refusal, status=200)
    return None


_MODELS: Mapping[str, type[BaseModel]] = {
    "initialize": types.InitializeRequest,
    "ping": types.PingRequest,
    "tools/list": types.ListToolsRequest,
    "tools/call": types.CallToolRequest,
    "resources/list": types.ListResourcesRequest,
    "resources/templates/list": types.ListResourceTemplatesRequest,
    "resources/read": types.ReadResourceRequest,
}
"""The SDK's model of each of ``REQUESTS``."""


def _protocol(method: str, params: dict[str, JsonValue]) -> bool:
    """Whether the params of a request are those of the SDK's model of its method. The SDK itself
    asks the union of every request it knows, which can take many times as long."""
    try:
        _MODELS[method].model_validate({"method": method, "params": params})
    except ValidationError:
        return False
    return True


def _is_uri(value: JsonValue) -> bool:
    try:
        AnyUrl(cast(str, value))
    except ValidationError:
        return False
    return True


_LEAST: Mapping[str, dict[str, JsonValue]] = {
    "initialize": {
        "protocolVersion": "",
        "capabilities": {},
        "clientInfo": {"name": "", "version": ""},
    },
    "tools/call": {"name": TOOLS[0].name},
    "resources/read": {"uri": "aibi://asked"},
    "notifications/cancelled": {},
    "notifications/progress": {"progressToken": 0, "progress": 0},
}
"""The least ``params`` the SDK's model takes of each method that must have some."""


def _least(value: dict[str, JsonValue]) -> bytes:
    """The message the SDK is given for one ``_envelope`` accepts: its method and its ``id``, and
    params of the server's own, but for a protocol version the SDK knows, which it answers with."""
    method = cast(str, value["method"])
    least: dict[str, JsonValue] = {"jsonrpc": "2.0", "method": method}
    if "id" in value:
        least["id"] = value["id"]
    if method in _LEAST:
        least["params"] = params = dict(_LEAST[method])
        if method == "initialize":
            asked = cast(dict[str, JsonValue], value["params"])["protocolVersion"]
            if asked in SUPPORTED_PROTOCOL_VERSIONS:
                params["protocolVersion"] = asked
    return json.dumps(least).encode("utf-8")


@dataclass(frozen=True)
class _Accepted:
    """A message the server answers: what the SDK is given for it (``_least``), and its own method,
    its ``id``, 0 for a notification, and its ``params``."""

    least: bytes
    method: str
    id: types.RequestId
    params: Mapping[str, JsonValue]


def _checked(body: bytes, digest: bytes | None, version: str | None) -> _Accepted | _Refused:
    """The message a body holds, or the refusal of one that is not one JSON-RPC message the loader
    and ``_envelope`` accept (D260, D278)."""
    try:
        value = parse_json(body)
    except JsonError as problem:
        limit = Limit(name=problem.limit[0], max=problem.limit[1]) if problem.limit else None
        refusal = Refusal(
            code=RefusalCode(problem.code),
            path=problem.pointer,
            message=[text(problem.message)],
            limit=limit,
        )
        return _Refused(PARSE_ERROR, None, refusal)
    refused = _envelope(value, digest, version)
    if refused is not None:
        return refused
    message = cast(dict[str, JsonValue], value)
    params = cast(dict[str, JsonValue], message.get("params", {}))
    id = cast(types.RequestId, message.get("id", 0))
    return _Accepted(_least(message), cast(str, message["method"]), id, params)


def _given(body: bytes, digest: bytes | None, version: str | None) -> _Accepted | tuple[int, bytes]:
    """The message a body holds, or the status and the JSON-RPC error that refuse it, written
    where it was read."""
    found = _checked(body, digest, version)
    if isinstance(found, _Accepted):
        return found
    return found.status, _rpc_error(found.code, found.refusal, found.id)


_HEAD: Mapping[str, Any] = {
    "path": "/mcp",
    "raw_path": b"/mcp",
    "query_string": b"",
    "headers": ((b"content-type", JSON.encode()), (b"accept", JSON.encode())),
}
"""The head of the request the SDK is given, in place of the client's."""


class McpTransport:
    """The ASGI application at ``/mcp`` (module docstring). ``lifespan`` runs the SDK's session
    manager, which the application's lifespan enters."""

    def __init__(self, calls: Calls, *, max_body_bytes: int = MAX_BODY_BYTES) -> None:
        self.calls = calls
        self.server = mcp_server(calls)
        self.max_body_bytes = max_body_bytes
        self._running: StreamableHTTPSessionManager | None = None

    @asynccontextmanager
    async def lifespan(self) -> AsyncGenerator[None]:
        if self._running is not None:
            yield
            return
        manager = StreamableHTTPSessionManager(
            app=self.server,
            json_response=True,
            stateless=True,
            security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=False),
            max_request_body_size=self.max_body_bytes,
        )
        async with manager.run():
            self._running = manager
            try:
                yield
            finally:
                self._running = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        manager = self._running
        if scope["type"] != "http":
            return
        if manager is None:
            await _answer(send, 503, _rpc_error(types.INTERNAL_ERROR, failed()))
            return
        media = _media(scope)
        if media is not None:
            await _answer(send, media[0], _rpc_error(INVALID_REQUEST, media[1]))
            return
        deadlines = self.calls.deadlines(declared_length(scope.get("headers", [])))
        try:
            body = await deadlines.read(_chunks(receive))
        except StoreRefused as slow:
            await _answer(send, 408, _rpc_error(INVALID_REQUEST, slow.refusal))
            return
        except _Gone:
            return
        ends = self.calls.ends()
        digest = self.calls.catalog.token_digest
        version = next(iter(_header(scope, b"mcp-protocol-version")), None)
        if len(body) <= INLINE_BYTES:
            found: _Accepted | tuple[int, bytes] | list[Refusal] = _given(body, digest, version)
        else:
            found = await self.calls.run(
                partial(_given, body, digest, version), client=_host(scope), ends=ends
            )
        if isinstance(found, list):
            failing = found[0].code == RefusalCode.INTERNAL_ERROR
            code = types.INTERNAL_ERROR if failing else SERVER_ERROR
            await _answer(send, 500 if failing else 503, _rpc_error(code, found[0]))
            return
        if isinstance(found, tuple):
            await _answer(send, *found)
            return
        asked = _Asked(_host(scope), ends, found.method, found.id, found.params)
        least = found.least
        sent = False

        async def replay() -> Message:
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": least, "more_body": False}

        given = {**scope, **_HEAD, ASKED: asked}
        await manager.handle_request(given, replay, _sending(asked, send))


def _sending(asked: _Asked, send: Send) -> Send:
    """``send``, with the answer a worker thread wrote, if one did, as the body of the SDK's
    response."""

    async def sending(message: Message) -> None:
        if asked.answer is not None and message["type"] == "http.response.start":
            length = (b"content-length", str(len(asked.answer)).encode())
            headers = cast(Sequence[tuple[bytes, bytes]], message.get("headers", ()))
            kept = [pair for pair in headers if pair[0].lower() != b"content-length"]
            message = {**message, "headers": [*kept, length]}
        elif asked.answer is not None and message["type"] == "http.response.body":
            message = {**message, "body": asked.answer}
        await send(message)

    return sending


class _Gone(Exception):  # noqa: N818 - the client left
    """The client left before its body arrived."""


async def _chunks(receive: Receive) -> AsyncIterator[bytes]:
    while True:
        message = await receive()
        if message["type"] == "http.disconnect":
            raise _Gone
        yield cast(bytes, message.get("body", b""))
        if not message.get("more_body", False):
            return


def _host(scope: Scope) -> str:
    """The address of the connection's client, ``""`` without one."""
    client = cast(object, scope.get("client"))
    if isinstance(client, tuple | list) and client:
        host = cast(Sequence[object], client)[0]
        return host if isinstance(host, str) else ""
    return ""


def _header(scope: Scope, name: bytes) -> list[str]:
    return [v.decode("latin-1") for n, v in scope.get("headers", []) if n == name]


def _media(scope: Scope) -> tuple[int, Refusal] | None:
    """The status and refusal of a request whose body is not JSON, or whose client does not
    accept JSON, which the SDK would answer in its own words."""
    given = _header(scope, b"content-type")
    if len(given) != 1 or given[0].split(";", 1)[0].strip().lower() != JSON:
        message = "A JSON-RPC message is JSON: Content-Type: application/json"
        return 415, Refusal(
            code=RefusalCode.UNSUPPORTED_MEDIA_TYPE, path=None, message=[text(message)]
        )
    accepted = [
        part.split(";", 1)[0].strip() for part in ",".join(_header(scope, b"accept")).split(",")
    ]
    if not any(part.startswith(JSON) for part in accepted):
        message = "The transport answers in JSON: Accept: application/json"
        return 406, Refusal(code=RefusalCode.INVALID_VALUE, path=None, message=[text(message)])
    return None


async def _answer(send: Send, status: int, body: bytes) -> None:
    headers = [(b"content-type", JSON.encode()), (b"content-length", str(len(body)).encode())]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


__all__ = [
    "ASKED",
    "INLINE_BYTES",
    "INVALID_PARAMS",
    "INVALID_REQUEST",
    "MAX_ID",
    "METHOD_NOT_FOUND",
    "NOTIFICATIONS",
    "PARSE_ERROR",
    "REQUESTS",
    "RESOURCE_NOT_FOUND",
    "SERVER_ERROR",
    "McpTransport",
    "mcp_server",
]
