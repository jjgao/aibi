"""The names that the CLI sends with an import and a re-import (SPEC D491, D226): the dataset's
(``--name``) and an uploaded file's (``--original-name``), which names its table.

**What must not happen:** a person who was asked by the operator's page goes on at the command line
with the same file, which has another name on their disk (``patients (1).csv``, of a second
download), and is asked something else there, whose printed answer publishes what nobody was asked
about: the whole table under another id, with nothing hidden in it. What a re-import asks, and its
``read`` (D488), are of both names. So the same file under the same names is asked the same by
either, and every command that is printed then is run here as it is printed.

Mutants: either option left out of the printed commands, or sent as the other; the file's own name
sent over the one that was given; ``--original-name`` taken without ``--upload``, or refused with
it."""

import shlex
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from tests.core.importers.asking import answers
from tests.core.operator.harness import Cli, Server

Json = dict[str, Any]
MakeServer = Callable[..., Server]

FIRST = b"id,postcode,age\na,1011,3\nb,1012,4\nc,1013,5\n"
HIDDEN = ("patients.age", "patients.postcode")
ON_DISK = "patients (1).csv"
NEXT: dict[str, tuple[bytes, list[tuple[str, str]]]] = {
    "gone": (
        b"id,age\na,3\nb,4\nc,5\n",
        [("CURATION_MOVED", "/descriptors/patients.postcode")],
    ),
    "read otherwise": (
        b"id,postcode,age\na,1011 AB,3\nb,1012,4\nc,1013,5\n",
        [("CURATION_MOVED", "/descriptors/patients.postcode")],
    ),
    "both": (
        b"id,postcode\na,1011 AB\nb,1012\nc,1013\n",
        [
            ("CURATION_MOVED", "/descriptors/patients.age"),
            ("CURATION_MOVED", "/descriptors/patients.postcode"),
        ],
    ),
}
"""A file that comes next, and what it is asked about."""


def route(server: Server, what: str) -> Json:
    found: Json = server.get(f"/operator/datasets/d/{what}").json()
    return found


def sent(server: Server, content: bytes, **names: Any) -> Json:
    """The body of an import of a file as the page sends it: uploaded, and named."""
    headers = {"Content-Type": "application/octet-stream"}
    path = "/operator/datasets/d/uploads?extension=csv"
    uploaded = server.client.post(path, content=content, headers={**server.headers(), **headers})
    assert uploaded.status_code == 200, uploaded.text
    return {"source": {"upload": uploaded.json()["upload"]}, **names}


@pytest.fixture
def study(server: Server) -> Server:
    """A dataset with a name of its own, and two columns that an operator hid: what the codes are,
    and their type."""
    body = sent(server, FIRST, original_name="patients.csv", name="Study")
    assert server.post("/operator/datasets/d/import", body).status_code == 200
    for each in HIDDEN:
        for field, value in (("identifier", True), ("datatype", "category")):
            edit = {"op": "set", "descriptor": each, "pointer": f"/fields/{field}", "value": value}
            server.curate("d", edit)
    return server


def holds(server: Server) -> dict[str, Json]:
    """What the latest release has of each descriptor, without who said it and when, nor where the
    source was."""
    latest = server.store.latest("d")
    assert latest is not None
    said = [
        each.model_dump(mode="json", include={"id", "label", "definition", "fields"})
        for each in server.store.descriptors(latest.manifest)
    ]
    for each in said:
        each["fields"].pop("source", None)
    return {each["id"]: each for each in said}


def commands(err: str) -> list[list[str]]:
    lines = [line.strip() for line in err.splitlines() if line.startswith("    aibi ")]
    return [shlex.split(line)[1:] for line in lines]


@pytest.mark.parametrize("which", [0, -1])
@pytest.mark.parametrize("case", NEXT)
def test_a_file_under_another_name_here_is_asked_what_the_page_was_asked(
    study: Server, run_cli: Cli, tmp_path: Path, case: str, which: int
) -> None:
    content, asks = NEXT[case]
    replaced = route(study, "replaces")
    names = {"original_name": "patients.csv", "name": replaced["name"]}
    body = sent(study, content, **names, expected=replaced["release"])
    page = study.client.post("/operator/datasets/d/reimport", json=body, headers=study.headers())
    refusals = page.json()["refusals"]
    assert [(each["code"], each["path"]) for each in refusals] == asks
    [read] = answers(refusals[0])["read"]

    file = tmp_path / ON_DISK
    file.write_bytes(content)
    given = ["--upload", "--original-name", "patients.csv", "--name", replaced["name"]]
    asked = run_cli("reimport", "d", str(file), *given, "--expected", replaced["release"])
    assert asked.code == 1
    for _, path in asks:
        assert path in asked.err
    was, words = holds(study), list[str]()
    for _ in asks:  # To keep what can be kept asks about the rest once more (D482).
        printed = commands(asked.err)
        assert printed
        for each in printed:
            # One ``read`` is one source under one pair of names, and so one set of questions.
            assert f"--read={read}" in each
            assert {*each} >= {"--original-name=patients.csv", "--name=Study"}
        words = printed[which]
        if (asked := run_cli(*words)).code == 0:
            break
    assert asked.code == 0, asked.err
    now = holds(study)
    gives = {each for each in words if each.startswith("--gives-up-settings=")}
    gone = {"patients.postcode": b"postcode", "patients.age": b"age"}
    assert was.keys() - now.keys() == {at for at, name in gone.items() if name not in content}
    assert now.keys() <= was.keys(), "no table or column of another name"
    for at in now.keys() - {"patients.postcode"}:
        assert now[at] == was[at], at
    # What the command names ends, and nothing else of what was set.
    if (held := now.get("patients.postcode")) is not None:
        type_ = "--gives-up-settings=patients.postcode/fields/datatype"
        assert held["fields"]["identifier"] is True
        assert (held["fields"]["datatype"] == "category") or type_ in gives
    assert route(study, "replaces")["name_held"]["value"] == "Study"


def test_without_the_names_it_is_another_table_and_another_dataset_s_name(
    study: Server, run_cli: Cli, tmp_path: Path
) -> None:
    """What the two options are for: the same file, as it is named here, asks of the table."""
    file = tmp_path / ON_DISK
    file.write_bytes(NEXT["gone"][0])
    asked = run_cli("reimport", "d", str(file), "--upload")
    assert asked.code == 1
    assert "--gives-up-settings=patients" in commands(asked.err)[-1]


@pytest.mark.parametrize("command", ["import", "reimport"])
def test_an_uploaded_file_is_named_as_it_is_said_or_as_it_is_here(
    server: Server, run_cli: Cli, tmp_path: Path, command: str
) -> None:
    file = tmp_path / ON_DISK
    for given, table, name in (
        ((), "patients_1", "patients (1)"),
        (("--original-name=patients.csv",), "patients", "patients"),
        (("--name=Study",), "patients_1", "Study"),
        (("--original-name=patients.csv", "--name=Study"), "patients", "Study"),
    ):
        dataset = f"d{len(server.store.datasets())}"
        if command == "reimport":
            assert run_cli("import", dataset, str(people(server))).code == 0
        file.write_bytes(FIRST)
        done = run_cli(command, dataset, str(file), "--upload", *given)
        assert done.code == 0, done.err
        found = server.get(f"/operator/datasets/{dataset}/replaces").json()
        assert [each["id"] for each in found["tables"]] == [table]
        assert (found["label_held"]["value"], found["name_held"]["value"]) == (name, name)


def people(server: Server) -> Path:
    path = server.imports / "people.csv"
    path.write_bytes(b"who\nx\ny\n")
    return path


def test_the_name_that_a_re_import_gives_keeps_the_dataset_s(server: Server, run_cli: Cli) -> None:
    """Of a file on the server too, where the name is the file's without it."""
    path = people(server)
    assert run_cli("import", "d", str(path), "--name", "Study").code == 0
    path.write_bytes(b"who\nx\ny\nz\n")
    kept = route(server, "replaces")["name"]
    assert run_cli("reimport", "d", str(path), "--name", kept).code == 0
    assert route(server, "replaces")["label_held"]["value"] == "Study"
    path.write_bytes(b"who\nx\n")
    assert run_cli("reimport", "d", str(path)).code == 0
    assert route(server, "replaces")["label_held"]["value"] == "people"


@pytest.mark.parametrize("command", ["import", "reimport"])
@pytest.mark.parametrize("how", [(), ("--connection",)])
def test_a_source_that_is_not_uploaded_takes_no_file_s_name(
    server: Server, run_cli: Cli, command: str, how: tuple[str, ...]
) -> None:
    path = people(server)
    if command == "reimport":
        assert run_cli("import", "d", str(path)).code == 0
    had = [each.label for each in server.store.labels("d")]
    refused = run_cli(command, "d", str(path), *how, "--original-name", "patients.csv")
    assert refused.code == 2
    assert "--original-name is the name of a file that --upload sends" in refused.err
    assert [each.label for each in server.store.labels("d")] == had
