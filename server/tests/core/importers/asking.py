"""A re-import that asks for what is set and would end (SPEC D482), answered as an operator does."""

import contextlib
import itertools
import shlex
from collections.abc import Callable, Iterator, Mapping, Sequence
from functools import partial
from typing import Any
from unittest import mock
from weakref import WeakKeyDictionary

from aibi.core.importers import run
from aibi.core.importers.errors import ImportRefused
from aibi.core.importers.run import Published
from aibi.core.schema.operator import GivesUp
from aibi.core.schema.output import DataSegment
from aibi.core.schema.refusals import Refusal
from aibi.core.store.store import Store

ANY_OF = "gives_up.settings, any one of"
"""What the one refusal without a path names of what may be why the release does not hold."""
TRIED = "given up already, and not enough"
"""And of what the request gave up, without which it does not hold either."""
Refused = Mapping[str, Any]
"""A refusal as the wire has it."""


def fields(refusal: Refusal) -> set[str]:
    """The fields that a refusal says would end, an extension's member as ``extensions/…``; all of
    a descriptor as ``*``."""
    named = [
        part.data.partition("/")[2] for part in refusal.message if isinstance(part, DataSegment)
    ]
    return {
        each.removeprefix("fields/")
        for each in named
        if each.startswith(("fields/", "extensions/"))
    } or {"*"}


def ends(refusal: Refusal) -> list[str]:
    """What the refusal names for ``gives_up.settings``: the fields that end, or ``all``."""
    return ending(refusal.model_dump(mode="json"))


def ending(refusal: Refused) -> list[str]:
    """``ends`` of a refusal as the wire has it."""
    return answers(refusal).get("gives_up.settings", [])


def questions(refusals: Sequence[Refused]) -> dict[str, dict[str, list[str]]]:
    """What the refusals that ask of an id name, by the id; a release's own refusals are none."""
    return {
        each["path"].removeprefix("/descriptors/"): answers(each)
        for each in refusals
        if each["code"] == "CURATION_MOVED" and each["path"] is not None
    }


def others(refusals: Sequence[Refused], label: str = ANY_OF) -> list[tuple[str, str]]:
    """What the refusal without a path names under ``label``, each by its id and what of it."""
    found = [
        answers(each)
        for each in refusals
        if each["code"] == "CURATION_MOVED" and each["path"] is None
    ]
    assert len(found) <= 1, "one names them all"
    return [
        (at, slash + rest or "all")
        for one in found
        for name in one.get(label, ())
        for at, slash, rest in [name.partition("/")]
    ]


def at_fault(refusals: Sequence[Refused]) -> dict[str, list[str]]:
    """What is listed at the very places that a release is refused at, by the id: of a check of one
    column, which is why; of one that reads two descriptors, perhaps the other."""
    paths = {each["path"] for each in refusals if each["code"] != "CURATION_MOVED"}
    found: dict[str, list[str]] = {}
    for at, one in others(refusals):
        place = f"/descriptors/{at}{one.removeprefix('all')}"
        if any(f"{path}/".startswith(f"{place}/") for path in paths):
            found.setdefault(at, []).append(one)
    return found


def beside(refusals: Sequence[Refused]) -> list[tuple[str, str]]:
    """What is listed on the very descriptors that a release is refused at."""
    own = [each["path"] or "//" for each in refusals if each["code"] != "CURATION_MOVED"]
    ids = {each.split("/")[2] for each in own}
    return [(at, one) for at, one in others(refusals) if at in ids]


OF = ", for the release that --expected names and the source that --read names, alone:"
"""What ends each sentence above a command."""
OF_SOURCE = (
    ". Give expected and read with any answer, as alternatives does: it is of this release and "
    "this source alone"
)
"""What ends the message of each refusal that asks."""
STALE = "No read was given, or it is of another source, so nothing of the answer was taken. "
"""What begins it where the request answered about another source."""
UNASKED = (
    "Nothing is asked of this source: if it is the right one, send it without an answer. Nothing "
    "was published"
)
"""And what follows where there is nothing to ask."""
ADDS = f"With one of what is listed below added{OF}"
"""What stands above the command to add to."""
STATES = {
    "--same": "says that every id after --same is of the same table or column still",
    "--keeps": "keeps every field after --keeps",
    "--read": "and the source that --read names, alone:",
    "--gives-up-settings": "gives up every field after --gives-up-settings",
    "--expected": "for the release that --expected names and",
}
"""What a sentence says of an option that the command under it adds; of no other is there one."""


def unsaid(ran: Sequence[str], err: str) -> list[str]:
    """Each word of a printed command that the one which ``ran`` had not, where the sentence
    directly above it does not say what it does. To keep or give up an id is to do so with each
    field of it."""
    return [
        each
        for above, line in itertools.pairwise(["", *err.splitlines()])
        if line.startswith("    aibi ")
        for each in itertools.dropwhile(lambda word: word != "reimport", shlex.split(line))
        if each != "--" and not {each, each.partition("/")[0]} & {*ran}
        if (says := STATES.get(each.partition("=")[0])) is None or says not in above
    ]


def answers(refusal: Mapping[str, Any]) -> dict[str, list[str]]:
    """What a refusal's ``alternatives`` name for each member of the request."""
    found: dict[str, list[str]] = {}
    for each in refusal["alternatives"]:
        if "text" in each:
            found[each["text"]] = []
        else:
            found[[*found][-1]].append(each["data"])
    return found


def naming(refusals: Sequence[Refused]) -> dict[str, list[str]]:
    """All that ``refusals`` name to be given up, by the id: what ends, and what may be why."""
    found = {at: [*each.get("gives_up.settings", ())] for at, each in questions(refusals).items()}
    for at, one in others(refusals):
        found.setdefault(at, []).append(one)
    return {at: each for at, each in found.items() if each}


def keeping(refusals: Sequence[Refused]) -> dict[str, Any]:
    """The members of a request that keeps all that ``refusals`` say can be kept."""
    asked = questions(refusals)
    keeps = {at: each["keeps"] for at, each in asked.items() if "keeps" in each}
    return {"keeps": keeps, "read": reading(refusals)} if keeps else {}


ASKS = ("CURATION_MOVED", "PROTECTION_LOST")
"""The codes of the refusals that ask."""
OTHER = f"sha256:{'0' * 64}"
"""The digest of no source."""


def reading(refusals: Sequence[Refused], name: str = "read") -> str:
    """The ``read`` of the source that ``refusals`` ask about, or the ``expected`` of the release,
    which each that asks names (D488)."""
    [read] = {tuple(answers(each)[name]) for each in refusals if each["code"] in ASKS}
    [digest] = read
    return digest


def read_of(ask: Callable[[], object]) -> dict[str, str]:
    """The ``read`` of the source that ``ask``, a request with an answer, re-imports, for a test of
    what the answer does. It is taken where the server compares it, and nothing is built: asking
    first would publish where nothing is asked. ``test_same_source.py`` has it from the refusals."""
    found: list[str] = []
    digest = run.read_digest

    def taken(*given: Any) -> str:
        found.append(digest(*given))
        raise ImportRefused([])

    with mock.patch.object(run, "read_digest", taken), contextlib.suppress(ImportRefused):
        ask()
    return {"read": found[0]} if found else {}


class Asked:
    """What each re-import was asked last, by where its source is (``at``): the ``expected`` and the
    ``read`` that the refusal named. An answer that leaves one out is of the release and the source
    as they are, which a test that has changed either since has to say (D488)."""

    def __init__(self) -> None:
        self.named: dict[str, tuple[str, str]] = {}

    def refused(self, at: str, refusals: Sequence[Refused]) -> None:
        if any(each["code"] in ASKS for each in refusals):
            self.named[at] = (reading(refusals, "expected"), reading(refusals))

    def release(self, at: str, now: str) -> str:
        assert self.named.get(at, (now,))[0] == now, "a release came since it asked: give expected"
        return now

    def source(self, at: str, now: dict[str, str]) -> dict[str, str]:
        same = not now or self.named.get(at, ("", now["read"]))[1] == now["read"]
        assert same, "the source is another than it was when it asked: give read"
        return now


ASKED: WeakKeyDictionary[Store, Asked] = WeakKeyDictionary()
"""Of each store that is re-imported into by ``reimport_dataset`` itself."""


def answering(send: Callable[..., Published]) -> Callable[..., Published]:
    """``reimport_dataset``, whose answers are of the latest release and of the source as it is, if
    no ``expected`` or no ``read`` is given (``Asked``)."""

    def sent(store: Store, source: object, options: Any, *args: Any, **given: Any) -> Published:
        gives, at = given.get("gives_up"), f"{options.dataset} {source}"
        asked = ASKED.setdefault(store, Asked())
        if given.get("same") or given.get("keeps") or gives not in (None, GivesUp()):
            latest = store.latest(options.dataset)
            if given.get("expected") is None and latest is not None:
                given["expected"] = asked.release(at, latest.manifest)
            if given.get("read") is None:
                ask = partial(send, store, source, options, *args, **given)
                given |= asked.source(at, read_of(ask))
        try:
            return send(store, source, options, *args, **given)
        except ImportRefused as error:
            asked.refused(at, [each.model_dump(mode="json") for each in error.refusals])
            raise

    return sent


def tries(refusals: Sequence[Refused], had: Mapping[str, Any]) -> Iterator[dict[str, Any]]:
    """The members of each request that gives up what ``refusals`` ask for and ``had`` did not keep,
    and one thing of what may be why the release does not hold, and then that beside what was not
    enough. Where it does not hold, what cannot be kept is asked for and not given up: it may stand
    then."""
    asked, may, tried = questions(refusals), others(refusals), others(refusals, TRIED)
    keeps, ups = dict[str, list[str]](), dict[str, list[str]]()
    for of, fields_ in had.get("keeps", {}).items():
        can = asked.get(of, {}).get("keeps", ()) if of in asked else fields_
        keeps[of] = [one for one in can if {one, "all"} & {*fields_}]
    for of, fields_ in had.get("gives_up", {}).get("settings", {}).items():
        ups[of] = [one for one in fields_ if of not in asked and (of, one) not in tried]
    for of, each in asked.items():
        can = [one for one in each.get("keeps", ()) if one not in keeps.get(of, ())]
        ups[of] = can if may else each.get("gives_up.settings", [])
    for beside in ([], tried) if tried else ([],):
        for option in may or [("", "")]:
            gives = {of: [*each] for of, each in ups.items()}
            for of, one in (option, *beside):
                gives.setdefault(of, []).append(one)
            gives = {of: left for of, each in gives.items() if (left := [e for e in each if e])}
            stays = {
                of: left
                for of, each in keeps.items()
                if (left := [e for e in each if {e, "all"}.isdisjoint(gives.get(of, ()))])
            }
            yield {
                "gives_up": {"settings": gives},
                **({"keeps": stays, "read": had["read"]} if stays else {}),
            }


def given_up(
    store: Store, dataset: str, send: Callable[..., Any]
) -> tuple[Any, dict[str, set[str]]]:
    """What ``send`` publishes, and what it asked for and was given up: the fields by descriptor.

    ``send`` takes ``reimport_dataset``'s answer and what it is of. Where the release is refused,
    what is set at the place of a refusal is given up as well; where nothing is, each one
    that is listed on the same descriptor in turn. A refusal that names nothing so is raised, and
    so is one that comes after the last answer."""
    try:
        return send(), {}
    except ImportRefused as error:
        wire = [each.model_dump(mode="json") for each in error.refusals]
        asked = {at: each["gives_up.settings"] for at, each in questions(wire).items()}
        fault = at_fault(wire)
        ways = [fault] if fault else [{at: [one]} for at, one in beside(wire)] or [{}]
        if not asked and ways == [{}]:
            raise
    latest = store.latest(dataset)
    assert latest is not None
    for turn, way in enumerate(ways, 1):
        settings = {at: [*asked.get(at, ()), *way.get(at, ())] for at in {*asked, *way}}
        try:
            given = {"expected": latest.manifest, "read": reading(wire)}
            published = send(gives_up=GivesUp(settings=settings), **given)
        except ImportRefused:
            if turn == len(ways):
                raise
            continue
        named = {"all": "*"}
        return published, {
            at: {named.get(one, one.removeprefix("/fields/").removeprefix("/")) for one in some}
            for at, some in settings.items()
        }
    raise AssertionError("there is a way, or it was raised")
