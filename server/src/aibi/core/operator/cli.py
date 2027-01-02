"""``aibi``, the operator CLI (SPEC §11.2, D262, D267, D268).

It talks to the operator router over HTTP only, and imports no store, importer or server module,
so the server process stays the only writer of the store.

- **The server** is ``--server`` or ``AIBI_SERVER``, ``http://127.0.0.1:8000`` by default. The
  curator token goes over plain HTTP only to a loopback host; any other server is ``https``.
- **The token** comes from ``AIBI_TOKEN`` or, on a terminal, a prompt that does not echo; never
  from a flag, which would land in the shell's history and ``ps``, or a file.
- **The operator** is ``--operator`` or ``AIBI_OPERATOR``, with no default: a login name would
  record a name nobody chose (Q7).
- **HTTP**: no proxy from the environment (it would carry the token to a third party), no
  redirect followed, TLS verified (``--ca-bundle`` names a CA file); changes wait for their
  answer, reads time out after 120 seconds.
- **Output**: every string from the server is printed with the code points of the visible form
  escaped (``escaped``, A6, D312), a refusal as its code, path and message; ``--json`` prints
  each answer's JSON, indented, with those characters written as JSON escapes: the same JSON value
  the server sent.
- **Arguments** never hold a secret: one that holds a token's or a handle's shape standing alone
  (``SECRET_ALONE_RE``), as written or percent-decoded (``holds_secret``), is a usage error
  before any request (a longer word that holds the shape is a name, D265), and so is
  a dataset that is not an identifier, since a dataset goes into a URL. A usage error repeats no
  value argparse quotes (``_Parser.error``), and every message the CLI writes has token and
  handle shapes blanked.
- **A draft's changes** (``aibi changes``, D463) come in pages, which are printed once every one is
  read and all are of one state (the session, its draft and the proposals accepted in it); a
  session that moved in between is refused. ``--json`` prints them as one object. The state is
  printed with the commands that take it: ``aibi session publish`` and ``discard`` given
  ``--state`` are refused once the session is at another, so that they do what was listed.
- **What an accept would change** (``aibi session preview``, D466) is printed as a draft's changes
  are, for the draft that is open now, held by this CLI or not; it ends with the ``aibi session
  accept`` that expects that draft and names the content that was shown (``--content``, for one
  proposal). ``--json`` prints the answer.
- **What a re-import would replace** (``aibi replaces``, D472) is the latest release with the names
  its tables' sources had. ``aibi reimport`` sends what its flags give up of what keeps small counts
  hidden (``--gives-up TABLE``, ``--gives-up-disclosure``) and the ids that are of the same table or
  column still (``--same ID``) or on which what is set is left behind, or ends
  (``--gives-up-settings ID``), or stays over what the importer infers now (``--keeps ID``, of the
  source that asked, ``--read``), all of the release that asked (``--expected``, D476, D482), and
  ``aibi import`` whether it starts anew (``--after-withdrawal``): the server refuses what is lost
  and not named, and the CLI never tries again with a flag by itself.
- **The names of an import and a re-import** (D491): ``--name``, the dataset's, and
  ``--original-name``, an uploaded file's name for the server, which has a stem and the ending of
  the file here. It names the table of a text or Parquet file; of a workbook or a ``.zip`` it
  names the dataset alone (D226). Without it an upload has its name on this disk, and without
  ``--name`` the source gives the dataset's (an upload, the stem of the name it is sent under).
  What a re-import asks is of both, so a command that answers it repeats them.
- **What other edits would change** (``--preview`` on the six commands that make them, D471) is
  printed the same way, after the edits in their order, with what is before and after and who is
  served by it in the page's words (D481): of the draft ``--expected`` names, or else
  of the one that is open now. It needs no handle and leaves the state file as it is. It ends with
  the same command without ``--preview``, that expects that draft and that state (``--state``) and,
  where the edits are read from a file, names them (``--edits-content``); or, where that line could
  not give them again as they were (standard input is spent, or an argument is not printed as it
  is), with what to give the command. A change request that holds an ``accept`` has no preview.
- **What a withdrawal would change** (``aibi withdraw --preview``, D490) is printed in the page's
  words. It ends with the same command, that names the release by its manifest and the releases
  that it was worked out from by ``--state``: refused once one was published or withdrawn since.
- **A command line that is printed** says who asks which server, through one function
  (``_command``): the server, the default one too, and the operator's name, always, and
  ``--ca-bundle`` where it was given; since the line may be run where the environment gives others,
  and would then ask another server or record another name (D471). Each word is quoted for a POSIX
  shell and zsh. Where one of the three is not printed as it is, or holds a secret, no command line
  is printed: the same function says in words which command it is and what of this one it takes.
  The token and a handle are never in one.
  The refusals and what answers them are blanked, so a command that answers a re-import is printed
  only where blanking leaves it as it is, and else is said in words (D491).
- **Sessions** (D267): ``$XDG_STATE_HOME/aibi/sessions.json`` (``~/.local/state`` by default),
  mode 0600 in a 0700 directory, written atomically, keeps each (server, dataset)'s handle and the
  last draft this CLI saw (``SessionState``). A change sends that draft as ``expected``, never one
  fetched afresh, which would defeat conflict detection (§12.3). Opening, taking over and each
  change replace the entry; publishing and discarding forget it; a handle given by ``--handle -``
  (read from standard input, or from a prompt that does not echo on a terminal) or
  ``AIBI_HANDLE``, and ``--expected``, override it. A handle is never an argument. Two CLIs
  writing the file at once: the last writer wins.
- **Erasure keys** (D269) are read as a JSON array from standard input, or from a prompt that does
  not echo on a terminal, never from an argument: an erased person's key would stay in the
  shell's history and show in ``ps``.
- **Files** a command reads are UTF-8; one that is not is a usage error.
- **Arguments and the environment are UTF-8**: an argument, or a value of ``AIBI_SERVER``,
  ``AIBI_OPERATOR``, ``AIBI_TOKEN`` or ``AIBI_HANDLE`` (``SENT``), that is not (a lone surrogate,
  as Python reads bytes that are not UTF-8) is a usage error before anything else, naming no
  value; ``XDG_STATE_HOME`` (``PATHS``) is a local path, used as given (D268, D398).
- **Exit codes**: 0 done, 1 refused, 2 usage (a missing token, operator or handle), 3 the server
  unreachable, 130 interrupted (the server may still finish the operation).
"""

import argparse
import contextlib
import getpass
import json
import os
import re
import shlex
import ssl
import sys
import tempfile
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass
from functools import partial
from pathlib import Path, PurePosixPath
from typing import NoReturn, TextIO, cast

import httpx
from pydantic import BaseModel, JsonValue

from aibi.core.operator.auth import is_loopback_host, is_token, valid_name
from aibi.core.operator.client import (
    Answer,
    OperatorClient,
    Refused,
    Unreachable,
    unbounded_json,
)
from aibi.core.schema.curation import CurationQueue
from aibi.core.schema.ids import is_identifier
from aibi.core.schema.jsonio import JsonError, escape_token, parse_json
from aibi.core.schema.operator import (
    ALL,
    ANY_OF,
    TRIED,
    AcceptPreview,
    Datasets,
    DatasetState,
    DescriptorShown,
    DisclosureChange,
    DraftChange,
    DraftChanged,
    DraftChanges,
    DraftNext,
    EditsPreview,
    ErasedOut,
    HeldText,
    ImportPublished,
    LoggedIssuance,
    OpenSession,
    ProposalsRejected,
    ProposersRan,
    Pruned,
    Rejected,
    Replaces,
    SessionEnded,
    SessionOpened,
    SessionPublishedOut,
    Uploaded,
    Withdrawn,
    WithdrawPreview,
)
from aibi.core.schema.output import DataSegment, Output, Segment, TextSegment
from aibi.core.schema.refusals import (
    SECRET_BLANK,
    Refusal,
    RefusalCode,
    blank,
    holds_secret,
)
from aibi.core.schema.visible import escape, unsafe

DONE, REFUSED, USAGE, UNREACHABLE, INTERRUPTED = 0, 1, 2, 3, 130
HANDLE_SHAPE = re.compile(r"^ses_[A-Za-z0-9_-]{43}$")
STDIN = "-"
SENT = ("AIBI_SERVER", "AIBI_OPERATOR", "AIBI_TOKEN", "AIBI_HANDLE")
"""The environment variables whose values reach a request's URL, a header or a body, and so must
be UTF-8 text (D268, D398)."""
PATHS = ("XDG_STATE_HOME",)
"""The environment variables that name a local path, used as the file system gives it and never
sent (D268, D398). ``HOME``, which the default state directory takes from ``Path.home()``, is
read from the process's own environment and not from the mapping the CLI is given, and is a path
of the same kind."""
DEFAULT_SERVER = "http://127.0.0.1:8000"
STATE_FORMAT = "aibi.cli-sessions/1"
EDITING = ("change", "set", "confirm", "remove", "put", "remove-descriptor")
"""The session commands that make edits, but ``accept``: each has a ``--preview`` (D471)."""
FROM_A_FILE = ("change", "put")
"""Those of them whose edits are not on the command line: they are read again when they are made."""

_LINES = frozenset("\t\n")
"""What the visible form keeps raw and one line of output does not: a text from data makes no line
of its own."""
_QUOTING = re.compile(
    r"^(?P<kept>.*?(?:unrecognized arguments|invalid choice|invalid [\w ]+ value|ambiguous "
    r"option)): .*$",
    re.DOTALL,
)
"""The argparse messages that quote what was given, which could be a secret or an erasure key."""


def _visible(text: str, written: Callable[[str], str], also: frozenset[str] = frozenset()) -> str:
    """``text`` with the unsafe code points of the visible form (``visible.unsafe``, D312), and
    ``also``, as ``written`` writes each."""
    found = {ord(point): written(point) for point in set(text) if point in also or unsafe(point)}
    return text.translate(found) if found else text


def escaped(text: str) -> str:
    """``text`` on one line, with the code points the server's page and the web write as escapes
    (D312: controls, format characters such as the bidi ones, the zero-width space, the soft hyphen
    and the tag characters, the line and paragraph separators), a tab and a line feed as
    ``\\xNN``, ``\\uNNNN`` or ``\\UNNNNNNNN``: text from data cannot drive the terminal (A6), nor
    differ from another text only in what is not drawn, but for the code points D312 leaves
    raw."""
    return _visible(text, escape, _LINES)


def _json_escape(character: str) -> str:
    point = ord(character)
    return f"\\u{point:04x}" if point < 0x10000 else json.dumps(character)[1:-1]


def json_text(value: JsonValue, *, indent: int | None = 2) -> str:
    """``value`` as JSON, indented or on one line, the same code points as JSON escapes (which
    ``json`` writes C0 as already)."""
    return _visible(json.dumps(value, ensure_ascii=False, indent=indent), _json_escape)


class Usage(Exception):  # noqa: N818 - how the CLI was used
    """A command that cannot run as given: a usage error (exit 2)."""


class _Exit(Exception):  # noqa: N818 - argparse's exit, raised rather than taken
    def __init__(self, status: int) -> None:
        super().__init__(status)
        self.status = status


_STREAMS: ContextVar[tuple[TextIO, TextIO]] = ContextVar("aibi_cli_streams")


class _Parser(argparse.ArgumentParser):
    """An argument parser that raises instead of exiting, and prints to the CLI's streams."""

    def _print_message(self, message: str, file: object = None) -> None:
        if message:
            out, err = _STREAMS.get()
            (err if file is sys.stderr else out).write(message)

    def exit(self, status: int = 0, message: str | None = None) -> NoReturn:
        if message:
            self._print_message(message, sys.stderr)
        raise _Exit(status)

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        quoting = _QUOTING.match(message)
        if quoting is not None:
            raise Usage(f"{blank(quoting['kept'])}, not repeated here; see --help")
        raise Usage(blank(message))


# --- Session state (D267) ----------------------------------------------------------------------


class StateError(Exception):
    """The session state file cannot be read as this CLI writes it."""


class SessionState:
    """Each (server, dataset)'s session handle and last draft, in a file only its owner reads."""

    def __init__(self, path: Path) -> None:
        self.path = path

    @classmethod
    def of(cls, environ: Mapping[str, str]) -> "SessionState":
        """``$XDG_STATE_HOME/aibi/sessions.json``, ``~/.local/state`` when that is unset or not
        absolute."""
        given = environ.get("XDG_STATE_HOME", "")
        base = Path(given) if given and os.path.isabs(given) else Path.home() / ".local" / "state"
        return cls(base / "aibi" / "sessions.json")

    def _read(self) -> dict[str, dict[str, dict[str, str]]]:
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            return {}
        except OSError as error:
            raise StateError(f"{self.path} cannot be read ({error.strerror})") from None
        try:
            value = parse_json(data)
        except JsonError:
            raise StateError(f"{self.path} is not JSON; remove it") from None
        if not isinstance(value, dict) or value.get("format") != STATE_FORMAT:
            raise StateError(f"{self.path} is not a session state file ({STATE_FORMAT})")
        sessions = value.get("sessions")
        if not isinstance(sessions, dict) or not all(
            isinstance(datasets, dict)
            and all(
                isinstance(entry, dict)
                and isinstance(entry.get("handle"), str)
                and isinstance(entry.get("draft"), str)
                for entry in datasets.values()
            )
            for datasets in sessions.values()
        ):
            raise StateError(f"{self.path} is damaged; remove it")
        return cast(dict[str, dict[str, dict[str, str]]], sessions)

    def _write(self, sessions: dict[str, dict[str, dict[str, str]]]) -> None:
        directory = self.path.parent
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(directory, 0o700)
        written = json.dumps({"format": STATE_FORMAT, "sessions": sessions}, indent=2)
        descriptor, temporary = tempfile.mkstemp(dir=directory, prefix=".sessions-")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as file:
                file.write(written + "\n")
                file.flush()
                os.fsync(file.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, self.path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(temporary)
            raise

    def get(self, server: str, dataset: str) -> tuple[str, str] | None:
        """The session's handle and the last draft this CLI saw, if it has them."""
        entry = self._read().get(server, {}).get(dataset)
        return None if entry is None else (entry["handle"], entry["draft"])

    def put(self, server: str, dataset: str, handle: str, draft: str) -> None:
        sessions = self._read()
        sessions.setdefault(server, {})[dataset] = {"handle": handle, "draft": draft}
        self._write(sessions)

    def forget(self, server: str, dataset: str) -> None:
        sessions = self._read()
        datasets = sessions.get(server, {})
        if dataset in datasets:
            del datasets[dataset]
            if not datasets:
                del sessions[server]
            self._write(sessions)


# --- The commands ----------------------------------------------------------------------------


_NOT_ASKED = (
    "A re-import asks before what hides a column's values goes with a column or a table that is "
    "not in the source any more. It does not ask of a column that is still there: hide postcode, "
    "and send a source that has postcode and, as zip, a copy of it, and zip is shown. Look at what "
    "is new in the source first (SPEC.md D476 lists what is not asked about)."
)


@dataclass(frozen=True)
class _Asked:
    """Who asks which server, as a command that is printed now repeats it."""

    options: tuple[str, ...] = ()
    hidden: tuple[str, ...] = ()
    """The options, by name, whose value is not printed: no command line is, then."""


_NOT_YET = _Asked()
_ASKED: ContextVar[_Asked] = ContextVar("asked", default=_NOT_YET)
"""What ``_command`` repeats, once the options are read."""


def _word(word: str) -> str:
    """``word`` as one word of a POSIX shell, and of zsh, which expands a bare word that begins with
    ``=`` to the path of a command."""
    quoted = shlex.quote(word)
    return f"'{word}'" if quoted == word and word.startswith("=") else quoted


def _asked(server: str, operator: str, ca_bundle: Path | None) -> _Asked:
    """The options that say again who asks which server."""
    given = (
        ("--server", server),
        ("--operator", operator),
        ("--ca-bundle", None if ca_bundle is None else str(ca_bundle)),
    )
    options: list[str] = []
    hidden: list[str] = []
    for name, value in given:
        if value is None:
            continue
        secret = holds_secret(value) or (name == "--server" and bool(httpx.URL(value).userinfo))
        if secret or escaped(value) != value:
            hidden.append(name)
        elif value.startswith("-"):  # an option takes no separate value that looks like an option
            options.append(_word(f"{name}={value}"))
        else:
            options += [name, _word(value)]
    return _Asked(tuple(options), tuple(hidden))


def _command(*words: str) -> str:
    """The command line that runs ``aibi`` with ``words`` as this one was asked, or, where that
    cannot be printed, what the command is, in words that no shell runs. Every command that the CLI
    prints is made here."""
    asked = _ASKED.get()
    written = [escaped(_word(word)) for word in words]
    if asked.hidden:
        return (
            f"(the command {' '.join(written)}, with the {' and the '.join(asked.hidden)} of this "
            "one, not printed here)"
        )
    return " ".join(["aibi", *asked.options, *written])


def _named_command(*words: str) -> str:
    """``_command`` within a sentence."""
    found = _command(*words)
    return found if _ASKED.get().hidden else f"`{found}`"


def _parser() -> _Parser:
    parser = _Parser(prog="aibi", description="Operate an aibi server through its operator router.")
    parser.add_argument("--server", help=f"the server's URL (AIBI_SERVER; {DEFAULT_SERVER})")
    parser.add_argument("--operator", help="your name, as the audit trail records it")
    parser.add_argument("--ca-bundle", type=Path, help="the CA certificates to verify TLS with")
    parser.add_argument("--json", action="store_true", help="print the answers as they came")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)

    status = commands.add_parser("status", help="the datasets, or one, and their sessions")
    status.add_argument("dataset", nargs="?")
    queue = commands.add_parser("queue", help="a dataset's curation queue")
    queue.add_argument("dataset")
    queue.add_argument("--release", type=int)
    show = commands.add_parser("show", help="a descriptor of a release or of the draft")
    show.add_argument("dataset")
    show.add_argument("descriptor", nargs="?", default="dataset")
    show.add_argument("--release", help="a label, draft or sha256:<hex>")
    changes = commands.add_parser(
        "changes", help="everything the open session's draft changes against its base"
    )
    changes.add_argument("dataset")
    replaces = commands.add_parser(
        "replaces", help="what a re-import of a dataset would replace; it changes nothing"
    )
    replaces.add_argument("dataset")
    upload = commands.add_parser("upload", help="send a file to a dataset's upload area")
    upload.add_argument("dataset")
    upload.add_argument("file", type=Path)
    for name in ("import", "reimport"):
        importing = commands.add_parser(
            name, help=f"{name} a dataset", epilog=_NOT_ASKED if name == "reimport" else None
        )
        importing.add_argument("dataset")
        importing.add_argument(
            "source",
            help="an absolute path on the server, with --upload a file here, or with --connection "
            "a named connection of the server's configuration",
        )
        how = importing.add_mutually_exclusive_group()
        how.add_argument("--upload", action="store_true", help="send the file first")
        how.add_argument(
            "--connection", action="store_true", help="snapshot the named database connection"
        )
        importing.add_argument("--pack", help="the pack whose importer reads the source")
        importing.add_argument(
            "--original-name",
            metavar="FILE",
            help="the uploaded file's name for the server, if not the one it has here, with the "
            "same ending: it names the table of a text or Parquet file, and the dataset without "
            "--name; only with --upload",
        )
        importing.add_argument(
            "--name",
            help="the dataset's name"
            if name == "import"
            else "the dataset's name; without it the source gives one, which replaces the label "
            "and the name that the dataset has where it is another than the last import's. "
            "`aibi replaces` prints the one that keeps both, where there is one",
        )
        if name == "import":
            importing.add_argument(
                "--after-withdrawal",
                action="store_true",
                help="import a dataset whose every release was withdrawn, without the curation "
                "and the disclosure settings they had (after_withdrawal)",
            )
        else:
            importing.add_argument(
                "--gives-up",
                action="append",
                metavar="TABLE",
                help="a table whose withhold_under_k the re-import may lose, or that may show "
                "a withheld table's rows (gives_up.tables); once for each",
            )
            importing.add_argument(
                "--gives-up-disclosure",
                action="store_true",
                help="the re-import may lower the dataset's min_cell_count or allow its row ids "
                "(gives_up.disclosure)",
            )
            importing.add_argument(
                "--same",
                action="append",
                metavar="ID",
                help="a table (TABLE) or column (TABLE.COLUMN) that the server asks about and that "
                "is the same one still, so that what is set on it stays (same); once for each",
            )
            importing.add_argument(
                "--gives-up-settings",
                action="append",
                metavar="ID[/FIELD]",
                help="what the server asks about: a field of a table (TABLE), a column "
                "(TABLE.COLUMN), a relationship, a coverage or an endpoint (rel:…, cov:…, ep:…), "
                "as the refusal names it (TABLE.COLUMN/fields/datatype), whose setting ends; or "
                "an id alone, only where the refusal names all of it: what ends whole, or, of an "
                "id that is gone, all that is set on it or names it. "
                "What it kept from being shown can be shown (gives_up.settings); once for each",
            )
            importing.add_argument(
                "--keeps",
                action="append",
                metavar="ID[/FIELD]",
                help="a field that the server asks about, or an id alone for all of it, whose "
                "setting is applied to the new data over what the importer infers now, and is not "
                "asked for while that is inferred (keeps); it can show more of the data than what "
                "the importer infers would; with --read; once for each",
            )
            importing.add_argument(
                "--read",
                metavar="DIGEST",
                help="the digest (sha256:<hex>) that the refusal names of the source as it was "
                "read, which --same, --keeps and every --gives-up option answer about: of another, "
                "or without it, nothing of them is taken and nothing is published (read)",
            )
            importing.add_argument(
                "--expected",
                metavar="RELEASE",
                help="the manifest (sha256:<hex>) of the latest release: refused if it is another "
                "now. --same, --keeps and every --gives-up option need the one that they answer "
                "about, which the server's refusal names",
            )
    withdraw = commands.add_parser("withdraw", help="withdraw a release")
    withdraw.add_argument("dataset")
    withdraw.add_argument("release", help="a label or sha256:<hex>")
    withdraw.add_argument(
        "--preview",
        action="store_true",
        help="print what the withdrawal would change, and withdraw nothing",
    )
    withdraw.add_argument(
        "--state",
        help="the state that --preview showed: refused if a release of the dataset was published "
        "or withdrawn since",
    )
    erase = commands.add_parser(
        "erase",
        help="erase a person's rows (D223); the key is a JSON array read from standard input, "
        "or asked for on a terminal",
    )
    erase.add_argument("dataset")
    erase.add_argument("table")
    erase.add_argument("--redact-only", action="store_true")
    proposers = commands.add_parser("proposers", help="run the curation proposers")
    proposers.add_argument("dataset")
    reject = commands.add_parser("reject", help="reject a proposal")
    reject.add_argument("dataset")
    reject.add_argument("proposal", type=int)
    reject_all = commands.add_parser(
        "reject-all",
        help="reject every open proposal of one proposer, or of every proposer of a kind, but "
        "those the open draft accepted and holds",
    )
    reject_all.add_argument("dataset")
    whose = reject_all.add_mutually_exclusive_group(required=True)
    whose.add_argument("--proposer", help="agent:<name>, model:<identifier> or importer:<name>@<v>")
    whose.add_argument("--kind", choices=("agent", "model", "importer"))

    issuance = commands.add_parser(
        "issuance", help="an issuance of the derivation log, with its document and parameters"
    )
    issuance.add_argument("issuance", help="iss: and a ULID")
    prune = commands.add_parser("prune", help="prune issuances from the derivation log")
    prune.add_argument(
        "--before",
        help="an RFC 3339 time with its offset; the configured period ([log]) by default",
    )

    session = commands.add_parser("session", help="curation sessions").add_subparsers(
        dest="action", required=True, parser_class=_Parser
    )
    actions: dict[str, argparse.ArgumentParser] = {}
    for name, summary in (
        ("open", "open a session on the latest release"),
        ("change", "apply a change request {edits} from a file, or - for standard input"),
        ("set", "set a field"),
        ("confirm", "assert the values of fields, or of every field"),
        ("remove", "remove a field"),
        ("put", "write a whole descriptor from a file"),
        ("remove-descriptor", "remove a descriptor"),
        ("accept", "accept proposals"),
        ("publish", "publish the draft"),
        ("discard", "discard the draft"),
        ("take-over", "take the session over with a new handle"),
    ):
        action = session.add_parser(name, help=summary)
        action.add_argument("dataset")
        action.add_argument(
            "--handle",
            choices=[STDIN],
            help="- reads the session's handle from standard input (or set AIBI_HANDLE), "
            "instead of the state file's",
        )
        action.add_argument("--expected", help="the draft expected, instead of the state file's")
        action.add_argument("--show-handle", action="store_true", help="print the handle")
        if name in ("publish", "discard"):
            action.add_argument(
                "--state",
                help="the state `aibi changes` listed the draft at: refused if it is another now. "
                + (
                    "Without it, every proposal accepted in the session that the draft still holds "
                    "is accepted, listed or not"
                    if name == "publish"
                    else "Without it, whatever the draft holds now is discarded, listed or not"
                ),
            )
        actions[name] = action
    preview = session.add_parser(
        "preview", help="what accepting a proposal would change of the draft; it changes nothing"
    )
    preview.add_argument("dataset")
    preview.add_argument("proposal", type=int)
    actions["change"].add_argument("file")
    actions["set"].add_argument("descriptor")
    actions["set"].add_argument("pointer")
    actions["set"].add_argument("value", nargs="?", help="the value, as JSON")
    actions["set"].add_argument("--text", help="the value, as text")
    actions["confirm"].add_argument("descriptor")
    actions["confirm"].add_argument("pointers", nargs="*")
    actions["remove"].add_argument("descriptor")
    actions["remove"].add_argument("pointer")
    actions["put"].add_argument("file", type=Path)
    actions["remove-descriptor"].add_argument("descriptor")
    actions["accept"].add_argument("proposals", nargs="+", type=int)
    actions["accept"].add_argument(
        "--content",
        help="the content that `aibi session preview` showed of the one proposal: refused if it "
        "proposes something else now",
    )
    actions["accept"].add_argument(
        "--state",
        help="the state `aibi session preview` showed: refused if the session is at another now. "
        "Without it, the accept may open again a proposal accepted in the session that the preview "
        "did not name",
    )
    for name in ("set", "confirm", "put"):
        actions[name].add_argument("--evidence")
    for name in EDITING:
        actions[name].add_argument(
            "--preview",
            action="store_true",
            help="print what the edits would change of the draft (the one --expected names, or "
            "the one that is open now), and change nothing; it needs no handle",
        )
        actions[name].add_argument(
            "--state",
            help="the state that --preview showed: refused if the session is at another now",
        )
    for name in FROM_A_FILE:
        actions[name].add_argument(
            "--edits-content",
            help="what --preview showed as the name of the edits: refused if the file holds "
            "others now",
        )
    return parser


class _Run:
    """One command, with its settings resolved."""

    def __init__(
        self,
        args: argparse.Namespace,
        client: OperatorClient,
        server: str,
        state: SessionState,
        stdin: TextIO,
        out: TextIO,
        environ: Mapping[str, str],
        prompt: Callable[[str], str],
    ) -> None:
        self.args = args
        self.client = client
        self.server = server
        self.state = state
        self.stdin = stdin
        self.out = out
        self.environ = environ
        self.prompt = prompt

    def say(self, *lines: str) -> None:
        for line in lines:
            self.out.write(line + "\n")

    def answer[M: BaseModel](self, answer: Answer[M], summary: Callable[[M], Sequence[str]]) -> M:
        if self.args.json:
            self.say(json_text(unbounded_json(answer.body)))
        else:
            self.say(*summary(answer.value))
        return answer.value

    def run(self) -> int:
        command = cast(str, self.args.command)
        if command == "session":
            return self.session(cast(str, self.args.action))
        handlers: dict[str, Callable[[], object]] = {
            "status": self.status,
            "queue": self.queue,
            "show": self.show,
            "changes": self.changes,
            "replaces": self.replaces,
            "upload": self.upload,
            "import": lambda: self.importing(reimport=False),
            "reimport": lambda: self.importing(reimport=True),
            "withdraw": self.withdraw,
            "erase": self.erase,
            "proposers": self.proposers,
            "reject": self.reject,
            "reject-all": self.reject_all,
            "issuance": self.issuance,
            "prune": self.prune,
        }
        handlers[command]()
        return DONE

    # --- Reads ---

    def status(self) -> None:
        dataset = cast(str | None, self.args.dataset)
        if dataset is None:
            self.answer(self.client.datasets(), _datasets)
        else:
            self.answer(self.client.dataset(dataset), lambda state: _dataset(state))

    def queue(self) -> None:
        self.answer(self.client.queue(self.args.dataset, release=self.args.release), _queue)

    def show(self) -> None:
        found = self.client.descriptor(
            self.args.dataset, self.args.descriptor, release=self.args.release
        )
        self.answer(found, _shown)

    def changes(self) -> None:
        """Every page of the draft's changes, printed once all of them are read and are of one
        state: the session, the base, the draft, the state and the total are the same on each
        (D463)."""
        dataset = cast(str, self.args.dataset)
        session = self.open_session(dataset)
        read = (session.session, session.base, session.draft)
        pages: list[Answer[DraftChanges]] = []
        after: DraftNext | None = None
        given = listed = 0
        while True:
            answer = self.client.changes(dataset, session.draft, after=after)
            page = answer.value
            first = pages[0].value if pages else page
            state = (page.session, page.base, page.draft, page.state, page.total)
            if state != (*read, first.state, first.total):
                raise _Moved("the draft moved while its changes were read; run it again")
            pages.append(answer)
            listed += len(page.changes)
            given += len(page.changes) + len(page.accepted)
            if page.next is None:
                break
            if page.next.start <= (0 if after is None else after.start):
                raise Unreachable("the server's pages do not come to an end")
            if page.next != DraftNext(state=first.state, start=given):
                raise Unreachable("the server's pages do not follow one another")
            after = page.next
        if listed != first.total:
            raise Unreachable("the server's pages do not hold every change")
        if self.args.json:
            self.say(json_text(_merged([answer.body for answer in pages])))
        else:
            self.say(*_changes([answer.value for answer in pages]))

    def replaces(self) -> None:
        self.answer(self.client.replaces(self.args.dataset), _replaces)

    def open_session(self, dataset: str) -> OpenSession:
        session = self.client.dataset(dataset).value.session
        if session is None:
            raise _Moved("no curation session is open on the dataset")
        return session

    def preview(self) -> None:
        """What accepting a proposal would change of the draft that is open now (D466)."""
        dataset, proposal = cast(str, self.args.dataset), cast(int, self.args.proposal)
        session = self.open_session(dataset)
        answer = self.client.preview(dataset, session.draft, proposal)
        found = answer.value
        read = (session.session, session.draft, proposal)
        if (found.session, found.draft, found.proposal.id) != read:
            raise _Moved("the draft moved while the change was worked out; run it again")
        if self.args.json:
            self.say(json_text(unbounded_json(answer.body)))
        else:
            self.say(*_preview(found))

    def preview_edits(self, action: str) -> None:
        """What the edits of ``action`` would change, of the draft given or of the one that is open
        now (D471)."""
        dataset = cast(str, self.args.dataset)
        if self.args.state is not None or getattr(self.args, "edits_content", None) is not None:
            raise Usage(
                "--state and --edits-content name what a preview showed: give them to the change, "
                "without --preview"
            )
        edits = self.edits(action)
        if any(isinstance(edit, dict) and edit.get("op") == "accept" for edit in edits):
            raise Usage(
                "a change request that holds an accept has no preview: "
                f"{_preview_of_an_accept(dataset)}, given a proposal's number, "
                "prints what accepting it would change"
            )
        draft = cast(str | None, self.args.expected)
        session = None if draft is not None else self.open_session(dataset)
        answer = self.client.preview_edits(
            dataset, draft or cast(OpenSession, session).draft, edits
        )
        found = answer.value
        read = (draft, found.session) if session is None else (session.draft, session.session)
        if (found.draft, found.session) != read:
            raise _Moved("the draft moved while the change was worked out; run it again")
        if self.args.json:
            self.say(json_text(unbounded_json(answer.body)))
        else:
            self.say(*_edits_preview(found, _again(self.args, action, found)))

    # --- Uploads and imports ---

    def upload(self) -> Uploaded:
        return self.answer(self.client.upload(self.args.dataset, self.args.file), _uploaded)

    def importing(self, *, reimport: bool) -> None:
        dataset = cast(str, self.args.dataset)
        source = cast(str, self.args.source)
        options: dict[str, JsonValue] = {"pack": self.args.pack}
        original = cast(str | None, self.args.original_name)
        if original is not None:
            if not self.args.upload:
                raise Usage("--original-name is the name of a file that --upload sends")
            # The server reads both as a POSIX path does, and the ending of the file that is sent.
            read, ending = PurePosixPath(original), Path(source).suffix.lower()
            if not read.stem or read.name.lower() == ending:
                raise Usage("--original-name is a file's name, which has a stem before its ending")
            if ending and not read.suffix:
                raise Usage("--original-name has no ending: give it with the ending of the file")
            if read.suffix.lower() != ending:
                raise Usage(
                    "--original-name has another ending than the file here, and the server reads "
                    "a file by the ending it has here: give the file that ending here first"
                )
        if self.args.name is not None:
            options["name"] = cast(str, self.args.name)
        if reimport:
            tables = cast(list[str], self.args.gives_up or [])
            disclosure = cast(bool, self.args.gives_up_disclosure)
            settings = cast(list[str], self.args.gives_up_settings or [])
            if keeps := cast(list[str], self.args.keeps or []):
                options["keeps"] = _settled(keeps)
            if self.args.read is not None:
                options["read"] = cast(str, self.args.read)
            if tables or disclosure or settings:
                options["gives_up"] = {
                    "tables": [*tables],
                    "disclosure": disclosure,
                    **({"settings": _settled(settings)} if settings else {}),
                }
            if self.args.expected is not None:
                options["expected"] = cast(str, self.args.expected)
            same = cast(list[str], self.args.same or [])
            if same:
                options["same"] = [*same]
        elif self.args.after_withdrawal:
            options["after_withdrawal"] = True
        given: dict[str, JsonValue]
        if self.args.upload:
            file = Path(source)
            sent = self.client.upload(dataset, file).value
            given = {"upload": sent.upload}
            options["original_name"] = file.name if original is None else original
        elif self.args.connection:
            given = {"connection": source}
        else:
            given = {"path": source}
        operation = self.client.reimport if reimport else self.client.import_
        answered = _answered(self.args) if reimport else []
        self.answer(operation(dataset, given, **options), partial(_imported, answered=answered))

    # --- Withdrawal, erasure and proposals ---

    def withdraw(self) -> None:
        release = cast(str, self.args.release)
        pin: int | str = int(release) if release.isascii() and release.isdigit() else release
        state = cast(str | None, self.args.state)
        if not self.args.preview:
            self.answer(self.client.withdraw(self.args.dataset, pin, state=state), _withdrawn)
            return
        if state is not None:
            raise Usage("--state names what a preview showed: give it without --preview")
        self.withdrawal(cast(str, self.args.dataset), pin)

    def withdrawal(self, dataset: str, pin: int | str) -> None:
        """What withdrawing a release would change (D490); the server is asked by the manifest."""
        manifest = pin
        if isinstance(pin, int):
            labels = self.client.dataset(dataset).value.labels
            manifest = next((each.manifest for each in labels if each.label == pin), pin)
            if isinstance(manifest, int):
                raise _Moved(f"the dataset has no release @{pin}")
        answer = self.client.withdrawal(dataset, cast(str, manifest))
        found = answer.value
        if found.manifest != manifest or (isinstance(pin, int) and pin not in found.labels):
            raise Unreachable("the server answered about another release")
        if self.args.json:
            self.say(json_text(unbounded_json(answer.body)))
        else:
            self.say(*_withdrawal(found))

    def key(self) -> list[JsonValue]:
        """The erasure key: a JSON array of scalars, from standard input or a prompt."""
        if self.stdin.isatty():
            written = self.prompt("Erasure key, a JSON array of the key's values: ")
        else:
            written = _read(self.stdin.read, "the erasure key")
        key = _json_argument(written, "the erasure key")
        if (
            not isinstance(key, list)
            or not key
            or any(isinstance(value, dict | list) for value in key)
        ):
            raise Usage('the erasure key is a JSON array of the key\'s values, such as ["s1"]')
        return key

    def erase(self) -> None:
        key = self.key()
        erased = self.client.erase(
            self.args.dataset, self.args.table, key, redact_only=self.args.redact_only
        )
        self.answer(erased, _erased)

    def proposers(self) -> None:
        self.answer(self.client.run_proposers(self.args.dataset), _proposers)

    def reject(self) -> None:
        self.answer(self.client.reject(self.args.dataset, self.args.proposal), _rejected)

    def reject_all(self) -> None:
        rejected = self.client.reject_all(
            self.args.dataset, proposer=self.args.proposer, kind=self.args.kind
        )
        self.answer(rejected, _rejected_all)

    # --- The derivation log ---

    def issuance(self) -> None:
        self.answer(self.client.issuance(self.args.issuance), _issuance)

    def prune(self) -> None:
        self.answer(self.client.prune(before=self.args.before), _pruned)

    # --- Sessions ---

    def given_handle(self) -> str | None:
        """The handle given by ``--handle -`` or ``AIBI_HANDLE``, checked for its form."""
        if self.args.handle == STDIN:
            if getattr(self.args, "file", None) == STDIN:
                raise Usage(
                    "standard input gives the handle or the change request, not both: set "
                    "AIBI_HANDLE instead"
                )
            if self.stdin.isatty():
                given = self.prompt("Session handle: ").strip()
            else:
                given = _read(self.stdin.readline, "the handle").strip()
        else:
            given = self.environ.get("AIBI_HANDLE")
            if not given:
                return None
        if HANDLE_SHAPE.fullmatch(given) is None:
            raise Usage("that is not a session handle: ses_ and 43 base64url characters")
        return given

    def held(self, dataset: str) -> tuple[str, str]:
        """The handle and the expected draft: given, or kept in the state file."""
        given = self.given_handle()
        kept = self.state.get(self.server, dataset)
        handle = given or (kept[0] if kept else None)
        expected = cast(str | None, self.args.expected) or (kept[1] if kept else None)
        if handle is None:
            raise Usage(
                f"no session of {escaped(dataset)} is kept for this server: open one, or "
                "give the handle of yours with --handle - or AIBI_HANDLE"
            )
        if expected is None:
            raise Usage("give --expected, the draft the change starts from")
        return handle, expected

    def edits(self, action: str) -> list[JsonValue]:
        args = self.args
        evidence = {"evidence": args.evidence} if getattr(args, "evidence", None) else {}
        if action == "change":
            source = self.stdin.read if args.file == STDIN else Path(args.file).read_bytes
            request = _json_argument(_read(source, "the change request"), "the change request")
            if not isinstance(request, dict) or not isinstance(request.get("edits"), list):
                raise Usage('a change request is a JSON object {"edits": [...]}')
            return cast(list[JsonValue], request["edits"])
        if action == "set":
            if (args.value is None) == (args.text is None):
                raise Usage("give the value as JSON, or --text, and not both")
            value = args.text if args.text is not None else _json_argument(args.value, "the value")
            edit: dict[str, JsonValue] = {
                "op": "set",
                "descriptor": args.descriptor,
                "pointer": args.pointer,
                "value": value,
            }
            return [{**edit, **evidence}]
        if action == "confirm":
            confirm: dict[str, JsonValue] = {"op": "confirm", "descriptor": args.descriptor}
            if args.pointers:
                confirm["pointers"] = list(args.pointers)
            return [{**confirm, **evidence}]
        if action == "remove":
            return [{"op": "remove", "descriptor": args.descriptor, "pointer": args.pointer}]
        if action == "put":
            written = _read(Path(args.file).read_bytes, "the descriptor")
            descriptor = _json_argument(written, "the descriptor")
            return [{"op": "put", "descriptor": descriptor, **evidence}]
        if action == "remove-descriptor":
            return [{"op": "remove_descriptor", "descriptor": args.descriptor}]
        if args.content is not None:
            if len(args.proposals) != 1:
                raise Usage("--content is what one proposal proposes: accept that one alone")
            return [{"op": "accept", "proposal": args.proposals[0], "content": args.content}]
        return [{"op": "accept", "proposal": proposal} for proposal in args.proposals]

    def session(self, action: str) -> int:
        dataset = cast(str, self.args.dataset)
        if action == "preview":
            self.preview()
            return DONE
        if action in EDITING and self.args.preview:
            self.preview_edits(action)
            return DONE
        if action in ("open", "take-over"):
            call = self.client.open if action == "open" else self.client.take_over
            opened = call(dataset).value
            self.state.put(self.server, dataset, opened.handle, opened.draft)
            if self.args.json:
                shown = opened.model_dump(
                    mode="json", exclude=set() if self.args.show_handle else {"handle"}
                )
                self.say(json_text(shown))
            else:
                self.say(*_opened(opened, show_handle=self.args.show_handle))
            return DONE
        handle, expected = self.held(dataset)
        try:
            if action == "publish":
                published = self.client.publish(dataset, handle, expected, state=self.args.state)
                self.answer(published, _session_published)
                self.state.forget(self.server, dataset)
            elif action == "discard":
                ended = self.client.discard(dataset, handle, expected, state=self.args.state)
                self.answer(ended, _discarded)
                self.state.forget(self.server, dataset)
            else:
                edits = self.edits(action)
                changed = self.client.change(
                    dataset,
                    handle,
                    expected,
                    edits,
                    state=self.args.state,
                    edits_content=getattr(self.args, "edits_content", None),
                )
                draft = self.answer(changed, _changed).draft
                self.state.put(self.server, dataset, handle, draft)
        except Refused as refused:
            # Another content (D466) is not the session's, which the hint speaks of.
            if any(
                str(refusal.code) == "CONFLICT" and not (refusal.path or "").endswith("/content")
                for refusal in refused.refusals
            ):
                raise _Conflict(refused, dataset) from None
            raise
        return DONE


class _Moved(Exception):  # noqa: N818 - what happened to the session
    """The session is not open, or not at the state that was read: refused (exit 1)."""


class _Conflict(Exception):  # noqa: N818 - a refusal with a hint
    def __init__(self, refused: Refused, dataset: str) -> None:
        super().__init__(str(refused))
        self.refused = refused
        self.dataset = dataset


def _read(source: Callable[[], str | bytes], what: str) -> str:
    """What ``source`` reads, as text: a file's bytes or a stream's text, refused (a usage
    error) unless it is UTF-8."""
    try:
        found = source()
        return found.decode("utf-8") if isinstance(found, bytes) else found
    except UnicodeDecodeError:
        raise Usage(f"{what} is not UTF-8 text") from None


def _json_argument(written: str, what: str) -> JsonValue:
    try:
        return parse_json(written)
    except JsonError as error:
        raise Usage(f"{what} is not JSON: {error.message}") from None


# --- Summaries: every string from the server escaped ------------------------------------------


def _segment(segment: Segment) -> str:
    """One segment's text, escaped; anything but a segment, which no output holds, is refused, so
    that a look-alike is never shown as the server's words (D399)."""
    if isinstance(segment, DataSegment):
        return escaped(segment.data)
    if isinstance(segment, TextSegment):  # pyright: ignore[reportUnnecessaryIsInstance]
        return escaped(segment.text)
    raise TypeError("A message holds text and data segments only (D399)")


def _segments(segments: Sequence[Segment]) -> str:
    return "".join(_segment(segment) for segment in segments)


def _given(name: str) -> str:
    """A name that somebody else chose (a JSON Pointer, whose parts an extension's writer names;
    who set, proposed or opened something; what a pack calls its proposal): as it is where it is
    plain (printable ASCII without a space, a quote or a backslash), and as JSON text otherwise,
    so that its own backslashes are told from an escape's and its spaces from the line's."""
    return name if _PLAIN.fullmatch(name) else json_text(name, indent=None)


_PLAIN = re.compile(r"[!#-\[\]-~]*")


def _refusal(refusal: Refusal) -> list[str]:
    where = "" if refusal.path is None else f" at {_given(refusal.path)}"
    lines = [f"refused: {escaped(str(refusal.code))}{where}: {_segments(refusal.message)}"]
    if refusal.alternatives:
        lines.append("  alternatives: " + ", ".join(_segments([a]) for a in refusal.alternatives))
    if refusal.limit is not None:
        lines.append(f"  limit: {escaped(refusal.limit.name)} (at most {refusal.limit.max})")
    return lines


def _dataset(state: DatasetState) -> list[str]:
    latest = "none" if state.latest is None else f"@{state.latest}"
    labels = ", ".join(f"@{label.label} {label.status}" for label in state.labels)
    lines = [f"{escaped(state.dataset)}: latest {latest}; releases {labels}"]
    if state.session is not None:
        session = state.session
        lines.append(
            f"  session {session.session}, opened by {_given(session.opened_by)}: "
            f"draft {session.draft}, from {session.base}"
        )
    return lines


def _datasets(found: Datasets) -> list[str]:
    if not found.datasets:
        return ["No dataset has a release."]
    return [line for state in found.datasets for line in _dataset(state)]


def _queue(queue: CurationQueue) -> list[str]:
    lines = [f"Curation queue of {escaped(queue.dataset)} @{queue.label} ({queue.release}):"]
    lines += [
        f"  field {escaped(item.descriptor)} {_given(item.pointer)}: {item.status} "
        f"by {_given(item.by)}"
        for item in queue.fields
    ]
    lines += [
        f"  undeclared {escaped(item.descriptor)} {_given(item.pointer)}"
        for item in queue.undeclared
    ]
    lines += [
        f"  proposal {item.id}"
        + (" (accepted in the draft)" if item.accepted_in_draft else "")
        + (" (stale)" if item.stale else "")
        + f": {escaped(item.descriptor)} {_given(item.pointer)} by {_given(item.proposer)}"
        for item in queue.proposals
    ]
    lines += [
        f"  note {item.kind} {escaped(item.subject or '')}: {_segments(item.message)}"
        for item in queue.notes
    ]
    if queue.truncated:
        lines.append(f"  … and {queue.truncated} more")
    return lines


def _shown(shown: DescriptorShown) -> list[str]:
    label = shown.label if shown.label == "draft" else f"@{shown.label}"
    return [f"{escaped(shown.dataset)} {label} ({shown.release}):", json_text(shown.descriptor)]


def _merged(bodies: Sequence[bytes]) -> JsonValue:
    """The pages of a draft's changes as the one object they are parts of: the first, with every
    page's changes and accepted proposals, and no ``next``."""
    pages = [cast(dict[str, JsonValue], unbounded_json(body)) for body in bodies]
    whole = {name: value for name, value in pages[0].items() if name != "next"}
    for member in ("changes", "accepted"):
        whole[member] = [item for page in pages for item in cast(list[JsonValue], page[member])]
    return whole


def _changes(pages: Sequence[DraftChanges]) -> list[str]:
    """Every page of a draft's changes; the first alone gives the tables."""
    first = pages[0]
    dataset = escaped(first.dataset)
    lines = [
        f"Draft of {dataset}, session {first.session}: {first.draft}, from {first.base}",
        f"  {first.total} changes against the base",
    ]
    for what, tables in (("cells", first.cells), ("statistics", first.statistics)):
        if tables:
            lines.append(f"  {what} differ in {', '.join(map(escaped, tables))}")
    if first.report:
        lines.append("  the import report's notes differ")
    if first.other:
        lines.append("  other parts of the release's manifest differ")
    if first.disclosure is not None:
        lines += _disclosure(first.disclosure)
    changes = [change for page in pages for change in page.changes]
    whole = {change.descriptor: change.happened for change in changes if change.pointer == ""}
    for change in changes:
        releases = _releases(first, change, whole.get(change.descriptor))
        lines += _change(change, releases, first.dataset)
    lines += [
        f"  a publish accepts proposal {item.id}: {escaped(item.descriptor)} "
        f"{_given(item.pointer) or _WHOLE}"
        for page in pages
        for item in page.accepted
    ]
    hidden = [change for change in changes if change.too_large is not None]
    if hidden:
        named = (
            f"{escaped(change.descriptor)} {_given(change.pointer) or _WHOLE}" for change in hidden
        )
        lines.append(f"  {len(hidden)} of {len(changes)} changes are not shown: {', '.join(named)}")
    if first.withdrawn:
        lines.append(
            "  the draft is a release that was withdrawn, which is never published again: "
            "whoever holds the session can change the draft, or discard it"
        )
        actions, ends = ("discard",), "discard"
    else:
        actions, ends = ("publish", "discard"), "publish or discard"
    lines.append(f"  at state {first.state}; to {ends} the draft at this state:")
    return lines + [
        f"    {_command('session', action, first.dataset, '--state', first.state)}"
        for action in actions
    ]


_DISCLOSED = {
    "count-moves": "The dataset's own smallest count besides 0 that may be shown (min_cell_count) "
    "changes. Small counts may be pooled otherwise, so some numbers that are hidden before may "
    "be shown, and some that are shown may be hidden.",
    "count-on": "The dataset declares a smallest count besides 0 that may be shown "
    "(min_cell_count) after, and none before. Some numbers that are shown before may be hidden. "
    "Where the server's floor or the latest release's count hid some already, some of those may "
    "be shown, since small counts may be pooled otherwise.",
    "count-off": "The dataset declares no smallest count besides 0 that may be shown "
    "(min_cell_count) after, and one before. Whatever that one alone hid may be shown, withheld "
    "tables and refused memberships among it. Where the server's floor or the latest release's "
    "count applies, some numbers that are shown may be hidden.",
    "publish-count-on": "The dataset declares a smallest count besides 0 that may be shown "
    "(min_cell_count) after, and none before. Some numbers that are shown before may be hidden. "
    "Where the server's floor hid some already, some of those may be shown, since small counts "
    "may be pooled otherwise.",
    "publish-count-off": "The dataset declares no smallest count besides 0 that may be shown "
    "(min_cell_count) after, and one before. Whatever that one alone hid may be shown, withheld "
    "tables and refused memberships among it. Where the server's floor applies, some numbers that "
    "are shown may be hidden.",
    "count-none": "No min_cell_count is declared before or after. Without one, a published "
    "release hides nothing for a small count, unless the server has a floor of its own.",
    "row-ids-on": "Row ids are allowed after, and not before (allow_row_ids). Units' keys and the "
    "values of identifier columns may be shown, and used to pick units.",
    "row-ids-off": "Row ids are not allowed after, and are before (allow_row_ids). Fewer answers "
    "may show or use units' keys and the values of identifier columns; this does not hide them "
    "from every answer.",
    "withheld-off": "These tables are set to be withheld (withhold_under_k) before, and not "
    "after. What that hides of them may be shown:",
    "withheld-on": "These tables are set to be withheld (withhold_under_k) after, and not before. "
    "Fewer answers may show or use their rows; this does not hide them from every answer:",
    "identifiers-off": "These columns are identifiers before, and not after. The values of each "
    "one that is still there may be shown:",
    "identifiers-on": "These columns are identifiers after, and not before. Fewer answers may "
    "show their values; this does not hide them from every answer:",
    "memberships-off": "Under a smallest count, how units spread over the categories of these "
    "relationships' rows may be refused before, and not after. It may be shown over each one "
    "that is still there:",
    "memberships-on": "Under a smallest count, how units spread over the categories of these "
    "relationships' rows may be refused after, and not before. Fewer answers may show it; this "
    "does not hide it from every answer:",
    "read-out-on": "Under a smallest count, a distribution or a comparison withholds the values "
    "of these columns before, because they may tell records apart, and not after. They may be "
    "shown:",
    "read-out-off": "Under a smallest count, a distribution or a comparison withholds the values "
    "of these columns after, because they may tell records apart, and not before. Fewer answers "
    "may show them; this does not hide them from every answer:",
    "counted-otherwise": "These may be counted otherwise after, so a count, a bin or a category "
    "that is hidden before may be shown. Each is named whatever its rows hold: this does not "
    "say that one is shown:",
    "hides-same": "Neither setting changes, and nothing is named beside them that could show what "
    "is hidden before.",
    "published-keep": "Releases that are published already go on serving what they serve now.",
    "edit-sides": "Before is the draft as it is now, and after is the draft with this change. "
    "The change publishes nothing.",
    "edit-serves": "Once this change is made, whoever asks for the draft is served by what holds "
    "after, but under no smaller min_cell_count than the latest published release's. Readers who "
    "do not ask for it are served by it only if the session is published. Releases that are "
    "published already go on serving what they serve now.",
    "withdraw-sides": "Before is this release, the latest published one. After is the one served "
    "next, which readers who name no release are then served.",
    "withdraw-others": "The other published releases keep their data and their settings. Where a "
    "table is withheld, a later one may list fewer notes of its import.",
    "withdraw-tables-on": "These tables are served again:",
    "withdraw-tables-off": "These tables are served no longer:",
    "withdraw-tables-otherwise": "The rows of these tables are stored otherwise; the release "
    "served next may have rows, columns or values that this one has not:",
    "withdraw-words": "What is said of these differs, or one of the two releases alone has them: a "
    "label, a definition, a description, terms of use, a type or another field, a setting named "
    "above, or who stated a thing and whether it is confirmed. Readers are then served what the "
    "release served next says, also where that was corrected or taken out since:",
    "withdraw-notes": "The curation queue then takes its notes of the import from the release "
    "served next, and may list some that it does not list for this one. A note may give the name "
    "of a source that was skipped, or a name that a table or a column had in it.",
    "withdraws": "Every label of this release is withdrawn. Whoever names it then is refused, and "
    "its data is deleted, but for what another published release has too.",
    "withdraw-final": "This cannot be undone, and this release is never published again: a "
    "re-import that would give the same one is refused. What was read before stays read.",
    "withdraw-erases-none": "This erases nobody: uploads, proposals and the log stay. If somebody "
    "is to be erased, do not withdraw first: an erasure ({erase}) finds their rows, and what else "
    "names them, in the releases that are published, and withdraws those that hold them. It is "
    "refused while the latest one holds them: re-import from a source without them before it. Of a "
    "release withdrawn before, only the key that is given can be looked for ({redact}).",
    "withdraw-next": "The next session starts from the release served next, and a re-import "
    "carries over what that one says.",
    "withdraw-none": "No release is left. An import under this id starts anew, without the "
    "curation and the settings of the releases before, from the command line alone ({anew}).",
}
"""What is said of a change of disclosure, by the move or the list it is said of, and of a
withdrawal (D490): the page's sentences, word for word (D467;
``web/tests/fixtures/disclosure-words.json``), but that ``_command`` writes the commands a sentence
names (``{erase}``). None promises that something is hidden from every answer."""


def _edits_disclosure(found: DisclosureChange) -> list[str]:
    """What edits would change of disclosure, as the page says it of an edit (D481): what is before
    and after stands first, and, where something changes, who is served by it stands last."""
    lines = _disclosure(found)
    kept = f"  {_DISCLOSED['published-keep']}"
    serves = [f"  {_DISCLOSED['edit-serves']}"] if lines[-1] == kept else lines[-1:]
    return [f"  {_DISCLOSED['edit-sides']}", *lines[:-1], *serves]


def _disclosure(found: DisclosureChange, *, releases: bool = False) -> list[str]:
    """What changes of disclosure (D468), in the page's order: what may show more, what may show
    less. A setting that stays is said to, so that none is left out. Where both sides are
    ``releases``, no other release's count can bind beside the one declared (D275). The answer has
    no floor of the server's, which alone hides a small count where the dataset declares no
    ``min_cell_count``, so the text says what holds without one."""
    k, rows = found.min_cell_count, found.allow_row_ids
    was, now = ("none" if count is None else str(count) for count in (k.before, k.after))
    lines = [
        f"  min_cell_count is {now}, as before"
        if was == now
        else f"  min_cell_count is {was} before and {now} after",
        f"  allow_row_ids is {json_text(rows.after)}, as before"
        if rows.before == rows.after
        else f"  allow_row_ids is {json_text(rows.before)} before and {json_text(rows.after)} "
        "after",
    ]
    said: list[str] = []

    def named(word: str, ids: Sequence[str]) -> None:
        if ids:
            said.append(f"  {_DISCLOSED[word]} {', '.join(map(escaped, ids))}")

    if was != now:
        word = "off" if k.after is None else "on" if k.before is None else "moves"
        whose = "publish-count" if releases and word != "moves" else "count"
        said.append(f"  {_DISCLOSED[f'{whose}-{word}']}")
    if rows.after and not rows.before:
        said.append(f"  {_DISCLOSED['row-ids-on']}")
    named("withheld-off", found.withheld.off)
    named("identifiers-off", found.identifiers.off)
    named("memberships-off", found.memberships.off)
    named("read-out-on", found.read_out.on)
    named("counted-otherwise", found.counting)
    if rows.before and not rows.after:
        said.append(f"  {_DISCLOSED['row-ids-off']}")
    named("withheld-on", found.withheld.on)
    named("identifiers-on", found.identifiers.on)
    named("memberships-on", found.memberships.on)
    named("read-out-off", found.read_out.off)
    if not said:
        return [*lines, f"  {_DISCLOSED['hides-same']}"]
    if k.before is None and k.after is None:
        said.append(f"  {_DISCLOSED['count-none']}")
    return [*lines, *said, f"  {_DISCLOSED['published-keep']}"]


_WHOLE = "(the descriptor)"


def _releases(page: DraftChanges, change: DraftChange, whole: str | None) -> list[str]:
    """The releases that hold the change's descriptor: the base, the draft, both or neither.
    ``whole`` is what happened to the descriptor itself, where that is listed: it is added or
    removed there and nowhere else, and neither side has one that has no kind."""
    if change.kind is None:
        return []
    return [
        *([] if whole == "added" else [page.base]),
        *([] if whole == "removed" else [page.draft]),
    ]


def _change(change: DraftChange, releases: Sequence[str], dataset: str) -> list[str]:
    kind = "" if change.kind is None else f" ({change.kind})"
    where = _given(change.pointer) or _WHOLE
    lines = [f"  {change.happened} {escaped(change.descriptor)}{kind} {where}"]
    sides: tuple[tuple[str, Output | None], ...] = (
        ("before", change.before),
        ("after", change.after),
        ("tombstone before", change.tombstone_before),
        ("tombstone after", change.tombstone_after),
    )
    lines += [
        f"    {name}: {json_text(side.model_dump(mode='json'), indent=None)}"
        for name, side in sides
        if side is not None
    ]
    if change.too_large is not None:
        see = " and ".join(
            _command("show", dataset, change.descriptor, "--release", release)
            for release in releases
        )
        elsewhere = (
            f"see {see}, which shows no tombstone"
            if see
            else "neither release has the descriptor, and no command shows its tombstone"
        )
        lines.append(f"    not shown: {change.too_large} bytes; {elsewhere}")
    return lines


def _preview(found: AcceptPreview) -> list[str]:
    """What accepting a proposal would change, in full: the server never gives a part of it."""
    dataset, proposal = escaped(found.dataset), found.proposal
    named = ("--expected", found.draft, "--content", found.content, "--state", found.state)
    lines = [
        f"Accepting proposal {proposal.id} into the draft of {dataset}, session {found.session}: "
        f"{found.draft}",
        f"  {'removes' if proposal.remove else 'proposes'} {escaped(proposal.descriptor)} "
        f"{_given(proposal.pointer) or _WHOLE}, by {_given(proposal.proposer)} at {proposal.at}",
        f"  made against {proposal.release}"
        + (" (stale: not the latest release)" if proposal.stale else ""),
        f"  content {found.content}, of the edits {found.edits_content}",
    ]
    if not proposal.remove:
        lines.append(f"  value: {json_text(proposal.value, indent=None)}")
    if proposal.evidence is not None:
        lines.append(f"  evidence: {json_text(proposal.evidence, indent=None)}")
    lines.append(
        f"  {len(found.changes)} changes of the draft"
        if found.changes
        else "  the draft holds this already: accepting changes nothing of it"
    )
    return [
        *lines,
        *_effect(found),
        "  the data and the packs' validators are checked when it is accepted, which they may "
        "still refuse:",
        f"    {_command('session', 'accept', found.dataset, str(proposal.id), *named)}",
    ]


_COMES_BACK = (
    "The release has nothing here that the last import gave, so nothing keeps the field out later: "
    "a re-import whose source gives a value puts that in, confirmed by nobody, and publishes it "
    "at once."
)
"""What a removal that leaves no tombstone says (D239, D482), in the browser's words."""


def _effect(found: AcceptPreview | EditsPreview) -> list[str]:
    """What a change that was previewed would do: every member that two previews share."""
    lines: list[str] = []
    gone = {change.descriptor for change in found.changes if not change.pointer}
    for change in found.changes:
        lines += _change(change, [], found.dataset)
        said = change.before is not None and change.before.entry is not None
        if said and change.after is None and not change.tombstone_after:
            lines += [] if change.descriptor in gone else [f"    {_COMES_BACK}"]
    for what, tables in (
        ("the cells are read again from their source", found.rebuilds),
        ("the statistics are counted again", found.statistics),
    ):
        if tables:
            lines.append(f"  {what}: {', '.join(map(escaped, tables))}")
    if found.report_may_change:
        lines.append(
            "  the import report may change: its notes on assumed cells are written, dropped or "
            "counted again"
        )
    if found.other_may_change:
        lines.append(
            "  what the release keeps of the check of a reshaped table's coverage may change: it "
            "may be checked again"
        )
    edits = isinstance(found, EditsPreview)
    lines += (_edits_disclosure if edits else _disclosure)(found.disclosure)
    lines += [
        f"  Proposal {number}, accepted in this session, is open again."
        for number in found.no_longer_accepted
    ]
    lines += [
        f"  Proposal {number}, accepted in this session and then edited away from, is accepted "
        "again."
        for number in found.accepted_again
    ]
    return lines


def _edits_preview(found: EditsPreview, again: Sequence[str]) -> list[str]:
    """What edits would change, in full, after the edits themselves; ``again`` are the lines that
    say how to make them."""
    dataset = escaped(found.dataset)
    return [
        f"Editing the draft of {dataset}, session {found.session}: {found.draft}",
        f"  {len(found.edits)} edits, {found.edits_content}, at state {found.state}",
        *(
            f"  edit {number}: {json_text(edit, indent=None)}"
            for number, edit in enumerate(found.edits, 1)
        ),
        f"  {len(found.changes)} changes of the draft"
        if found.changes
        else "  the draft stays as it is: the edits change nothing of it",
        *_effect(found),
        "  the data and the packs' validators are checked when the change is made, which they may "
        "still refuse:",
        *again,
    ]


def _again(args: argparse.Namespace, action: str, found: EditsPreview) -> list[str]:
    """How to make the edits of ``action`` that were previewed: the command line that gives the same
    ones, or, where no line that can be printed does, what to add to the one that was run."""
    named = ["--expected", found.draft, "--state", found.state]
    if action in FROM_A_FILE:
        named += ["--edits-content", found.edits_content]
    given = [str(args.file)] if action in FROM_A_FILE else [cast(str, args.descriptor)]
    if action in ("set", "remove"):
        given.append(args.pointer)
    if action == "set" and args.value is not None:
        given.append(args.value)
    if action == "confirm":
        given += args.pointers
    options: list[str] = []
    text = cast(str | None, getattr(args, "text", None))
    evidence = cast(str | None, getattr(args, "evidence", None))
    for name, value in (("text", text), ("evidence", evidence)):
        if value is not None:
            # An option takes no separate value that looks like an option.
            options += [f"--{name}={value}"] if value.startswith("-") else [f"--{name}", value]
    spent = action == "change" and args.file == STDIN
    if spent or _ASKED.get().hidden or any(escaped(word) != word for word in (*given, *options)):
        return [
            "    the same command, with the same input, without --preview and with "
            + " ".join(named)
        ]
    words = [args.dataset, *given]
    if any(word.startswith("-") for word in given):
        words = [*options, *named, "--", *words]
    else:
        words = [*words, *options, *named]
    return [f"    {_command('session', action, *words)}"]


def _uploaded(uploaded: Uploaded) -> list[str]:
    return [f"Uploaded {uploaded.bytes} bytes for {escaped(uploaded.dataset)}: {uploaded.upload}"]


def _proposers_lines(ran: ProposersRan | None) -> list[str]:
    if ran is None:
        return []
    lines: list[str] = []
    if ran.release is not None:
        lines.append(f"  the curation proposers read {ran.release}")
    if ran.proposals:
        lines.append("  proposals: " + ", ".join(str(number) for number in ran.proposals))
    if ran.proposals_truncated:
        lines.append(f"  … and {ran.proposals_truncated} more proposals")
    lines += [
        f"  skipped from {escaped(item.pack)}: {_named(item.descriptor, '(the proposer)')} "
        f"{_named(item.pointer, '')} ({escaped(', '.join(item.codes))})"
        for item in ran.skipped
    ]
    if ran.truncated:
        lines.append(f"  … and {ran.truncated} more skipped")
    return lines


def _named(name: str | TextSegment | None, absent: str) -> str:
    """A skipped proposal's name: the pack's text as ``_given`` prints it, or the core's own words
    as they are."""
    if name is None:
        return absent
    if isinstance(name, TextSegment):
        return name.text
    return _given(name)


def _left_out(count: int) -> str:
    """The line under a count whose list the answer cut: the plain form prints no item of it."""
    return f"  … the server's answer leaves out {count} of them"


def _settled(settings: Sequence[str]) -> dict[str, JsonValue]:
    """What ends or is kept of each id (``gives_up.settings``, ``keeps``): the pointers after it,
    or, of an id alone, all of it."""
    found: dict[str, JsonValue] = {}
    for each in settings:
        identifier, slash, rest = each.partition("/")
        ended = cast(list[JsonValue], found.setdefault(identifier, []))
        ended.append(slash + rest or ALL)
    return found


def _answered(args: argparse.Namespace) -> list[str]:
    """What a re-import was told, in lines. An answer is taken whole or refused (D488), so that of
    a release that was published all of it is so."""
    said: list[tuple[str, list[str] | None]] = [
        ("given up, as asked: withhold_under_k of ", args.gives_up),
        ("given up, as asked: what was set, on ", args.gives_up_settings),
        ("kept, as asked: what was set, on ", args.keeps),
        ("the same still, as said: ", args.same),
    ]
    lines = [f"  {says}{', '.join(map(escaped, ids))}" for says, ids in said if ids]
    if args.gives_up_disclosure:
        lines.append("  given up, as asked: the dataset's disclosure setting")
    return lines


_SAYS = {
    "same": "says that every id after --same is of the same table or column still (its values are "
    "shown where they come under another id too)",
    "keeps": "keeps every field after --keeps, and of an id alone all that is asked for on it, "
    "over what the importer infers now; what does not hold so is asked for then",
    "gives_up_settings": "gives up every field after --gives-up-settings, and all of an id that "
    "stands alone, so that what it hid can be shown, now or in a later release",
}
"""What the command of ``_answering`` states, by the option that states it."""


def _asks(refusal: Refusal) -> dict[str, list[str]]:
    """What a refusal's ``alternatives`` name for each member that would answer it."""
    found: dict[str, list[str]] = {}
    for each in refusal.alternatives:
        if isinstance(each, TextSegment):
            found[each.text] = []
        elif found:
            found[[*found][-1]].append(each.data)
    return found


def _answering(args: argparse.Namespace, refusals: Sequence[Refusal]) -> list[str]:
    """The commands that answer what a re-import was asked (D476, D482), whole: what was given, with
    what is asked about, and the release and the source, which each refusal names last. First the
    one that keeps what can be and is not yet; then, where the release does not hold and all is
    answered, the one to add to, which has nothing that the request had not; and last, where one was
    built, the one that gives up what would end. Where none can be printed, what to add to it and
    to leave out. Of an answer that nothing is asked about (D488), the command without it."""
    asked = [each for each in refusals if each.code == RefusalCode.CURATION_MOVED]
    unasked_of = any(
        each.code == RefusalCode.CONFLICT and each.path == "/read" for each in refusals
    )
    if args.command != "reimport" or not (asked or unasked_of):
        return []
    unasked = {each.path for each in refusals if each.code == RefusalCode.INVALID_VALUE}
    given = cast(
        dict[str, list[str] | None],
        {
            "gives_up": args.gives_up,
            "same": args.same,
            "keeps": args.keeps,
            "gives_up_settings": args.gives_up_settings,
        },
    )
    asks = {(each.path or "").removeprefix("/descriptors/"): _asks(each) for each in asked}
    # The one refusal without a path: the release does not hold.
    unheld = asks.pop("", {})
    may = unheld.get(ANY_OF, [])
    tried = unheld.get(TRIED, [])
    built = all(
        each.code in (RefusalCode.CURATION_MOVED, RefusalCode.PROTECTION_LOST)
        or (each.path or "").startswith(("/gives_up/", "/keeps/", "/same/"))
        for each in refusals
    )
    had = [f"{_flag(name)}={each}" for name, some in given.items() for each in some or ()]
    had += [f"--expected={args.expected}"] if args.expected else []
    had += [f"--read={args.read}"] if args.read else []
    had += ["--gives-up-disclosure"] if args.gives_up_disclosure else []
    # Each value is one word with its option, and what has none comes after ``--``: either may
    # begin with a dash.
    words = ["--upload"] if args.upload else []
    words += ["--connection"] if args.connection else []
    words += [] if args.pack is None else [f"--pack={args.pack}"]
    # ``read`` is of the names too: without them the answer would be of another source (D491).
    words += [] if args.original_name is None else [f"--original-name={args.original_name}"]
    words += [] if args.name is None else [f"--name={args.name}"]
    of = ["--", cast(str, args.dataset), cast(str, args.source)]

    def again(flags: Sequence[str], added: Sequence[str]) -> str:
        """The command with these, or, where that can't be printed, what to change of it."""
        line = f"    {_command('reimport', *words, *flags, *added, *of)}"
        if all(escaped(word) == word for word in (*words, *flags, *of)) and not (
            _blanked(line, *added)
        ):
            return line
        more = [each for each in added if not _listed(each, had)]
        less = [each for each in had if not _listed(each, (*words, *flags, *added))]
        ways = [f"with {' '.join(more)}"] if more else []
        ways += [f"without {escaped(' '.join(less))}"] if less else []
        said = f"    the same command{', ' * bool(ways)}{', and '.join(ways)}"
        return said + _IN_FULL if _blanked(said, *more, *less) else said

    if unasked_of:
        return [_WITHOUT, again([], [f"--expected={args.expected}"])]
    [release], [read] = (_asks(asked[0])[name] for name in ("expected", "read"))
    if read != args.read:  # What was said of another source is for none of this one's questions.
        given = dict.fromkeys(given)

    def kept(name: str, member: str) -> list[str]:
        """The ids that were given, less what the server doesn't ask for or found not enough."""
        settled = name in ("keeps", "gives_up_settings")
        ids = {each: _place(each) if settled else at for at, each in enumerate(given[name] or [])}
        return [
            each
            for each, place in ids.items()
            if not _listed(each, tried)
            and not any(
                blank(f"{path}/").startswith(blank(f"/{member}/{place}/")) for path in unasked
            )
        ]

    words += [f"--gives-up={each}" for each in kept("gives_up", "gives_up/tables")]
    if args.gives_up_disclosure and read == args.read and "/gives_up/disclosure" not in unasked:
        words.append("--gives-up-disclosure")

    def named(member: str) -> list[str]:
        """What the server asks for, as an option names it."""
        return [
            at + one.removeprefix(ALL) for at, each in asks.items() for one in each.get(member, ())
        ]

    can, ends = named("keeps"), named("gives_up.settings")
    keeps, was = kept("keeps", "keeps"), kept("same", "same")
    gives = kept("gives_up_settings", "gives_up/settings")
    # All that is asked for comes in the place of what was given of it.
    renewed = {at for at, each in asks.items() if "same" not in each}
    flags = [f"{_flag('same')}={each}" for each in was]
    flags += [
        f"{_flag(name)}={each}"
        for name, some in (("keeps", keeps), ("gives_up_settings", gives))
        for each in some
        if not _listed(each.partition("/")[0], renewed)
    ]

    def among(some: Sequence[str], names: Sequence[str]) -> list[str]:
        """Those of ``names`` that are in ``some``, by themselves or by the id alone."""
        return [at for at in names if _listed(at, some) or _listed(at.partition("/")[0], some)]

    held, ended = among(keeps, can), among(gives, can)
    same = [at for at, each in asks.items() if "same" in each]
    unkept, unsaid = {*can} - {*held}, same or {*can} - {*held, *ended}

    def answer(stays: list[str], ups: list[str]) -> list[str]:
        """The command that keeps and gives up these, under what it does."""
        new = {"same": same, "keeps": stays, "gives_up_settings": ups}
        added = [f"{_flag(name)}={each}" for name, some in new.items() for each in some]
        has = {each.partition("=")[0] for each in (*flags, *added)}
        added = [f"--expected={release}", f"--read={read}", *added]
        says = [_SAYS[name] for name in new if _flag(name) in has]
        return [f"This {', and '.join(says)}{_OF}:", again(flags, added)]

    def options(says: str, names: list[str]) -> list[str]:
        """What may be given up besides, under what is said of it."""
        more = len(names) - _OPTIONS
        found: list[str] = []
        for at in names[:_OPTIONS]:
            line = f"    {escaped(_word(f'--gives-up-settings={at}'))}"
            line += " (in place of its --keeps)" if among(keeps, [at]) else ""
            found.append(line + _IN_FULL if _blanked(line, at) else line)
        found += [f"    and {more} more, all named in the alternatives above"] if more > 0 else []
        return [says, *found] if found else []

    adds = [
        *([f"With one of what is listed below added{_OF}:", answer(held, ended)[1]] if may else ()),
        *options(
            "Any one of these may be why the release does not hold, or none. Add one at a time to "
            "the command above, and give up no more than is enough:",
            may,
        ),
        *options(
            "Given up already, which was not enough, and left out of the command. Add it again "
            "beside another only where neither is enough alone:",
            tried,
        ),
    ]
    adds = [_NO_MORE] if tried and not may else adds
    # Without --original-name an upload is sent under its name here, which may not be the one that
    # its table had.
    renamed = (
        args.upload
        and args.original_name is None
        and args.pack is None
        and Path(args.source).suffix.lower() in _NAMES_ITS_TABLE
        # A table is gone, or goes to another: its id, which may be blanked, has no "." or ":".
        and any(
            ALL in each.get("gives_up.settings", ()) and not {".", ":"} & {*at}
            for at, each in asks.items()
        )
    )
    return [
        *([_RENAMED] if renamed else []),
        *(answer(can, []) if unkept else answer(held, ended) if unheld and same else ()),
        *([_LATER] if unheld and unsaid else adds),
        *(answer([at for at in held if at not in ends], ends) if built and asks else ()),
        *(
            ["  What else is refused above it does not give up."]
            if any(each.code == RefusalCode.PROTECTION_LOST for each in refusals)
            else []
        ),
    ]


_WITHOUT = "Without the answer, for the release that --expected names:"
_LATER = "Where the release does not hold so either, the rest that may be why is listed then."
_NO_MORE = "What was given up already was not enough, and nothing else is listed that may be why."
_OF = ", for the release that --expected names and the source that --read names, alone"
_OPTIONS = 20
"""How many of what may be given up are printed as options."""
_IN_FULL = f" ({SECRET_BLANK} stands for what is not printed here: give that in full)"
_NAMES_ITS_TABLE = (".csv", ".tsv", ".txt", ".parquet")
"""The endings of a file whose own name names its one table (D226)."""
_RENAMED = (
    "The file's name names its table. If it had another name when it was imported last, "
    "--original-name can give that one."
)


def _blanked(line: str, *ids: str) -> bool:
    """Whether ``line``, which goes to standard error, would not be read there as it is: blanking
    changes it, or one of ``ids`` came from the server blanked already."""
    return blank(line) != line or any(SECRET_BLANK in each for each in ids)


def _preview_of_an_accept(dataset: str) -> str:
    """The command that a usage error names, which is blanked as every one is."""
    found = _named_command("session", "preview", dataset)
    return "the session preview command" if blank(found) != found else found


def _listed(one: str, others: Iterable[str]) -> bool:
    """Whether ``one`` is among ``others``, each as blanking leaves it: the server blanks an id
    that holds a secret's shape, and the person may give it in full."""
    return blank(one) in {blank(other) for other in others}


def _place(setting: str) -> str:
    """The id that a setting is on, as a path has it."""
    return escape_token(setting.partition("/")[0])


def _flag(name: str) -> str:
    return "--" + name.replace("_", "-")


def _text(name: str) -> str:
    """A name from data as ``_given`` prints it; an empty one as JSON text, so that it is seen."""
    return _given(name) or json_text(name, indent=None)


def _held(held: HeldText) -> str:
    """A text, with its entry's status, which one that is there always has."""
    value = "none" if held.value is None else _text(held.value)
    return value if held.status is None else f"{value} ({held.status})"


def _keeping(name: str) -> str:
    """The option that keeps the dataset's label and name, as a shell takes it; where the name is
    not printed as it is, the name, as ``_text`` writes it."""
    if escaped(name) != name:
        return f"  the name in a request that keeps both as they are: {_text(name)}"
    return f"  keeps both as they are: {_word(f'--name={name}')}"


def _replaces(found: Replaces) -> list[str]:
    """What a re-import would replace (D472). A text from data is JSON text where it is not plain,
    so that none makes a line or a word of its own."""
    k = "none" if found.min_cell_count is None else str(found.min_cell_count)
    lines = [
        f"A re-import of {escaped(found.dataset)} replaces @{found.label} ({found.release})",
        f"  label {_held(found.label_held)}",
        f"  name {_held(found.name_held)}",
        "  no one name in a request keeps both the label and the name as they are"
        if found.name is None
        else _keeping(found.name),
        f"  min_cell_count {k}",
        f"  allow_row_ids {json_text(found.allow_row_ids)}",
        f"  importers: {', '.join(map(escaped, found.importers)) or 'none'}",
        f"  {found.curated} asserted on relationships, coverages and endpoints",
        f"  tables: {len(found.tables) + (found.tables_truncated or 0)}",
    ]
    for table in found.tables:
        came = (
            "no source"
            if table.kind is None or table.original_name is None
            else f"{table.kind} {_text(table.original_name)}"
        )
        found_by = "" if table.name is None else f"  found again as {_text(table.name)}"
        withheld = "  withheld whole under any min_cell_count" if table.withheld else ""
        lines.append(
            f"    {escaped(table.id)}  {came}{found_by}{withheld}  {table.curated} asserted"
        )
    if found.tables_truncated:
        lines.append(_left_out(found.tables_truncated))
    return lines


def _imported(published: ImportPublished, answered: Sequence[str] = ()) -> list[str]:
    """What was published, and what the request ``answered``, in lines. Each count is of the whole
    list, what the server's answer leaves out included (D470). The queue is named with its own
    bound, whether or not that answer was cut: it lists every unconfirmed field first, so it can be
    short where the answer is whole."""
    dataset = escaped(published.dataset)
    lines = [f"Published {dataset} @{published.label} ({published.manifest})", *answered]
    queue = _named_command("queue", published.dataset, "--release", str(published.label))
    unlisted = published.changes_truncated or 0
    if changes := len(published.changes) + unlisted:
        lines.append(f"  {changes} changes carried or made by the re-import")
    if unlisted:
        lines.append(_left_out(unlisted))
    lines += _ended(published)
    unlisted = published.notes_truncated or 0
    if notes := len(published.notes) + unlisted:
        lines.append(
            f"  {notes} notes in the import report ({queue} lists them as far as its own bound "
            "allows)"
        )
    if unlisted:
        lines.append(_left_out(unlisted))
    return lines + _proposers_lines(published.proposers)


def _ended(published: ImportPublished) -> list[str]:
    """What ended or was read anew, whatever an operator had set on it; what was kept against the
    importer (D482); and the columns that are new in a table that was there (D476): a line for each,
    where there is any, by the changes that the answer lists, which are not all where it was cut."""
    of = {each.descriptor for each in published.changes if each.happened == "added"}
    ended = [
        each.descriptor + each.pointer
        for each in published.changes
        # What is set on the dataset is what ``aibi replaces`` shows first.
        if each.descriptor != "dataset"
        if each.happened in ("proposed", "removed", "returned")
        # A table or a column that is gone took along nothing that was not asked for.
        or (each.happened == "gone" and ":" in each.descriptor)
    ]
    beside = [each for each in sorted(of) if "." in each and ":" not in each]
    beside = [each for each in beside if each.partition(".")[0] not in of]
    where = f"({_named_command('queue', published.dataset, '--release', str(published.label))})"
    least = "at least " if published.changes_truncated else ""
    lines: list[str] = []
    if ended:
        lines.append(
            f"  {least}{len(ended)} ended or read anew by the importer, whatever was set on "
            f"{'it' if len(ended) == 1 and not least else 'them'}: {_first(ended)} {where}"
        )
    if kept := [
        each.descriptor + each.pointer
        for each in published.changes
        if each.happened == "kept" and each.descriptor != "dataset"
    ]:
        lines.append(
            f"  {least}{len(kept)} kept as set, though the importer reads the new data otherwise: "
            f"{_first(kept)} {where}"
        )
    if beside:
        one = len(beside) == 1 and not least
        lines.append(
            f"  {least}{len(beside)} new column{'' if one else 's'} in tables that were there, "
            f"with nothing set on {'it' if one else 'them'}: {_first(beside)} {where}"
        )
    return lines


def _first(names: Sequence[str]) -> str:
    more = f" and {len(names) - 5} more" if len(names) > 5 else ""
    return ", ".join(escaped(each) for each in names[:5]) + more


def _withdrawal(found: WithdrawPreview) -> list[str]:
    """What withdrawing a release would change, in the page's words (D490): what is served to who
    names no release and, where that is another release then, what changes of disclosure, the tables
    it stores otherwise, what else it says otherwise and whether its notes may be others; then what
    goes and what does not."""
    labels = ", ".join(f"@{label}" for label in found.labels)
    lines = [
        f"Withdrawing {labels} of {escaped(found.dataset)}: {found.manifest}",
        f"  served now where no release is named: @{found.latest.label}, {found.latest.manifest}",
        "  served next: nothing"
        if found.next is None
        else f"  served next: @{found.next.label}, {found.next.manifest}",
    ]
    if found.disclosure is not None:
        said = _disclosure(found.disclosure, releases=True)
        kept = f"  {_DISCLOSED['published-keep']}"
        lines.append(f"  {_DISCLOSED['withdraw-sides']}")
        lines += [line for line in said if line != kept]
    tables = found.tables
    for word, ids in (
        ("withdraw-tables-on", tables and tables.on),
        ("withdraw-tables-off", tables and tables.off),
        ("withdraw-tables-otherwise", tables and tables.otherwise),
        ("withdraw-words", found.described),
    ):
        if ids:
            lines.append(f"  {_DISCLOSED[word]} {', '.join(map(escaped, ids))}")
    if found.notes:
        lines.append(f"  {_DISCLOSED['withdraw-notes']}")
    words = [
        *(["withdraw-others"] if found.next is not None else []),
        *("withdraws", "withdraw-final", "withdraw-erases-none"),
        "withdraw-none" if found.next is None else "withdraw-next",
    ]
    commands = {
        "erase": _command("erase", found.dataset),
        "redact": _command("erase", found.dataset, "--redact-only"),
        "anew": _command("import", found.dataset, "--after-withdrawal"),
    }
    given = ("withdraw", found.dataset, found.manifest, "--state", found.state)
    return [
        *lines,
        *(f"  {_DISCLOSED[word].format_map(commands)}" for word in words),
        "  to withdraw it while the dataset's releases are these:",
        f"    {_command(*given)}",
    ]


def _withdrawn(withdrawn: Withdrawn) -> list[str]:
    labels = ", ".join(f"@{label}" for label in withdrawn.labels)
    return [f"Withdrew {labels} of {escaped(withdrawn.dataset)}"]


def _erased(erased: ErasedOut) -> list[str]:
    labels = ", ".join(f"@{label}" for label in erased.withdrawn) or "no release"
    when = "now" if erased.redacted else "once no running query holds the releases withdrawn"
    lines = [
        f"Erased from {escaped(erased.dataset)}: withdrew {labels}; {erased.terms} terms "
        f"redacted {when}"
    ]
    if erased.uploads_pending:
        lines.append(
            "  the upload area is still to delete: once its files can be deleted, erase again "
            "with --redact-only, which also deletes every upload of the dataset, later ones "
            "included"
        )
    return lines


def _proposers(ran: ProposersRan) -> list[str]:
    return ["Ran the curation proposers", *_proposers_lines(ran)]


def _rejected(rejected: Rejected) -> list[str]:
    return [f"Rejected proposal {rejected.proposal} of {escaped(rejected.dataset)}"]


def _rejected_all(rejected: ProposalsRejected) -> list[str]:
    return [
        f"Rejected {rejected.rejected} open proposals of {escaped(rejected.dataset)}; kept "
        f"{rejected.kept} that the open draft accepted and holds"
    ]


def _issuance(logged: LoggedIssuance) -> list[str]:
    source = "" if logged.values_from == logged.id else f", its values from {logged.values_from}"
    return [
        f"{logged.id} of {logged.derivation}, by {logged.tool} at {logged.at}{source}:",
        json_text(logged.model_dump(mode="json", include={"document", "params", "sql"})),
    ]


def _pruned(pruned: Pruned) -> list[str]:
    counts = "kept" if pruned.before is None else f"recorded before {pruned.before}"
    results = "kept" if pruned.results_before is None else f"before {pruned.results_before}"
    return [
        f"Pruned {pruned.pruned} issuances, of counts {counts} and of results {results}; the "
        f"log holds {pruned.log_bytes} bytes"
    ]


def _opened(opened: SessionOpened, *, show_handle: bool) -> list[str]:
    lines = [
        f"Session {opened.session} on {escaped(opened.dataset)}: draft {opened.draft}, "
        f"from {opened.base}"
    ]
    if show_handle:
        lines.append(f"  handle {opened.handle}")
    return lines


def _changed(changed: DraftChanged) -> list[str]:
    return [f"Draft of {escaped(changed.dataset)} is now {changed.draft}"]


def _session_published(published: SessionPublishedOut) -> list[str]:
    lines = [
        f"Published {escaped(published.dataset)} @{published.label} ({published.manifest}), "
        f"session {published.session}"
    ]
    if published.proposers is None:
        lines.append(
            "  what the curation proposers did is not known: "
            f"{_named_command('queue', published.dataset)} lists the proposals"
        )
    return lines + _proposers_lines(published.proposers)


def _discarded(ended: SessionEnded) -> list[str]:
    return [f"Discarded the session on {escaped(ended.dataset)}"]


# --- Running ---------------------------------------------------------------------------------


def _server(given: str) -> str:
    """The server's URL, refused unless the token would go over TLS or to a loopback host."""
    try:
        url = httpx.URL(given)
    except httpx.InvalidURL:
        raise Usage("the server is not a URL") from None
    if url.scheme not in ("http", "https") or not url.host:
        raise Usage("the server is an http or https URL")
    if url.scheme == "http" and not is_loopback_host(url.host):
        raise Usage(
            "the curator token goes over plain HTTP only to a loopback host; use https for "
            "any other server"
        )
    return given.rstrip("/")


def _token(environ: Mapping[str, str], stdin: TextIO, prompt: Callable[[str], str]) -> str:
    token = environ.get("AIBI_TOKEN")
    if token is None:
        if not stdin.isatty():
            raise Usage("set AIBI_TOKEN, or run on a terminal to be asked for the curator token")
        token = prompt("Curator token: ")
    if not is_token(token.strip()):
        raise Usage("that is not a curator token: aibi_ and 43 base64url characters")
    return token.strip()


@contextlib.contextmanager
def _http(server: str, ca_bundle: Path | None) -> Generator[httpx.Client]:
    verify: ssl.SSLContext | bool = True
    if ca_bundle is not None:
        try:
            verify = ssl.create_default_context(cafile=ca_bundle)
        except (OSError, ssl.SSLError):
            raise Usage("the CA bundle cannot be read") from None
    with httpx.Client(
        base_url=server, trust_env=False, follow_redirects=False, verify=verify
    ) as http:
        yield http


def main(
    argv: Sequence[str] | None = None,
    *,
    client: httpx.Client | None = None,
    environ: Mapping[str, str] | None = None,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    prompt: Callable[[str], str] = getpass.getpass,
) -> int:
    """Run ``aibi`` with ``argv``; ``client`` replaces the HTTP client the CLI would make (its
    base URL is the server's), which tests use to talk to an application in process."""
    environ = os.environ if environ is None else environ
    out = sys.stdout if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr
    source = sys.stdin if stdin is None else stdin
    token = _STREAMS.set((out, err))
    asked = _ASKED.set(_NOT_YET)
    try:
        return _main(argv, client, environ, source, out, err, prompt)
    finally:
        _ASKED.reset(asked)
        _STREAMS.reset(token)


def _utf8(given: Sequence[str], environ: Mapping[str, str]) -> None:
    """Refuse, before anything else, an argument or an environment value that is sent and is not
    UTF-8 text (a byte the file system or the terminal gave that is not UTF-8, read as a lone
    surrogate): it could go into no request. The message names no value (D268, D398)."""
    if not all(_encodes(argument) for argument in given):
        raise Usage("an argument is not UTF-8 text; give names and paths as UTF-8")
    for variable in SENT:
        if not _encodes(environ.get(variable, "")):
            raise Usage(f"{variable} is not UTF-8 text")


def _encodes(value: str) -> bool:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _main(
    argv: Sequence[str] | None,
    client: httpx.Client | None,
    environ: Mapping[str, str],
    stdin: TextIO,
    out: TextIO,
    err: TextIO,
    prompt: Callable[[str], str],
) -> int:
    args: argparse.Namespace | None = None
    try:
        given = list(sys.argv[1:] if argv is None else argv)
        _utf8(given, environ)
        if any(holds_secret(argument) for argument in given):
            raise Usage(
                "an argument has a token's or a handle's shape, and secrets are never arguments: "
                "give the token by AIBI_TOKEN, a handle by --handle - or AIBI_HANDLE"
            )
        args = _parser().parse_args(given)
        dataset = getattr(args, "dataset", None)
        if dataset is not None and not is_identifier(dataset):
            raise Usage(
                "a dataset is an identifier: a lower-case letter, then lower-case letters, digits "
                "and single underscores"
            )
        server = _server(args.server or environ.get("AIBI_SERVER") or DEFAULT_SERVER)
        operator = args.operator or environ.get("AIBI_OPERATOR")
        if not operator:
            raise Usage(
                "name yourself with --operator or AIBI_OPERATOR, as the audit trail records"
            )
        if not valid_name(operator):
            raise Usage(
                "an operator's name has 1 to 200 characters, without control or bidi formatting "
                "characters, and holds no token or handle"
            )
        _ASKED.set(_asked(server, operator, args.ca_bundle))
        secret = _token(environ, stdin, prompt)
        state = SessionState.of(environ)
        with contextlib.ExitStack() as stack:
            http = (
                client if client is not None else stack.enter_context(_http(server, args.ca_bundle))
            )
            operations = OperatorClient(http, token=secret, operator=operator)
            return _Run(args, operations, server, state, stdin, out, environ, prompt).run()
    except _Exit as done:
        return done.status
    except (Usage, StateError) as problem:
        err.write(f"aibi: {escaped(blank(str(problem)))}\n")
        return USAGE
    except _Moved as moved:
        err.write(f"refused: {moved}\n")
        return REFUSED
    except _Conflict as conflict:
        for line in (line for refusal in conflict.refused.refusals for line in _refusal(refusal)):
            err.write(blank(line) + "\n")
        err.write(
            "hint: the session may have been taken over, changed elsewhere, or ended, and the one "
            "that is open now may be a colleague's; "
            f"{_named_command('status', conflict.dataset)} "
            f"shows who opened it, and {_named_command('changes', conflict.dataset)} lists its "
            "current draft\n"
        )
        return REFUSED
    except Refused as refused:
        for line in (line for refusal in refused.refusals for line in _refusal(refusal)):
            err.write(blank(line) + "\n")
        for line in () if args is None else _answering(args, refused.refusals):
            err.write(blank(line) + "\n")
        return REFUSED
    except Unreachable as problem:
        err.write(f"aibi: {escaped(blank(str(problem)))}\n")
        return UNREACHABLE
    except OSError as problem:
        err.write(f"aibi: {escaped(problem.strerror or type(problem).__name__)}\n")
        return USAGE
    except KeyboardInterrupt:
        err.write("aibi: interrupted; the server may still finish the operation\n")
        return INTERRUPTED


__all__ = ["DEFAULT_SERVER", "STATE_FORMAT", "SessionState", "escaped", "json_text", "main"]
