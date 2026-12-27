"""The event loop, which every request shares, reads, logs and writes nothing whose size a request
without a token can choose (SPEC D478): over MCP, over HTTP, at the pages and at every other route.

A spy counts the characters that are parsed as JSON, validated, blanked, dumped, made a response of
or logged at any level, by whether on the loop. What is asked is enumerated: each method that the
transport takes, with each member of a message made large in turn (those of JSON-RPC, those of the
params that the SDK's models name, and one that neither names) by each kind of value; and each route
of the application, the web bundle's among them, with its path, its query, each header that the
server reads and its body made large, without a token. Each is held to what the least request of its
method, or of its route, costs, and each method's least request to a bound of its own. Nothing is
timed.

It does not see what is done on the loop in other ways. The head of a request, which is read there,
is bounded by the HTTP server (``tests/core/api/test_turns.py``)."""

import asyncio
import itertools
import json
import logging
import shutil
import typing
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path
from typing import Any

import anyio
import httpx
import mcp.types as types
import pytest
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.routing import iter_route_contexts
from mcp import ClientSession, McpError
from mcp.client.streamable_http import streamable_http_client
from mcp.server.lowlevel import Server
from mcp.server.lowlevel.helper_types import ReadResourceContents
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from pydantic import AnyUrl, BaseModel
from starlette._utils import is_async_callable
from starlette.exceptions import HTTPException, WebSocketException
from starlette.responses import Response
from starlette.testclient import TestClient

from aibi.core.api import logs
from aibi.core.api.app import create_app
from aibi.core.api.bundle import load_bundle
from aibi.core.api.logs import ACCESS, WithoutSecrets
from aibi.core.api.protection import Policy
from aibi.core.catalog.service import refusals_of
from aibi.core.importers.errors import ImportRefused
from aibi.core.mcp import server as transport
from aibi.core.operator.auth import blank_path
from aibi.core.schema import refusals
from aibi.core.schema.catalog import CatalogHits
from aibi.core.schema.output import data
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.store.build import BuildRefused
from aibi.core.store.carry import CarryRefused
from aibi.core.store.edits import EditRefused
from aibi.core.store.store import StoreRefused

Served = Any
BUNDLE = Path(__file__).resolve().parents[1] / "api" / "fixtures" / "vite8"
LARGE = 40_000
"""The characters of the member made large, so that a part of it left on the loop is seen."""
LITTLE = 4 * transport.INLINE_BYTES
"""The characters the loop may take for the least request of a method, and more than those for a
larger one: an ``id`` and a refusal of the server's words, each counted at each step."""
JSON_HEADERS = {"Content-Type": "application/json", "Accept": "application/json"}


def on_the_loop() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


@pytest.fixture
def worked(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[bool, int]]:
    """The characters of the module docstring, by whether on the loop."""
    count = {True: 0, False: 0}

    def told(size: int) -> None:
        count[on_the_loop()] += size

    def spied(owner: Any, name: str, size: Callable[..., int]) -> None:
        real = getattr(owner, name)

        def spy(*given: Any, **named: Any) -> Any:
            found = real(*given, **named)
            told(size(found, *given))
            return found

        monkeypatch.setattr(owner, name, spy)

    loads = json.loads

    def loaded(text: str | bytes, **named: Any) -> Any:
        told(len(text))
        return loads(text, **named)

    monkeypatch.setattr(json, "loads", loaded)
    spied(json, "dumps", lambda found, *_: len(found))
    spied(refusals, "blank", lambda found, value: len(value))
    spied(BaseModel, "model_dump_json", lambda found, *_: len(found))
    spied(BaseModel, "model_dump", lambda found, *_: len(str(found)))
    spied(Response, "__init__", lambda found, response, *_: len(response.body))
    validate = BaseModel.model_validate.__func__  # type: ignore[attr-defined]

    def validated(cls: type[BaseModel], value: Any, *given: Any, **named: Any) -> Any:
        told(len(str(value)))
        return validate(cls, value, *given, **named)

    monkeypatch.setattr(BaseModel, "model_validate", classmethod(validated))
    make = logging.getLogRecordFactory()

    def made(*given: Any, **named: Any) -> logging.LogRecord:
        record = make(*given, **named)
        told(len(record.getMessage()) + len(str(record.exc_info)))
        return record

    logging.setLogRecordFactory(made)
    root = logging.getLogger()
    level = root.level
    root.setLevel(logging.DEBUG)
    yield count
    root.setLevel(level)
    logging.setLogRecordFactory(make)


def loop_s(worked: dict[bool, int], ask: Callable[[], Any]) -> int:
    worked.update({True: 0, False: 0})
    ask()
    return worked[True]


# --- The messages ---------------------------------------------------------------------------------

METHODS = sorted(transport.REQUESTS | transport.NOTIFICATIONS)
MODELS = {
    typing.get_args(model.model_fields["method"].annotation)[0]: model
    for union in (types.ClientRequestType, types.ClientNotificationType)
    for model in typing.get_args(union)
}
"""The SDK's own model of each method a client sends."""
VALUES: dict[str, Any] = {
    "a text": "x" * LARGE,
    "secrets' starts": "aibi_%" * (LARGE // 6),
    "wrong items": ["orchid"] * (LARGE // 8),
    "members": {f"{n}": "%" for n in range(LARGE // 10)},
    "a uri": "aibi://" + "x" * LARGE,
    "a member's name": {"x" * LARGE: 1},
}


def least(method: str) -> dict[str, Any]:
    params = {
        "initialize": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "c", "version": "1"},
        },
        "tools/call": {"name": "list_leaf_kinds", "arguments": {}},
        "resources/read": {"uri": "aibi://concept/x"},
        "notifications/progress": {"progressToken": 1, "progress": 1},
    }.get(method, {})
    message = {"jsonrpc": "2.0", "method": method, "params": params}
    return message if method in transport.NOTIFICATIONS else {**message, "id": 1}


def members_of(method: str) -> list[str]:
    params = MODELS[method].model_fields["params"].annotation
    found = {
        field.alias or name
        for model in (params, *typing.get_args(params))
        for name, field in getattr(model, "model_fields", {}).items()
    }
    assert found >= {"_meta"}
    return sorted(found | {"name", "other"})  # one that another method has, and one that none has


def larger(method: str) -> Iterator[dict[str, Any]]:
    message = least(method)
    for value in VALUES.values():
        for member in ("jsonrpc", "id", "method", "params", "result", "error", "other"):
            yield {**message, member: value}
        for member in members_of(method):
            yield {**message, "params": {**message["params"], member: value}}
        if method == "initialize":
            for member in ("name", "icons", "other"):
                client = {**message["params"]["clientInfo"], member: value}
                yield {**message, "params": {**message["params"], "clientInfo": client}}
        # What JSON-RPC takes as an answer, whatever its method.
        yield {**message, "result": {"a": value}}
        yield {**message, "error": {"code": 1, "message": "no", "data": value}}


@pytest.mark.parametrize("method", METHODS)
def test_no_member_of_a_message_is_worked_on_by_the_loop(
    served: Served, worked: dict[bool, int], method: str
) -> None:
    def posting(body: bytes) -> Callable[[], Any]:
        return lambda: served.client.post("/mcp", content=body, headers=JSON_HEADERS)

    posting(json.dumps(least(method)).encode())()
    held = loop_s(worked, posting(json.dumps(least(method)).encode()))
    assert held <= LITTLE  # the tools' list too, which is written once, with the server
    asked = 0
    for message in larger(method):
        said = json.dumps(message)
        # An ``id`` in the other form of a number that the reader takes as the same integer.
        bodies = [said, said.replace('"id": 1', '"id": 1.0')] if '"other": "x' in said else [said]
        for body in bodies:
            on = loop_s(worked, posting(body.encode()))
            assert on <= held + LITTLE, (body[:200], on, held)
            assert worked[False] >= len(body)
            asked += 1
    assert asked >= len(VALUES) * 9


@pytest.mark.parametrize(
    "body",
    [
        '{"a": "' + "x" * LARGE,
        '{"' + "x" * LARGE + '": 1, "' + "x" * LARGE + '": 1}',
        "[" * LARGE,
        "1" * LARGE,
        '["' + "x" * LARGE + '"]',
        '"' + "x" * LARGE + '"',
        '{"' + "% " * 8_000 + '": {"a": 1, "a": 2}, "b": "' + "x" * LARGE + '"}',
    ],
    ids=["unended", "a member twice", "nested", "a number", "a batch", "a text", "a long place"],
)
def test_no_body_that_is_not_a_message_is_worked_on_by_the_loop(
    served: Served, worked: dict[bool, int], body: str
) -> None:
    def post() -> None:
        answered = served.client.post("/mcp", content=body.encode(), headers=JSON_HEADERS)
        assert answered.status_code == 400

    assert loop_s(worked, post) <= 1_000  # its refusal is written where it was read
    assert worked[False] >= LARGE


# --- The answers ----------------------------------------------------------------------------------

SAID = "% " * 1_000
MANY = [
    Refusal(code=RefusalCode.INVALID_VALUE, path=f"/{SAID}{n}", message=[data("% " * 100)] * 9)
    for n in range(80)
]
CAVEAT = {"code": "SMALL_N", "severity": "warn", "message": [{"data": "% " * 100}], "affects": []}
HITS = CatalogHits.model_validate(
    {"hits": [], "total": 0, "next_offset": None, "caveats": [CAVEAT] * 1_200}
)


def raising(*_: Any) -> Any:
    raise EditRefused(MANY)


ANSWERS: dict[str, tuple[str, Callable[..., Any], Callable[[Served], Any]]] = {
    "a tool's answer over HTTP": (
        "search_catalog",
        lambda *_: HITS,
        lambda served: served.api("search_catalog", {}),
    ),
    "a tool's refusals over HTTP": (
        "search_catalog",
        raising,
        lambda served: served.api("search_catalog", {}),
    ),
    "a tool's answer over MCP": (
        "search_catalog",
        lambda *_: HITS,
        lambda served: served.rpc("tools/call", {"name": "search_catalog", "arguments": {}}),
    ),
    "a tool's refusals over MCP": (
        "search_catalog",
        raising,
        lambda served: served.rpc("tools/call", {"name": "search_catalog", "arguments": {}}),
    ),
    "a page's refusals": ("search_catalog", raising, lambda served: served.client.get("/")),
    "the list of resources": (
        "resources",
        lambda *_: [(f"aibi://concept/{n}", SAID) for n in range(200)],
        lambda served: served.rpc("resources/list"),
    ),
    "a resource": (
        "read_resource",
        lambda *_: SAID * 200,
        lambda served: served.rpc("resources/read", {"uri": "aibi://concept/x"}),
    ),
    "a resource's refusals": (
        "read_resource",
        raising,
        lambda served: served.rpc("resources/read", {"uri": "aibi://concept/x"}),
    ),
}


@pytest.mark.parametrize("name", ANSWERS)
def test_no_answer_and_no_refusals_are_written_by_the_loop(
    served: Served, worked: dict[bool, int], monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    assert refusals_of(EditRefused(MANY)) is not None
    method, answer, ask = ANSWERS[name]
    monkeypatch.setattr(type(served.calls.catalog), method, answer)
    answered: list[httpx.Response] = []
    assert loop_s(worked, lambda: answered.append(ask(served))) <= LITTLE
    refused = "refusals" in name and "MCP" not in name and "resource" not in name
    assert answered[0].status_code == (422 if refused else 200)
    assert worked[False] >= LARGE


def test_the_arguments_of_a_tool_are_not_worked_on_by_the_loop(
    served: Served, worked: dict[bool, int]
) -> None:
    """Nor their refusals, which name each member that the tool does not take."""
    unknown = {f"{SAID[:1_000]}{n}": 1 for n in range(200)}
    for body in (unknown, *({"text": value, "other": value} for value in VALUES.values())):
        # Every tool, and every other route, is given large bodies below.
        assert loop_s(worked, lambda body=body: served.api("count_cohort", body)) <= LITTLE
        assert worked[False] >= LARGE
        given = {"name": "count_cohort", "arguments": body}
        assert loop_s(worked, lambda given=given: served.rpc("tools/call", given)) <= LITTLE
        assert worked[False] >= LARGE


HANDLERS = {
    *(StoreRefused, ImportRefused, EditRefused, BuildRefused, CarryRefused),
    *(RequestValidationError, HTTPException, Exception),
}
"""What the application answers itself, whichever route raised it."""


def test_every_handler_of_an_error_is_run_in_a_thread(served: Served) -> None:
    handlers = dict(served.app.exception_handlers)
    # The framework's own, which closes a WebSocket: the server serves none.
    del handlers[next(kind for kind in handlers if kind.__name__.startswith("WebSocketRequest"))]
    assert handlers.keys() - {WebSocketException} == HANDLERS
    for kind, handler in handlers.items():
        assert not is_async_callable(handler), kind


# --- The heads ------------------------------------------------------------------------------------

HEAD = 40_000
"""More than the HTTP server takes of a request's head, so that a part of it left on the loop is
seen."""
HEADERS = (
    *("accept", "authorization", "content-type", "cookie", "aibi-operator", "aibi-csrf"),
    "aibi-attempt",
    *("mcp-protocol-version", "mcp-session-id", "origin", "sec-fetch-site", "user-agent", "x"),
)


@pytest.fixture
def bundled(served: Served, tmp_path: Path) -> FastAPI:
    """The application that serves the web bundle in the catalogue page's place."""
    held = tmp_path / "bundle"
    shutil.copytree(BUNDLE, held)
    for found in (held, *held.rglob("*")):  # modes that the loader takes, whatever the checkout's
        found.chmod(0o755 if found.is_dir() else 0o644)
    policy = Policy.of(served.config, csrf_key=b"k" * 32)
    return create_app(policy, served.services, tools=served.calls, bundle=load_bundle(held))


def paths(app: FastAPI) -> set[tuple[str, str]]:
    """Each method and path of the application's routes, a parameter as one word, and a path that
    it has none for."""
    found = {("GET", "/nothing")}
    for route in iter_route_contexts(app.routes):
        assert route.path is not None
        for method in route.methods or ("GET",):
            found.add((method, route.path.replace("{", "").replace("}", "")))
    assert {path for _, path in found} >= {"/", "/mcp", "/api/health", "/datasets/dataset"}
    return found


def test_no_head_of_a_request_is_worked_on_by_the_loop(
    served: Served, bundled: FastAPI, worked: dict[bool, int]
) -> None:
    large = "/%25%x" * (HEAD // 6)
    own = {route for route in paths(bundled) if route[1].startswith(("/assets", "/curate", "/d"))}
    assert len(own) == 3
    asked = [(served.app, paths(served.app)), (bundled, {("GET", "/"), *own})]
    for app, routes in asked:
        client = TestClient(app, base_url="http://127.0.0.1:8000", follow_redirects=False)
        for method, path in sorted(routes):

            def ask(
                path: str = path,
                headers: Mapping[str, str] | None = None,
                client: TestClient = client,
                method: str = method,
            ) -> Callable[[], Any]:
                return lambda: client.request(method, path, headers=headers)

            held = loop_s(worked, ask())
            for form in (path + large, f"{path}?a={large}"):
                assert loop_s(worked, ask(form)) <= held + LITTLE, (method, form[:80])
            # The operator's routes are refused alike, before one is chosen.
            alike = path.startswith("/operator/") and path != "/operator/datasets"
            for name in ("authorization",) if alike else HEADERS:
                on = loop_s(worked, ask(headers={name: "aibi_, " * (HEAD // 7)}))
                assert on <= held + LITTLE, (method, path, name)


@pytest.mark.parametrize("header", ["mcp-protocol-version", "mcp-session-id", "accept", "x"])
def test_no_header_of_a_message_that_is_answered_is_worked_on_by_the_loop(
    served: Served, worked: dict[bool, int], header: str
) -> None:
    """Those of the request that is a message, which the test above does not send."""
    body = json.dumps(least("ping"))

    def post(**named: str) -> Callable[[], Any]:
        given = {**JSON_HEADERS, **named}
        return lambda: served.client.post("/mcp", content=body, headers=given)

    held = loop_s(worked, post())
    large = f"{JSON_HEADERS['Accept']}, {'%, ' * HEAD}"
    assert loop_s(worked, post(**{header: large})) <= held + LITTLE


BODIES = (
    {"a": "x" * LARGE},
    {f"{n}" + "%" * 90: 1 for n in range(LARGE // 90)},
    ["orchid"] * (LARGE // 8),
)


def test_no_body_that_a_route_takes_is_worked_on_by_the_loop(
    served: Served, worked: dict[bool, int]
) -> None:
    """Whatever the route makes of it. The operator's routes ask for the token before they read a
    body, and are asked without; the web bundle's take none."""
    taken: set[str] = set()
    for method, path in sorted(paths(served.app)):
        if method not in ("POST", "PUT", "PATCH", "DELETE"):
            continue

        def ask(body: Any, method: str = method, path: str = path) -> Callable[[], Any]:
            said = json.dumps(body)
            return lambda: served.client.request(method, path, content=said, headers=JSON_HEADERS)

        least = loop_s(worked, ask({}))
        for body in BODIES:
            on = loop_s(worked, ask(body))
            assert on <= least + LITTLE, (method, path, str(body)[:40], on, least)
            if worked[False] >= LARGE:
                taken.add(path)
    assert taken == {"/mcp", *(f"/api/tools/{name}" for name in transport.BY_NAME)}


# --- The log --------------------------------------------------------------------------------------

RANDOM = "Zq9-w_Xk7Vb3" * 4
SECRETS = ("aibi_" + RANDOM[:43], "ses_" + RANDOM[:43])


def filtered(record: logging.LogRecord) -> str:
    assert WithoutSecrets().filter(record)
    return logging.Formatter().format(record)


def access(path: str, client: str = "127.0.0.1:1", method: str = "GET") -> logging.LogRecord:
    given = (client, method, path, "1.1", 404)
    return logging.LogRecord(ACCESS, logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', given, None)


def plain(said: str, error: Exception | None = None, stack: str | None = None) -> logging.LogRecord:
    info = None if error is None else (type(error), error, None)
    return logging.LogRecord("aibi", logging.ERROR, "", 0, said, None, info, sinfo=stack)


LINES: dict[str, Callable[[str], logging.LogRecord]] = {
    "a path": lambda said: access(said),
    "a method": lambda said: access("/", method=said),
    "a client": lambda said: access("/", client=said),
    "a message": lambda said: plain(said),
    "an exception": lambda said: plain("failed", ValueError(said)),
    "a stack": lambda said: plain("failed", stack=said),
}
ACCESS_LINES = ("a path", "a method", "a client")


KEPT = 16_384
"""The characters of a text that are logged, written here and not read from the module."""


@pytest.mark.parametrize("line", LINES)
@pytest.mark.parametrize("each", ["/", "x", "/%25", "x ", "\n"])
def test_a_line_of_the_log_is_cut_before_it_is_blanked(
    monkeypatch: pytest.MonkeyPatch, line: str, each: str
) -> None:
    blanked: list[int] = []

    def spy(path: str) -> str:
        blanked.append(len(path))
        return blank_path(path)

    monkeypatch.setattr(logs, "blank_path", spy)
    written = filtered(LINES[line]("/first" + each * 100_000 + "/last"))
    assert len(written) <= KEPT + 200
    # An access line is read once more, whole, before it is let through.
    assert sum(blanked) <= (2 if line in ACCESS_LINES else 1) * (KEPT + 200)
    assert "[cut]" in written
    if each != "x":
        assert "/first" in written
        assert "/last" in written


def test_a_path_is_logged_without_its_query_wherever_it_is_cut() -> None:
    for before in (1, KEPT // 2 - 3, KEPT, 3 * KEPT):
        said = "/ab" * (before // 3) + "/end?" + "asked/" * KEPT
        for written in (filtered(access(said)), logs.logged_path(said)):
            assert "asked" not in written
            assert "/end" in written


def test_the_error_of_a_request_is_logged_with_its_path_cut(
    served: Served, caplog: pytest.LogCaptureFixture
) -> None:
    """Before its line is made of it, which is then cut as every line is."""

    async def failing(*_: Any) -> None:
        raise RuntimeError("no")

    given: list[Any] = []
    make = logging.getLogRecordFactory()

    def made(*args: Any, **named: Any) -> logging.LogRecord:
        record = make(*args, **named)
        given.append((record.msg, record.args))
        return record

    policy = Policy.of(served.config, csrf_key=b"k" * 32)
    app = create_app(policy, served.services, tools=served.calls, mounts={"/broken": failing})
    client = TestClient(app, base_url="http://127.0.0.1:8000")
    logging.setLogRecordFactory(made)
    try:
        assert client.get("/broken/first/" + "a" * 3 * KEPT).status_code == 500
    finally:
        logging.setLogRecordFactory(make)
    [(_, path)] = [args for said, args in given if said == "An error answering %s %s"]
    assert len(path) <= KEPT + 200
    [line] = [r.getMessage() for r in caplog.records if "An error answering" in r.getMessage()]
    assert line.startswith("An error answering GET /broken/first/")
    assert "[cut]" in line


@pytest.mark.parametrize("secret", SECRETS)
@pytest.mark.parametrize("written", ["as it is", "encoded", "encoded twice"])
def test_no_part_of_a_secret_that_a_cut_falls_in_is_logged(secret: str, written: str) -> None:
    """At each place of the secret about each of the two cuts of a path and of a message, and at
    some of them for the other texts of a line, which are cut as a message is."""
    if written != "as it is":
        percent = "%" if written == "encoded" else "%25"
        secret = "".join(f"{percent}{ord(one):02X}" for one in secret)
    parts = {secret[at : at + 10] for at in range(len(secret) - 9)}
    half = KEPT // 2
    pads = ("/ab" * KEPT, "z" * KEPT * 3)
    step = 7 if written != "as it is" else 1 if secret.startswith("ses_") else 4
    for line, each in LINES.items():
        every = step if line in ("a path", "a message") else 5 * step
        for at in range(-len(secret) - 2, 3, every):
            for before, after in ((half + at, KEPT), (KEPT, half - len(secret) - at)):
                for start, end, pad in itertools.product("/z", "/z", pads):
                    said = pad[: before - 1] + start + secret + end + pad[: after - 1]
                    found = filtered(each(said))
                    assert not [part for part in parts if part in found], (line, at, before, start)


# --- The protocol ---------------------------------------------------------------------------------


def test_what_the_worker_writes_is_what_the_sdk_writes_of_the_same_answer(
    served: Served, orchard: Callable[..., dict[str, bytes]]
) -> None:
    """Byte for byte, by a server of the SDK's whose handlers give it the whole answer."""
    served.import_("orchard", orchard())
    calls = served.calls
    server: Server[Any, Any] = Server("aibi")

    @server.call_tool(validate_input=False)
    async def call_tool(name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        tool = transport.BY_NAME[name]
        body = json.dumps(arguments).encode()
        found: Any = await calls.tool(tool, body, "", transport._result)
        return found

    @server.list_tools()
    async def list_tools() -> list[types.Tool]:
        return [transport._definition(tool) for tool in transport.TOOLS]

    @server.list_resources()
    async def list_resources() -> list[types.Resource]:
        return transport._resources(calls).resources

    @server.read_resource()
    async def read_resource(uri: AnyUrl) -> Iterable[ReadResourceContents]:
        found = transport._read(calls, uri)
        if isinstance(found, types.ErrorData):
            raise McpError(found)
        [content] = found.contents
        assert isinstance(content, types.TextResourceContents)
        return [ReadResourceContents(content=content.text, mime_type=content.mimeType)]

    manager = StreamableHTTPSessionManager(app=server, json_response=True, stateless=True)
    called: Any = {"name": "describe_dataset", "arguments": {"dataset": "orchard"}}
    escaped = "".join(map(chr, [*range(0x120), 0x2028, 0xFFFD, 0x1F600]))
    ids: list[int | str] = [0, -1, 2**53 - 1, "", "7", "\0", escaped, "}{" * 512]
    asked: list[tuple[str, Any]] = [
        ("tools/list", {"cursor": "x", "name": "describe_dataset"}),
        ("tools/call", called),  # which looks up the tool in the list
        ("tools/list", {}),
        ("tools/call", called),
        ("tools/call", {"name": "describe_dataset", "arguments": {"dataset": "nowhere"}}),
        ("tools/call", {"name": "search_catalog", "arguments": {"no": None}}),
        ("resources/read", {"uri": "aibi://dataset/orchard@1/trees"}),
        ("resources/read", {"uri": "AIBI://dataset/orchard@1/nothing"}),
        ("resources/list", {}),
    ]
    requests = [
        *((id, "tools/list", {}) for id in ids),
        *((7, method, params) for method, params in asked),
    ]

    async def theirs() -> list[Any]:
        async with (
            manager.run(),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(manager.handle_request),
                base_url="http://127.0.0.1:8000",
            ) as client,
        ):
            return [
                await client.post(
                    "/mcp",
                    json={"jsonrpc": "2.0", "id": id, "method": method, "params": params},
                    headers=JSON_HEADERS,
                )
                for id, method, params in requests
            ]

    for (id, method, params), other in zip(requests, anyio.run(theirs), strict=True):
        ours = served.rpc(method, params, id=id)
        assert ours.status_code == other.status_code == 200, (id, method, ours.text[:300])
        same = ours.content == other.content
        assert same, (id, method, params, ours.text[:300], other.text[:300])
        for name in ("content-type", "content-length"):
            assert ours.headers[name] == other.headers[name]


@pytest.mark.filterwarnings("ignore:Pydantic serializer warnings")  # of the client's own
def test_the_sdk_s_client_goes_on_after_a_refusal(live: Any) -> None:
    """After each kind of answer it may get, a message its own models would not send among them."""
    bad = types.ReadResourceRequest.model_construct(
        method="resources/read",
        params=types.ReadResourceRequestParams.model_construct(uri="x"),  # type: ignore[arg-type]
    )
    wrong = types.ProgressNotification.model_construct(
        method="notifications/progress",
        params=types.ProgressNotificationParams.model_construct(progressToken=1, progress="x"),
    )

    async def main() -> list[int]:
        codes: list[int] = []
        async with (
            streamable_http_client(f"{live.url}/mcp") as (read, write, _),
            ClientSession(read, write) as session,
        ):
            with anyio.fail_after(30):
                await session.initialize()
                for request in (
                    lambda: session.read_resource(AnyUrl("aibi://concept/x")),
                    lambda: session.send_request(
                        types.ClientRequest.model_construct(root=bad), types.ReadResourceResult
                    ),
                ):
                    with pytest.raises(McpError) as refused:
                        await request()
                    codes.append(refused.value.error.code)
                    await session.send_ping()
                await session.send_notification(
                    types.ClientNotification.model_construct(root=wrong)
                )
                assert (await session.call_tool("nothing", {})).isError
                assert not (await session.call_tool("search_catalog", {})).isError
        return codes

    assert anyio.run(main) == [-32002, -32602]
