"""A write that arrives more than once (SPEC §14, D477): a browser, or a proxy, sends one request
again by itself, and the page that asked sees the last answer alone. Whatever becomes of each
transmission and in whatever order they arrive, that answer never says of a write that was made
that it was not, and one process makes no write twice."""

import asyncio
import json
import logging
import secrets
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest
from fastapi.routing import APIRoute, iter_route_contexts
from starlette.requests import ClientDisconnect
from starlette.types import Message, Receive, Scope, Send

from aibi.core.api.attempts import MAX_ATTEMPTS, Attempts
from aibi.core.api.config import Rates
from aibi.core.api.protection import Policy, RequestProtection
from aibi.core.operator.auth import csrf_token, encode_operator

Built = Any
MakeApp = Any
OWN = "http://127.0.0.1:8000"
UPLOAD = "/operator/datasets/{dataset}/uploads"


def codes(response: Any) -> list[str]:
    return [refusal["code"] for refusal in response.json()["refusals"]]


def attempt() -> str:
    return secrets.token_urlsafe(32)


def browser(built: Built, **extra: str) -> dict[str, str]:
    return built.headers(**{"Origin": OWN, "Aibi-CSRF": built.csrf(), **extra})


# --- Every interleaving of the transmissions of one write -------------------------------------


@dataclass
class World:
    """One write, sent ``count`` times, over the real protection and a stub of what is behind it.

    ``again`` is a store that makes the write each time it is asked; the other refuses once the
    write was made, as the store does when the state a write names has moved."""

    count: int
    csrf: bool
    again: bool
    made: int = 0
    answers: dict[int, str] = field(default_factory=dict[int, str])
    arrived: list[int] = field(default_factory=list[int])


Choose = Callable[[list[tuple[str, int, str]]], tuple[str, int, str]]


async def play(policy: Policy, token: str, world: World, choose: Choose) -> None:
    """One schedule: at each step ``choose`` picks what happens next to which transmission."""
    gates: dict[int, asyncio.Future[str]] = {}
    waiting: dict[int, str] = {}
    current: list[int] = []
    limited: list[bool] = []

    async def at(index: int, step: str) -> str:
        waiting[index] = step
        gates[index] = asyncio.get_running_loop().create_future()
        return await gates[index]

    async def behind(scope: Scope, receive: Receive, send: Send) -> None:
        index = scope["index"]
        read = await at(index, "body")
        if read == "cut":
            raise ClientDisconnect
        if read == "slow":
            await answer(send, 408, "LIMIT_EXCEEDED")
            return
        ran = await at(index, "store")
        if ran == "refuse" or (world.made and not world.again):
            await answer(send, 409, "CONFLICT")
            return
        world.made += 1
        await answer(send, 200, "made")

    async def answer(send: Send, status: int, code: str) -> None:
        body = b"{}" if code == "made" else json.dumps({"refusals": [{"code": code}]}).encode()
        await send({"type": "http.response.start", "status": status, "headers": []})
        await send({"type": "http.response.body", "body": body})

    class Bucket:
        def take(self, client: str) -> float | None:
            return 1.0 if limited.pop() else None

    middleware = RequestProtection(behind, policy=policy)
    middleware._buckets = {**middleware._buckets, "operator": Bucket()}  # type: ignore[dict-item]
    headers = [
        (b"host", b"127.0.0.1:8000"),
        (b"origin", OWN.encode()),
        (b"authorization", f"Bearer {token}".encode()),
        (b"aibi-operator", encode_operator("Ada").encode()),
        (b"aibi-csrf", (csrf(policy) if world.csrf else "x" * 43).encode()),
        (b"aibi-attempt", b"A" * 43),
        (b"content-type", b"application/json"),
    ]

    async def transmission(index: int) -> None:
        status = 0
        body = b""

        async def receive() -> Message:
            raise AssertionError("the stub reads no body itself")  # pragma: no cover

        async def send(message: Message) -> None:
            nonlocal status, body
            if message["type"] == "http.response.start":
                status = message["status"]
            else:
                body += message.get("body", b"")

        path = "/operator/datasets/d/session/open"
        scope = {"type": "http", "method": "POST", "path": path, "index": index}
        scope |= {"headers": headers, "client": ("127.0.0.1", 5), "query_string": b""}
        await middleware(scope, receive, send)
        if status == 0:
            world.answers[index] = "cut"
        elif status == 200:
            world.answers[index] = "made"
        else:
            [found] = json.loads(body)["refusals"]
            world.answers[index] = found["code"]

    tasks: dict[int, asyncio.Task[None]] = {}
    while True:
        options = [
            ("arrive", index, rate)
            for index in range(world.count)
            if index not in tasks
            for rate in ("free", "limited")
        ]
        for index, step in sorted(waiting.items()):
            kinds = ("whole", "cut", "slow") if step == "body" else ("run", "refuse")
            options += [(step, index, kind) for kind in kinds]
        if not options:
            break
        step, index, kind = choose(options)
        if step == "arrive":
            limited.append(kind == "limited")
            current.append(index)
            world.arrived.append(index)
            tasks[index] = asyncio.create_task(transmission(index))
        else:
            del waiting[index]
            gates[index].set_result(kind)
        for _ in range(6):
            await asyncio.sleep(0)
        assert index in waiting or tasks[index].done()
    await asyncio.gather(*tasks.values())


def csrf(policy: Policy) -> str:
    return csrf_token(policy.csrf_key, policy.token_digest)


async def every_schedule(
    policy: Policy, token: str, count: int, csrf: bool, again: bool
) -> list[World]:
    """Every schedule of ``count`` transmissions, each choice in turn."""
    found: list[World] = []
    prefix: list[int] = []
    sizes: list[int] = []

    def choose(options: list[tuple[str, int, str]]) -> tuple[str, int, str]:
        at = len(sizes)
        sizes.append(len(options))
        if at == len(prefix):
            prefix.append(0)
        return options[prefix[at]]

    while True:
        sizes.clear()
        world = World(count, csrf, again)
        await play(policy, token, world, choose)
        found.append(world)
        while prefix and prefix[-1] + 1 == sizes[len(prefix) - 1]:
            prefix.pop()
        if not prefix:
            return found
        prefix[-1] += 1


@pytest.mark.parametrize("again", [False, True], ids=["store refuses a second", "store repeats"])
@pytest.mark.parametrize("csrf", [True, False], ids=["csrf", "no csrf"])
@pytest.mark.parametrize("count", [1, 2, 3])
def test_no_order_of_repeats_tells_a_made_write_as_refused(
    built: Built, count: int, csrf: bool, again: bool
) -> None:
    """The oracle reads what was made and what the page is told, the answer to the last
    transmission sent, once every transmission has ended: a refusal that is not ``ALREADY_SENT``
    means that nothing was made, by it, before it or after it; an answer that it was made means
    it was, once; and an ``ALREADY_SENT`` is only ever given to one that another came before."""
    policy = Policy.of(built.config)
    worlds = asyncio.run(every_schedule(policy, built.token, count, csrf, again))
    told: Counter[tuple[str, int]] = Counter()
    for world in worlds:
        assert len(world.answers) == count
        last = world.answers[count - 1]
        told[(last, world.made)] += 1
        assert world.made <= 1, world
        if last == "made":
            assert world.made == 1, world
        elif last not in ("ALREADY_SENT", "cut"):
            assert world.made == 0, world
        if last == "ALREADY_SENT":
            assert world.arrived[0] != count - 1, world
        assert world.answers[world.arrived[0]] != "ALREADY_SENT", world
    seen = {answer for answer, _ in told}
    own = (
        {"made", "cut", "CONFLICT", "LIMIT_EXCEEDED"}
        if csrf
        else {
            "CSRF_REQUIRED",
            "LIMIT_EXCEEDED",
        }
    )
    assert seen == own | ({"ALREADY_SENT"} if count > 1 else set())
    if csrf and count > 1:
        assert told[("ALREADY_SENT", 1)]
        assert told[("ALREADY_SENT", 0)]


# --- The routes -------------------------------------------------------------------------------


OPEN = "/operator/datasets/d/session/open"


def operator_routes(built: Built) -> Iterator[tuple[str, str]]:
    for context in iter_route_contexts(built.app.routes):
        route = context.original_route
        path = context.path or ""
        if isinstance(route, APIRoute) and path.startswith("/operator/"):
            for method in route.methods or ():
                yield method, path


def filled(path: str) -> str:
    found = path.replace("{dataset}", "d").replace("{descriptor}", "x").replace("{proposal}", "1")
    assert "{" not in found, path
    return found


def send(built: Built, method: str, path: str, headers: dict[str, str]) -> Any:
    kind = "application/octet-stream" if path == UPLOAD else "application/json"
    query = {"extension": "csv"} if path == UPLOAD else {}
    body = b"a\n1\n" if path == UPLOAD else b"{}"
    given = {} if method == "GET" else {"content": body}
    headers = {**headers, "Content-Type": kind}
    return built.client.request(method, filled(path), headers=headers, params=query, **given)


def names_the_header(response: Any) -> bool:
    found = response.json().get("refusals", []) if response.status_code >= 400 else []
    return any(
        refusal["code"] == "INVALID_VALUE" and "Aibi-Attempt" in json.dumps(refusal)
        for refusal in found
    )


def test_every_write_but_an_upload_names_its_attempt(built: Built) -> None:
    """Over the router's own routes: a write is refused without an id and answered once with
    one; a read and the upload, the one write left out, need none and may repeat."""
    routes = sorted(operator_routes(built))
    writes = [(method, path) for method, path in routes if method != "GET"]
    assert len(writes) >= 10
    assert ("POST", UPLOAD) in writes
    for method, path in routes:
        own = browser(built)
        needs = method != "GET" and path != UPLOAD
        assert names_the_header(send(built, method, path, own)) == needs, (method, path)
        given = {**own, "Aibi-Attempt": attempt()}
        first = send(built, method, path, given)
        assert not names_the_header(first), (method, path)
        assert first.status_code < 400 or "ALREADY_SENT" not in codes(first), (method, path)
        second = send(built, method, path, given)
        repeated = second.status_code == 409 and codes(second) == ["ALREADY_SENT"]
        assert repeated == needs, (method, path)


@pytest.mark.parametrize("path", ["/operator", "/operator/", "/operator/no/such/route"])
@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "BREW"])
def test_a_method_or_a_path_no_route_takes_is_a_write_too(
    built: Built, method: str, path: str
) -> None:
    given = {**browser(built), "Aibi-Attempt": attempt()}
    first = built.client.request(method, path, headers=given)
    assert first.status_code in (404, 405, 415)
    second = built.client.request(method, path, headers=given)
    assert codes(second) == ["ALREADY_SENT"]


@pytest.mark.parametrize("path", ["/operator", "/operator/datasets", OPEN])
@pytest.mark.parametrize("method", ["GET", "HEAD", "OPTIONS"])
def test_a_method_that_changes_nothing_keeps_no_id(built: Built, method: str, path: str) -> None:
    given = {**built.headers(), "Aibi-Attempt": attempt()}
    first, second = (built.client.request(method, path, headers=given) for _ in range(2))
    assert second.status_code == first.status_code != 409
    assert built.client.request(method, path, headers=browser(built)).status_code != 422


def test_an_id_is_one_for_every_path_and_for_every_client(built: Built) -> None:
    given = {**browser(built), "Aibi-Attempt": attempt()}
    built.client.post("/operator/datasets/a/session/open", json={}, headers=given)
    elsewhere = built.client.post("/operator/datasets/b/session/publish", json={}, headers=given)
    assert codes(elsewhere) == ["ALREADY_SENT"]
    plain = built.headers(**{"Aibi-Attempt": given["Aibi-Attempt"]})
    other = built.other(client=("10.0.0.9", 5))
    assert codes(other.post("/operator/import", json={}, headers=plain)) == ["ALREADY_SENT"]


# --- The header -------------------------------------------------------------------------------

BAD = ["", "A" * 42, "A" * 44, "A" * 42 + "=", "A" * 42 + "+", "A" * 42 + "é", "A" * 43 + "\n"]
HOST = (b"host", b"127.0.0.1:8000")
BODY = {"release": "sha256:" + "0" * 64}
"""An opening of a dataset that is not there: ``UNKNOWN_DATASET``, from the store."""


@pytest.mark.parametrize("bad", BAD)
def test_a_malformed_id_is_refused_to_every_client(built: Built, asgi: Any, bad: str) -> None:
    for base in (built.headers(), browser(built)):
        headers = [(name.lower().encode(), value.encode()) for name, value in base.items()]
        headers += [
            HOST,
            (b"content-type", b"application/json"),
            (b"aibi-attempt", bad.encode("latin-1")),
        ]
        for _ in range(2):
            found = asgi(built.app, OPEN, method="POST", headers=headers)
            assert found.status == 422, bad
            assert b"Aibi-Attempt" in found.body


def test_two_ids_are_none(built: Built, asgi: Any) -> None:
    ids = [(b"aibi-attempt", attempt().encode()), (b"aibi-attempt", attempt().encode())]
    base = [(name.lower().encode(), value.encode()) for name, value in built.headers().items()]
    base += [HOST, (b"content-type", b"application/json")]
    assert asgi(built.app, OPEN, method="POST", headers=base + ids).status == 422
    for one in ids:
        found = asgi(built.app, OPEN, method="POST", headers=[*base, one])
        assert b"ALREADY_SENT" not in found.body


def test_a_client_that_is_no_browser_may_leave_it_out(built: Built) -> None:
    for _ in range(2):
        response = built.client.post(OPEN, json=BODY, headers=built.headers())
        assert codes(response) == ["UNKNOWN_DATASET"]


def test_a_browser_with_no_origin_is_asked_for_an_id(built: Built) -> None:
    """D263's browser is one with ``Sec-Fetch-*`` alone too."""
    own = built.headers(**{"Sec-Fetch-Site": "same-origin", "Aibi-CSRF": built.csrf()})
    assert names_the_header(built.client.post(OPEN, json=BODY, headers=own))


def test_an_id_is_kept_when_the_body_is_cut(built: Built, asgi: Any) -> None:
    given = {**browser(built), "Aibi-Attempt": attempt()}
    headers = [(name.lower().encode(), value.encode()) for name, value in given.items()]
    headers += [HOST, (b"content-type", b"application/json")]
    cut = asgi(
        built.app, OPEN, method="POST", headers=headers, messages=[{"type": "http.disconnect"}]
    )
    assert cut.status is None
    assert cut.received == 1
    assert codes(built.client.post(OPEN, json=BODY, headers=given)) == ["ALREADY_SENT"]


def test_a_browsers_request_without_the_csrf_token_is_told_so_first(built: Built) -> None:
    """The page fetches another token and sends its write again on ``CSRF_REQUIRED`` alone."""
    own = built.headers(Origin=OWN)
    assert codes(built.client.post(OPEN, json=BODY, headers=own)) == ["CSRF_REQUIRED"]


def test_without_the_curator_token_no_id_is_kept_or_told(built: Built) -> None:
    """Who has no token can neither use up another's id nor ask whether it came."""
    one = attempt()
    bare = {"Origin": OWN, "Aibi-Attempt": one, "Aibi-CSRF": "x" * 43}
    for _ in range(2):
        assert codes(built.client.post(OPEN, json=BODY, headers=bare)) == ["TOKEN_REQUIRED"]
    given = {**browser(built), "Aibi-Attempt": one}
    assert codes(built.client.post(OPEN, json=BODY, headers=given)) == ["UNKNOWN_DATASET"]
    assert codes(built.client.post(OPEN, json=BODY, headers=bare)) == ["TOKEN_REQUIRED"]


# --- The rate ---------------------------------------------------------------------------------


def test_a_repeat_is_told_so_with_the_rate_used_up(make_app: MakeApp) -> None:
    """The first took the last token: its repeat says that it came, not that it was refused; and
    one refused by the rate stays kept, so that its repeat, let past, does not run."""
    rates = Rates.model_validate({"operator": {"per_minute": 1, "burst": 2}})
    built = make_app(server={"rates": rates.model_dump()})
    one = {**browser(built), "Aibi-Attempt": attempt()}
    assert codes(built.client.post(OPEN, json=BODY, headers=one)) == ["UNKNOWN_DATASET"]
    assert codes(built.client.post(OPEN, json=BODY, headers=one)) == ["ALREADY_SENT"]
    late = {**one, "Aibi-Attempt": attempt()}
    assert codes(built.client.post(OPEN, json=BODY, headers=late)) == ["LIMIT_EXCEEDED"]
    built.clock.now += 120
    assert codes(built.client.post(OPEN, json=BODY, headers=late)) == ["ALREADY_SENT"]


def test_a_repeat_takes_a_token_of_the_operators_rate(make_app: MakeApp) -> None:
    """Three tokens: the CSRF token's, the write's and its repeat's (D259)."""
    rates = Rates.model_validate({"operator": {"per_minute": 1, "burst": 3}})
    built = make_app(server={"rates": rates.model_dump()})
    one = {**browser(built), "Aibi-Attempt": attempt()}
    assert codes(built.client.post(OPEN, json=BODY, headers=one)) == ["UNKNOWN_DATASET"]
    assert codes(built.client.post(OPEN, json=BODY, headers=one)) == ["ALREADY_SENT"]
    late = {**one, "Aibi-Attempt": attempt()}
    assert codes(built.client.post(OPEN, json=BODY, headers=late)) == ["LIMIT_EXCEEDED"]


# --- What is kept -----------------------------------------------------------------------------


@pytest.mark.parametrize("limit", [1, 2, 3])
def test_the_oldest_id_is_dropped_first_and_no_more_than_the_limit_are_kept(limit: int) -> None:
    """Every sequence of up to six arrivals of four ids, against a list of what came."""
    ids = "abcd"
    for length in range(7):
        for number in range(len(ids) ** length):
            kept = Attempts(limit)
            expected: list[str] = []
            for place in range(length):
                one = ids[number // len(ids) ** place % len(ids)]
                assert kept.first(one) == (one not in expected), (limit, length, number)
                if one not in expected:
                    expected = [*expected, one][-limit:]
                assert len(kept) == len(expected) <= limit


def test_another_write_between_leaves_the_first_id_kept(built: Built) -> None:
    """A second tab's write between a write and its repeat."""
    own = browser(built)
    first, other = ({**own, "Aibi-Attempt": attempt()} for _ in range(2))
    for headers in (first, other):
        assert codes(built.client.post(OPEN, json=BODY, headers=headers)) == ["UNKNOWN_DATASET"]
    assert codes(built.client.post(OPEN, json=BODY, headers=first)) == ["ALREADY_SENT"]


def test_request_protection_keeps_max_attempts(built: Built) -> None:
    middleware = RequestProtection(built.app, policy=Policy.of(built.config))
    assert middleware._attempts._limit == MAX_ATTEMPTS


def test_the_limit_is_100_000_and_at_least_one() -> None:
    assert MAX_ATTEMPTS == 100_000
    assert Attempts()._limit == MAX_ATTEMPTS
    with pytest.raises(ValueError, match="at least one"):
        Attempts(0)


def test_an_id_is_in_no_answer_and_no_log(built: Built, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    one = attempt()
    for headers in (built.headers(), browser(built)):
        for given in (one, one, one + "x"):
            for path in (OPEN, "/operator/import", "/operator/none"):
                sent = {**headers, "Aibi-Attempt": given}
                found = built.client.post(path, json={}, headers=sent)
                assert found.status_code >= 400
                assert one not in found.text + str(dict(found.headers))
    ours = [record.getMessage() for record in caplog.records if record.name.startswith("aibi")]
    assert one not in "\n".join(ours)
