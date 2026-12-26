"""Rows of ``pending_redactions`` taken out and written back, for the tests of the state that a
session is at (SPEC D463).

No proposal is accepted while a redaction of the dataset waits, and none is added while a session is
open (D223, D248), so no order of the store's operations gives a session that accepted a proposal
and has a redaction waiting. The state names the waiting redactions all the same, as a second
defence, and those tests hold it: they accept with the rows set aside, and write the same rows
back."""

from collections.abc import Iterator
from contextlib import contextmanager

from aibi.core.store.store import Store


@contextmanager
def set_aside(store: Store) -> Iterator[None]:
    """The store with no redaction waiting, and then with those that waited, by their ids."""
    with store.db.transaction() as db:
        rows = db.execute("SELECT * FROM pending_redactions ORDER BY id").fetchall()
        db.execute("DELETE FROM pending_redactions")
    try:
        yield
    finally:
        with store.db.transaction() as db:
            db.executemany("INSERT INTO pending_redactions VALUES (?, ?, ?, ?, ?)", rows)
