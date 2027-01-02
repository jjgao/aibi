"""The command lines that ``aibi`` prints (SPEC §11.2, D471): each says who asks which server, so
that it does the same wherever it is run, whoever the environment there names, and holds no secret.
The global options are the parser's own, so that a new one fails here until it is decided.

``web/tests/fixtures/notice-commands.json`` has each command that a notice of the operator screens
names after a write, and the writes it is named for; the page's own test (``fate-below.test.tsx``)
holds the notices to it. Here each is given to the parser, and the one that has a person look at
what was written is run after each of those writes."""

import ast
import inspect
import json
import re
import shlex
import shutil
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from tests.core.operator.harness import ADA, BASE_URL, Cli, Server
from tests.core.operator.test_accept_preview import propose

from aibi.core.operator import cli
from aibi.core.operator.cli import DEFAULT_SERVER
from aibi.core.schema.refusals import RefusalCode
from aibi.core.store import changes, sessions
from aibi.core.store.store import StoreRefused

GRACE = "Grace Hopper"
REPEATED = {
    "server": ("--server", "http://localhost:9"),
    "operator": ("--operator", GRACE),
    "ca_bundle": ("--ca-bundle", "certificates/the ca.pem"),
}
"""The global options that change who asks or where, each with a value that is not the default."""
NOT_REPEATED = {
    "help": "it asks nothing",
    "json": "how an answer is printed, which changes neither who asks nor where",
}
COMMANDS = {
    "changes to discard": "session discard",
    "changes to publish": "session publish",
    "a change not shown": "show",
    "a preview of an accept": "session accept",
    "a preview of edits": "session set",
    "an accept among the edits": "session preview",
    "the notes of an import": "queue",
    "proposers not known": "queue",
    "a re-import that asks": "reimport",
    "what a re-import ended": "queue",
    "the columns that a re-import has new": "queue",
    "a conflict, to list": "changes",
    "a conflict, to see whose": "status",
}
"""Every command line that is printed, by where, and the command that it is of."""
LINE = re.compile(
    r"^    (aibi .*)$|`(aibi [^`]*)`|(?:see|and) (aibi .*?)(?= and aibi |, which )", re.M
)

TOLD = re.compile(r"\(the command .*?, not printed here\)|^    the same command, .*$", re.M)

Run = Callable[..., Any]


def printed(text: str) -> list[str]:
    return [next(filter(None, found)) for found in LINE.findall(text)]


def told(text: str) -> list[str]:
    """What stands where a command line cannot be printed."""
    return [found.group().strip() for found in TOLD.finditer(text)]


def every_line(
    server: Server,
    run: Run,
    sites: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    read: Callable[[str], list[str]] = printed,
) -> dict[str, str]:
    """One command line of each kind of ``COMMANDS``, of commands run by ``run``, as ``read`` finds
    them."""

    def out(*argv: str, code: int = 0, **given: Any) -> str:
        ran = run(*argv, **given)
        assert ran.code == code, (argv, ran.err)
        text: str = ran.out + ran.err
        return text

    (sites / "marks.csv").write_bytes(b"mark_id,at\n1,2020-01-01\n2,2020-01-01\n3,soon\n")
    found: dict[str, str] = {}
    [found["the notes of an import"]] = read(out("import", "d", str(sites)))
    out("session", "open", "d")
    out("session", "set", "d", "sites", "/label", "--text", "Places")
    discard_or_publish = read(out("changes", "d"))
    found["changes to publish"], found["changes to discard"] = discard_or_publish
    with monkeypatch.context() as patched:
        patched.setattr(changes, "MAX_CHANGES_BYTES", 1)
        shows = read(out("changes", "d"))[:-2]
    assert len(shows) == 2, "the release and the draft both hold it"
    found["a change not shown"] = shows[0]
    number = str(propose(server, "sites", value="P"))
    [found["a preview of an accept"]] = read(out("session", "preview", "d", number))
    given = ("session", "set", "d", "sites", "/label", "--text", "Sites", "--preview")
    [found["a preview of edits"]] = read(out(*given))
    held = '{"edits": [{"op": "accept", "proposal": 1}]}'
    [found["an accept among the edits"]] = read(
        out("session", "change", "d", "-", "--preview", code=2, stdin=held)
    )
    stale = ("session", "publish", "d", "--expected", "sha256:" + "0" * 64)
    conflict = read(out(*stale, code=1))
    found["a conflict, to see whose"], found["a conflict, to list"] = conflict

    def refused(*given: Any, **named: Any) -> Any:
        raise StoreRefused(RefusalCode.DATASET_BUSY, "Busy")

    with monkeypatch.context() as patched:
        patched.setattr(sessions, "run_proposers", refused)
        [found["proposers not known"]] = read(out("session", "publish", "d"))
    out("session", "open", "d")
    out("session", "set", "d", "marks", "/fields/primary_key", '["mark_id", "at"]')
    out("session", "publish", "d")
    (sites / "marks.csv").write_bytes(b"mark_id,day\n1,2020-01-01\n2,2020-01-01\n3,soon\n")
    [command] = read(out("reimport", "d", str(sites), code=1))
    found["a re-import that asks"] = command
    words = shlex.split(command)
    assert "--gives-up-settings=marks.at" in words
    gives_up = [each for each in words if each.startswith(("--gives-up", "--expected", "--read"))]
    lines = read(out("reimport", "d", str(sites), *gives_up))
    found["what a re-import ended"], found["the columns that a re-import has new"], _ = lines
    return found


def as_read(line: str) -> Any:
    """What ``aibi`` reads of the line, once a shell has taken it apart."""
    words = shlex.split(line)
    assert words[0] == "aibi"
    if words[-3:-1] == ["session", "preview"]:
        words.append("1")  # the sentence asks for the proposal's number
    return cli._parser().parse_args(words[1:])  # pyright: ignore[reportPrivateUsage]


def test_every_global_option_is_decided() -> None:
    parser = cli._parser()  # pyright: ignore[reportPrivateUsage]
    options = {action.dest for action in parser._actions if action.option_strings}  # pyright: ignore[reportPrivateUsage]
    assert options == REPEATED.keys() | NOT_REPEATED.keys()


@pytest.fixture
def surveyed(make_server: Callable[..., Server], surveys: Any) -> Server:
    return make_server(name="surveyed", registry=surveys)


@pytest.mark.parametrize("flags", [(), *((name,) for name in REPEATED), tuple(REPEATED)])
@pytest.mark.parametrize("environment", [False, True], ids=["", "the environment names a server"])
def test_every_line_says_who_asks_which_server(
    surveyed: Server,
    sites: Path,
    tmp_path: Path,
    make_cli: Callable[..., Cli],
    monkeypatch: pytest.MonkeyPatch,
    flags: tuple[str, ...],
    environment: bool,
) -> None:
    """The environment always names Ada, as it would again where the line is run. The server is said
    where nobody named one too: where the line is run, the environment may name another."""
    own = surveyed.imports / "sites"
    shutil.copytree(sites, own)
    aibi = make_cli(surveyed, tmp_path / "state")
    environ = {"AIBI_SERVER": "http://127.0.0.1:7"} if environment else {}
    options = [word for name in flags for word in REPEATED[name]]
    outputs: list[str] = []

    def run(*argv: str, **given: Any) -> Any:
        ran = aibi(*options, *argv, **given, **environ)
        outputs.append(ran.out + ran.err)
        return ran

    lines = every_line(surveyed, run, own, tmp_path, monkeypatch)
    assert lines.keys() == COMMANDS.keys()
    assert DEFAULT_SERVER == BASE_URL
    expected: dict[str, str | None] = {
        "server": environ.get("AIBI_SERVER", DEFAULT_SERVER),
        "operator": ADA,
        "ca_bundle": None,
        **{name: REPEATED[name][1] for name in flags},
    }
    for where, line in lines.items():
        read = as_read(line)
        given = {name: getattr(read, name) for name in ("server", "operator")}
        given["ca_bundle"] = None if read.ca_bundle is None else str(read.ca_bundle)
        assert given == expected, (where, line)
        asked = read.command if read.command != "session" else f"session {read.action}"
        assert (asked, read.dataset) == (COMMANDS[where], "d"), line
        assert not read.json
    for output in outputs:
        assert surveyed.token not in output
        assert "ses_" not in output


def test_the_line_of_a_preview_records_the_name_that_the_preview_showed(
    server: Server, sites: Path, run_cli: Cli
) -> None:
    server.import_("d", sites)
    assert run_cli("session", "open", "d").code == 0
    number = str(propose(server, "sites", value="P"))
    for given in (
        ("session", "set", "d", "sites", "/label", "--text", "Places", "--preview"),
        ("session", "preview", "d", number),
    ):
        shown = run_cli("--operator", GRACE, *given).out
        assert f'"by": "operator:{GRACE}"' in shown
        assert run_cli(*shlex.split(shown.splitlines()[-1])[1:]).code == 0
        assert f'"by": "operator:{GRACE}"' in run_cli("changes", "d").out
        assert f'"by": "operator:{ADA}"' not in run_cli("changes", "d").out


# --- What the page's notices name -----------------------------------------------------------------

NOTICED: dict[str, list[str]] = json.loads(
    (Path(__file__).parents[4] / "web/tests/fixtures/notice-commands.json").read_text("utf-8")
)
SENDS = {line: line.split()[1] for line in NOTICED if line.endswith(" -- <dataset> <file>")}
"""The commands that send a file, with places that a person puts their values in (D475): each is run
as it stands in ``test_import_names.py``."""


SOURCES = {
    "aibi reimport --pack=<pack> --expected=<manifest> -- <dataset> <path>": {
        "<pack>": "surveys",
        "<path>": "'/srv/a b'",
    },
    "aibi reimport --connection --expected=<manifest> -- <dataset> <connection>": {
        "<connection>": "surveys"
    },
}
"""Those that read a source where it is, for a dataset that the page does not re-import (R88a)."""


def test_every_command_that_a_notice_names_is_the_parser_s() -> None:
    lines = [line for line in NOTICED if line.startswith("aibi show ")]
    assert {*lines, *SENDS, *SOURCES, "aibi replaces <dataset>"} == NOTICED.keys()
    assert sorted(SENDS.values()) == ["import", "reimport", "reimport"]
    for line, given in SOURCES.items():
        manifest = f"sha256:{'a' * 64}"
        for place, held in {**given, "<manifest>": manifest, "<dataset>": "d"}.items():
            line = line.replace(place, held)
        read = as_read(line)
        assert (read.command, read.dataset, read.expected) == ("reimport", "d", manifest)
        assert (read.source, read.pack, read.connection, read.upload) == (
            "/srv/a b" if "<pack>" in given else "surveys",
            "surveys" if "<pack>" in given else None,
            "<pack>" not in given,
            False,
        )
    for line in lines:
        assert set(re.findall("<[a-z]+>", line)) == {"<dataset>", "<descriptor>"}
        read = as_read(line.replace("<dataset>", "d").replace("<descriptor>", "sites"))
        assert (read.command, read.dataset, read.descriptor, read.release) == (
            "show", "d", "sites", None,
        )  # fmt: skip


@pytest.mark.parametrize("line", SENDS)
@pytest.mark.parametrize(
    "value",
    ["trees.csv", "Ada's $(trees) `x`.csv", "--json", "a b=c.csv", " a\u00a0b\u202e\\u200b.csv"],
)
def test_each_command_that_sends_a_file_gives_back_each_value(line: str, value: str) -> None:
    """Whatever a name holds, once it is quoted for a shell: as it was, and where it was put."""
    command, manifest = SENDS[line], f"sha256:{'a' * 64}"
    named = f"The {value}" if "--name=" in line else None
    given = {
        "<file name>": value,
        **({} if named is None else {"<dataset's name>": named}),
        **({"<manifest>": manifest} if command == "reimport" else {}),
        "<dataset>": "d",
        "<file>": value,
    }
    assert re.findall("<[^>]+>", line) == list(given)
    for place, held in given.items():
        line = line.replace(place, shlex.quote(held))
    read = as_read(line)
    assert (read.command, read.upload, read.original_name, read.name) == (
        command, True, value, named,
    )  # fmt: skip
    assert (read.dataset, read.source, read.pack) == ("d", value, None)
    if command == "reimport":
        assert (read.expected, read.read) == (manifest, None)
    else:
        assert read.after_withdrawal is True


def test_the_command_that_a_notice_has_a_person_look_with_shows_what_was_written(
    server: Server, sites: Path, run_cli: Cli
) -> None:
    """After each write that it is named for, once its session is published: what the notice says of
    the field is there, and it is of the descriptor that was written and of no other; or the
    descriptor is not."""
    server.import_("d", sites)
    [line] = [line for line in NOTICED if line.startswith("aibi show ")]

    def shown() -> dict[str, Any]:
        command = line.replace("<dataset>", "d").replace("<descriptor>", "sites")
        ran = run_cli("--json", *shlex.split(command)[1:])
        assert ran.code == 0, ran.err
        found: dict[str, Any] = json.loads(ran.out)["descriptor"]
        assert found["id"] == "sites"
        return found

    def entry(pointer: str) -> tuple[Any, Any]:
        held = shown()["curation"].get(pointer, {})
        return held.get("status"), held.get("by")

    stated = ("asserted", f"operator:{ADA}")
    seen: list[str] = []
    assert entry("/label") != stated
    server.curate("d", {"op": "confirm", "descriptor": "sites", "pointers": ["/label"]})
    assert entry("/label") == stated
    seen.append("confirm")
    # A proposal that is gone from the queue was accepted, whichever write is asked about.
    number = propose(server, "sites", value="Places")
    server.curate("d", {"op": "accept", "proposal": number})
    assert (shown()["definition"], entry("/definition")) == ("Places", stated)
    seen += ["accept", "reject"]
    server.curate("d", {"op": "remove", "descriptor": "sites", "pointer": "/definition"})
    assert shown().get("definition") is None
    seen.append("remove")
    typed = {"op": "set", "descriptor": "sites", "pointer": "/definition", "value": "Typed"}
    server.curate("d", typed)
    assert (shown()["definition"], entry("/definition")) == ("Typed", stated)
    seen.append("set")
    # Of a whole descriptor that was removed: the command is refused, for there is none of that id.
    derived = {"op": "value_map", "input": "name", "map": {"North": "north"}}
    fields = {"datatype": "category", "derived": derived}
    at, said = "sites.north", {"label": "North", "fields": fields}
    server.curate("d", {"op": "put", "descriptor": {"kind": "column", "id": at, **said}})
    command = shlex.split(line.replace("<dataset>", "d").replace("<descriptor>", at))[1:]
    assert json.loads(run_cli("--json", *command).out)["descriptor"]["id"] == at
    server.curate("d", {"op": "remove_descriptor", "descriptor": at})
    ran = run_cli("--json", *command)
    assert ran.code != 0
    assert "NOT_FOUND" in ran.out + ran.err
    seen.append("remove_descriptor")
    assert sorted(seen) == NOTICED[line]


# --- No line but by the one function --------------------------------------------------------------


def written_in(tree: ast.AST) -> Iterator[str]:
    """The texts of a module that a run may print: neither a docstring nor the parser's help, which
    names a command and is printed before anybody asks anything."""
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_parser":
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value
        yield from written_in(node)


def test_no_other_text_of_the_cli_holds_a_command() -> None:
    parser = cli._parser()  # pyright: ignore[reportPrivateUsage]
    [commands] = [action.choices for action in parser._actions if action.dest == "command"]  # pyright: ignore[reportPrivateUsage]
    assert commands is not None
    named = re.compile(rf"\baibi (?:{'|'.join(commands)}|-)")
    texts = list(written_in(ast.parse(inspect.getsource(cli))))
    assert "aibi" in texts, "the function's own"
    assert not [text for text in texts if named.search(text)]


# --- A shell reads what was given -----------------------------------------------------------------

HOSTILE = [
    "=ls",
    "=",
    "a=b",
    "~",
    "~root",
    "$HOME",
    "`id`",
    "$(id)",
    "it's",
    'the "one"',
    "a\\b",
    "*",
    "?[a]{b,c}",
    "#one",
    "!!",
    "a;b&c|d<e>f",
    "-x",
    "-a b; c",
    "--json",
    "--",
    " led by a space",
    "Zoë 名",
]
SHELLS = [found for name in ("sh", "bash", "dash", "zsh") if (found := shutil.which(name))]


def read_by(shell: str, line: str, where: Path) -> list[str]:
    """The words that ``shell`` gives ``aibi`` of the line; none where it does not run it."""
    script = f"aibi() {{ printf '%s\\0' \"$@\"; }}\n{line}\n"
    ran = subprocess.run([shell, "-c", script], cwd=where, capture_output=True, check=False)
    return ran.stdout.decode().split("\0")[:-1]


@pytest.mark.parametrize("value", HOSTILE)
def test_a_shell_gives_back_each_value_as_it_was(
    server: Server, sites: Path, run_cli: Cli, tmp_path: Path, value: str
) -> None:
    server.import_("d", sites)
    assert run_cli("session", "open", "d").code == 0
    options = (f"--operator={value}", f"--ca-bundle={value}")
    edit = ("session", "set", "d", "sites", "/label", f"--text={value}")
    ran = run_cli(*options, *edit, "--preview")
    assert ran.code == 0, ran.err
    line = ran.out.splitlines()[-1].strip()
    # As zsh reads it, which is not on every machine: it expands a bare word that begins so.
    assert not re.search(r"(?:^| )=", re.sub(r"'[^']*'|\"[^\"]*\"", "Q", line))
    assert SHELLS
    for shell in SHELLS:
        read = cli._parser().parse_args(read_by(shell, line, tmp_path))  # pyright: ignore[reportPrivateUsage]
        assert (read.operator, str(read.ca_bundle), read.text) == (value, value, value)


HIDDEN: dict[str, tuple[tuple[str, ...], dict[str, str], str]] = {
    "not drawn": (("--operator", "Ada\u200bLovelace"), {}, "with the --operator of"),
    "a line feed": (("--ca-bundle", "a\nb"), {}, "with the --ca-bundle of"),
    "a password": (("--server", "http://ada:secret@localhost"), {}, "with the --server of"),
    "a token": (
        (),
        {"AIBI_SERVER": "http://localhost/aibi_" + "a" * 43},
        "with the --server of",
    ),
    "two of them": (
        ("--operator", "Ada\u200bLovelace", "--server", "http://ada@localhost"),
        {},
        "with the --server and the --operator of",
    ),
}
"""Options that cannot be printed as they are, and what the CLI says of them."""


@pytest.mark.parametrize("name", HIDDEN)
def test_where_who_asks_cannot_be_printed_no_command_line_is(
    surveyed: Server,
    sites: Path,
    tmp_path: Path,
    make_cli: Callable[..., Cli],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    """At every place that prints one: it says in words which command it is, and what of this one
    it takes, and a shell in a directory of files named as any of its words runs no ``aibi``."""
    options, environ, words = HIDDEN[name]
    own = surveyed.imports / "sites"
    shutil.copytree(sites, own)
    aibi = make_cli(surveyed, tmp_path / "state")
    outputs: list[str] = []

    def run(*argv: str, **given: Any) -> Any:
        ran = aibi(*options, *argv, **given, **environ)
        outputs.append(ran.out + ran.err)
        return ran

    lines = every_line(surveyed, run, own, tmp_path, monkeypatch, told)
    assert lines.keys() == COMMANDS.keys()
    where = tmp_path / "files"
    where.mkdir()
    for output in outputs:
        assert not re.search(r"\baibi (?:-|[a-z-]+ d\b|session)", output)
        assert "`(" not in output  # nothing within backquotes, which a shell runs
        assert "secret" not in output
        assert "a" * 43 not in output
        assert not re.search(r"<[a-z-]+>", output)
    for place, said in lines.items():
        command = COMMANDS[place]
        if place == "a preview of edits":
            assert said.startswith("the same command, with the same input, without --preview")
        else:
            begins = "--expected=" if place == "a re-import that asks" else "d"
            assert said.startswith(f"(the command {command} {begins}"), (place, said)
            assert f"{words} this one, not printed here)" in said
        for word in re.findall(r"[\w-]+", said):
            (where / word).touch()
        for shell in SHELLS:
            assert read_by(shell, said, where) == [], (shell, said)
