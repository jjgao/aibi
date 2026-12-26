"""Every statement of the server that writes a proposal, held to the columns that say whether a
draft holds one (SPEC D248, D463).

``session_state`` names what a session's draft changes and which proposals its publish accepts. It
does so without the proposals' values, so it is right only while every write that can change what
``held`` and ``holds`` read moves it. The columns they read are found by a proposal that records
what is asked of it, and by the source of the two; the writers by reading every text of the
server's source that is SQL and asking SQLite what each writes. A new column read, and a new
writer of one, fail here until ``MOVES`` says what moves the state with it."""

import ast
import dataclasses
import inspect
import re
import sqlite3
import textwrap
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, NamedTuple

import pytest
from sqlglot import exp, parse_one
from tests.core.store.test_erasure import KEY
from tests.core.store.test_erasure import (
    _without_the_member as without_the_member,  # pyright: ignore[reportPrivateUsage]
)

import aibi
from aibi.core.schema.curation import ProposalInput
from aibi.core.schema.descriptors import Descriptor
from aibi.core.store import edits, proposals, sessions
from aibi.core.store.appdb import AppDB, StoredProposal
from aibi.core.store.erasure import erase
from aibi.core.store.proposals import held, propose_descriptor
from aibi.core.store.redaction import Terms
from aibi.core.store.store import Store, StoreRefused

Library = Any
SOURCE = Path(aibi.__file__).parent
ADA = "operator:ada"
AGENT = "agent:helper"

# --- What is read ---------------------------------------------------------------------------------

COLUMN = {"remove": "value"}
"""The column that a member of ``StoredProposal`` is made of, where it has another name."""


class Recorded:
    """A proposal that notes each member asked of it."""

    def __init__(self, proposal: StoredProposal, read: set[str]) -> None:
        self._proposal = proposal
        self._read = read

    def __getattr__(self, name: str) -> Any:
        self._read.add(name)
        return getattr(self._proposal, name)


def _proposed(descriptors: tuple[Descriptor, ...]) -> Iterator[StoredProposal]:
    """Proposals of every shape ``holds`` tells apart, held and not: a whole descriptor and a
    field, a value and a removal, of a descriptor that is there and one that is not, at a
    pointer that is a curated field's and one that is not, and a value no descriptor takes."""
    for found in descriptors:
        body = found.model_dump(mode="json", exclude={"version", "curation"})
        cases: list[tuple[str, Any]] = [("", body), ("", {**body, "label": 3}), ("/label", "x")]
        cases += [("/label", body["label"]), ("/nowhere", 1), ("/fields/nothing", 1)]
        for (pointer, value), remove, name in (
            (case, remove, name)
            for case in cases
            for remove in (False, True)
            for name in (found.id, "ep:not_there")
        ):
            given = None if remove else value
            yield StoredProposal(
                1, "lib", "sha256:", name, pointer, given, remove, AGENT, "e", "2026", "open"
            )


def _asked(function: Callable[..., Any]) -> set[str]:
    """The members the function's source asks of its ``proposal``."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
    return {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "proposal"
    }


def _selected(store: Store) -> set[str]:
    """The columns by which ``held`` chooses its rows: those of its query but the ones it gives."""
    written: list[str] = []
    store.db.connection.set_trace_callback(written.append)
    try:
        list(held(store, "lib", store.descriptors(store.resolve("lib").manifest), [1]))
    finally:
        store.db.connection.set_trace_callback(None)
    chosen: set[str] = set()
    for query in written:
        parsed = parse_one(query, dialect="sqlite")
        if any(table.name == "proposals" for table in parsed.find_all(exp.Table)):
            for clause in (parsed.args.get("where"), parsed.args.get("order")):
                assert clause is not None
                chosen |= {column.name for column in clause.find_all(exp.Column)}
    return chosen - {"value"}  # ``json_each``'s, not the proposal's


@pytest.fixture
def columns_read(store: Store, imported: str, monkeypatch: pytest.MonkeyPatch) -> set[str]:
    descriptors = store.descriptors(imported)
    by_id = {found.id: found for found in descriptors}
    read: set[str] = set()
    answers = {
        edits.holds(by_id, Recorded(proposal, read))  # pyright: ignore[reportArgumentType]
        for proposal in _proposed(descriptors)
    }
    assert answers == {True, False}
    # Nothing is asked that no proposal above meets, and nobody is handed the proposal whole.
    assert read == _asked(edits.holds)
    real = proposals.holds
    propose_descriptor(
        store, "lib", ProposalInput(descriptor="books", pointer="/definition", value="B"), AGENT
    )

    def recorded(drafted: Any, proposal: Any) -> bool:
        return real(drafted, Recorded(proposal, read))  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(proposals, "holds", recorded)
    chosen = _selected(store)
    assert {"status", "dataset", "id"} <= chosen
    members = {field.name for field in dataclasses.fields(StoredProposal)}
    assert read <= members
    return {COLUMN.get(name, name) for name in read} | _asked(held) | chosen


# --- What is written ------------------------------------------------------------------------------


class Writer(NamedTuple):
    """A statement that writes a table: the module and the function it stands in, its kind, and
    the columns it sets."""

    module: str
    function: str
    kind: str
    columns: frozenset[str]


MOVES = {
    Writer("core/store/appdb.py", "AppDB.add_proposal", "INSERT", frozenset()): (
        "a new id, which no session has decided: the ids of its open decisions are the same, and "
        "so is what is held, until an accept adds it to them"
    ),
    Writer(
        "core/store/appdb.py",
        "AppDB.decide",
        "UPDATE",
        frozenset({"status", "decided_at", "decided_by"}),
    ): "the ids of the session's open decisions",
    Writer(
        "core/store/redaction.py", "_proposals", "UPDATE", frozenset({"value", "evidence"})
    ): "the ids of the dataset's waiting redactions",
}
"""What moves ``session_state`` with each statement that writes a column read."""
COMMENT = re.compile(r"--[^\n]*|/\*.*?(?:\*/|$)", re.DOTALL)
VERB = (
    r"\b(?:(?:insert(?:\s+or\s+\w+)?|replace)\s+into|update(?:\s+or\s+(?:abort|fail|ignore|"
    r"replace|rollback))?|delete\s+from)"
)
QUOTE = r"[\"'`\[\]]?"
WRITES = re.compile(
    rf"{VERB}(?:\s+|(?=[\"'`\[]))(?:{QUOTE}(?:main|temp){QUOTE}\s*\.\s*)?{QUOTE}(\w+|[{{%$?:@])",
    re.IGNORECASE,
)
"""A statement that writes, and its table: a sign where that is put in later."""
CUT = re.compile(
    rf"(?:\b(?:UPDATE|INTO|FROM)|(?i:{VERB}))"
    rf"(?:\s*{QUOTE}(?i:main|temp){QUOTE}\s*\.)?[\s\"'`\[]*$"
)
"""A text that ends where the table goes."""


def _texts(module: Path) -> Iterator[tuple[str, str]]:
    """The texts of a module, bytes among them, each with the function it stands in; those of an
    f-string with its fields as ``{}``."""

    def within(node: ast.AST, function: str) -> Iterator[tuple[str, str]]:
        if isinstance(node, ast.JoinedStr):
            yield (
                function,
                "".join(
                    str(part.value) if isinstance(part, ast.Constant) else "{}"
                    for part in node.values
                ),
            )
            for part in node.values:
                if isinstance(part, ast.FormattedValue):
                    yield from within(part.value, function)
            return
        if isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                yield function, node.value
            elif isinstance(node.value, bytes):
                yield function, node.value.decode("latin-1")
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            function = f"{function}.{node.name}".lstrip(".")
        for child in ast.iter_child_nodes(node):
            yield from within(child, function)

    yield from within(ast.parse(module.read_text(encoding="utf-8")), "")


def _sets(statement: str, database: sqlite3.Connection, table: str) -> tuple[set[str], set[str]]:
    """What SQLite says a statement does to ``table`` once compiled: the kinds, and the columns
    an update sets."""
    kinds: set[str] = set()
    columns: set[str] = set()
    names = {
        sqlite3.SQLITE_INSERT: "INSERT",
        sqlite3.SQLITE_UPDATE: "UPDATE",
        sqlite3.SQLITE_DELETE: "DELETE",
    }

    def noted(action: int, written: str | None, column: str | None, *_: str | None) -> int:
        if action in names and written == table:
            kinds.add(names[action])
            if column is not None:
                columns.add(column)
        return sqlite3.SQLITE_OK

    database.set_authorizer(noted)
    try:
        database.execute("EXPLAIN " + statement, [None] * statement.count("?"))
    finally:
        database.set_authorizer(None)
    return kinds, columns


def writers(
    source: Path, database: sqlite3.Connection, table: str = "proposals"
) -> Counter[Writer]:
    """The statements that write ``table``, counted: two alike in one function are two. A text
    that is a write without its table, or that SQLite does not compile, is an error."""
    found: Counter[Writer] = Counter()
    for module in sorted(source.rglob("*.py")):
        for function, given in _texts(module):
            text = COMMENT.sub(" ", given)
            tables = {name.lower() for name in WRITES.findall(text)}
            written = all(name.isidentifier() for name in tables) and not CUT.search(text)
            assert written, f"{module}, {function}: a write whose table is not written out"
            if table in tables:
                [kind], columns = _sets(text, database, table)
                name = module.relative_to(source).as_posix()
                found[Writer(name, function, kind, frozenset(columns))] += 1
    return found


@pytest.fixture
def database(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    db = AppDB(tmp_path / "statements.sqlite")
    yield db.connection
    db.close()


def test_every_write_of_what_a_draft_s_holding_reads_moves_the_state(
    columns_read: set[str], database: sqlite3.Connection
) -> None:
    assert columns_read == {
        *("id", "dataset", "descriptor", "pointer", "value", "proposer", "at", "status"),
    }
    found = writers(SOURCE, database)
    # A row's insertion and its deletion write every column it has.
    of_concern = {w: n for w, n in found.items() if w.kind != "UPDATE" or w.columns & columns_read}
    assert of_concern == dict.fromkeys(MOVES, 1)
    # What is left writes nothing that is read: a proposal made again names a later release.
    assert {w: n for w, n in found.items() if w not in of_concern} == {
        Writer("core/store/appdb.py", "AppDB.restate", "UPDATE", frozenset({"release"})): 1,
    }


def _more(tmp_path: Path, statement: str) -> Path:
    package = tmp_path / "source" / "deep"
    package.mkdir(parents=True)
    (package / "more.py").write_text(f"def f(db, table):\n    db.execute({statement})\n")
    return package.parent


@pytest.mark.parametrize(
    "statement",
    [
        '"UPDATE proposals SET pointer = ? WHERE id = ?"',
        '"update  proposals\\n set VALUE = ?"',
        '"DELETE FROM proposals WHERE id = ?"',
        '"INSERT OR REPLACE INTO proposals (id, at) VALUES (?, ?)"',
        '("UPDATE OR IGNORE proposals"\n " SET proposer = ?")',
        '"UPDATE main.proposals SET value = ?"',
        '\'UPDATE "main" . "proposals" SET value = ?\'',
        '"UPDATE /* the queue */ proposals SET value = ?"',
        '"UPDATE -- the queue\\n proposals SET value = ?"',
        "'UPDATE\"proposals\"SET value = ?'",
        '"UPDATE[proposals]SET value = ?"',
        'b"UPDATE proposals SET value = ?".decode()',
        """f"UPDATE proposals SET value = '{table}'\"""",
    ],
)
def test_a_further_writer_is_found(
    tmp_path: Path, database: sqlite3.Connection, statement: str
) -> None:
    [writer] = writers(_more(tmp_path, statement), database).elements()
    assert writer not in MOVES
    assert (writer.module, writer.function) == ("deep/more.py", "f")


@pytest.mark.parametrize(
    "statement",
    [
        'f"UPDATE {table} SET value = ?"',
        'f"UPDATE main.{table} SET value = ?"',
        '"UPDATE {} SET value = ?".format(table)',
        '"UPDATE %s SET value = ?" % table',
        '"UPDATE \\"%s\\" SET value = ?" % table',
        '"DELETE FROM %(table)s" % {"table": table}',
        '"UPDATE " + table + " SET value = ?"',
        '"update " + table + " set value = ?"',
        '"UPDATE main." + table + " SET value = ?"',
        '"INSERT INTO " + table + " (id) VALUES (?)"',
        '"DELETE FROM " + table',
        '" ".join(["UPDATE", table, "SET value = ?"])',
        '" ".join(["DELETE", "FROM", table])',
        '" ".join(["INSERT", "INTO", table, "(id) VALUES (?)"])',
        '"UPDATE /* the queue */" + table + " SET value = ?"',
    ],
)
def test_a_write_whose_table_is_not_written_out_fails(
    tmp_path: Path, database: sqlite3.Connection, statement: str
) -> None:
    with pytest.raises(AssertionError, match="not written out"):
        writers(_more(tmp_path, statement), database)


def test_a_second_statement_like_one_there_is_counted(
    tmp_path: Path, database: sqlite3.Connection
) -> None:
    [there] = [writer for writer in MOVES if writer.module == "core/store/redaction.py"]
    source = tmp_path / "source"
    module = source / there.module
    module.parent.mkdir(parents=True)
    text = (SOURCE / there.module).read_text(encoding="utf-8")
    statement = '"UPDATE proposals SET value = ?, evidence = ? WHERE id = ?"'
    assert text.count(statement) == 1
    module.write_text(text.replace(statement, f"{statement} or {statement}"), encoding="utf-8")
    assert writers(source, database) == {there: 2}


# --- What the redactions' ids say -----------------------------------------------------------------


def _callers(name: str) -> set[str]:
    return {
        module.relative_to(SOURCE).as_posix()
        for module in SOURCE.rglob("*.py")
        for node in ast.walk(ast.parse(module.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == name
    }


def test_no_redaction_is_added_while_a_session_is_open(
    store: Store, library: Library, imported: str, database: sqlite3.Connection
) -> None:
    """An erasure alone asks for one, and it is refused; a redaction added and run between two
    reads would leave no trace in the ids that wait."""
    found = writers(SOURCE, database, "pending_redactions")
    assert {(w.module, w.function, w.kind): n for w, n in found.items()} == {
        ("core/store/store.py", "Store.request_redaction", "INSERT"): 1,
        ("core/store/store.py", "Store.run_pending_redactions", "DELETE"): 1,
    }
    assert _callers("request_redaction") == {
        "core/store/erasure.py",
        "core/store/store.py",  # ``Store.redact``, which nothing of the server calls
    }
    assert _callers("redact") == {"core/store/store.py"}  # ``redaction.redact``, of one that waits
    without_the_member(store, library)
    opened = sessions.open_session(store, "lib", ADA)
    with store.pin() as query:
        query.manifest(imported)
        for only in (False, True):
            with pytest.raises(StoreRefused) as refused:
                erase(store, "lib", "members", [KEY], ADA, redact_only=only)
            assert refused.value.refusal.code == "ERASURE_BLOCKED"
        assert store.waiting_redactions("lib") == []
        # The session is why: once it ends, the same erasure is done, and its redaction waits.
        sessions.discard(store, "lib", opened.handle, opened.draft, ADA)
        assert not erase(store, "lib", "members", [KEY], ADA).redacted
        assert len(store.waiting_redactions("lib")) == 1


def test_a_redaction_s_row_leaves_in_the_transaction_that_rewrites_the_proposals(
    store: Store, imported: str
) -> None:
    given = ProposalInput(descriptor="books", pointer="/definition", value="As m-17 said")
    propose_descriptor(store, "lib", given, AGENT)
    with store.pin() as pin:
        pin.manifest(imported)
        assert not store.redact("lib", Terms(["m-17"]), [imported])
        [waiting] = store.waiting_redactions("lib")
        assert [*store.pending_redactions("lib")] == [waiting]
        assert store.waiting_redactions("other") == []
        written: list[str] = []
        store.db.connection.set_trace_callback(written.append)
    store.housekept()
    store.db.connection.set_trace_callback(None)
    assert store.waiting_redactions("lib") == []
    kept = [w for w in written if re.match(r"BEGIN|COMMIT|UPDATE proposals|DELETE FROM pend", w)]
    at = next(n for n, statement in enumerate(kept) if statement.startswith("UPDATE proposals"))
    assert [statement.split()[0] for statement in kept[at - 1 : at + 3]] == [
        *("BEGIN", "UPDATE", "DELETE", "COMMIT"),
    ]
    # Its id is not given again: two moments with the same ids have no redaction between them.
    with store.pin() as pin:
        pin.manifest(imported)
        store.redact("lib", Terms(["m-18"]), [imported])
        assert store.waiting_redactions("lib") > [waiting]
