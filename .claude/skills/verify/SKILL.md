---
name: verify
description: Show that a change works before a PR leaves draft, and write the PR's "Verification evidence" section. Use before opening a PR for review or marking one ready, and whenever a change's effect is not obvious from its tests.
---

# verify

A passing suite says the checks passed; it doesn't say the change does what was asked. Before
you call a change done, see it work, and put what you saw in the PR's "Verification evidence".

1. **Say what the change should do**, in one line, from the issue and the SPEC sections it cites.
2. **Run what the change touches.** `CLAUDE.md`'s "If you touch X, run Y" table names the checks
   that a file's readers depend on; run them and the gates under Tooling that apply (the core
   suite must load no pack). Read only the end of the output, and keep the exit status.
3. **Check the readers of what you changed.** For a document, a name, a generated file or a
   constant, `grep` the repo for the readers, tests and CI steps included, before you edit it;
   #205 almost merged with a test failing because a test read `CLAUDE.md`.
4. **See the behaviour, not only the test.** For a change to a result, a tool, a disclosure rule or
   an import, run it on a real input: an analysis against a fixture, a tool call through the
   server, an import of a study's synthetic fixture. Compare it with the reference evaluator or
   with R where a reference fixture exists. For a disclosure change, try to break it at *k* 2 to 5.
   A change that adds a check shows that check failing without the change.
5. **Say what you did not run.** A gate you could not run here (the interpreter, a long marked
   suite left to CI), a case you did not try, a real study you did not read: name each in the
   section, with the reason. "CI will show" is not evidence.
6. **Never make a failing check pass by editing the check** (a test, a golden file, a budget, a
   CI limit) without saying so, with the reason, in the PR, and have the reviewer look at it first.
   Never skip or retry a test to get green: find the cause.
7. **Three failed rounds on one problem is a stop.** Say so in the PR and ask the owner; don't try
   a fourth variation of the same fix.

The section reads: what the change should do, each command or run with its result, what was not
run and why.
