"""The ids of the writes that have arrived, so that one process runs none twice (SPEC §14, D477).

A browser, and a proxy too, can send one request again by itself: when a connection closes before
its answer, or after a 408 or a 421, any number of times, and the page that asked sees one request
and the last answer. So a write of a page names its attempt with an id of its own, and request
protection asks ``Attempts`` for each as it arrives: the first of an id is let past, and every
later one is ``ALREADY_SENT``, whatever became of the first.

An id is 256 random bits and no secret: it is kept as it was sent, in memory alone, for this
process. At most ``limit`` are kept, the oldest dropped first, so that a write repeated after
``limit`` others would be taken for a new one. An id is kept before the rate's refusal, so refused
requests fill the store too. Only a holder of the curator token can add one.
Nothing here waits or locks: request protection runs on the event loop, and the look-up and the
mark are one call.
"""

from collections import deque

MAX_ATTEMPTS = 100_000
"""The most ids kept (about 12 MB); each is 43 characters."""


class Attempts:
    """The ids seen (module docstring)."""

    def __init__(self, limit: int = MAX_ATTEMPTS) -> None:
        if limit < 1:
            raise ValueError("at least one attempt is kept")
        self._limit = limit
        self._kept: set[str] = set()
        self._order: deque[str] = deque()

    def first(self, attempt: str) -> bool:
        """Whether no request with this id arrived before; it is kept from here on."""
        if attempt in self._kept:
            return False
        if len(self._order) >= self._limit:
            self._kept.remove(self._order.popleft())
        self._kept.add(attempt)
        self._order.append(attempt)
        return True

    def __len__(self) -> int:
        return len(self._order)


__all__ = ["MAX_ATTEMPTS", "Attempts"]
