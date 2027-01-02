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
it, or taken with no stem or another ending; either name changed on its way into the request; a
command printed that the blanking of standard error changes."""

import json
import re
import shlex
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import httpx
import pytest
from tests.core.importers.asking import answers
from tests.core.operator.harness import BASE_URL, Cli, Server, surveys_registry
from tests.core.operator.test_answering import ODD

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


PAGE = Path(__file__).parents[4] / "web/tests/fixtures/notice-commands.json"


def as_named(command: str, **given: str) -> list[str]:
    """The one command of a file's that the page names (``CLI_FILE`` in ``Ways.tsx``, held to its
    sentences by ``fate-below.test.tsx``) with exactly these places, as it stands, with a value in
    each of them."""
    places = {"file name": "original", "dataset's name": "name"}
    lines: dict[str, Any] = json.loads(PAGE.read_text("utf-8"))
    [line] = [
        one
        for one in lines
        if one.startswith(f"aibi {command} ")
        if {places.get(each, each) for each in re.findall("<([^>]+)>", one)} == given.keys()
    ]
    # A place is of one word with what stands before it.
    words = re.findall(r"(?:<[^>]+>|\S)+", line)
    return [
        re.sub("<([^>]+)>", lambda at: given[places.get(at[1], at[1])], word) for word in words[1:]
    ]


def test_the_command_that_the_page_names_replaces_the_release_that_was_shown(
    study: Server, run_cli: Cli, tmp_path: Path
) -> None:
    """Where the page does not re-import a dataset, it says: ``aibi replaces`` shows its latest
    release, and a file is sent over that one and no other, under its names. So a file that is named
    otherwise here is the next release of the same tables, with all that was set on them; and where
    another release came in between, which nobody here saw, nothing is published."""
    shown = run_cli(*as_named("replaces", dataset="d"))
    assert shown.code == 0, shown.err
    [manifest] = re.findall(r"^A re-import of d replaces @\d+ \((\S+)\)$", shown.out, re.M)
    [name] = re.findall(r"keeps both as they are: --name=(\S+)", shown.out)
    [table] = re.findall(r"found again as (\S+)", shown.out)
    file = tmp_path / ON_DISK
    file.write_bytes(FIRST + b"d,1014,6\n")
    names = {"original": f"{table}{file.suffix}", "name": name}
    line = as_named("reimport", **names, manifest=manifest, dataset="d", file=str(file))
    was = holds(study)
    done = run_cli(*line)
    assert done.code == 0, done.err
    now = holds(study)
    assert now.keys() == was.keys()
    assert all(now[each]["fields"]["identifier"] is True for each in HIDDEN)
    replaced = route(study, "replaces")
    assert replaced["name_held"]["value"] == "Study"

    file.write_bytes(FIRST + b"e,1015,7\n")
    late = run_cli(*line)
    assert (late.code, "CONFLICT" in late.err) == (1, True)
    assert route(study, "replaces") == replaced


def test_the_command_without_a_name_is_of_the_same_tables_and_the_source_names_the_dataset(
    study: Server, run_cli: Cli, tmp_path: Path
) -> None:
    """What the page names where no one name keeps both the dataset's label and its name (R88a),
    which the core's own importers alone never bring about: of one where a name would, it shows what
    the page says of the command, that without ``--name`` both can be replaced by the source's."""
    replaced = route(study, "replaces")
    file = tmp_path / ON_DISK
    file.write_bytes(FIRST + b"d,1014,6\n")
    was = holds(study)
    names = {"original": "patients.csv", "dataset": "d", "file": str(file)}
    done = run_cli(*as_named("reimport", **names, manifest=replaced["release"]))
    assert done.code == 0, done.err
    assert holds(study).keys() == was.keys()
    now = route(study, "replaces")
    assert now["label"] == replaced["label"] + 1
    assert [now[each]["value"] for each in ("label_held", "name_held")] == ["patients"] * 2


@pytest.mark.parametrize("by", ["pack", "connection"])
def test_the_command_that_the_page_names_for_a_dataset_of_another_importer_s(
    make_server: MakeServer, make_cli: Callable[..., Cli], tmp_path: Path, by: str
) -> None:
    """Each reads the source where it is, with the importer that it came by, over that release."""
    server = make_server(
        registry=surveys_registry(),
        databases={"db": {"kind": "sqlite", "path": "imports/db.sqlite"}},
    )
    run_cli, folder = make_cli(server, tmp_path / "cli"), server.imports / "the files"
    folder.mkdir()

    def write(rows: int) -> None:
        (folder / "patients.csv").write_bytes(FIRST + b"d,1014,6\n" * rows)
        with closing(sqlite3.connect(server.imports / "db.sqlite")) as made:
            made.execute("create table if not exists t (id text primary key)")
            made.execute("insert into t values (?)", (f"row {rows}",))
            made.commit()

    write(0)
    source: Json = {"connection": "db"} if by == "connection" else {"path": str(folder)}
    pack = {"pack": "surveys"} if by == "pack" else {}
    first = server.post("/operator/datasets/d/import", {"source": source, **pack})
    assert first.status_code == 200, first.text
    replaced = route(server, "replaces")
    write(1)
    given = {"connection": "db"} if by == "connection" else {"pack": "surveys", "path": str(folder)}
    line = as_named("reimport", **given, dataset="d", manifest=replaced["release"])
    done = run_cli(*line)
    assert done.code == 0, done.err
    now = route(server, "replaces")
    assert now["label"] == replaced["label"] + 1
    for same in ("importers", "label_held", "name_held", "tables"):
        assert now[same] == replaced[same], same
    write(2)
    late = run_cli(*line)
    assert (late.code, "CONFLICT" in late.err) == (1, True)


def test_the_command_that_the_page_names_after_a_withdrawal_imports_what_was_refused(
    server: Server, run_cli: Cli, tmp_path: Path
) -> None:
    """Every release was withdrawn, and the page's import is refused: the command does what that
    import was to do, under both its names, whatever the file is called here."""
    names = {"original_name": "patients.csv", "name": "Study"}
    first = sent(server, FIRST, **names)
    assert server.post("/operator/datasets/d/import", first).status_code == 200
    was = holds(server)
    assert server.post("/operator/datasets/d/withdraw", {"release": 1}).status_code == 200
    refused = server.post("/operator/datasets/d/import", sent(server, FIRST, **names))
    assert [each["code"] for each in refused.json()["refusals"]] == ["PROTECTION_LOST"]
    file = tmp_path / ON_DISK
    file.write_bytes(FIRST)
    both = {"original": "patients.csv", "name": "Study"}
    done = run_cli(*as_named("import", **both, dataset="d", file=str(file)))
    assert done.code == 0, done.err
    assert holds(server) == was
    assert route(server, "replaces")["name_held"]["value"] == "Study"


def test_without_the_names_it_is_another_table_and_another_dataset_s_name(
    study: Server, run_cli: Cli, tmp_path: Path
) -> None:
    """What the two options are for: the same file, as it is named here, asks of the table."""
    file = tmp_path / ON_DISK
    file.write_bytes(NEXT["gone"][0])
    asked = run_cli("reimport", "d", str(file), "--upload")
    assert asked.code == 1
    assert "--gives-up-settings=patients" in commands(asked.err)[-1]
    lines = asked.err.splitlines()
    [at] = [number for number, line in enumerate(lines) if "--original-name" in line]
    assert lines[at].startswith("The file's name names its table.")
    assert at < next(number for number, line in enumerate(lines) if "aibi " in line)
    asked = run_cli("reimport", "d", str(file), "--upload", "--original-name", "other.csv")
    assert asked.code == 1
    assert "/descriptors/patients:" in asked.err
    assert "The file's name names its table." not in asked.err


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


LONG_NAME = "My courses_" + "a" * 44
LONG_FILE = "diagnoses_and_procedures_by_admission_2019_2024_final_v2"
"""An ordinary name that holds a handle's shape inside it (``diagnoses_…``, D265)."""


@pytest.mark.parametrize(
    ("table", "name", "disk", "operator"),
    [
        ("patients", LONG_NAME, ON_DISK, None),
        ("patients", "Study", f"{LONG_FILE} (all).csv", None),
        ("patients", "Study", ON_DISK, LONG_NAME),
        (LONG_FILE, "Study", ON_DISK, None),
    ],
    ids=["the name", "the file here", "the operator", "the table's id"],
)
def test_no_command_is_printed_that_the_blanking_changes(
    server: Server,
    run_cli: Cli,
    tmp_path: Path,
    table: str,
    name: str,
    disk: str,
    operator: str | None,
) -> None:
    """What is on standard error is blanked, and a command with ``<secret>`` in it would send
    another value, or be read by a shell as a redirection. What is said in its place is followed
    here: added to the command that was run."""
    file = tmp_path / disk
    file.write_bytes(FIRST)
    names = ["--upload", f"--original-name={table}.csv", f"--name={name}"]
    asker = [] if operator is None else [f"--operator={operator}"]
    assert run_cli("import", "d", str(file), *names).code == 0
    server.curate(
        "d",
        {
            "op": "set",
            "descriptor": f"{table}.postcode",
            "pointer": "/fields/identifier",
            "value": True,
        },
    )
    file.write_bytes(NEXT["gone"][0])
    ran = [*asker, "reimport", "d", str(file), *names]
    asked = run_cli(*ran)
    assert asked.code == 1
    assert "    aibi " not in asked.err
    said = [line for line in asked.err.splitlines() if line.startswith("    the same command")]
    assert said
    if table == LONG_FILE:  # The server blanked the id, so it is to be given whole by hand.
        assert all(line.endswith("give that in full)") for line in said)
        assert "<secret>" in said[-1]
        return
    assert "<secret>" not in "".join(said)
    added = shlex.split(said[-1].partition(", with ")[2])
    done = run_cli(*ran, *added)
    assert done.code == 0, done.err
    found = route(server, "replaces")
    assert found["name_held"]["value"] == name
    assert [each["id"] for each in found["tables"]] == [table]


def test_a_usage_error_that_names_a_command_names_none_that_is_blanked(run_cli: Cli) -> None:
    accept = json.dumps({"edits": [{"op": "accept", "proposal": 1}]})
    for dataset in ("d", "courses_" + "a" * 44):
        ran = run_cli("session", "change", dataset, "-", "--preview", stdin=accept)
        assert ran.code == 2
        assert "<secret>" not in ran.err
        named = "session preview d`" if dataset == "d" else "the session preview command, given"
        assert named in ran.err


def recording(sent: list[tuple[str, Any]]) -> httpx.Client:
    """A client that keeps what is sent, takes an upload and refuses an import."""

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/uploads"):
            sent.append(("upload", None))
            return httpx.Response(200, json={"dataset": "d", "upload": UPLOAD, "bytes": 1})
        sent.append((request.url.path.rsplit("/", 1)[1], json.loads(request.content)))
        return httpx.Response(
            400,
            json={"refusals": [{"code": "INVALID_VALUE", "path": "/x", "message": []}]},
        )

    return httpx.Client(transport=httpx.MockTransport(answer), base_url=BASE_URL)


UPLOAD = "f" * 64 + ".csv"
NAMES = (*ODD, " led", "trailed ", " both ")
FILE_NAMES = (*(f"{each}.csv" for each in NAMES if each), "a/patients.csv", "a.b.CsV")


@pytest.mark.parametrize("command", ["import", "reimport"])
@pytest.mark.parametrize("how", ["--upload", "--connection", None], ids=str)
def test_the_names_are_sent_as_they_are_given(
    run_cli: Cli, tmp_path: Path, command: str, how: str | None
) -> None:
    file = tmp_path / ON_DISK
    file.write_bytes(FIRST)
    source = str(file) if how == "--upload" else "patients.csv"
    said = {"--upload": {"upload": UPLOAD}, "--connection": {"connection": source}}
    of = said.get(how or "", {"path": source})

    def body(*given: str) -> dict[str, Any]:
        sent: list[tuple[str, Any]] = []
        flags = () if how is None else (how,)
        ran = run_cli(command, "d", source, *flags, *given, client=recording(sent))
        assert ran.code == 1, ran.err
        [*uploads, (route_, body_)] = sent
        assert (len(uploads), route_) == (how == "--upload", command)
        assert body_.pop("source") == of
        return {key: value for key, value in body_.items() if value is not None}

    own = {"original_name": ON_DISK} if how == "--upload" else {}
    assert body() == own
    for value in NAMES:
        assert body(f"--name={value}") == {**own, "name": value}, value
    if how == "--upload":
        for value in FILE_NAMES:
            assert body(f"--original-name={value}") == {"original_name": value}, value


@pytest.mark.parametrize("command", ["import", "reimport"])
def test_a_name_of_a_file_that_the_server_would_not_read_so_is_refused_here(
    run_cli: Cli, tmp_path: Path, command: str
) -> None:
    """Empty or with no stem, which the server takes as not given; or with another ending than the
    file here, by which it reads. Nothing is sent."""
    file = tmp_path / ON_DISK
    file.write_bytes(FIRST)
    other = ("patients.txt", "patients.tsv", "patients.csv.1", "patients.csv.download")
    for names, says in (
        (("", "/", ".", ".csv", ".CSV"), "which has a stem before its ending"),
        (("patients", "..", "a/"), "has no ending: give it with the ending of the file"),
        (other, "has another ending than the file here"),
    ):
        for name in names:
            sent: list[tuple[str, Any]] = []
            ran = run_cli(
                command,
                "d",
                str(file),
                "--upload",
                f"--original-name={name}",
                client=recording(sent),
            )
            assert (ran.code, sent) == (2, []), name
            assert says in ran.err, name
    # Without --upload an empty one is given too.
    sent = []
    ran = run_cli(command, "d", str(file), "--original-name=", client=recording(sent))
    assert (ran.code, sent) == (2, [])
    assert "that --upload sends" in ran.err
    upper = tmp_path / "X.CSV"
    upper.write_bytes(FIRST)
    # Where the file here has no ending, a name without one is the server's to refuse.
    bare = tmp_path / "patients"
    bare.write_bytes(FIRST)
    for disk, name in ((file, "patients.CSV"), (upper, "patients.csv"), (bare, "patients")):
        sent = []
        ran = run_cli(
            command,
            "d",
            str(disk),
            "--upload",
            f"--original-name={name}",
            client=recording(sent),
        )
        assert (ran.code, len(sent)) == (1, 2), name


def test_an_id_given_in_full_is_not_shown_and_is_left_out(
    server: Server, run_cli: Cli, tmp_path: Path
) -> None:
    """Through the whole command: what the person gave is on standard error only as blanked."""
    file = tmp_path / ON_DISK
    file.write_bytes(FIRST)
    names = ["--upload", f"--original-name={LONG_FILE}.csv", "--name=Study"]
    assert run_cli("import", "d", str(file), *names).code == 0
    edit = {"op": "set", "pointer": "/fields/identifier", "value": True}
    server.curate("d", {**edit, "descriptor": f"{LONG_FILE}.postcode"})
    file.write_bytes(NEXT["gone"][0])
    ran = ["reimport", "d", str(file), *names]
    first = run_cli(*ran).err.splitlines()
    [said] = [line for line in first if line.startswith("    the same command")]
    of = [each for each in shlex.split(said.partition(", with ")[2]) if each.startswith("--re")]
    of += [each for each in shlex.split(said) if each.startswith("--expected=")]
    assert len(of) == 2
    extra = f"--gives-up-settings={LONG_FILE}.age"
    asked = run_cli(*ran, *of, extra)
    assert asked.code == 1
    assert "ses_and" not in asked.err
    [said] = [line for line in asked.err.splitlines() if line.startswith("    the same command")]
    assert (
        f"without --gives-up-settings={LONG_FILE}.age".replace(LONG_FILE, "diagno<secret>_v2")
        in said
    )


@pytest.mark.parametrize("gone", [True, False], ids=["gone", "found again"])
def test_the_line_of_a_file_s_name_is_said_of_a_table_that_is_gone(
    server: Server, run_cli: Cli, tmp_path: Path, gone: bool
) -> None:
    """Also where the id of the one that is gone is blanked, and not of a question about a field of
    a table that is found under its name."""
    table = LONG_FILE if gone else "patients"
    file = tmp_path / f"{table}.csv"
    file.write_bytes(FIRST)
    assert run_cli("import", "d", str(file), "--upload").code == 0
    edit = {"op": "set", "descriptor": table, "pointer": "/fields/primary_key"}
    server.curate("d", {**edit, "value": ["age"]})
    if gone:
        file = tmp_path / f"{table} (1).csv"
    file.write_bytes(b"id,postcode,age\na,1011,3\na,1012,3\n")
    asked = run_cli("reimport", "d", str(file), "--upload")
    assert asked.code == 1, asked.err
    assert ("all, expected" if gone else "keeps, /fields/primary_key") in asked.err
    assert ("The file's name names its table." in asked.err) == gone
