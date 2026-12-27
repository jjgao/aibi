"""Turns at the HTTP parser (SPEC D254, D478): in one turn of the event loop the parsers of a
server's connections are given a bounded part of what was read, whatever it is made of, and what
the application gets and what the client is answered are what uvicorn's own protocol gives.

The protocol is the real one, over a transport that the test plays, on asyncio's own loop, whose
turns are told apart and what the parsers did in each counted, so nothing is timed. The
oracle is ``H11Protocol`` given the same reads: it works through each at once, in order."""

import asyncio
import random
from typing import Any, NamedTuple

import h11
import pytest
import uvicorn
from uvicorn.protocols.http.h11_impl import H11Protocol
from uvicorn.server import ServerState

from aibi.core.api.connections import GuardedProtocol, guarded_protocol

TURN = 2_048
"""The bytes a turn gives, written here and not read from the module."""
READ = 256 * 1024
"""What asyncio reads of a socket at once."""
SHORTEST_EVENT = 6
"""The bytes of the shortest thing the parser makes an event of: a chunk of one byte."""


class Turn(NamedTuple):
    given: int
    pieces: int
    events: int


class Counting(asyncio.SelectorEventLoop):
    """Counts what the parsers did in each of its turns."""

    def __init__(self) -> None:
        super().__init__()
        self.now = {"given": 0, "pieces": 0, "events": 0}
        self.turns: list[Turn] = []

    def _run_once(self) -> None:
        self.now.update(given=0, pieces=0, events=0)
        super()._run_once()  # type: ignore[misc]
        self.turns.append(Turn(**self.now))


class Ends(asyncio.Transport):
    """The transport of a client that sends these reads, each once the last was taken."""

    def __init__(self, reads: list[bytes]) -> None:
        super().__init__()
        self.reads = list(reads)
        self.reading = True
        self.closing = False
        self.written = b""

    def get_extra_info(self, name: str, default: Any = None) -> Any:
        return {"peername": ("127.0.0.1", 5), "sockname": ("127.0.0.1", 8)}.get(name, default)

    def is_closing(self) -> bool:
        return self.closing

    def close(self) -> None:
        self.closing = True

    abort = close

    def get_write_buffer_size(self) -> int:
        return 0

    def write(self, data: bytes | bytearray | memoryview) -> None:
        if not self.closing:
            self.written += bytes(data)

    def pause_reading(self) -> None:
        self.reading = False

    def resume_reading(self) -> None:
        self.reading = True


async def echo(scope: Any, receive: Any, send: Any) -> None:
    """Answers with what it was asked: the path and the whole body; at ``/early`` before it has
    read any of it, and at ``/slow`` some turns later."""
    found = b""
    for _ in range(30 if scope["path"] == "/slow" else 0):
        await asyncio.sleep(0)
    more = scope["path"] != "/early"
    while more:
        message = await receive()
        if message["type"] == "http.disconnect":
            return
        found += message["body"]
        more = message["more_body"]
    said = f"{scope['method']} {scope['path']} {found.hex()[:40]} {len(found)};".encode()
    length = [(b"content-length", str(len(said)).encode())]
    await send({"type": "http.response.start", "status": 200, "headers": length})
    await send({"type": "http.response.body", "body": said})


def played(
    monkeypatch: pytest.MonkeyPatch,
    protocol: type[H11Protocol],
    clients: list[list[bytes]],
    app: Any = echo,
) -> tuple[list[bytes], list[Turn], list[bool]]:
    """What each client was sent, what each turn did, and whether each client's reads were taken."""
    loop = Counting()
    now = loop.now
    config = uvicorn.Config(app, http=protocol, log_config=None, access_log=False)
    config.server_header = False
    config.date_header = False
    state = ServerState()
    give, next_event = h11.Connection.receive_data, h11.Connection.next_event

    def giving(self: h11.Connection, data: bytes) -> None:
        now["given"] += len(data)
        now["pieces"] += 1
        give(self, data)

    def reading(self: h11.Connection) -> Any:
        event = next_event(self)
        now["events"] += event not in (h11.NEED_DATA, h11.PAUSED)
        return event

    opened: list[tuple[H11Protocol, Ends]] = []

    async def main() -> None:
        for reads in clients:
            made = protocol(config=config, server_state=state, app_state={}, _loop=loop)
            opened.append((made, Ends(reads)))
            made.connection_made(opened[-1][1])
        quiet = 0
        while quiet < 40:
            asked = False
            # As the selector does: each socket that is ready and read, once a turn.
            for made, transport in opened:
                if transport.reads and transport.reading and not transport.closing:
                    asked = True
                    try:
                        made.data_received(transport.reads.pop(0))
                    except Exception:
                        transport.abort()
            await asyncio.sleep(0)
            for made, transport in opened:
                # What waits is bounded by one read: no more is read while some of it is left, or
                # while uvicorn asked for none.
                if isinstance(made, GuardedProtocol) and not transport.closing:
                    waits = bool(made._unparsed) or made.flow.read_paused
                    assert not (waits and transport.reading)
            quiet = 0 if asked or any(loop.turns[-1]) else quiet + 1
        for made, transport in opened:
            transport.closing = True
            made.connection_lost(None)
        for _ in range(5):
            await asyncio.sleep(0)
        left = asyncio.all_tasks(loop) - {asyncio.current_task()}
        assert not left, (protocol, left)

    with monkeypatch.context() as patched:
        patched.setattr(h11.Connection, "receive_data", giving)
        patched.setattr(h11.Connection, "next_event", reading)
        loop.set_exception_handler(lambda *_: None)
        taken: list[bool] = []
        try:
            loop.run_until_complete(main())
        finally:
            taken.extend(not transport.reads for _, transport in opened)
            loop.close()
    return [transport.written for _, transport in opened], loop.turns, taken


def guarded() -> type[GuardedProtocol]:
    return guarded_protocol(request_head_seconds=60, max_connections_per_client=99, send_seconds=60)


def head(framing: str, path: str = "/x") -> bytes:
    return f"POST {path} HTTP/1.1\r\nHost: a\r\n{framing}\r\n\r\n".encode()


def chunked(body: bytes, size: int, extension: bytes = b"", trailer: bytes = b"") -> bytes:
    parts = [body[at : at + size] for at in range(0, len(body), size)]
    said = b"".join(b"%x%s\r\n%s\r\n" % (len(part), extension, part) for part in parts)
    return head("Transfer-Encoding: chunked") + said + b"0\r\n" + trailer + b"\r\n"


def split(sent: bytes, size: int = READ) -> list[bytes]:
    return [sent[at : at + size] for at in range(0, len(sent), size)]


GET = b"GET /%d HTTP/1.1\r\nHost: a\r\n\r\n"
REST = head("Content-Length: 3", "/last") + b"end"
"""One more request, so that what comes after each kind of read is held as well."""
READS: dict[str, list[bytes]] = {
    "chunks of 1": split(chunked(b"x" * 45_000, 1) + REST),
    "chunks of 2": split(chunked(b"xy" * 30_000, 2) + REST),
    "chunks of 16": split(chunked(b"x" * 400_000, 16) + REST),
    "chunks of 3,000": split(chunked(b"x" * 400_000, 3_000) + REST),
    "one chunk": split(chunked(b"x" * 700_000, 700_000) + REST),
    "extensions": split(chunked(b"x" * 30_000, 1, b";a=b") + REST),
    "long extensions": split(chunked(b"x" * 40, 1, b";" + b"a" * 12_000) + REST),
    "a trailer": split(chunked(b"x" * 10, 1, trailer=b"a:\r\n" * 3_000) + REST),
    "header lines": split(b"GET /h HTTP/1.1\r\nHost: a\r\n" + b"a:\r\n" * 3_500 + b"\r\n" + REST),
    "pipelined": split(b"".join(GET % n for n in range(400)) + REST),
    "pipelined bodies": split(chunked(b"x" * 500, 1) * 30 + REST),
    "chunks after a request": split(GET.replace(b"%d", b"slow") + chunked(b"x" * 20_000, 1) + REST),
    "tiny reads": split(chunked(b"x" * 300, 1) + REST, 1),
    "small reads": split(chunked(b"x" * 9_000, 1) + REST, 700),
    "a declared length": split(head("Content-Length: 900000") + b"x" * 900_000 + REST),
    "answered before its body": split(
        chunked(b"x" * 45_000, 1).replace(b"/x", b"/early", 1) + GET % 7 + REST
    ),
}
WHOLE = {"one chunk", "chunks of 3,000", "a declared length"}
"""Those with a chunk or a body that a turn passes on whole."""


@pytest.mark.parametrize("name", READS)
@pytest.mark.parametrize("connections", [1, 14])
def test_a_turn_of_the_loop_gives_the_parsers_a_bounded_part_of_what_was_read(
    monkeypatch: pytest.MonkeyPatch, name: str, connections: int
) -> None:
    reads = READS[name]
    if connections > 1:
        reads = split(b"".join(reads)[:30_000], len(reads[0]))
    written, turns, taken = played(monkeypatch, guarded(), [reads] * connections)
    assert all(taken)
    assert sum(turn.given for turn in turns) == connections * sum(map(len, reads))
    whole = READ if name in WHOLE else 0
    assert max(turn.given for turn in turns) <= TURN + whole
    assert max(turn.events for turn in turns) <= 2 * TURN / SHORTEST_EVENT
    if name in ("one chunk", "a declared length"):
        # Such a read is one or two pieces, so that an upload is not taken 2 KiB at a time.
        assert sum(turn.pieces for turn in turns) <= connections * (3 * len(reads) + 3)
    if connections == 1:
        [alone], *_ = played(monkeypatch, H11Protocol, [reads])
        assert alone.endswith(b"POST /last 656e64 3;")
        same = [found == alone for found in written]
        assert all(same)


def test_every_connection_has_its_turn(monkeypatch: pytest.MonkeyPatch) -> None:
    """A small request that comes while others' reads wait is given to its parser after one turn
    for each of them, not after all they sent."""
    protocol = guarded()
    parse = protocol.parse
    given: list[int] = []

    def parsing(self: GuardedProtocol, most: int) -> int:
        given.append(parse(self, most))
        return given[-1]

    monkeypatch.setattr(protocol, "parse", parsing)
    long = READS["chunks of 1"][:1]
    written, *_ = played(monkeypatch, protocol, [*[long] * 3, [GET % 1], *[long] * 2])
    assert b"GET /1  0;" in written[3]
    assert given.index(len(GET % 1)) <= 6


@pytest.mark.parametrize("seed", range(40))
def test_the_application_gets_and_the_client_is_answered_what_uvicorn_s_own_gives(
    monkeypatch: pytest.MonkeyPatch, seed: int
) -> None:
    """Requests of every framing in a random order, cut into random reads, some with a byte
    changed that the parser refuses. Which answers the client gets before that refusal depends,
    with uvicorn's own too, on how much one read brought: there one is the start of the other."""
    chance = random.Random(seed)
    clients: list[tuple[list[bytes], bool]] = []
    for _ in range(6):
        sent = b""
        for n in range(chance.randrange(1, 9)):
            body = chance.randbytes(chance.choice([0, 1, 30, 3_000, 20_000]))
            size = chance.choice([1, 5, 700, 5_000]) if len(body) < 9_000 else 900
            sent += chance.choice(
                [
                    GET % n,
                    head(f"Content-Length: {len(body)}", chance.choice(["/x", "/early"])) + body,
                    chunked(body, size, chance.choice([b"", b";a=b"])),
                    chunked(body, size).replace(b"/x", b"/early", 1),
                    chunked(body, size, trailer=b"a: b\r\n" * chance.randrange(300)),
                ]
            )
        if chance.random() < 0.3:
            sent += head("Connection: close\r\nContent-Length: 0")
        broken = chance.random() < 0.4 and sent != b""
        if broken:
            at = chance.randrange(len(sent))
            sent = sent[:at] + b"\x00" + sent[at + 1 :]
        size = chance.choice([1_000, 5_000, 70_000, READ])
        clients.append((split(sent, size), broken))
    ours, turns, _ = played(monkeypatch, guarded(), [reads for reads, _ in clients])
    for (reads, broken), found in zip(clients, ours, strict=True):
        [theirs], *_ = played(monkeypatch, H11Protocol, [reads])
        refused = b"HTTP/1.1 400 "
        ours_first, theirs_first = found.split(refused)[0], theirs.split(refused)[0]
        same = found == theirs or (
            broken and (ours_first.startswith(theirs_first) or theirs_first.startswith(ours_first))
        )
        assert same, (len(found), len(theirs), found[-200:], theirs[-200:])
    assert max(turn.given for turn in turns) <= TURN + 20_000


def test_what_one_read_brings_after_a_client_s_last_request_does_not_replace_its_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """As with uvicorn's own, wherever in the turns' pieces the last request ends."""
    last = head("Connection: close\r\nContent-Length: 1", "/last") + b"x"
    for before in range(0, 2 * TURN, 97):
        reads = [chunked(b"x" * before, 5_000) + last + b"\r\n" * 3_000]
        [found], *_ = played(monkeypatch, guarded(), [reads])
        assert found.endswith(b"POST /last 78 1;"), before
        assert found == played(monkeypatch, H11Protocol, [reads])[0][0]


@pytest.mark.parametrize(
    "sent",
    [
        b"GET / HTTP/1.1\r\nHost: a\r\n" + b"a:\r\n" * 60_000 + b"\r\n",
        b"GET /" + b"a" * 200_000 + b" HTTP/1.1\r\nHost: a\r\n\r\n",
        chunked(b"x", 1, trailer=b"a:\r\n" * 60_000),
        chunked(b"x", 1, b";" + b"a" * 200_000),
    ],
    ids=["header lines", "a path", "a trailer", "an extension"],
)
def test_a_part_longer_than_the_parser_s_limit_is_refused_though_one_read_brings_it_whole(
    monkeypatch: pytest.MonkeyPatch, sent: bytes
) -> None:
    [written], turns, _ = played(monkeypatch, guarded(), [[sent]])
    assert written.startswith(b"HTTP/1.1 400 ")
    assert sum(turn.given for turn in turns) <= 16 * 1024 + 2 * TURN


def test_what_waits_is_at_most_one_read_and_goes_with_its_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    protocol = guarded()
    loop = Counting()
    config = uvicorn.Config(echo, http=protocol, log_config=None)
    state = ServerState()

    def opening() -> tuple[GuardedProtocol, Ends]:
        made = protocol(config=config, server_state=state, app_state={}, _loop=loop)
        transport = Ends([])
        made.connection_made(transport)
        return made, transport

    def turn() -> None:
        loop.run_until_complete(asyncio.sleep(0))

    read = READS["chunks of 1"][0]
    assert protocol.turns is not guarded().turns  # another server has another loop
    try:
        # A transport that gives more though it was paused: nothing is lost, and all in order.
        early, transport = opening()
        sent = chunked(b"early" * 700, 1)
        early.data_received(sent[:9_000])
        early.data_received(sent[9_000:])
        for _ in range(40):
            turn()
        assert transport.written.endswith(b"POST /x " + (b"early" * 4).hex().encode() + b" 3500;")
        first, transport = opening()
        first.data_received(read)
        assert not transport.reading
        for _ in range(3):
            turn()
            assert not transport.reading
        # A connection that is closed, or lost, has nothing more given, and holds up no other.
        transport.close()
        lost, _ = opening()
        lost.data_received(read)
        lost.connection_lost(None)
        other, answered = opening()
        other.data_received(GET % 3)
        for _ in range(12):
            turn()
        assert b"GET /3  0;" in answered.written
        assert answered.reading
        assert not first.has_unparsed
        assert not lost.has_unparsed
        # Nor does one whose parsing fails, whose connection asyncio would have closed.
        failing, ended = opening()

        def fails(self: Any) -> None:
            raise RuntimeError("no")

        failing.data_received(read)
        said: list[dict[str, Any]] = []
        loop.set_exception_handler(lambda _, context: said.append(context))
        with monkeypatch.context() as patched:
            patched.setattr(H11Protocol, "handle_events", fails)
            turn()
            turn()
        assert ended.closing
        assert [str(context["exception"]) for context in said] == ["no"]
        other.data_received(GET % 4)
        for _ in range(12):
            turn()
        assert b"GET /4  0;" in answered.written
        # One of them is a turn's work, however little of it was done: each of several has its own.
        several = [opening() for _ in range(5)]
        when: list[int] = []

        def failing_now(self: Any) -> None:
            when.append(len(loop.turns))
            raise RuntimeError("no")

        with monkeypatch.context() as patched:
            patched.setattr(H11Protocol, "handle_events", failing_now)
            for made, _ in several:
                loop.call_soon(made.data_received, read)
            for _ in range(5):
                turn()
        assert all(ended.closing for _, ended in several)
        assert len(set(when)) == len(when) == 5
        for made in (early, first, failing, other, *(made for made, _ in several)):
            made.connection_lost(None)
        for _ in range(5):
            turn()
    finally:
        loop.close()
