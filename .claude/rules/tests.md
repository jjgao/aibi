---
paths:
  - "server/tests/**"
  - "web/tests/**"
---

# Tests of a cost's shape

Where a test claims how a cost grows (a timing, a ratio, a count of work), write it from its mutants, not
from the real code's numbers: list the slow variants a change could introduce (a list scan for each node or
each edge, a copy for each visit, a stack or a visited set kept as a list), then measure each against each
candidate test, on more than one shape of input (a ring, a star and a chord found different survivors) and,
for a clock, on a busy runner as well as an idle one, and choose the line from those numbers.

- Prefer a count of the work (lookups, calls) to the clock: it is deterministic, and where the work is a
  hash or an equality the count can be taken with a counting node.
- A fixed cost squeezes a ratio: it is in both runs and dominates the short one, so it hides a small quadratic
  term (`check_release`'s 20 ms hid a walk of 1 ms at 1,000 nodes). Time the part itself, and keep the whole as
  a correctness check or a coarse bound.
- Load raises the real code's ratio (the longer run is preempted more): set the line between the real code's
  ratio on a busy runner and the slowest surviving mutant's ratio on an idle one, with a measured margin on each
  side, never from the real code alone.

Source: #121 (round 4: a 5 s bound lets a lean quadratic walk pass) and PR 210 (rounds 1 to 3, one class of
major each round).
