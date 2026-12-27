"""Connections: a deadline for each request's head and for sending its answers, a cap on each
client's connections, and turns at the parser (SPEC §14, D254, D255, D478).

uvicorn counts every open connection against ``limit_concurrency`` (``max_connections``) when a
request's head arrives, idle ones included, and arms no timer on a connection before its first
response; so connections that stay open without sending a request, or that send part of one and
stop, would hold every place and lock every client out, the operator included, before request
protection sees a request. ``guarded_protocol`` gives uvicorn's h11 protocol five rules:

- **A deadline for the request head.** A connection that has no request under way
  ``request_head_seconds`` after it opened, or after its last response ended, is closed: it sent
  no request, or not the whole of one's head. A request whose head arrived is under way until
  its response ends, however long it runs; its body is the router's to time (D266).
- **Idle connections make room.** A connection that opens when the open connections have
  reached ``max_connections`` closes the connection that has been idle (no request under way)
  the longest, so that idle connections never keep a request out; it has no place only when
  every other connection has a request under way, and then uvicorn answers 503.
- **A cap per client.** A client (its address, keyed as ``client_key`` keys it) has at
  most ``max_connections_per_client`` connections open, fewer than ``max_connections``: a new
  one past the cap closes that client's longest idle connection, or, if every one of them has a
  request under way, is closed at once. So no one client holds every place.
- **A deadline for sending.** uvicorn waits, with no deadline, for a client to take what was
  written before it writes more, so a client that sends requests and never reads the answers
  would keep its connection busy, out of reach of the other rules. When the responses waiting
  for a client pass the transport's high-water mark (``pause_writing``), or a connection closed
  by these rules still holds some, the client must take ``MIN_SEND_BYTES_PER_SECOND`` of them a
  second, on average over each ``send_seconds``, until they fall below the low-water mark
  (``resume_writing``) or are all sent; a connection whose client takes less is aborted and its
  socket reset, so that neither it nor its unsent answers outlive the deadline. What a client
  took is what its end acknowledged (``tcpi_bytes_acked`` of Linux's ``TCP_INFO``), since the
  kernel refills its send buffer from the transport only after it has sent about a third of it,
  which a pipelining client reading tens of KiB a second may take longer than ``send_seconds``
  to do. Where ``TCP_INFO`` is not there, it is how far the transport's buffer fell, and then a
  client that reads less than about a third of the kernel's send buffer each ``send_seconds``
  can be reset.
- **Turns at the parser.** The parser works on the event loop, so in one turn of the loop it is
  given at most ``BYTES_PER_TURN`` of what was read, whatever that is made of, for all the server's
  connections together, each in its place in the queue and each connection's bytes in their order;
  the rest of a read waits for the next turns, and its socket is not read until it was all given.
  What is left of a chunk, or of a body whose length was declared, is given whole, since the parser
  passes it on as one piece whatever its length. A connection has at most one read waiting, and one
  whose parser is paused (a pipelined request, a body the application has not taken) waits until
  uvicorn reads it again. A head, a chunk's header or a trailer longer than h11's 16 KiB is refused
  with 400, also when one read brings all of it. A request is under way once its whole head was
  given. And in one turn at most ``CONNECTIONS_PER_TURN`` connections and one more are accepted; the
  others wait in the kernel (``Server``).

uvicorn also answers 503 while the requests under way (its tasks) reach ``limit_concurrency``, and
a connection that pipelines holds two for a moment as one answer ends and the next request
starts; closing an idle connection frees none of them, so a request can meet a 503 while fewer
than ``max_connections`` connections are open, if others are all under way.

Everything runs on the event loop, so no lock is needed.
"""

import asyncio
import contextlib
import socket
import struct
from collections import deque
from collections.abc import Callable
from typing import ClassVar, cast

import h11
import uvicorn
from uvicorn.protocols.http.flow_control import FlowControl
from uvicorn.protocols.http.h11_impl import H11Protocol, RequestResponseCycle

from aibi.core.api.rates import client_key

MIN_SEND_BYTES_PER_SECOND = 1024
"""The least a client must take of the responses waiting for it, on average over each
``send_seconds``, while they are over the high-water mark or its connection is closing."""
BYTES_PER_TURN = 2048
"""The most the parsers of a server's connections are given in one turn of the event loop, but for
the rest of a chunk or of a body whose length was declared."""
CONNECTIONS_PER_TURN = 64
"""The backlog asyncio is given: it accepts at most this many of the connections that wait, and one
more, in one turn of the event loop, however many are opened."""
CONNECTIONS_WAITING = 2048
"""The connections that the kernel keeps for the server until it accepts them, unless the system's
own limit is lower: one past them is tried again by its client, a second later at the earliest."""
_BYTES_ACKED = 120
"""Where ``tcpi_bytes_acked``, a 64-bit count, sits in Linux's ``struct tcp_info``."""
_RESET = struct.pack("ii", 1, 0)
"""``SO_LINGER`` on, with no time: closing the socket resets it and drops what it holds."""


class Server(uvicorn.Server):
    """uvicorn's server, whose kernel keeps ``CONNECTIONS_WAITING`` connections for it. Its
    configuration's ``backlog`` is both that and what asyncio accepts in a turn, which is
    ``CONNECTIONS_PER_TURN``, so the first is set again once asyncio has its own."""

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        for server in self.servers:
            for listening in server.sockets:
                with listening.dup() as same:
                    same.listen(CONNECTIONS_WAITING)


class _Turns:
    """Gives the parsers of one server's connections ``BYTES_PER_TURN`` a turn of the loop."""

    def __init__(self) -> None:
        self._waiting: deque[GuardedProtocol] = deque()
        self._left = BYTES_PER_TURN
        self._renewal: asyncio.Handle | None = None

    def join(self, asking: "GuardedProtocol") -> None:
        """Queue a connection that has bytes to give; it is given them by ``give``."""
        if asking not in self._waiting:
            self._waiting.append(asking)
        if self._renewal is None:
            self._renewal = asking.loop.call_soon(self._renew)

    def give(self) -> None:
        """Give what this turn has left to those that wait, the first first."""
        while self._left > 0 and self._waiting:
            first = self._waiting.popleft()
            self._left -= first.parse(self._left)
            if first.has_unparsed:
                self._waiting.append(first)
        if self._waiting:
            self.join(self._waiting[0])

    def _renew(self) -> None:
        self._renewal = None
        self._left = BYTES_PER_TURN
        self.give()


class _Reading(FlowControl):
    """uvicorn's flow control, which on resuming reads what waits before it reads the socket."""

    def __init__(self, transport: asyncio.Transport, resume: Callable[[], None]) -> None:
        super().__init__(transport)
        self._resume = resume

    def resume_reading(self) -> None:
        if self.read_paused:
            self.read_paused = False
            self._resume()


class GuardedProtocol(H11Protocol):
    """uvicorn's h11 protocol with the rules of the module docstring; ``guarded_protocol``
    makes one with its settings."""

    request_head_seconds: ClassVar[float] = 10.0
    max_connections_per_client: ClassVar[int] = 16
    send_seconds: ClassVar[float] = 30.0
    turns: ClassVar[_Turns] = _Turns()

    _key: str = ""
    _idle_since: float = 0.0
    _deadline: asyncio.TimerHandle | None = None
    _sending: asyncio.TimerHandle | None = None
    _taken: int = 0
    _unparsed: memoryview = memoryview(b"")
    _held: bool = False
    _parsing: bool = False

    def connection_made(self, transport: asyncio.Transport) -> None:  # type: ignore[override]
        super().connection_made(transport)
        self.flow = _Reading(transport, self._read_on)
        self._key = client_key(self.client[0]) if self.client else ""
        self._idle_since = self.loop.time()
        self._make_room()
        if not self.transport.is_closing():
            self._arm()

    def connection_lost(self, exc: Exception | None) -> None:
        self._disarm()
        self._stop_sending_deadline()
        super().connection_lost(exc)

    def data_received(self, data: bytes) -> None:
        self._unparsed = memoryview(bytes(self._unparsed) + data if self._unparsed else data)
        self.turns.join(self)
        self.turns.give()
        if self._unparsed:
            self.transport.pause_reading()

    @property
    def has_unparsed(self) -> bool:
        """Whether bytes wait for the parser, or in it for its turn, and it would take them."""
        return (self._held or bool(self._unparsed)) and not self.flow.read_paused

    def handle_events(self) -> None:
        """What the parser holds, a pipelined request once the answer before it ended, is worked
        through in a turn as well."""
        if self._parsing:
            super().handle_events()
        elif self.conn.trailing_data[0]:
            self._held = True
            self.turns.join(self)

    def parse(self, most: int) -> int:
        """Work through what the parser holds, or else through the next ``most`` bytes, or the
        rest of a chunk or of a body whose length was declared if that is more; how many."""
        if self.transport.is_closing():
            self._held, self._unparsed = False, memoryview(b"")
        if not self.has_unparsed:
            return 0
        self._parsing = True
        try:
            if self._held:
                self._held = False
                count = len(self.conn.trailing_data[0])
                self.handle_events()
            else:
                reader = getattr(self.conn, "_reader", None)
                whole = getattr(reader, "_remaining", 0) or getattr(reader, "_bytes_in_chunk", 0)
                given = bytes(self._unparsed[: max(most, whole)])
                count = len(given)
                self._unparsed = self._unparsed[count:]
                super().data_received(given)
        except Exception as error:
            # What asyncio does when a protocol's ``data_received`` fails.
            count = most
            context = {"exception": error, "transport": self.transport, "protocol": self}
            message = "Fatal error: protocol.data_received() call failed."
            self.loop.call_exception_handler({"message": message, **context})
            self.transport.abort()
        finally:
            self._parsing = False
        if self.conn.their_state is h11.MUST_CLOSE:
            # A client that said this was its last request sends no more: uvicorn leaves the
            # rest of the read alone.
            self._unparsed = memoryview(b"")
        if self._unparsed:
            self.transport.pause_reading()
        elif not self.flow.read_paused:
            self.transport.resume_reading()
        return count

    def _read_on(self) -> None:
        """uvicorn reads again: what waits first, then the socket."""
        if self._unparsed:
            self.turns.join(self)
        else:
            self.transport.resume_reading()

    def pause_writing(self) -> None:
        super().pause_writing()
        self._start_sending_deadline()

    def resume_writing(self) -> None:
        super().resume_writing()
        if not self.transport.is_closing():
            self._stop_sending_deadline()

    def on_response_complete(self) -> None:
        super().on_response_complete()
        self._idle_since = self.loop.time()
        self._arm()

    @property
    def busy(self) -> bool:
        """Whether a request is under way: its head arrived, and its response has not ended."""
        cycle = cast(RequestResponseCycle | None, self.cycle)
        return cycle is not None and not cycle.response_complete

    def _others(self) -> list["GuardedProtocol"]:
        return [
            found
            for found in cast(set[object], self.connections)
            if isinstance(found, GuardedProtocol) and found is not self
        ]

    def _make_room(self) -> None:
        others = self._others()
        mine = [found for found in others if found._key == self._key]
        if len(mine) >= self.max_connections_per_client and not _close_idlest(mine):
            self._close()
            return
        limit = self.config.limit_concurrency
        if limit is not None and len(others) + 1 >= limit:
            _close_idlest(others)

    def _arm(self) -> None:
        self._disarm()
        self._deadline = self.loop.call_later(self.request_head_seconds, self._expired)

    def _disarm(self) -> None:
        if self._deadline is not None:
            self._deadline.cancel()
            self._deadline = None

    def _expired(self) -> None:
        self._deadline = None
        if not self.busy:
            self._close()

    def _close(self) -> None:
        self._disarm()
        self.connections.discard(self)
        if not self.transport.is_closing():
            self.transport.close()
        if self.transport.get_write_buffer_size():
            self._start_sending_deadline()

    def _start_sending_deadline(self) -> None:
        if self._sending is None:
            self._taken = self._taken_so_far()
            self._sending = self.loop.call_later(self.send_seconds, self._sending_expired)

    def _stop_sending_deadline(self) -> None:
        if self._sending is not None:
            self._sending.cancel()
            self._sending = None

    def _taken_so_far(self) -> int:
        """A count that grows by what the client takes: what its end acknowledged, or, where
        the socket does not say, the transport's unsent bytes negated."""
        acked = _bytes_acked(self.transport.get_extra_info("socket"))
        return -self.transport.get_write_buffer_size() if acked is None else acked

    def _sending_expired(self) -> None:
        self._sending = None
        if not self.transport.get_write_buffer_size():
            return
        if self._taken_so_far() - self._taken >= MIN_SEND_BYTES_PER_SECOND * self.send_seconds:
            self._start_sending_deadline()
            return
        self.connections.discard(self)
        found = self.transport.get_extra_info("socket")
        if found is not None:
            with contextlib.suppress(OSError):
                found.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, _RESET)
        self.transport.abort()


def _bytes_acked(found: object) -> int | None:
    """``tcpi_bytes_acked`` of a TCP socket on Linux; ``None`` where the socket cannot say."""
    option = getattr(socket, "TCP_INFO", None)
    getsockopt = getattr(found, "getsockopt", None)
    if option is None or getsockopt is None:
        return None
    try:
        info = cast(bytes, getsockopt(socket.IPPROTO_TCP, option, 256))
    except OSError:
        return None
    if len(info) < _BYTES_ACKED + 8:
        return None
    (acked,) = struct.unpack_from("=Q", info, _BYTES_ACKED)
    return acked


def _close_idlest(candidates: list[GuardedProtocol]) -> bool:
    """Close the candidate that has been idle the longest; whether one was idle."""
    idle = [found for found in candidates if not found.busy]
    if not idle:
        return False
    min(idle, key=lambda found: found._idle_since)._close()  # pyright: ignore[reportPrivateUsage]
    return True


def guarded_protocol(
    *, request_head_seconds: float, max_connections_per_client: int, send_seconds: float
) -> type[GuardedProtocol]:
    """A ``GuardedProtocol`` with these settings, for uvicorn's ``http``."""
    return cast(
        type[GuardedProtocol],
        type(
            "GuardedProtocol",
            (GuardedProtocol,),
            {
                "request_head_seconds": float(request_head_seconds),
                "max_connections_per_client": max_connections_per_client,
                "send_seconds": float(send_seconds),
                "turns": _Turns(),
            },
        ),
    )


__all__ = [
    "BYTES_PER_TURN",
    "CONNECTIONS_PER_TURN",
    "CONNECTIONS_WAITING",
    "MIN_SEND_BYTES_PER_SECOND",
    "GuardedProtocol",
    "guarded_protocol",
]
