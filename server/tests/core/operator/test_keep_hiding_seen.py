"""What an operator sets has in view what the latest file was read as (SPEC D482), through the
router and the core's importer: ``tests/core/store/test_keeping_ledger.py`` has the rule, over
every history of a field and of a relationship. Here are histories of a column's type in three
files; what is served where a coverage's relationship moves; and what a question says of a removal.

Mutants: an entry or a tombstone that keeps an older inference; a coverage, or a relationship of
which one field is set, that follows another parent in silence; a removal that is not said to be
one; a removal that is kept, answered as dropped; a check's token in a refusal."""

import itertools
import json
import re
from typing import Any

import pytest
from tests.core.importers.asking import ending, keeping, others
from tests.core.operator.harness import Cli
from tests.core.operator.test_curation_moved import OTHERS, codes, command, descriptors, set_, words
from tests.core.operator.test_every_field import WORKERS
from tests.core.operator.test_keep_hiding_related import (
    COVERED,
    FIRST,
    REL,
    Files,
    but,
    confirm,
    marks,
    remove,
)
from tests.core.operator.test_keep_hiding_ways import AREAS, ROWS, TEXT, ZIPS, File, told
from tests.core.store.test_keeping_ledger import Ledger

from aibi.core.catalog.cohorts import count_cohort
from aibi.core.catalog.service import Catalog
from aibi.core.schema.cohorts import CountCohort

Json = dict[str, Any]
Server = Any
CELLS = {"integer": ZIPS, "string": TEXT, "category": AREAS, None: [""] * ROWS}
"""By what the importer infers of them, cells of a column."""


def edit(column: str, did: str) -> Json:
    at = {"descriptor": column, "pointer": "/fields/datatype"}
    if did == "confirm":
        return {"op": "confirm", "descriptor": column, "pointers": [at["pointer"]]}
    return {"op": "remove", **at} if did == "remove" else {"op": "set", **at, "value": did}


def test_an_edit_between_any_two_files_has_the_last_one_in_view(server: Server) -> None:
    """Each history is a column of its own, and what is asked for is kept of every other one."""
    dids = ("nothing", "category", "confirm", "remove")
    histories = {
        f"h{at}": each
        for at, each in enumerate(
            itertools.product(itertools.product(CELLS, repeat=3), itertools.product(dids, repeat=2))
        )
        if each[0][0] is not None and each[1][0] != "nothing"
    }
    ledgers = {name: Ledger(files[0]) for name, (files, _) in histories.items()}
    file, asked = File(server), 0

    def body(step: int) -> Json:
        return file.write(**{name: CELLS[files[step]] for name, (files, _) in histories.items()})

    answer = server.post("/operator/datasets/d/import", body(0))
    assert answer.status_code == 200, answer.text
    for step in range(2):
        edits = [
            edit(f"t.{name}", dids_[step])
            for name, (_, dids_) in histories.items()
            if ledgers[name].edit(dids_[step])
        ]
        for start in range(0, len(edits), 200):
            server.curate("d", *edits[start : start + 200])
        now = {name: files[step + 1] for name, (files, _) in histories.items()}
        made = body(step + 1)
        asks = {f"t.{name}" for name, each in ledgers.items() if each.asks(now[name])}
        refused = file.send(made)
        found = {each["path"].rpartition("/")[2]: each for each in refused.json()["refusals"]}
        assert found.keys() == asks
        assert all(ending(each) == ["/fields/datatype"] for each in found.values())
        asked += len(asks)
        kept = {at for at in asks if int(at.removeprefix("t.h")) % 2}
        given = keeping([each for at, each in found.items() if at in kept])
        given["gives_up"] = {"settings": {at: ["/fields/datatype"] for at in asks - kept}}
        answer = file.send(made, **given, expected=server.store.latest("d").manifest)
        assert answer.status_code == 200, answer.text[:600]
        release = descriptors(server)
        for name, each in ledgers.items():
            if f"t.{name}" in asks - kept:
                each.mine = None
            each.seen = now[name]
            assert release[f"t.{name}"].fields.datatype == each.value, histories[name]
    assert asked > 200


def test_missing_codes_that_are_set_again_are_over_those_that_were_found(
    server: Server, file: File
) -> None:
    coded = ["NA", *ZIPS[1:]]
    file.import_(code=ZIPS)
    server.curate("d", set_("t.code", "missing_codes", {"NA": "UNKNOWN"}))
    assert codes(file.send(file.write(code=coded))) == []
    server.curate("d", set_("t.code", "missing_codes", {"NA": "UNKNOWN", ZIPS[0]: "UNKNOWN"}))
    assert codes(file.send(file.write(code=ZIPS[::-1]))) == [
        ("CURATION_MOVED", "/descriptors/t.code")
    ]


@pytest.fixture
def file(server: Server) -> File:
    return File(server)


# --- A relationship to another parent ------------------------------------------------------------

STAFF = {"sid": marks("q"), "job": marks("j", 3)}
PARENTS = {**FIRST, "staff.csv": STAFF}
MOVED = {
    **but("visits.csv", "pid", marks("q", 8)),
    "staff.csv": STAFF,
}
"""The visits are of another table's rows than they were."""


def without_visits(server: Server, dataset: str, table: str) -> tuple[int | None, int | None]:
    """How many of a table's rows have no visit, and of how many that is not known."""
    none = {"not": {"kind": "exists", "table": "visits"}}
    document = {
        "aibi": "1",
        "dataset": dataset,
        "unit": table,
        "cohorts": {"none": {"all": [none]}},
    }
    catalog = Catalog(server.store, registry=None, floor=None, workers=WORKERS)
    [found] = count_cohort(catalog, CountCohort(document=document)).counts
    return found.count.population.n_true, found.count.population.n_unknown


@pytest.mark.parametrize("keeps", [True, False], ids=["kept", "given up"])
def test_a_coverage_does_not_follow_its_relationship_in_silence(
    server: Server, keeps: bool
) -> None:
    """That every person's visits are here says nothing of the staff's."""
    files = Files(server)
    files.import_("d", PARENTS)
    assert files.takes("d", [COVERED]), files.said
    files.import_("plain", MOVED)
    body = files.write(MOVED)
    refused = server.post("/operator/datasets/d/reimport", body)
    assert codes(refused) == [("CURATION_MOVED", "/descriptors/cov:visits.pid")]
    [each] = refused.json()["refusals"]
    assert "all of it (the importer gives its relationship another parent now)" in words(each)
    given = keeping([each]) if keeps else {"gives_up": {"settings": {"cov:visits.pid": ["all"]}}}
    given["expected"] = server.store.latest("d").manifest
    answer = server.post("/operator/datasets/d/reimport", {**body, **given})
    assert told(answer)["cov:visits.pid"] == ("kept" if keeps else "removed")
    release = descriptors(server)
    assert release[REL].fields.parent_table == "staff"
    assert ("cov:visits.pid" in release) == keeps
    assert without_visits(server, "plain", "staff") == (0, 16)
    assert without_visits(server, "d", "staff") == ((16, 0) if keeps else (0, 16))
    again = server.post("/operator/datasets/d/reimport", body)
    assert codes(again) == [("NO_CHANGE", None)]


@pytest.mark.parametrize("name", ["child_columns", "cardinality", "parent_table"])
def test_a_relationship_is_moved_whole_by_any_field_that_is_set(server: Server, name: str) -> None:
    files = Files(server)
    files.import_("d", PARENTS)
    assert files.takes("d", [{**confirm(REL), "pointers": [f"/fields/{name}"]}]), files.said
    refused = server.post("/operator/datasets/d/reimport", files.write(MOVED))
    assert codes(refused) == [("CURATION_MOVED", f"/descriptors/{REL}")]
    assert ending(refused.json()["refusals"][0]) == ["all"]


# --- A removal ------------------------------------------------------------------------------------


def test_the_question_about_a_removal_says_so_and_what_each_answer_leaves(
    server: Server, run_cli: Cli
) -> None:
    files = Files(server)
    files.import_("d", PARENTS)
    assert files.takes("d", remove(REL)), files.said
    path = files.write(MOVED)["source"]["path"]
    refused = run_cli("reimport", "d", path)
    said = re.sub(r"\s+", " ", refused.err)
    assert f"{REL}, which was removed (the importer says otherwise now)" in said
    assert "What was removed stays out of the release then." in said
    assert "What was removed is in the release again then, as the importer proposes it." in said
    kept = run_cli(*command(refused.err, keeps=True))
    assert kept.code == 0, kept.err
    assert "1 kept as set" in kept.out, kept.out
    assert REL not in descriptors(server)
    path = files.write(PARENTS)["source"]["path"]
    given = run_cli(*command(run_cli("reimport", "d", path).err))
    assert given.code == 0, given.err
    assert descriptors(server)[REL].fields.parent_table == "people"


def test_a_removal_that_is_kept_is_answered_as_kept(server: Server) -> None:
    files = Files(server)
    files.import_("d", PARENTS)
    assert files.takes("d", remove(REL)), files.said
    body = files.write(MOVED)
    given = keeping(server.post("/operator/datasets/d/reimport", body).json()["refusals"])
    given["expected"] = server.store.latest("d").manifest
    assert told(server.post("/operator/datasets/d/reimport", {**body, **given})) == {REL: "kept"}


# --- What a check says ----------------------------------------------------------------------------


def test_no_token_is_in_a_refusal(server: Server, file: File) -> None:
    """A check of the values that are permissible names the one that is a missing code now."""
    values = [*AREAS[:3], "N/A-x", "N/A"]
    file.import_(code=[values[row % 4] for row in range(ROWS)])
    allowed = {"values": [{"value": each} for each in values]}
    server.curate("d", set_("t.code", "permissible_values", allowed))
    new = [[*AREAS[:3], "N/A"][row % 4] for row in range(ROWS)]
    refused = file.send(file.write(code=new))
    [each, own] = refused.json()["refusals"]
    assert codes(refused)[0] == OTHERS
    assert "A permissible value is not also a missing code: " in words(own), "as it always was"
    assert "N/A" not in json.dumps(each)
    assert others([each]) == [("t.code", "/fields/permissible_values")]


def test_a_draft_says_that_nothing_was_inferred_of_what_was_removed(
    server: Server, file: File
) -> None:
    """After a file with nothing to infer a type from; and what is put back has no inference
    either, so that the next file that has one is asked about."""
    file.import_(code=AREAS)
    server.curate("d", *remove("t.code", "datatype"))
    assert codes(file.send(file.write(code=[""] * len(AREAS)))) == []
    opened = server.open("d")
    changed = server.change("d", opened, set_("t.code", "datatype", "string"))
    draft = changed.json()["draft"]
    answer = server.get("/operator/datasets/d/session/changes", params={"draft": draft})
    [change] = answer.json()["changes"]
    assert change["tombstone_before"] == {"version": 1}
    assert "inferred" not in change["after"]["entry"]
    assert server.end("d", opened, draft, "publish").status_code == 200
    assert codes(file.send(file.write(code=AREAS))) == [("CURATION_MOVED", "/descriptors/t.code")]
