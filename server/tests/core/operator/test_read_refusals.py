"""Every refusal that a read of the browser's operator screens can give (SPEC D480), for the page's
table of those that the same request gets for good (``FINAL``, ``web/src/operator/Curation.tsx``).

``web/tests/fixtures/read-refusals.json`` gives them by the read, each with its status, as the
server's own code has them: every code that a function the route's handler can reach (``reached``)
names, itself or in a module's constant, with the status ``errors.status_of`` gives it, and those of
the request's protection, which answer any route. The search follows each name to whatever function
of the server's has it, to what a class that is named runs when it is made or entered and left by a
``with``, and to what a decorator or a wrapper of the suite's holds, so it finds more than a request
can meet. ``curation.test.tsx`` marks each as for good or passing. The file is written again with
``AIBI_WRITE_WEB_FIXTURES=1``.

**What it does not see** is a refusal whose code no name in those functions leads to: one built
while the request runs (``RefusalCode(value)``, a pack's own code), one raised by a method that
Python calls under no name the code writes (``__getitem__``, ``__iter__``, ``__eq__``, a pydantic
validator), or by an implementation whose class none of those functions names.

**What is for good is so here too:** each of the refusals that end a place's read is met on a real
server, asked for a second time after other work was done there, and is the same.
"""

import json
import os
import types
from collections.abc import Iterable, Iterator, Mapping
from enum import Enum
from functools import partial
from pathlib import Path
from typing import Any, TypeGuard, cast

import pytest
from fastapi.routing import iter_route_contexts

from aibi.core.api import errors, protection
from aibi.core.schema.curation import ProposalInput
from aibi.core.schema.refusals import Limit, Refusal, RefusalCode
from aibi.core.store import changes
from aibi.core.store.proposals import propose_descriptor
from aibi.core.store.store import Store

Server = Any
Json = dict[str, Any]
FIXTURE = Path(__file__).parents[4] / "web" / "tests" / "fixtures" / "read-refusals.json"
READS = (
    "datasets",
    "dataset_state",
    "queue",
    "session_changes",
    "session_descriptors",
    "session_descriptor",
    "accept_preview",
    "edits_preview",
    "withdraw_preview",
)
LINK = "rel:visits.site_id"
CODES = frozenset(code.name for code in RefusalCode)


def codes_in(code: types.CodeType) -> Iterator[types.CodeType]:
    yield code
    for one in code.co_consts:
        if isinstance(one, types.CodeType):
            yield from codes_in(one)


def status(code: str, limit: str | None = None) -> int:
    given = None if limit is None else Limit(name=limit, max=1)
    return errors.status_of(Refusal(code=code, path=None, message=[], limit=given))


def callable_here(value: object) -> TypeGuard[types.FunctionType]:
    return isinstance(value, types.FunctionType)


RUN_UNNAMED = ("__new__", "__init__", "__post_init__", "__enter__", "__exit__")
"""What a class that is named runs under no name of its own."""


def constants(value: object, depth: int = 0) -> Iterator[str]:
    """The codes that a value holds: itself, or what a tuple, a set or a mapping's values do."""
    if isinstance(value, str):
        # An enum's member of another vocabulary, a caveat's say, is no refusal's code.
        if value in CODES and (not isinstance(value, Enum) or isinstance(value, RefusalCode)):
            yield str(value)
    elif depth < 3 and isinstance(value, (Mapping, tuple, list, set, frozenset)):
        inner = value.values() if isinstance(value, Mapping) else value
        for one in cast(Iterable[object], inner):
            yield from constants(one, depth + 1)


def reached(*roots: types.FunctionType, db: type) -> set[tuple[int, str]]:
    """The refusals named by the functions of the server's that these can call."""
    found: set[tuple[int, str]] = set()
    # By function, not by its code: every wrapper that one decorator makes has the same.
    pending, seen = list(roots), set[types.FunctionType]()
    while pending:
        function = pending.pop()
        if function in seen:
            continue
        seen.add(function)
        if not function.__module__.startswith("aibi."):
            # A wrapper put over one of the server's, as the suite's watch on a pin's release is:
            # what it holds.
            held = (cell.cell_contents for cell in function.__closure__ or ())
            pending += [
                one for one in held if callable_here(one) and one.__module__.startswith("aibi.")
            ]
            continue
        wrapped = getattr(function, "__wrapped__", None)
        if callable_here(wrapped):
            pending.append(wrapped)
        names = {
            name
            for code in codes_in(function.__code__)
            for name in (*code.co_names, *code.co_freevars)
        }
        given = {name: function.__globals__[name] for name in names if name in function.__globals__}
        cells = zip(function.__code__.co_freevars, function.__closure__ or (), strict=True)
        given |= {name: cell.cell_contents for name, cell in cells}
        # What an attribute's name can be of: a module, or a class or an instance of one that is
        # named. Those of the function's module too, one of which it may be given.
        owners: list[Any] = [
            Store,
            db,
            *(one for one in function.__globals__.values() if isinstance(one, type)),
        ]
        for each in given.values():
            owners.append(each if isinstance(each, (types.ModuleType, type)) else type(each))
        candidates = [
            *given.values(),
            *(vars(owner).get(name) for owner in owners for name in names),
        ]
        codes = names & CODES
        for each in candidates:
            codes |= set(constants(each))
        for name in codes:
            found.add((status(name), name))
            if name == "LIMIT_EXCEEDED":
                # The limit that a refusal names decides its status: any that the module knows.
                known = {each for each in function.__globals__.values() if isinstance(each, str)}
                found |= {(status(name, limit), name) for limit in known & LIMITS}
        for each in candidates:
            each = getattr(each, "__func__", each)
            each = each.fget if isinstance(each, property) else each
            if isinstance(each, types.FunctionType):
                pending.append(each)
            elif isinstance(each, type):
                made = (vars(one).get(name) for one in each.__mro__ for name in RUN_UNNAMED)
                pending += [
                    one
                    for one in (getattr(method, "__func__", method) for method in made)
                    if callable_here(one)
                ]
            elif isinstance(each, partial):
                pending += [one for one in (each.func, *each.args) if callable_here(one)]
            elif isinstance(each, (Mapping, tuple, frozenset)):
                inner = each.values() if isinstance(each, Mapping) else each
                pending += [one for one in cast(Iterable[Any], inner) if callable_here(one)]
            elif type(each).__module__.startswith("aibi."):
                # One of the server's own things, a set of places say: what it was made with.
                pending += [
                    one for one in getattr(each, "__dict__", {}).values() if callable_here(one)
                ]
    return found


LIMITS = frozenset(vars(errors)["_LIMITS"])


def refusals(server: Server) -> dict[str, list[list[Any]]]:
    db = type(server.store.db)
    guard = [
        each
        for module in (protection, errors)
        for owner in (module, *(one for one in vars(module).values() if isinstance(one, type)))
        if getattr(owner, "__module__", module.__name__) == module.__name__
        for each in vars(owner).values()
        if isinstance(each, types.FunctionType)
        and each.__module__ == module.__name__
        and each.__name__ not in ("status_of", "refusal_statuses")
    ]
    ends = {
        route.operation_id: route.endpoint
        for route in iter_route_contexts(server.app.routes)
        if callable_here(route.endpoint)
    }
    anywhere = reached(*guard, db=db)
    return {
        read: [[*pair] for pair in sorted(reached(ends[read], db=db) | anywhere)] for read in READS
    }


def test_the_file_has_every_refusal_that_each_read_can_give(server: Server) -> None:
    rendered = json.dumps(refusals(server), indent=1) + "\n"
    if os.environ.get("AIBI_WRITE_WEB_FIXTURES") == "1":
        FIXTURE.write_text(rendered, encoding="utf-8")
    assert FIXTURE.read_text(encoding="utf-8") == rendered


def test_what_the_page_takes_as_for_good_is(
    server: Server, sites: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The refusals of ``FINAL``, each at its read; asked for again once other work was done on the
    server, each is the same."""

    def propose(descriptor: str, value: str) -> int:
        wanted = ProposalInput(descriptor=descriptor, pointer="/definition", value=value)
        return propose_descriptor(server.store, "d", wanted, "agent:helper")

    def asked(dataset: str, path: str, params: Json) -> tuple[int, list[str]]:
        response = server.get(f"/operator/datasets/{dataset}{path}", params=params)
        return response.status_code, [one["code"] for one in response.json()["refusals"]]

    server.import_("d", sites)
    first = server.store.resolve("d").manifest
    server.curate("d", {"op": "set", "descriptor": "sites", "pointer": "/label", "value": "S"})
    assert server.post("/operator/datasets/d/withdraw", {"release": 1}).status_code == 200
    lost, decided, whole = (
        propose(LINK, "Calls"),
        propose("sites", "One"),
        propose("sites", "Two"),
    )
    assert server.post(f"/operator/datasets/d/proposals/{decided}/reject").status_code == 200
    opened = server.open("d")
    # The relationship is removed in the draft, which a proposal is of.
    gone = {"op": "remove_descriptor", "descriptor": LINK}
    draft = {"draft": server.change("d", opened, gone).json()["draft"]}
    server.import_("e", sites)
    server.import_("h", sites)
    withdrawn = {"release": server.store.resolve("h").manifest}
    assert server.post("/operator/datasets/h/withdraw", withdrawn).status_code == 200
    ended = {"draft": first}
    confirm = {"op": "confirm", "descriptor": "sites", "pointers": ["/definition"]}
    of_none = {**confirm, "descriptor": LINK}

    def worked(dataset: str, params: Json, edit: Json) -> tuple[int, list[str]]:
        body = {**params, "edits": [edit]}
        response = server.post(f"/operator/datasets/{dataset}/session/preview", body)
        return response.status_code, [each["code"] for each in response.json()["refusals"]]

    session, one, accept = "/session/changes", "/session/descriptors/sites", "/session/proposals"
    cases: list[tuple[str, str, Json, int, str]] = [
        ("d", "/queue", {"release": "1"}, 409, "RELEASE_WITHDRAWN"),
        ("h", "/withdrawal", withdrawn, 409, "RELEASE_WITHDRAWN"),
        ("d", f"/session/descriptors/{LINK}", draft, 404, "NOT_FOUND"),
        ("d", f"{accept}/{decided}", draft, 404, "UNKNOWN_PROPOSAL"),
        ("d", f"{accept}/{lost}", draft, 422, "UNKNOWN_DESCRIPTOR"),
        *(
            (dataset, path, params, 409, code)
            for dataset, params, code in (("d", ended, "CONFLICT"), ("e", ended, "NO_SESSION"))
            for path in (session, "/session/descriptors", one, f"{accept}/{whole}")
        ),
    ]
    edits: list[tuple[str, Json, Json, int, str]] = [
        ("d", ended, confirm, 409, "CONFLICT"),
        ("e", ended, confirm, 409, "NO_SESSION"),
        ("d", draft, of_none, 422, "UNKNOWN_DESCRIPTOR"),
        ("d", draft, {**confirm, "pointers": ["/fields/withhold_under_k"]}, 422, "INVALID_VALUE"),
    ]
    for others in ("f", "g"):
        for dataset, path, params, status_, code in cases:
            assert asked(dataset, path, params) == (status_, [code]), (dataset, path)
        for dataset, params, edit, status_, code in edits:
            assert worked(dataset, params, edit) == (status_, [code]), (dataset, edit)
        server.import_(others, sites)
    # Over the server's bound: of this draft there is no smaller answer.
    monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", 100)
    for path in (one, f"{accept}/{whole}"):
        for _ in range(2):
            assert asked("d", path, draft) == (422, ["LIMIT_EXCEEDED"]), path
            assert worked("d", draft, {**confirm, "pointers": ["/label"]})[0] == 422
