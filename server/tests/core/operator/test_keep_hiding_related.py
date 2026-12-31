"""What an operator set on tables, and between them, is in the next release too, or the re-import
asks (SPEC D482): keys, relationships, coverages, endpoints, derived columns, and a table's own
fields. ``test_keep_hiding.py`` has a column's.

**The domain.** ``SET``, each in every way it is set (over what is inferred, where nothing is,
confirmed, removed), under each of ``NEXT``, the next files. **The oracle** is the same release
made by hand: the new files imported on their own, and the same settings made there. Where nobody
was asked, the two have the same descriptors, field by field. Where somebody was, a session refuses
the settings over the new files, or the importer infers another thing there (or, of a coverage,
another parent of its relationship) than when they were made, so that nobody is asked for nothing;
and once that is given up, what ended is as in a release where it was never set.

Mutants: a relationship dropped where the importer proposes it no more; a derived column kept over
an input that it cannot read; a removal of a relationship consumed where what the importer infers of
it is new."""

import itertools
import zipfile
from collections.abc import Mapping
from typing import Any

import pytest
from tests.core.importers.asking import ending, keeping, tries
from tests.core.operator.test_curation_moved import codes, descriptors, set_

from aibi.core.importers import run
from aibi.core.importers.errors import refused as refused_
from aibi.core.schema.refusals import RefusalCode

Json = dict[str, Any]
Server = Any
Table = Mapping[str, list[Any]]
ROWS = 24
REL, COV = "rel:visits.pid", "cov:visits.pid"


def marks(mark: str, among: int = ROWS) -> list[Any]:
    return [f"{mark}{row % among}" for row in range(ROWS)]


PEOPLE: Table = {"pid": marks("p"), "mrn": marks("p"), "kind": marks("k", 3)}
VISITS: Table = {
    "vid": marks("v"),
    "code": marks("c"),
    "pid": marks("p", 8),
    "days": [row % 6 for row in range(ROWS)],
    "state": marks("s", 2),
    "when": [f"2024-01-{row % 9 + 1:02}" for row in range(ROWS)],
}
FIRST = {"people.csv": PEOPLE, "visits.csv": VISITS}


def but(table: str, column: str, cells: list[Any]) -> dict[str, Table]:
    """The files with other cells in a column."""
    return {**FIRST, table: {**FIRST[table], column: cells}}


NEXT: dict[str, dict[str, Table]] = {
    "in another order": {
        path: {name: cells[::-1] for name, cells in table.items()} for path, table in FIRST.items()
    },
    "one visit of nobody": but("visits.csv", "pid", [*marks("p", 8)[:-1], "p99"]),
    "visits of nobody": but("visits.csv", "pid", marks("q", 8)),
    "a visit without a person": but("visits.csv", "pid", [*marks("p", 8)[:-1], ""]),
    "no visit of a person": but("visits.csv", "pid", [""] * ROWS),
    "a person twice": but("people.csv", "pid", [*marks("p")[:-1], "p0"]),
    "an mrn twice": but("people.csv", "mrn", [*marks("p")[:-1], "p0"]),
    "a visit twice": but("visits.csv", "vid", [*marks("v")[:-1], "v0"]),
    "a code twice": but("visits.csv", "code", [*marks("c")[:-1], "c0"]),
    "days in words": but("visits.csv", "days", [*VISITS["days"][:-1], "some"]),
    "days in halves": but("visits.csv", "days", [*VISITS["days"][:-1], 1.5]),
    "a time in words": but("visits.csv", "when", [*VISITS["when"][:-1], "soon"]),
}


def confirm(descriptor: str) -> Json:
    return {"op": "confirm", "descriptor": descriptor}


def put(kind: str, identifier: str, **fields: Any) -> Json:
    given = {"kind": kind, "id": identifier, "label": identifier, "fields": fields}
    return {"op": "put", "descriptor": given}


def remove(descriptor: str, *fields: str) -> list[Json]:
    if not fields:
        return [{"op": "remove_descriptor", "descriptor": descriptor}]
    return [
        {"op": "remove", "descriptor": descriptor, "pointer": f"/fields/{field}"}
        for field in fields
    ]


def derived(identifier: str, operation: Json) -> Json:
    return put("column", identifier, derived=operation)


TO_MRN = [set_("people", "primary_key", ["mrn"]), set_(REL, "parent_columns", ["mrn"])]
COVERED = put("coverage", COV, relationship=REL, parents="all")
SET: dict[str, list[Json]] = {
    "a key confirmed": [{**confirm("visits"), "pointers": ["/fields/primary_key"]}],
    "a key set over another": [set_("visits", "primary_key", ["code"])],
    "a key of two": [set_("visits", "primary_key", ["code", "pid"])],
    "a key removed": remove("visits", "primary_key"),
    "a role": [set_("visits", "role", "event")],
    "a table confirmed": [confirm("visits")],
    "a relationship confirmed": [confirm(REL)],
    "one field of a relationship confirmed": [
        {**confirm(REL), "pointers": ["/fields/cardinality"]}
    ],
    "a relationship to another key": TO_MRN,
    "a relationship and all it needs": [confirm(REL), confirm("people"), confirm("visits")],
    "a relationship removed": remove(REL),
    "a coverage": [confirm(REL), COVERED],
    "a coverage of what is inferred": [COVERED],
    "a relationship of the operator's": [
        remove(REL)[0],
        put(
            "relationship",
            "rel:visits.by",
            child_table="visits",
            child_columns=["pid"],
            parent_table="people",
            parent_columns=["pid"],
            cardinality="many-to-one",
            role="by",
        ),
    ],
    "an endpoint": [
        set_("visits.days", "datatype", "time_offset"),
        set_("visits.days", "units", "d"),
        put("endpoint", "ep:last", table="visits", time_column="days", status_column="state"),
    ],
    "a derived column": [
        derived("visits.later", {"op": "arith", "operator": "+", "args": ["days", 1]})
    ],
    "a derived date": [
        derived("visits.since", {"op": "date_diff", "from": "when", "to": "when", "units": "d"})
    ],
}


class Files:
    def __init__(self, server: Server) -> None:
        self.server = server
        self.turns = itertools.count(1)
        self.said = ""

    def write(self, files: Mapping[str, Table]) -> Json:
        at = self.server.imports / f"r{next(self.turns)}.zip"
        with zipfile.ZipFile(at, "w") as written:
            for path, table in files.items():
                rows = zip(*table.values(), strict=True)
                lines = [",".join(table), *(",".join(map(str, row)) for row in rows), ""]
                written.writestr(path, "\n".join(lines))
        return {"source": {"path": str(at)}}

    def import_(self, dataset: str, files: Mapping[str, Table]) -> None:
        answer = self.server.post(f"/operator/datasets/{dataset}/import", self.write(files))
        assert answer.status_code == 200, answer.text

    def takes(self, dataset: str, edits: list[Json]) -> bool:
        """Whether a session takes the edits, and publishes them."""
        opened = self.server.open(dataset)
        changed = self.server.change(dataset, opened, *edits)
        draft, how = opened["draft"], "discard"
        if changed.status_code == 200:
            draft, how = changed.json()["draft"], "publish"
        ended = self.server.end(dataset, opened, draft, how)
        assert ended.status_code == 200, ended.text
        self.said = changed.text
        return changed.status_code == 200


def said(server: Server, dataset: str) -> dict[str, Json]:
    """What the latest release says, but who said it."""
    latest = server.store.latest(dataset).manifest
    left = {"curation", "version", "label"}
    return {
        each.id: each.model_dump(mode="json", exclude=left, exclude_none=True)
        for each in server.store.descriptors(latest)
        if each.kind != "dataset"
    }


def by_hand(edits: list[Json], were: Mapping[str, Json], now: Mapping[str, Json]) -> list[Json]:
    """The settings made over the new files: what was confirmed is put as it was, and what is not
    there is not removed."""
    found: list[Json] = []
    for edit in edits:
        name = edit["descriptor"]
        if edit["op"] == "confirm":
            if name.startswith("rel:"):
                # What was not confirmed on it is the importer's, as long as it proposes it.
                fields = dict(were[name]["fields"])
                if name in now and "pointers" in edit:
                    said_of = {each.removeprefix("/fields/") for each in edit["pointers"]}
                    fields = now[name]["fields"] | {k: fields[k] for k in said_of}
                found.append(put("relationship", name, **fields))
                continue
            pointers = [each.removeprefix("/fields/") for each in edit.get("pointers", ())]
            some = {k: v for k, v in were[name]["fields"].items() if k != "source"}
            found += [set_(name, each, some[each]) for each in pointers or some]
        elif edit["op"] == "remove_descriptor":
            found += [edit] if name in now else []
        elif edit["op"] == "remove":
            at = edit["pointer"].removeprefix("/fields/")
            found += [edit] if at in now[name]["fields"] else []
        elif edit["op"] == "set" and name.startswith("rel:") and name not in now:
            # What is not proposed any more is put, with what was set on it.
            at = edit["pointer"].removeprefix("/fields/")
            fields = {**were[name]["fields"], at: edit["value"]}
            found.append(put("relationship", name, **fields))
        else:
            found.append(edit)
    return found


def _at(release: Mapping[str, Json], identifier: str, pointer: str) -> Any:
    """What a release says at a field, or of a whole descriptor for ``all``."""
    found: Any = release.get(identifier)
    for token in pointer.split("/")[1:]:
        found = (found or {}).get(token)
    return found


@pytest.mark.parametrize("keeps", [False, True])
@pytest.mark.parametrize("next_", NEXT)
def test_what_is_set_between_tables_is_kept_or_asked_for(
    server: Server, next_: str, keeps: bool
) -> None:
    """And with ``keeps``, all that can be kept is: what is asked for then does not hold."""
    files = Files(server)
    made = NEXT[next_]
    for at, (name, edits) in enumerate(SET.items()):
        dataset, anew, plain = f"d{at}", f"anew{at}", f"plain{at}"
        files.import_(dataset, FIRST)
        were = said(server, dataset)
        assert files.takes(dataset, edits), (name, files.said)
        body = files.write(made)
        answer = server.post(f"/operator/datasets/{dataset}/reimport", body)
        given: Json = {}
        if keeps and answer.status_code == 409 and codes(answer) != [("NO_CHANGE", None)]:
            given = keeping(answer.json()["refusals"])
            if given:
                given["expected"] = server.store.latest(dataset).manifest
                answer = server.post(f"/operator/datasets/{dataset}/reimport", {**body, **given})
        files.import_(anew, made)
        now = said(server, anew)
        again = by_hand(edits, were, now)
        fits = not again or files.takes(anew, again)
        if answer.status_code == 200:
            assert fits, f"{name}: kept what no session takes"
            assert said(server, dataset) == said(server, anew), name
            continue
        assert {code for code, _ in codes(answer)} == {"CURATION_MOVED"}, (name, answer.text)
        ids = {
            each["path"].removeprefix("/descriptors/"): ending(each)
            for each in answer.json()["refusals"]
        }
        news = [
            _at(were, each, pointer) != _at(now, each, pointer)
            for each, pointers in ids.items()
            for pointer in pointers
        ]
        # A coverage is of whom its relationship is to.
        news += [
            _at(were, of, pointer) != _at(now, of, pointer)
            for of in ("rel:" + each[4:] for each in ids if each.startswith("cov:"))
            for pointer in ("/fields/parent_table", "/fields/parent_columns")
        ]
        assert not fits or any(news), f"{name}: asked for nothing"
        assert not (given and fits), f"{name}: what is kept holds"
        latest = server.store.latest(dataset).manifest
        turns = [(answer, given)]
        while True:
            assert len(turns) < 40, f"{name}: none is enough: {answer.text}"
            refusals, had = turns[0][0].json()["refusals"], turns.pop(0)[1]
            for tried in tries(refusals, had):
                sent = {**body, **tried, "expected": latest}
                again = server.post(f"/operator/datasets/{dataset}/reimport", sent)
                if again.status_code == 200:
                    break
                turns.append((again, tried))
            else:
                continue
            ids = tried["gives_up"]["settings"]
            break
        files.import_(plain, made)
        after = said(server, dataset)
        theirs = said(server, plain)
        for each, pointers in ids.items():
            for pointer in pointers:
                case = (name, each, pointer)
                assert _at(after, each, pointer) == _at(theirs, each, pointer), case


def test_nothing_ends_that_an_answer_did_not_name_whatever_file_came_in_between(
    server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each form of answer to the question of each file, over each other file: what ended was named
    by its field, or by ``all`` of what ends whole, or it is asked for; and a keep, which may name
    ``all`` of any id, keeps nothing of another file than its question's."""
    pid = VISITS["pid"]
    nexts = {
        "another order": NEXT["in another order"],
        "nobody": NEXT["one visit of nobody"],
        "a token": but("visits.csv", "pid", [*pid[:-1], "N/A"]),
        "numbers": {
            "people.csv": {**PEOPLE, "pid": [*range(ROWS)]},
            "visits.csv": {**VISITS, "pid": [row % 8 for row in range(ROWS)]},
        },
        "both": but("visits.csv", "pid", [*(["N/A"] * 9), *range(ROWS - 9)]),
    }
    files = Files(server)
    files.import_("d", but("visits.csv", "pid", [*pid[:-1], "NA"]))
    some = [{**confirm("visits.pid"), "pointers": ["/fields/datatype", "/fields/missing_codes"]}]
    some += [confirm(REL), {**confirm("people"), "pointers": ["/fields/primary_key"]}]
    assert files.takes("d", some), files.said
    latest = server.store.latest("d").manifest
    held = {
        (each.id, at)
        for each in server.store.descriptors(latest)
        for at, entry in each.curation.items()
        if entry.status == "asserted" and at != "/label"
    }
    published: list[set[tuple[str, str]]] = []

    def publish(store: Any, dataset: str, built: Any, *_: Any) -> str:
        published.append(
            {
                (each.id, at)
                for each in built.descriptors
                for at, entry in each.curation.items()
                if entry.status == "asserted"
            }
        )
        raise refused_(RefusalCode.NO_CHANGE, "It would be published")

    monkeypatch.setattr(run, "_publish", publish)
    bodies = {name: files.write(made) for name, made in nexts.items()}

    def sent(name: str, **given: Any) -> Any:
        published.clear()
        said_ = {"expected": latest, **given} if given else {}
        return server.post("/operator/datasets/d/reimport", {**bodies[name], **said_})

    asks = {name: sent(name) for name in nexts}
    asked = {name: [] if published else each.json()["refusals"] for name, each in asks.items()}
    asked["another order"] = []
    assert sum(map(bool, asked.values())) == 4
    ended = refusing = 0
    for name, refusals in asked.items():
        ids = {each["path"].removeprefix("/descriptors/"): ending(each) for each in refusals}
        every = {of: [at for each, at in held if each == of] for of in ids}
        all_ = {of: ["all"] for of in ids}
        kept = keeping(refusals)
        for other in nexts if ids else ():
            for form in (all_, ids, every, {**every, REL: ["all"]}):
                answer = sent(other, gives_up={"settings": form})
                case = (name, other, form)
                assert answer.status_code in (409, 422), (case, answer.text)
                asks = {at for code, at in codes(answer) if code == "CURATION_MOVED"}
                for of in form.keys() - {REL} if form is all_ else ():
                    assert not published, (case, "only what ends whole is named so")
                    if f"/descriptors/{of}" in asks:
                        assert ("INVALID_VALUE", f"/gives_up/settings/{of}/0") in codes(answer)
                        refusing += 1
                for of, at in held - published[0] if published else ():
                    ended += 1
                    assert {at, "all"} & {*form.get(of, ())}, case
            for keeps in (kept["keeps"], {of: ["all"] for of in kept["keeps"]}) if kept else ():
                answer = sent(other, **{**kept, "keeps": keeps})
                assert not published or other == name or not asked[other], (name, other)
                assert ("source is not the one" in answer.text) <= (other != name)
    assert ended > 3
    assert refusing > 3


def test_a_new_token_in_a_foreign_key_is_asked_for_and_not_the_relationship(
    server: Server,
) -> None:
    """Once it is a missing code again the relationship holds, and the operator's word of it is
    not lost; kept as it is, the token has no parent, and the relationship is asked for as well."""
    files = Files(server)
    tokens = {
        mark: but("visits.csv", "pid", [*marks("p", 8)[:-5], *[mark] * 5]) for mark in ("NA", "N/A")
    }
    confirmed = [{**confirm("visits.pid"), "pointers": ["/fields/missing_codes"]}, confirm(REL)]
    for dataset, keeps in (("given", False), ("kept", True)):
        files.import_(dataset, tokens["NA"])
        assert files.takes(dataset, confirmed), files.said
        body = files.write(tokens["N/A"])
        at = f"/operator/datasets/{dataset}/reimport"
        refused = server.post(at, body)
        assert codes(refused) == [("CURATION_MOVED", "/descriptors/visits.pid")]
        [each] = refused.json()["refusals"]
        assert ending(each) == ["/fields/missing_codes"]
        given = (
            keeping([each]) if keeps else {"gives_up": {"settings": {"visits.pid": ending(each)}}}
        )
        given["expected"] = server.store.latest(dataset).manifest
        answer = server.post(at, {**body, **given})
        if keeps:
            both = [("CURATION_MOVED", f"/descriptors/{at}") for at in (REL, "visits.pid")]
            assert codes(answer) == both, "either is enough"
            given["gives_up"] = {"settings": {REL: ["all"]}}
            answer = server.post(at, {**body, **given})
        assert answer.status_code == 200, answer.text
        release = {
            each.id: each
            for each in server.store.descriptors(server.store.latest(dataset).manifest)
        }
        assert (REL in release) is not keeps
        if not keeps:
            assert {each.status for each in release[REL].curation.values()} == {"asserted"}


def test_what_the_gate_drops_is_not_said_to_be_added(server: Server) -> None:
    """The operator's own type, over whole numbers that a new table refers to: the release has no
    such relationship (D482's limit), and what it says of it is that it was dropped."""
    files = Files(server)
    people = {**PEOPLE, "pid": [700 + row for row in range(ROWS)]}
    files.import_("d", {"people.csv": people})
    assert files.takes("d", [set_("people.pid", "datatype", "string")]), files.said
    visits = {**VISITS, "pid": [700 + row % 8 for row in range(ROWS)]}
    body = files.write({"people.csv": people, "visits.csv": visits})
    answer = server.post("/operator/datasets/d/reimport", body)
    assert answer.status_code == 200, answer.text
    assert REL not in descriptors(server)
    of = [each["happened"] for each in answer.json()["changes"] if each["descriptor"] == REL]
    assert of == ["dropped"]


def test_descriptors_are_read(server: Server) -> None:
    """The first files have what the settings are made of."""
    files = Files(server)
    files.import_("d", FIRST)
    found = descriptors(server)
    assert {REL, "visits.days"} <= found.keys()
    assert (found["people"].fields.primary_key, found["visits"].fields.primary_key) == (
        ["pid"],
        ["vid"],
    )
