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

# Tests of a rule over a class of inputs

Where a rule claims to hold for a class (every shape of type a reader can meet, every signature that can sit
beside a wrapper), a fix keyed on the shape a finding showed does not close it: the next round finds the next
shape (PR 216: iterable containers, then other library generics, then derived types; PR 217: one reading of a
merged value, then an early return, then a skipped signature, then the oracle sharing the rule's own predicate).
Write the class test before the fix, and fix the class on the first finding.

- Enumerate the domain from its source (the checker's exports of a package, the default lib's callables, a
  grid of every position and every part), not from the shapes found so far, and state its size.
- Take the expected verdict from a closed form or from running code (`typeof` at run time), never from the
  rule's own predicate; say in the header what the oracle still shares with the rule.
- Assert where a refusal sits (the slot or tag itself): a refusal at an argument for another reason is not
  a kill.
- Hold a differential: a variant that reads less must never refuse more (monotonicity against the base).
- A placement the compiler rejects is counted `invalid`, not a probe, and every compiler code but the
  allowed one is asserted absent.
- A mutant gate has an identity check (the unmutated rule passes every probe), counts a crash as a harness
  error, never a kill, and a mutant the corpus leaves alive gets its probe in the same commit.

Source: PR 216 (rounds 1 to 3) and PR 217 (rounds 1 to 4, the cap round and its verification round).
