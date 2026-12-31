"""CI's shape, held by tests (issue #191): every job's and every test step's time limit is
D340's list; every script under ``.github/scripts`` that decides a job's result is run by exactly
one step, as its exact command, whose result decides the job; each directory script's logic, and
the mutation script's command line, are held against synthetic reports (the mutation script's logic
is held by ``tests/packs/onco/test_retention_mutants.py``); the core and other tests' steps
select nothing of their own, and no job that runs pytest selects through its environment; ``npm
test`` runs only as shards 1 to N of N, and ``Web checks`` stands for them and the web static
checks; the steps of those jobs, the package scripts they run and the files vitest's two projects
include are each compared whole.

Each holder is a function that returns what is wrong, and a table of mutants (edits a mistake would
make to the workflow, SPEC or a script) asserts that each is noticed, with the reason expected."""

import contextlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import pytest
import yaml

SERVER = Path(__file__).parents[2]
ROOT = SERVER.parent
CI = ROOT / ".github" / "workflows" / "ci.yml"
SCRIPTS_DIR = ROOT / ".github" / "scripts"
SPEC = ROOT / "SPEC.md"
PACKAGE = ROOT / "web" / "package.json"
VITEST_CONFIG = ROOT / "web" / "vitest.config.ts"
WEB_TESTS = ROOT / "web" / "tests"

ANNOTATIONS = "python3 ../.github/scripts/annotations.py"
ANNOTATION_STEP = "Failed tests as annotations"
PYTEST = re.compile(r"\bpytest\b")

LIMITS_SENTENCE = re.compile(
    r"\*\*The limits, as the workflow states them\*\* \(`tests/core/test_ci\.py` holds the workflow"
    r" to this list\): (?P<list>[^|]*?); the web static checks' steps have no limit of their"
    r" own, a stated gap"
)
"""D340's list of the limits, closing its decision cell."""
LIMIT_ENTRY = re.compile(
    r"`(?P<job>[a-z]+)` (?P<limit>[1-9]\d*)(?: \(`(?P<step>[^`]+)` (?P<step_limit>[1-9]\d*)\))?"
)
"""One entry of the list: a job and its limit, then the step named by its id (else its name) and
the step's limit, where the step has one."""


def _jobs(ci: str) -> dict[str, dict[str, Any]]:
    return cast(dict[str, dict[str, Any]], yaml.safe_load(ci)["jobs"])


def _steps(job: dict[str, Any]) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], job.get("steps") or [])


def _label(step: dict[str, Any]) -> str:
    """A step as D340's list names it: its id, else its name."""
    return str(step.get("id") or step.get("name") or step.get("uses"))


def _d340(spec: str) -> list[str]:
    return [line for line in spec.splitlines() if line.startswith("| D340 |")]


def _stated(spec: str) -> tuple[dict[tuple[str, str | None], int], list[str]]:
    """D340's list, keyed (job, None) for a job and (job, step) for a step, and what is wrong with
    the text."""
    found: list[str] = []
    rows = _d340(spec)
    if len(rows) != 1:
        return {}, [f"SPEC: {len(rows)} rows of D340, not one"]
    matches = list(LIMITS_SENTENCE.finditer(rows[0]))
    if len(matches) != 1:
        return {}, [f"D340: the limits sentence is found {len(matches)} times, not once"]
    stated: dict[tuple[str, str | None], int] = {}
    for entry in matches[0].group("list").split(", "):
        parsed = LIMIT_ENTRY.fullmatch(entry)
        if parsed is None:
            found.append(f"D340: the entry {entry!r} does not parse")
            continue
        job = parsed.group("job")
        keys: list[tuple[tuple[str, str | None], str]] = [((job, None), parsed.group("limit"))]
        if parsed.group("step") is not None:
            keys.append(((job, parsed.group("step")), parsed.group("step_limit")))
        for key, limit in keys:
            if key in stated:
                found.append(f"D340: {key} is listed twice")
            stated[key] = int(limit)
    return stated, found


def _limit_violations(ci: str, spec: str) -> list[str]:
    """What is wrong with CI's time limits (D340): the workflow's limits, job and step, are exactly
    D340's list; every job has one; every step that runs pytest has one of its own, strictly below
    its job's, and an id; and each job with such a step has exactly one annotation step (D334), run
    on failure, whose ``OUTCOMES`` names each of them."""
    stated, found = _stated(spec)
    given: dict[tuple[str, str | None], int] = {}
    for name, job in _jobs(ci).items():
        limit = job.get("timeout-minutes")
        if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
            found.append(f"{name}: the job has no time limit of its own")
        else:
            given[(name, None)] = limit
        tests: list[str] = []
        for step in _steps(job):
            label = _label(step)
            own = step.get("timeout-minutes")
            if own is not None:
                if not isinstance(own, int) or isinstance(own, bool) or own <= 0:
                    found.append(f"{name}: {label}'s limit {own!r} is not a number of minutes")
                    own = None
                elif (name, label) in given:
                    found.append(f"{name}: two steps are named {label} and have limits")
                else:
                    given[(name, label)] = own
            if not PYTEST.search(str(step.get("run", ""))):
                continue
            if "id" not in step:
                found.append(f"{name}: {label} runs pytest without an id")
            else:
                tests.append(str(step["id"]))
            if own is None and "timeout-minutes" not in step:
                found.append(f"{name}: {label} runs pytest without a time limit of its own")
            elif own is not None and isinstance(limit, int) and not own < limit:
                found.append(f"{name}: {label}'s limit {own} is not below the job's {limit}")
        if not tests:
            continue
        annotations = [
            step
            for step in _steps(job)
            if step.get("name") == ANNOTATION_STEP or "annotations.py" in str(step.get("run", ""))
        ]
        if len(annotations) != 1:
            found.append(f"{name}: {len(annotations)} annotation steps, not one")
            continue
        [step] = annotations
        if step.get("run") != ANNOTATIONS:
            found.append(f"{name}: the annotation step does not run annotations.py")
        if step.get("if") != "failure()":
            found.append(f"{name}: the annotation step does not run on failure")
        outcomes = str((step.get("env") or {}).get("OUTCOMES", ""))
        for test in tests:
            if f"${{{{ steps.{test}.outcome }}}}" not in outcomes:
                found.append(f"{name}: the annotation step's OUTCOMES does not name {test}")
    for key in sorted(given.keys() - stated.keys(), key=str):
        found.append(f"{key}: a limit in the workflow that D340 does not list")
    for key in sorted(stated.keys() - given.keys(), key=str):
        found.append(f"{key}: a limit D340 lists that the workflow does not have")
    for key in sorted(given.keys() & stated.keys(), key=str):
        if given[key] != stated[key]:
            found.append(f"{key}: {given[key]} minutes in the workflow, {stated[key]} in D340")
    return found


def test_every_time_limit_is_d340s() -> None:
    """D340: each job has a limit and each test step its own below it, and the figures are D340's
    list (issue #191: a step's limit reverted, or removed, failed no test)."""
    assert _limit_violations(CI.read_text(), SPEC.read_text(encoding="utf-8")) == []


LIMIT_MUTANTS: dict[str, tuple[tuple[str, str], tuple[str, str], str]] = {
    "the web tests' step limit removed": (
        ("        id: vitest\n        timeout-minutes: 20\n", "        id: vitest\n"),
        ("", ""),
        "('webtests', 'vitest'): a limit D340 lists that the workflow does not have",
    ),
    "the web tests' job limit changed": (
        ("", ""),
        ("`webtests` 25", "`webtests` 30"),
        "('webtests', None): 25 minutes in the workflow, 30 in D340",
    ),
    "the other step's limit reverted (the issue's)": (
        (
            "        id: other\n        timeout-minutes: 30\n",
            "        id: other\n        timeout-minutes: 25\n",
        ),
        ("", ""),
        "('other', 'other'): 25 minutes in the workflow, 30 in D340",
    ),
    "the siteclass step's limit removed (the issue's)": (
        ("        id: siteclass\n        timeout-minutes: 15\n", "        id: siteclass\n"),
        ("", ""),
        "siteclass: siteclass runs pytest without a time limit of its own",
    ),
    "the siteclass step's limit removed in both": (
        ("        id: siteclass\n        timeout-minutes: 15\n", "        id: siteclass\n"),
        ("`siteclass` 20 (`siteclass` 15)", "`siteclass` 20"),
        "siteclass: siteclass runs pytest without a time limit of its own",
    ),
    "the domain step's limit raised to its job's in both": (
        (
            "        id: domain\n        timeout-minutes: 30\n",
            "        id: domain\n        timeout-minutes: 35\n",
        ),
        ("`domain` 35 (`domain` 30)", "`domain` 35 (`domain` 35)"),
        "domain: domain's limit 35 is not below the job's 35",
    ),
    "the histories job's limit removed (D340 still lists one)": (
        (
            "(D340).\n    runs-on: ubuntu-latest\n    timeout-minutes: 20\n    defaults:",
            "(D340).\n    runs-on: ubuntu-latest\n    defaults:",
        ),
        ("`histories` 20 (`histories` 15)", "`histories` 15 (`histories` 15)"),
        "histories: the job has no time limit of its own",
    ),
    "the determinism job's limit changed": (
        (
            "thread counts.\n    runs-on: ubuntu-latest\n    timeout-minutes: 25\n",
            "thread counts.\n    runs-on: ubuntu-latest\n    timeout-minutes: 26\n",
        ),
        ("", ""),
        "('determinism', None): 26 minutes in the workflow, 25 in D340",
    ),
    "pyright's limit removed": (
        (
            "        timeout-minutes: 10\n        run: uv run pyright\n",
            "        run: uv run pyright\n",
        ),
        ("", ""),
        "('static', 'Type check'): a limit D340 lists that the workflow does not have",
    ),
    "a new pytest step without a limit": (
        (
            "      - name: Every genomic test ran and passed\n",
            "      - name: More\n        id: more\n        run: python -m pytest tests/x\n"
            "      - name: Every genomic test ran and passed\n",
        ),
        ("", ""),
        "genomic: more runs pytest without a time limit of its own",
    ),
    "a test step's id removed": (
        ("        id: flagsweep\n", ""),
        ("", ""),
        "flagsweep: The sweep of a table withheld under k (SPEC D451) runs pytest without an id",
    ),
    "the determinism job's annotation step does not run": (
        (
            "      - name: Failed tests as annotations\n        if: failure()\n        env:\n"
            '          OUTCOMES: "Determinism tests=',
            '      - name: Failed tests as annotations\n        if: "false"\n        env:\n'
            '          OUTCOMES: "Determinism tests=',
        ),
        ("", ""),
        "determinism: the annotation step does not run on failure",
    ),
    "the annotation step's OUTCOMES names another step": (
        ("=${{ steps.domain.outcome }}", "=${{ steps.flagsweep.outcome }}"),
        ("", ""),
        "domain: the annotation step's OUTCOMES does not name domain",
    ),
    "the domain job's annotation step removed": (
        (
            "      - name: Failed tests as annotations\n        if: failure()\n        env:\n"
            '          OUTCOMES: "Domain tests, shard ${{ matrix.shard }}'
            '=${{ steps.domain.outcome }}"\n'
            "        run: python3 ../.github/scripts/annotations.py\n",
            "",
        ),
        ("", ""),
        "domain: 0 annotation steps, not one",
    ),
    "a second annotation step in the genomic job": (
        (
            "      - name: Every genomic test ran and passed\n",
            "      - name: Failed tests as annotations\n        if: failure()\n"
            "        run: python3 ../.github/scripts/annotations.py\n"
            "      - name: Every genomic test ran and passed\n",
        ),
        ("", ""),
        "genomic: 2 annotation steps, not one",
    ),
    "the histories job's annotation step runs something else": (
        (
            '          OUTCOMES: "Histories tests=${{ steps.histories.outcome }}"\n'
            "        run: python3 ../.github/scripts/annotations.py\n",
            '          OUTCOMES: "Histories tests=${{ steps.histories.outcome }}"\n'
            '        run: "true"\n',
        ),
        ("", ""),
        "histories: the annotation step does not run annotations.py",
    ),
    "a new job without a limit or an entry in D340": (
        (
            "\n  web:\n",
            "\n  extra:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo\n\n  web:\n",
        ),
        ("", ""),
        "extra: the job has no time limit of its own",
    ),
    "a step's limit that is not a number": (
        (
            "        id: genomic\n        timeout-minutes: 10\n",
            '        id: genomic\n        timeout-minutes: "10"\n',
        ),
        ("", ""),
        "genomic: genomic's limit '10' is not a number of minutes",
    ),
    "D340's figure changed": (
        ("", ""),
        ("`genomic` 15 (`genomic` 10)", "`genomic` 15 (`genomic` 11)"),
        "('genomic', 'genomic'): 10 minutes in the workflow, 11 in D340",
    ),
    "a job dropped from D340": (
        ("", ""),
        (", `server` 5", ""),
        "('server', None): a limit in the workflow that D340 does not list",
    ),
    "an entry of D340 that does not parse": (
        ("", ""),
        ("`server` 5", "`server` five"),
        "D340: the entry '`server` five' does not parse",
    ),
    "an entry of D340 with trailing text": (
        ("", ""),
        ("`server` 5", "`server` 5x"),
        "D340: the entry '`server` 5x' does not parse",
    ),
    "a job listed twice in D340, the wrong figure first": (
        ("", ""),
        (", `server` 5", ", `server` 4, `server` 5"),
        "D340: ('server', None) is listed twice",
    ),
    "D340's row twice": (
        ("", ""),
        ("\n| D340 |", "\n| D340 | a copy |\n| D340 |"),
        "SPEC: 2 rows of D340, not one",
    ),
    "the sentence twice": (
        ("", ""),
        (
            "**The limits, as the workflow states them**",
            "**The limits, as the workflow states them** (`tests/core/test_ci.py` holds the"
            " workflow to this list): `web` 5; the web static checks' steps have no limit of"
            " their own, a stated gap; **The limits, as the workflow states them**",
        ),
        "D340: the limits sentence is found 2 times, not once",
    ),
}
"""Each way CI's limits could drift from D340, as an edit of the workflow (first pair) and of SPEC
(second pair), and the violation expected."""


def _mutate(text: str, old: str, new: str) -> str:
    if not old:
        return text
    assert text.count(old) == 1, old
    return text.replace(old, new)


@pytest.mark.parametrize("name", list(LIMIT_MUTANTS))
def test_the_check_of_the_limits_notices_each_way_they_drift(name: str) -> None:
    (ci_old, ci_new), (spec_old, spec_new), expected = LIMIT_MUTANTS[name]
    ci = _mutate(CI.read_text(), ci_old, ci_new)
    spec = _mutate(SPEC.read_text(encoding="utf-8"), spec_old, spec_new)
    assert expected in _limit_violations(ci, spec)


SCRIPTS = {
    "annotations.py": "annotations",
    "determinism_report.py": "count",
    "domain_report.py": "leg",
    "flagsweep_report.py": "leg",
    "genomic_report.py": "names",
    "histories_report.py": "names",
    "mutation_report.py": "mutation",
    "siteclass_report.py": "names",
}
"""Every script under ``.github/scripts``, by kind: ``names`` and ``count`` check that a marked
directory's tests all passed (by name, or by count), ``leg`` that the tests of the files a leg
names all passed (by name), ``mutation`` that a leg replayed its share of
D438's table, and ``annotations`` turns failed tests into annotations after a failure (D334): it
always exits 0 and decides no job's result. The directory scripts' logic is tested here, the
mutation script's command line here and its logic with the pack's suite
(``tests/packs/onco/test_retention_mutants.py``)."""
DECIDING = sorted(name for name, kind in SCRIPTS.items() if kind != "annotations")
DIRECTORY = sorted(name for name, kind in SCRIPTS.items() if kind in ("names", "count", "leg"))
REPORT = re.compile(r"\.github/scripts/(\w+\.py)")


def _report_command(name: str) -> str:
    """The one command CI runs a deciding script by: on its job's report, and the mutation
    script on its leg, and a ``leg`` script on its leg's report and files."""
    job = name.removesuffix("_report.py")
    command = f"python3 ../.github/scripts/{name} reports/{job}.xml"
    if SCRIPTS[name] == "leg":
        command = (
            f"python3 ../.github/scripts/{name} reports/{job}-${{{{ matrix.shard }}}}.xml"
            " ${{ matrix.tests }}"
        )
    if name == "mutation_report.py":
        command += ' --shard "${AIBI_MUTANT_SHARD}"'
    return command


def _kind(text: str) -> str:
    """A script's kind, read from its text."""
    if re.search(r'^TESTS = Path\("[^"]+"\)$', text, re.M):
        if "def expected() -> set[str]:" in text:
            return "names"
        if "def expected() -> int:" in text:
            return "count"
        if "def expected(paths: list[str]) -> set[str]:" in text:
            return "leg"
    if re.search(r'^TABLE = Path\("[^"]+"\)$', text, re.M):
        return "mutation"
    if "OUTCOMES" in text and "::error" in text:
        return "annotations"
    return "unknown"


def test_every_script_is_held_by_kind_and_run_by_ci_once() -> None:
    """The scripts on disk are ``SCRIPTS``' keys, each of the kind its text says (loading a script
    in another test, test_package's histories test among them, leaves a ``__pycache__`` beside
    them, which git ignores)."""
    on_disk = [path.name for path in SCRIPTS_DIR.iterdir() if path.name != "__pycache__"]
    assert sorted(on_disk) == sorted(SCRIPTS)
    assert {name: _kind((SCRIPTS_DIR / name).read_text()) for name in SCRIPTS} == SCRIPTS


def _report_violations(ci: str) -> list[str]:
    """Every deciding script is run by exactly one step, whose ``run`` is its exact command (so its
    exit is the step's: no ``|| true``, ``; exit 0`` or further command) and which neither skips
    nor forgives it (no ``if``, ``continue-on-error`` or ``shell``); no other step names a
    script but the annotation steps, which run ``annotations.py`` and nothing else."""
    found: list[str] = []
    runs: Counter[str] = Counter()
    for name, job in _jobs(ci).items():
        for step in _steps(job):
            run = str(step.get("run", ""))
            scripts = REPORT.findall(run)
            if not scripts or run == ANNOTATIONS:
                continue
            label = f"{name}: {_label(step)}"
            if len(scripts) != 1 or scripts[0] not in DECIDING:
                found.append(f"{label} runs {scripts}, not one deciding script")
                continue
            [script] = scripts
            runs[script] += 1
            if run != _report_command(script):
                found.append(f"{label} does not run {script} as its exact command")
            for key in ("if", "continue-on-error", "shell"):
                if key in step:
                    found.append(f"{label} has {key!r}")
    for script in DECIDING:
        if runs[script] != 1:
            found.append(f"{script} is run by {runs[script]} steps, not one")
    return found


def test_every_deciding_script_decides_its_job() -> None:
    """Issue #191: a report step that ignores its script's exit kept its job green whatever the
    script read."""
    assert _report_violations(CI.read_text()) == []


DOMAIN_REPORT = "domain_report.py reports/domain-${{ matrix.shard }}.xml"
DOMAIN_FILES = DOMAIN_REPORT + " ${{ matrix.tests }}"
REPORT_MUTANTS = {
    "its exit ignored by a further command": (
        "_report.py reports/determinism.xml\n",
        "_report.py reports/determinism.xml; exit 0\n",
        "determinism: Every determinism test ran and passed does not run determinism_report.py"
        " as its exact command",
    ),
    "its exit forgiven": (
        "_report.py reports/siteclass.xml\n",
        "_report.py reports/siteclass.xml || true\n",
        "siteclass: Every site class test ran and passed does not run siteclass_report.py as its"
        " exact command",
    ),
    "the step forgiven": (
        "      - name: Every genomic test ran and passed\n",
        "      - name: Every genomic test ran and passed\n        continue-on-error: true\n",
        "genomic: Every genomic test ran and passed has 'continue-on-error'",
    ),
    "the step skipped": (
        "      - name: Every domain test ran and passed\n",
        "      - name: Every domain test ran and passed\n        if: false\n",
        "domain: Every domain test ran and passed has 'if'",
    ),
    "the step run by another shell": (
        "      - name: Every histories test ran and passed\n",
        "      - name: Every histories test ran and passed\n        shell: bash {0}\n",
        "histories: Every histories test ran and passed has 'shell'",
    ),
    "the step removed": (
        "      - name: Every flag sweep test ran and passed\n"
        "        run: python3 ../.github/scripts/flagsweep_report.py"
        " reports/flagsweep-${{ matrix.shard }}.xml ${{ matrix.tests }}\n",
        "",
        "flagsweep_report.py is run by 0 steps, not one",
    ),
    "the shard not passed": (
        ' --shard "${AIBI_MUTANT_SHARD}"\n',
        "\n",
        "mutation: Every mutant of the shard was replayed does not run mutation_report.py as its"
        " exact command",
    ),
    "the annotation script made to decide": (
        DOMAIN_FILES + "\n      - name: Failed",
        DOMAIN_FILES + " && python3 ../.github/scripts/annotations.py\n      - name: Failed",
        "domain: Every domain test ran and passed runs ['domain_report.py', 'annotations.py'],"
        " not one deciding script",
    ),
    "the domain script given another leg's files": (
        DOMAIN_FILES + "\n      - name: Failed",
        DOMAIN_REPORT + " tests/core/domain/test_grouped_domain.py\n      - name: Failed",
        "domain: Every domain test ran and passed does not run domain_report.py as its exact"
        " command",
    ),
    "the domain script given no files": (
        DOMAIN_FILES + "\n      - name: Failed",
        DOMAIN_REPORT + "\n      - name: Failed",
        "domain: Every domain test ran and passed does not run domain_report.py as its exact"
        " command",
    ),
}


@pytest.mark.parametrize("name", list(REPORT_MUTANTS))
def test_the_check_of_the_report_steps_notices_each_way_out(name: str) -> None:
    old, new, expected = REPORT_MUTANTS[name]
    assert expected in _report_violations(_mutate(CI.read_text(), old, new))


def _load(path: Path, name: str) -> ModuleType:
    """The script as a module, with no bytecode written beside it."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    writes, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = writes
    return module


def _tests_path(text: str) -> str:
    match = re.search(r'^TESTS = Path\("([^"]+)"\)$', text, re.M)
    assert match is not None
    return match.group(1)


def _junit(path: Path, cases: list[tuple[str, str]]) -> str:
    """A junit report of the given cases, each a name and its body (``""`` for a pass)."""
    body = "".join(
        f"<testcase classname='x' name='{name}'>{inner}</testcase>" for name, inner in cases
    )
    path.write_text(f"<testsuites><testsuite>{body}</testsuite></testsuites>")
    return str(path)


TREE = {
    "a.py": (
        "import pytest\n\n\ndef helper():\n    pass\n\n\n"
        "def test_one():\n    pass\n\n\ndef test_two():\n    pass\n"
    ),
    "sub/b.py": "def test_three():\n    pass\n",
    "conftest.py": "def test_in_conftest():\n    pass\n",
    "__init__.py": "def test_in_init():\n    pass\n",
    "sub/__init__.py": "",
}
"""A synthetic test directory: three test functions (one in a subdirectory), a helper, and test
functions in a conftest and a package's ``__init__`` that pytest does not collect as tests."""
EMPTY = {"conftest.py": "def test_in_conftest():\n    pass\n", "__init__.py": ""}
"""A directory with no test module."""


def _tree(root: Path, tests: str, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = root / tests / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


PASS = ""
SKIP = "<skipped/>"
FAIL = "<failure/>"
ERROR = "<error/>"
NAMES_CASES: list[tuple[str, dict[str, str], list[tuple[str, str]], int]] = [
    (
        "a whole pass",
        TREE,
        [("test_one", PASS), ("test_two[x]", PASS), ("test_two[y]", PASS), ("test_three", PASS)],
        0,
    ),
    ("test_one missing", TREE, [("test_two[x]", PASS), ("test_three", PASS)], 1),
    ("test_two missing", TREE, [("test_one", PASS), ("test_three", PASS)], 1),
    ("test_three missing", TREE, [("test_one", PASS), ("test_two[x]", PASS)], 1),
    ("a case skipped", TREE, [("test_one", SKIP), ("test_two", PASS), ("test_three", PASS)], 1),
    ("a case failed", TREE, [("test_one", FAIL), ("test_two", PASS), ("test_three", PASS)], 1),
    ("a case errored", TREE, [("test_one", ERROR), ("test_two", PASS), ("test_three", PASS)], 1),
    (
        "a pass and a teardown error",
        TREE,
        [("test_one", PASS), ("test_one", ERROR), ("test_two", PASS), ("test_three", PASS)],
        1,
    ),
    (
        "a whole pass and another failed",
        TREE,
        [("test_one", PASS), ("test_two", PASS), ("test_three", PASS), ("test_other", FAIL)],
        1,
    ),
    ("an empty report", TREE, [], 1),
    ("another test's name", TREE, [("test_something_else", PASS)], 1),
    (
        "a name with a suffix",
        TREE,
        [("test_one_suffix", PASS), ("test_two", PASS), ("test_three", PASS)],
        1,
    ),
    ("no test module, an empty report", EMPTY, [], 1),
    ("no test module, a passing case", EMPTY, [("test_one", PASS)], 1),
]
"""A ``names`` script against the tree: the expected exit for each report. A whole pass with an
extra passing case of another name passes today (``want <= ran``); that is not pinned here."""
COUNT_CASES: list[tuple[str, dict[str, str], list[tuple[str, str]], int]] = [
    ("a whole pass", TREE, [("test_one", PASS), ("test_two", PASS), ("test_three", PASS)], 0),
    ("one missing", TREE, [("test_one", PASS), ("test_two", PASS)], 1),
    (
        "one twice",
        TREE,
        [("test_one", PASS), ("test_one", PASS), ("test_two", PASS), ("test_three", PASS)],
        1,
    ),
    (
        "a whole pass and another skipped",
        TREE,
        [("test_one", PASS), ("test_two", PASS), ("test_three", PASS), ("test_other", SKIP)],
        1,
    ),
    (
        "a whole pass and another errored",
        TREE,
        [("test_one", PASS), ("test_two", PASS), ("test_three", PASS), ("test_other", ERROR)],
        1,
    ),
    ("a case skipped", TREE, [("test_one", SKIP), ("test_two", PASS), ("test_three", PASS)], 1),
    ("a case failed", TREE, [("test_one", FAIL), ("test_two", PASS), ("test_three", PASS)], 1),
    ("a case errored", TREE, [("test_one", ERROR), ("test_two", PASS), ("test_three", PASS)], 1),
    ("an empty report", TREE, [], 1),
    ("no test module, an empty report", EMPTY, [], 1),
]
"""A ``count`` script against the tree: one passing case per function, nothing else. One test
run twice with another missing passes it (it compares counts): a stated gap of the script, not
pinned."""


def _modules(files: dict[str, str]) -> list[str]:
    """The test modules of a synthetic directory, as a leg names them."""
    return [name for name in files if Path(name).name not in ("conftest.py", "__init__.py")]


ONE = [("test_one", PASS), ("test_two", PASS)]
THREE = [("test_three", PASS)]
LEG_CASES: list[tuple[str, dict[str, str], list[str], list[tuple[str, str]], int]] = [
    ("one file of two", TREE, ["a.py"], ONE, 0),
    ("the other file", TREE, ["sub/b.py"], THREE, 0),
    ("another leg's files", TREE, ["sub/b.py"], ONE, 1),
    ("a file the report lacks", TREE, ["a.py", "sub/b.py"], ONE, 1),
    ("no file", TREE, [], [*ONE, *THREE], 1),
    ("a conftest", TREE, ["a.py", "conftest.py"], [*ONE, ("test_in_conftest", PASS)], 1),
    ("an __init__", TREE, ["a.py", "__init__.py"], [*ONE, ("test_in_init", PASS)], 1),
    ("a file that is not there", TREE, ["a.py", "c.py"], ONE, 1),
    ("a file outside the directory", TREE, ["a.py", "../test_out.py"], ONE, 1),
    ("a file with no test", {"a.py": "def helper():\n    pass\n"}, ["a.py"], ONE, 1),
]
"""The ``leg`` script against a tree: the files its command line names (under its ``TESTS``), the
report and the expected exit."""


def _leg_violations(script: Path, work: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """What a ``leg`` script gets wrong: the ``names`` cases, given every test module of the tree,
    and ``LEG_CASES``, each in process and through its command line."""
    tests = _tests_path(script.read_text())
    cases = [
        (label, files, _modules(files), report, want) for label, files, report, want in NAMES_CASES
    ] + LEG_CASES
    found: list[str] = []
    for index, (label, files, names, report, want) in enumerate(cases):
        root = work / f"case-{index}"
        _tree(root, tests, files)
        (root / tests / ".." / "test_out.py").write_text("def test_one():\n    pass\n")
        monkeypatch.chdir(root)
        paths = [f"{tests}/{name}" for name in names]
        given = _junit(root / "report.xml", report)
        module = _load(script, f"leg_{index}")
        returned = None
        with contextlib.suppress(OSError):
            returned = module.main(given, paths)
        if returned != want:
            found.append(f"{label}: main returned {returned}, not {want}")
        ran = subprocess.run(
            ["python3", str(script), given, *paths], cwd=root, capture_output=True, check=False
        )
        if ran.returncode != want:
            found.append(f"{label}: the command exited {ran.returncode}, not {want}")
    missing = subprocess.run(
        ["python3", str(script), str(work / "missing.xml"), f"{tests}/a.py"],
        cwd=work / "case-0",
        capture_output=True,
        check=False,
    )
    if missing.returncode == 0:
        found.append("a missing report: the command exited 0")
    return found


def _directory_violations(script: Path, work: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """What a ``names`` or ``count`` script gets wrong: each case of its kind's table, run in
    process from a working directory holding the synthetic tree at the script's own ``TESTS``
    path, and its command line on a passing and a failing report (CI reads only its exit
    status) and on a missing one. A ``leg`` script's are ``_leg_violations``."""
    text = script.read_text()
    if _kind(text) == "leg":
        return _leg_violations(script, work, monkeypatch)
    tests = _tests_path(text)
    cases = NAMES_CASES if _kind(text) == "names" else COUNT_CASES
    found: list[str] = []
    for index, (label, files, report, want) in enumerate(cases):
        root = work / f"case-{index}"
        _tree(root, tests, files)
        monkeypatch.chdir(root)
        module = _load(script, f"report_{index}")
        given = module.main(_junit(root / "report.xml", report))
        if given != want:
            found.append(f"{label}: main returned {given}, not {want}")
        if index < 2:
            ran = subprocess.run(
                ["python3", str(script), str(root / "report.xml")],
                cwd=root,
                capture_output=True,
                check=False,
            )
            if ran.returncode != want:
                found.append(f"{label}: the command exited {ran.returncode}, not {want}")
    missing = subprocess.run(
        ["python3", str(script), str(work / "missing.xml")],
        cwd=work / "case-0",
        capture_output=True,
        check=False,
    )
    if missing.returncode == 0:
        found.append("a missing report: the command exited 0")
    return found


@pytest.mark.parametrize("name", DIRECTORY)
def test_a_directory_script_passes_only_a_whole_pass(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Issue #191: each script that checks a marked directory's report fails on every report
    short of a whole pass, and on a directory with no test module, in process and as CI runs it."""
    assert _directory_violations(SCRIPTS_DIR / name, tmp_path, monkeypatch) == []


TOP_TEST = re.compile(r"^def (test_\w+)\(", re.M)


@pytest.mark.parametrize("name", DIRECTORY)
def test_a_directory_script_reads_its_real_directory(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """From ``server/``, as the job runs it, the script expects the test functions a plain reading
    of its directory finds (none of them a method or a coroutine, which neither reading counts)."""
    text = (SCRIPTS_DIR / name).read_text()
    modules = [
        module
        for module in sorted((SERVER / _tests_path(text)).rglob("*.py"))
        if module.name not in ("conftest.py", "__init__.py")
    ]
    names = [found for module in modules for found in TOP_TEST.findall(module.read_text())]
    assert names
    for module in modules:
        assert not re.search(r"^\s*(class Test|async def test_)", module.read_text(), re.M), module
    monkeypatch.chdir(SERVER)
    module = _load(SCRIPTS_DIR / name, f"real_{name[:-3]}")
    if _kind(text) == "names":
        assert module.expected() == set(names)
    elif _kind(text) == "leg":
        assert module.modules() == {path.relative_to(SERVER) for path in modules}
        given = [str(path.relative_to(SERVER)) for path in modules]
        assert module.expected(given) == set(names)
    else:
        assert module.expected() == len(names)


MUTATION_TABLE = (
    "MUTANTS = (\n"
    '    Mutant("A", tests=("t",)),\n'
    '    Mutant("B", tests=("t", "u")),\n'
    '    Mutant("C"),\n'
    ")\n"
)
"""A synthetic D438 table: dealt to two legs by tests then name, B and C to the first, A to the
second."""
CASE = "test_the_mutant_has_its_recorded_outcome"
REQUIRED = [
    "test_the_replay_of_the_unchanged_tree_kills_nothing",
    "test_the_replay_covered_the_table",
]


def _mutation_violations(script: Path, work: Path) -> list[str]:
    """What ``mutation_report.py`` gets wrong through its command line, run from a working
    directory holding the synthetic table at the script's ``TABLE`` path."""
    text = script.read_text()
    match = re.search(r'^TABLE = Path\("([^"]+)"\)$', text, re.M)
    assert match is not None
    table = work / match.group(1)
    table.parent.mkdir(parents=True, exist_ok=True)
    table.write_text(MUTATION_TABLE)

    def named(*mutants: str) -> list[tuple[str, str]]:
        return [(f"{CASE}[{mutant}]", PASS) for mutant in mutants] + [
            (test, PASS) for test in REQUIRED
        ]

    cases: list[tuple[str, list[str], list[tuple[str, str]], int]] = [
        ("the whole table", [], named("A", "B", "C"), 0),
        ("a mutant missing", [], named("A", "B"), 1),
        ("a mutant skipped", [], [*named("A", "B"), (f"{CASE}[C]", SKIP)], 1),
        ("the first leg's share", ["--shard", "1/2"], named("B", "C"), 0),
        ("the whole table on the first leg", ["--shard", "1/2"], named("A", "B", "C"), 1),
        ("the second leg's share", ["--shard", "2/2"], named("A"), 0),
        ("the first leg's share on the second", ["--shard", "2/2"], named("B", "C"), 1),
    ]
    found: list[str] = []
    for index, (label, extra, report, want) in enumerate(cases):
        path = _junit(work / f"report-{index}.xml", report)
        ran = subprocess.run(
            ["python3", str(script), path, *extra], cwd=work, capture_output=True, check=False
        )
        if ran.returncode != want:
            found.append(f"{label}: the command exited {ran.returncode}, not {want}")
    return found


def test_the_mutation_script_s_command_exits_as_it_judges(tmp_path: Path) -> None:
    """Issue #191: ``mutation_report.py``'s logic is tested in process with the pack's suite
    (``test_retention_mutants.py``); here its command line, which is all CI reads, fails on a
    report short of the leg's share and passes the share, for the whole table and each leg."""
    assert _mutation_violations(SCRIPTS_DIR / "mutation_report.py", tmp_path) == []


NAMES_MUTANTS = {
    "a function may be missing": ("not want <= ran", "not want >= ran"),
    "a non-pass among passes is let through": (" or len(passed) != len(cases)", ""),
    "an empty directory passes": ("not want or ", ""),
    "a parametrised case does not count": ('.split("[", 1)[0]', ""),
    "a skip passes": ('("failure", "error", "skipped")', '("failure", "error")'),
    "a helper is expected": (' and node.name.startswith("test_")', ""),
    "a conftest's function is expected": ('("conftest.py", "__init__.py")', '("__init__.py",)'),
    "an __init__'s function is expected": ('("conftest.py", "__init__.py")', '("conftest.py",)'),
    "a subdirectory is not read": (".rglob(", ".glob("),
    "the command exits 0": ("sys.exit(main(sys.argv[1]))", "main(sys.argv[1])"),
}
COUNT_MUTANTS = {
    "a count of cases need not match": (" or len(cases) != want", ""),
    "an empty directory passes": ("want == 0 or ", ""),
    "passes need not match": (" or len(passed) != want", ""),
    "a skip passes": ('("failure", "error", "skipped")', '("failure", "error")'),
    "a helper is expected": (' and node.name.startswith("test_")', ""),
    "a conftest's function is expected": ('("conftest.py", "__init__.py")', '("__init__.py",)'),
    "a subdirectory is not read": (".rglob(", ".glob("),
    "the command exits 0": ("sys.exit(main(sys.argv[1]))", "main(sys.argv[1])"),
}
LEG_MUTANTS = {
    **NAMES_MUTANTS,
    "the command exits 0": (
        "sys.exit(main(sys.argv[1], sys.argv[2:]))",
        "main(sys.argv[1], sys.argv[2:])",
    ),
    "a path that is no module passes": ("if other:", "if False:"),
    "the whole directory is expected": ("expected(paths)\n", "expected([str(m) for m in known])\n"),
}
MUTATION_MUTANTS = {
    "the command exits 0": ("sys.exit(main(named, given=leg))", "main(named, given=leg)"),
    "the leg is not passed on": ("main(named, given=leg)", "main(named)"),
}
SCRIPT_MUTANTS = [
    (script, label, *edit)
    for script, kind in sorted(SCRIPTS.items())
    for label, edit in {
        "names": NAMES_MUTANTS,
        "count": COUNT_MUTANTS,
        "leg": LEG_MUTANTS,
        "mutation": MUTATION_MUTANTS,
    }.get(kind, {}).items()
]
"""Each edit a mistake could make to a deciding script, applied to each script of its kind."""


@pytest.mark.parametrize(
    ("script", "label", "old", "new"),
    SCRIPT_MUTANTS,
    ids=[f"{script}: {label}" for script, label, _, _ in SCRIPT_MUTANTS],
)
def test_the_scripts_tests_notice_each_mutant(
    script: str, label: str, old: str, new: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = (SCRIPTS_DIR / script).read_text()
    assert text.count(old) == 1, label
    copy = tmp_path / "scripts" / script
    copy.parent.mkdir()
    copy.write_text(text.replace(old, new))
    work = tmp_path / "work"
    work.mkdir()
    if SCRIPTS[script] == "mutation":
        assert _mutation_violations(copy, work)
    else:
        assert _directory_violations(copy, work, monkeypatch)


TEST_RUNS = {
    "core": "uv run pytest ${{ matrix.tests }} --tb=short -o junit_family=xunit1"
    " --junitxml=reports/core-${{ matrix.shard }}.xml",
    "other": "uv run pytest ${{ matrix.tests }} --tb=short -o junit_family=xunit1"
    " --junitxml=reports/other-${{ matrix.shard }}.xml",
}
"""The core and other tests' steps' commands (issue #191, item 3): any selection of its own, a
``-m``, a ``-k``, an ``--ignore``, changes one; the legs' paths are
``tests/core/test_package.py``'s to hold."""
ENVIRONMENT_WRITES = {
    "core": ['echo "AIBI_WORDING_BASE=${RUNNER_TEMP}/wording-base" >> "${GITHUB_ENV}"'],
}
"""The lines of each job that may write the environment of later steps (D399's base wording)."""
STEP_ENV = {ANNOTATION_STEP: {"OUTCOMES"}, "The base branch's wording (D374, D399)": {"BASE_REF"}}
"""The steps that may carry an ``env``, and its names."""
JOB_ENV = {"mutation": {"AIBI_MUTANT_SHARD"}}
"""The jobs running pytest that may carry an ``env``, and its names (D438's leg)."""
USES = ("actions/checkout@", "astral-sh/setup-uv@")


def _selection_violations(ci: str) -> list[str]:
    """The core and other tests' steps run exactly ``TEST_RUNS``' commands, and in no job that runs
    pytest is anything selected some other way: no step writes ``GITHUB_ENV`` or ``GITHUB_PATH``
    but by ``ENVIRONMENT_WRITES``, none names ``PYTEST_ADDOPTS``, none carries an ``env`` but by
    ``STEP_ENV``, none uses an action but checkout and setup-uv, and neither the workflow nor the
    job has an ``env`` but by ``JOB_ENV``."""
    found: list[str] = []
    if "env" in yaml.safe_load(ci):
        found.append("the workflow has an env")
    jobs = _jobs(ci)
    for name, command in TEST_RUNS.items():
        runs = [step.get("run") for step in _steps(jobs[name]) if step.get("id") == name]
        if runs != [command]:
            found.append(f"{name}: the tests' step does not run exactly its stated command")
    for name, job in jobs.items():
        if not any(PYTEST.search(str(step.get("run", ""))) for step in _steps(job)):
            continue
        for step in _steps(job):
            label = f"{name}: {_label(step)}"
            run = str(step.get("run", ""))
            writes = [line.strip() for line in run.splitlines() if "GITHUB_" in line]
            if [line for line in writes if line not in ENVIRONMENT_WRITES.get(name, [])]:
                found.append(f"{label} writes an environment for later steps")
            if "PYTEST_ADDOPTS" in run:
                found.append(f"{label} names PYTEST_ADDOPTS")
            env = step.get("env")
            if env is not None and set(env) != STEP_ENV.get(str(step.get("name")), set()):
                found.append(f"{label} has an env of its own")
            uses = step.get("uses")
            if uses is not None and not str(uses).startswith(USES):
                found.append(f"{label} uses an action that is not checkout or setup-uv")
        if set(job.get("env") or {}) != JOB_ENV.get(name, set()):
            found.append(f"{name}: the job has an env")
    return found


def test_the_core_and_other_tests_select_nothing_of_their_own() -> None:
    assert _selection_violations(CI.read_text()) == []


SELECTION_MUTANTS = {
    "a marker of its own": (
        "--junitxml=reports/other-${{ matrix.shard }}.xml\n",
        '--junitxml=reports/other-${{ matrix.shard }}.xml -m "not slow"\n',
        "other: the tests' step does not run exactly its stated command",
    ),
    "another ignored directory": (
        "--junitxml=reports/other-${{ matrix.shard }}.xml\n",
        "--junitxml=reports/other-${{ matrix.shard }}.xml --ignore=tests/packs\n",
        "other: the tests' step does not run exactly its stated command",
    ),
    "a deselection in a core shard": (
        "--junitxml=reports/core-${{ matrix.shard }}.xml\n",
        "--junitxml=reports/core-${{ matrix.shard }}.xml -k 'not slow'\n",
        "core: the tests' step does not run exactly its stated command",
    ),
    "options through the environment": (
        "      - name: Other tests\n",
        '      - name: Select\n        run: echo "PYTEST_ADDOPTS=-m nothing" >> "${GITHUB_ENV}"\n'
        "      - name: Other tests\n",
        "other: Select names PYTEST_ADDOPTS",
    ),
    "the environment written by another name": (
        "      - name: Other tests\n",
        '      - name: Select\n        run: cat select.env >> "${GITHUB_ENV}"\n'
        "      - name: Other tests\n",
        "other: Select writes an environment for later steps",
    ),
    "a core shard's environment written": (
        '          echo "AIBI_WORDING_BASE=${RUNNER_TEMP}/wording-base" >> "${GITHUB_ENV}"\n',
        '          echo "AIBI_WORDING_BASE=${RUNNER_TEMP}/wording-base" >> "${GITHUB_ENV}"\n'
        '          echo "PYTEST_ADDOPTS=--deselect x" >> "${GITHUB_ENV}"\n',
        "core: The base branch's wording (D374, D399) writes an environment for later steps",
    ),
    "a command shimmed on the path": (
        "      - name: Other tests\n",
        '      - name: Shim\n        run: echo "${PWD}/shim" >> "${GITHUB_PATH}"\n'
        "      - name: Other tests\n",
        "other: Shim writes an environment for later steps",
    ),
    "options through the step's env": (
        "        id: other\n",
        "        id: other\n        env:\n          PYTEST_ADDOPTS: -m nothing\n",
        "other: other has an env of its own",
    ),
    "an action that sets the environment": (
        "      - name: Other tests\n",
        "      - uses: example/set-env@v1\n      - name: Other tests\n",
        "other: example/set-env@v1 uses an action that is not checkout or setup-uv",
    ),
    "options through the domain step's env": (
        "        id: domain\n",
        "        id: domain\n        env:\n          PYTEST_ADDOPTS: -k nothing\n",
        "domain: domain has an env of its own",
    ),
    "options through the environment before the domain's step": (
        "      - name: The domain of grouped coverage (SPEC D449)\n",
        '      - name: Select\n        run: echo "PYTEST_ADDOPTS=-k x" >> "${GITHUB_ENV}"\n'
        "      - name: The domain of grouped coverage (SPEC D449)\n",
        "domain: Select names PYTEST_ADDOPTS",
    ),
    "the environment written before the determinism tests": (
        "      - name: Thread-count determinism tests (SPEC §9.3)\n",
        '      - name: Select\n        run: cat select.env >> "${GITHUB_ENV}"\n'
        "      - name: Thread-count determinism tests (SPEC §9.3)\n",
        "determinism: Select writes an environment for later steps",
    ),
    "options through the mutation job's env": (
        "      AIBI_MUTANT_SHARD: ${{ matrix.shard }}/${{ strategy.job-total }}\n",
        "      AIBI_MUTANT_SHARD: ${{ matrix.shard }}/${{ strategy.job-total }}\n"
        "      PYTEST_ADDOPTS: -x\n",
        "mutation: the job has an env",
    ),
}


@pytest.mark.parametrize("name", list(SELECTION_MUTANTS))
def test_the_check_of_the_selection_notices_each_way_in(name: str) -> None:
    old, new, expected = SELECTION_MUTANTS[name]
    assert expected in _selection_violations(_mutate(CI.read_text(), old, new))


WEB_NEEDED = ("webstatic", "webtests")
"""The jobs the ``Web checks`` job stands for."""
WEB_TEST = "npm test -- --shard=${{ matrix.shard }}/${{ strategy.job-total }}"
"""The one command CI runs the web package's tests by."""
RUNS_VITEST = re.compile(r"\bnpm\s+(?:run\s+)?(?:test|t)(?![\w:-])|\bvitest\b")
"""A command that runs the web package's tests (``test:shuffle``, the bundles job's, is another
script)."""
RESULTS = ("success", "failure", "cancelled", "skipped")
WEB_STEPS = {
    "webstatic": (
        "uses actions/checkout",
        "uses actions/setup-node",
        "npm ci --ignore-scripts",
        "npm run licenses",
        "npm audit --omit=dev --audit-level=high",
        "npm run generate:check",
        "npm run typecheck",
        "npm run lint",
    ),
    "webtests": (
        "uses actions/checkout",
        "uses actions/setup-node",
        "uses astral-sh/setup-uv",
        "uv python install\nuv sync --locked\n",
        "npm ci --ignore-scripts",
        WEB_TEST,
    ),
}
"""Every step of the two web jobs, in order: an action by its name, else the step's ``run``."""
WEB_SCRIPTS = {
    "licenses": "node scripts/check-licenses.mjs package-lock.json",
    "generate:check": (
        "node scripts/generate-types.mjs --check && node scripts/display-table.mjs --check"
    ),
    "typecheck": "tsc --noEmit -p tsconfig.app.json && tsc --noEmit -p tsconfig.node.json",
    "lint": "eslint --max-warnings 0 .",
    "test": "vitest run",
}
"""The package scripts those steps run, as each must read."""


def _web_shard_violations(ci: str, package: str) -> list[str]:
    """What is wrong with how CI runs the web package's tests and static checks: each script CI
    runs reads as ``WEB_SCRIPTS`` has it, with no ``pre`` or ``post`` hook; CI runs ``npm test`` by
    one step, ``webtests``', as shard ``matrix.shard`` of as many shards as the job has legs, those
    legs 1 to N; the two jobs have the steps of ``WEB_STEPS`` and no others; and no job or step of
    theirs is skipped or forgiven."""
    found: list[str] = []
    scripts = json.loads(package)["scripts"]
    for script, text in WEB_SCRIPTS.items():
        if scripts.get(script) != text:
            found.append(f"package.json: `{script}` is not `{text}`")
        found += [
            f"package.json: `{script}` has a hook, {hook}{script}"
            for hook in ("pre", "post")
            if f"{hook}{script}" in scripts
        ]
    jobs = _jobs(ci)
    tests = jobs.get("webtests") or {}
    strategy = tests.get("strategy") or {}
    matrix = strategy.get("matrix") or {}
    shards = matrix.get("shard")
    if set(matrix) != {"shard"} or not isinstance(shards, list) or not shards:
        found.append("webtests: the matrix is not of shards alone")
    elif shards != list(range(1, len(shards) + 1)):
        found.append(f"webtests: the shards are {shards}, not 1 to {len(shards)}")
    if strategy.get("fail-fast") is not False:
        found.append("webtests: one shard's failure cancels the others")
    ran = [
        (name, str(step.get("run", "")))
        for name, job in jobs.items()
        for step in _steps(job)
        if RUNS_VITEST.search(str(step.get("run", "")))
    ]
    if ran != [("webtests", WEB_TEST)]:
        found.append(f"the web tests are not run by webtests' shard step alone: {ran}")
    for name in WEB_NEEDED:
        job = jobs.get(name) or {}
        if {"if", "continue-on-error", "env"} & set(job):
            found.append(f"{name}: the job has an if, continue-on-error or env")
        if job.get("defaults") != {"run": {"working-directory": "web"}}:
            found.append(f"{name}: the job's defaults are other than its working directory")
        for step in _steps(job):
            run = str(step.get("run", ""))
            if {"if", "continue-on-error", "shell", "env"} & set(step) or (
                "working-directory" in step and not run.startswith("uv ")
            ):
                found.append(f"{name}: {_label(step)} is conditional, forgiven or changed")
            if "||" in run:
                found.append(f"{name}: {_label(step)} tolerates a failure (||)")
    for name, expected in WEB_STEPS.items():
        steps = tuple(
            f"uses {str(step['uses']).split('@')[0]}" if "uses" in step else str(step.get("run"))
            for step in _steps(jobs.get(name) or {})
        )
        if steps != expected:
            found.append(f"{name}: the job's steps are not WEB_STEPS'")
    return found


def test_the_web_tests_run_as_the_whole_of_their_shards() -> None:
    """D340: the web package's tests run in shards 1 to N of N, each shard of them once, and
    nowhere without its shard."""
    assert _web_shard_violations(CI.read_text(), PACKAGE.read_text()) == []


def _web_checks_violations(ci: str) -> list[str]:
    """What CI's ``web`` job (``Web checks``) must be: run whatever the static checks and the
    shards did, and fail, with an annotation naming each result, unless both succeeded, read from
    the workflow and run by ``bash`` with and without ``-e``."""
    workflow = yaml.safe_load(ci)
    jobs = workflow["jobs"]
    job = jobs.get("web") or {}
    found: list[str] = []
    if "defaults" in workflow or "defaults" in job:
        found.append("a default of the workflow or the job reaches the step (a shell)")
    if job.get("name") != "Web checks":
        found.append("the job is not named Web checks")
    if sorted(job.get("needs") or []) != sorted(WEB_NEEDED) or not set(WEB_NEEDED) <= set(jobs):
        found.append(f"the job does not need exactly {', '.join(WEB_NEEDED)}")
    if job.get("if") != "always()":
        found.append("the job does not run whatever the jobs it needs did")
    if "continue-on-error" in job:
        found.append("the job's failure is tolerated")
    steps = _steps(job)
    if len(steps) != 1:
        return [*found, f"the job has {len(steps)} steps, not one"]
    [step] = steps
    if set(step) - {"name", "env", "run"}:
        found.append(f"the step has keys beyond the ones read: {sorted(step)}")
    if step.get("env") != {name.upper(): f"${{{{ needs.{name}.result }}}}" for name in WEB_NEEDED}:
        found.append("the step does not read each needed job's result, by env alone")
    run = str(step.get("run", ""))
    if "${{" in run:
        found.append("an expression is interpolated into the script")
    success = dict.fromkeys(WEB_NEEDED, "success")
    cases = [{WEB_NEEDED[0]: a, WEB_NEEDED[1]: b} for a in RESULTS for b in RESULTS]
    for results, errexit in [(results, e) for results in cases for e in (["-e"], [])]:
        ran = subprocess.run(
            ["bash", "--noprofile", "--norc", *errexit, "-c", run],
            env={"PATH": os.environ["PATH"], **{key.upper(): v for key, v in results.items()}},
            capture_output=True,
            check=False,
        )
        if (ran.returncode == 0) != (results == success):
            found.append(f"the script exits {ran.returncode} ({errexit}) on {results}")
        said = "::error title=Web checks::" + "; ".join(
            f"{name} {results[name]}" for name in WEB_NEEDED
        )
        if (said in ran.stdout.decode().splitlines()) == (results == success):
            found.append(f"the script's annotation is wrong when the results are {results}")
    return found


def test_web_checks_stands_for_the_static_checks_and_every_shard() -> None:
    """``Web checks``, the check the single web job was, runs whatever the web static checks and
    the shards did and fails unless each succeeded: failed, cancelled or skipped fails it."""
    assert _web_checks_violations(CI.read_text()) == []


SHARDS = "        shard: [1, 2, 3]\n"
SHARD_RUN = "        run: npm test -- --shard=${{ matrix.shard }}/${{ strategy.job-total }}\n"
NOT_ALONE = "the web tests are not run by webtests' shard step alone"

WEB_SHARD_MUTANTS = {
    "a shard left out of the middle": (
        SHARDS,
        "        shard: [1, 3]\n",
        "webtests: the shards are [1, 3], not 1 to 2",
    ),
    "a shard twice": (
        SHARDS,
        "        shard: [1, 2, 2]\n",
        "webtests: the shards are [1, 2, 2], not 1 to 3",
    ),
    "a leg beside the shards": (
        SHARDS,
        SHARDS + "        os: [a, b]\n",
        "webtests: the matrix is not of shards alone",
    ),
    "a failed shard cancels the others": (
        "      fail-fast: false\n      matrix:\n" + SHARDS,
        "      matrix:\n" + SHARDS,
        "webtests: one shard's failure cancels the others",
    ),
    "no shard passed": (SHARD_RUN, "        run: npm test\n", NOT_ALONE),
    "a total that is not the job's": (
        SHARD_RUN,
        "        run: npm test -- --shard=${{ matrix.shard }}/4\n",
        NOT_ALONE,
    ),
    "one project alone": (
        SHARD_RUN,
        SHARD_RUN.replace("npm test --", "npm test -- --project=unit"),
        NOT_ALONE,
    ),
    "the tests run again without a shard": (
        "      - name: The policy matrix\n",
        "      - name: Again\n        run: npm run test\n      - name: The policy matrix\n",
        NOT_ALONE,
    ),
    "vitest run directly": (
        "      - name: Lint\n        run: npm run lint\n",
        "      - name: Lint\n        run: npm run lint && npx vitest run\n",
        NOT_ALONE,
    ),
    "the shard's failure tolerated": (
        SHARD_RUN,
        SHARD_RUN + "        continue-on-error: true\n",
        "webtests: vitest is conditional, forgiven or changed",
    ),
    "the shards skipped": (
        "    timeout-minutes: 25\n    strategy:\n      fail-fast: false\n      matrix:\n" + SHARDS,
        "    timeout-minutes: 25\n    if: false\n    strategy:\n      fail-fast: false\n"
        "      matrix:\n" + SHARDS,
        "webtests: the job has an if, continue-on-error or env",
    ),
    "lint not run": (
        "        run: npm run lint\n",
        '        run: "true"\n',
        "webstatic: the job's steps are not WEB_STEPS'",
    ),
    "the types' failure tolerated": (
        "        run: npm run typecheck\n",
        "        run: npm run typecheck || true\n",
        "webstatic: Type check tolerates a failure (||)",
    ),
    "a step of the static job in another directory": (
        "      - name: Licences, from the committed lockfile\n",
        "      - name: Licences, from the committed lockfile\n        working-directory: server\n",
        "webstatic: Licences, from the committed lockfile is conditional, forgiven or changed",
    ),
    "an env of the static job": (
        "    name: Web static checks\n",
        "    name: Web static checks\n    env: {npm_config_if_present: true}\n",
        "webstatic: the job has an if, continue-on-error or env",
    ),
    "a test file removed before the shard": (
        "      - name: Unit and build tests\n",
        "      - run: rm tests/gates/display.test.ts\n      - name: Unit and build tests\n",
        "webtests: the job's steps are not WEB_STEPS'",
    ),
    "the script shell changed for later steps": (
        "      - name: Unit and build tests\n",
        '      - run: echo "npm_config_script_shell=/bin/true" >> "${GITHUB_ENV}"\n'
        "      - name: Unit and build tests\n",
        "webtests: the job's steps are not WEB_STEPS'",
    ),
    "the script shell written to npm's configuration": (
        "      - name: Licences, from the committed lockfile\n",
        '      - run: echo "script-shell=/bin/true" >> .npmrc\n'
        "      - name: Licences, from the committed lockfile\n",
        "webstatic: the job's steps are not WEB_STEPS'",
    ),
    "the audit dropped": (
        "        run: npm audit --omit=dev --audit-level=high\n",
        '        run: "true"\n',
        "webstatic: the job's steps are not WEB_STEPS'",
    ),
    "another action among the steps": (
        "      - name: Licences, from the committed lockfile\n",
        "      - uses: actions/cache@v6\n      - name: Licences, from the committed lockfile\n",
        "webstatic: the job's steps are not WEB_STEPS'",
    ),
}
"""Each way CI could run less than the whole of the web package's checks, as a change of the
workflow's text, and the violation expected."""


@pytest.mark.parametrize("name", list(WEB_SHARD_MUTANTS))
def test_the_check_of_the_web_shards_notices_each_way_they_drift(name: str) -> None:
    old, new, expected = WEB_SHARD_MUTANTS[name]
    violations = _web_shard_violations(_mutate(CI.read_text(), old, new), PACKAGE.read_text())
    assert any(violation.startswith(expected) for violation in violations), violations


PACKAGE_MUTANTS: dict[str, tuple[str, str | None]] = {
    "one project alone": ("test", "vitest run --project unit"),
    "no test passes": ("test", "vitest run --passWithNoTests"),
    "watching": ("test", "vitest"),
    "warnings allowed": ("lint", "eslint ."),
    "no types checked": ("typecheck", "true"),
    "no licences checked": ("licenses", "true"),
    "half of the generated files": ("generate:check", "node scripts/generate-types.mjs --check"),
    "a script removed": ("lint", None),
    "a hook before the tests": ("pretest", "rm tests/gates/display.test.ts"),
    "a hook after the tests": ("posttest", "true"),
    "a hook before the lint": ("prelint", "true"),
    "a hook before the generated files": ("pregenerate:check", "npm run generate"),
}
"""A script of ``package.json`` set to a text (None: removed)."""


@pytest.mark.parametrize("name", list(PACKAGE_MUTANTS))
def test_the_check_of_the_web_scripts_notices_each_way_they_drift(name: str) -> None:
    script, text = PACKAGE_MUTANTS[name]
    package = json.loads(PACKAGE.read_text())
    if text is None:
        del package["scripts"][script]
    else:
        package["scripts"][script] = text
    violations = _web_shard_violations(CI.read_text(), json.dumps(package))
    assert any(violation.startswith("package.json: ") for violation in violations), violations


def test_a_web_job_outside_web_is_noticed() -> None:
    workflow = yaml.safe_load(CI.read_text())
    workflow["jobs"]["webtests"]["defaults"] = {"run": {"working-directory": "server"}}
    violations = _web_shard_violations(yaml.safe_dump(workflow), PACKAGE.read_text())
    assert "webtests: the job's defaults are other than its working directory" in violations


WEB_CHECKS_MUTANTS = {
    "skipped when a job it needs failed": (
        "    needs: [webstatic, webtests]\n    if: always()\n",
        "    needs: [webstatic, webtests]\n",
        "the job does not run whatever the jobs it needs did",
    ),
    "the shards not needed": (
        "needs: [webstatic, webtests]",
        "needs: [webstatic]",
        "the job does not need exactly webstatic, webtests",
    ),
    "the static checks not needed": (
        "needs: [webstatic, webtests]",
        "needs: [webtests]",
        "the job does not need exactly webstatic, webtests",
    ),
    "renamed": (
        "    name: Web checks\n",
        "    name: Web\n",
        "the job is not named Web checks",
    ),
    "the shards' result not tested": (
        ' && test "${WEBTESTS}" = success',
        "",
        "the script exits 0 (['-e']) on {'webstatic': 'success', 'webtests': 'failure'}",
    ),
    "a failure tolerated": (
        'test "${WEBSTATIC}" = success',
        'test "${WEBSTATIC}" = success || true',
        "the script exits 0 (['-e']) on {'webstatic': 'failure', 'webtests': 'success'}",
    ),
    "a cancelled shard passes": (
        'test "${WEBTESTS}" = success',
        'test "${WEBTESTS}" != failure',
        "the script exits 0 (['-e']) on {'webstatic': 'success', 'webtests': 'cancelled'}",
    ),
    "another job's result read": (
        "WEBTESTS: ${{ needs.webtests.result }}",
        "WEBTESTS: ${{ needs.webstatic.result }}",
        "the step does not read each needed job's result, by env alone",
    ),
    "an expression in the script": (
        'echo "webstatic: ${WEBSTATIC}',
        'echo "webstatic: ${{ github.ref }}',
        "an expression is interpolated into the script",
    ),
    "the step forgiven": (
        "      - name: Every web check succeeded\n",
        "      - name: Every web check succeeded\n        continue-on-error: true\n",
        "the step has keys beyond the ones read",
    ),
    "the job forgiven": (
        "    name: Web checks\n",
        "    name: Web checks\n    continue-on-error: true\n",
        "the job's failure is tolerated",
    ),
    "a second step": (
        "      - name: Every web check succeeded\n",
        "      - run: exit 0\n      - name: Every web check succeeded\n",
        "the job has 2 steps, not one",
    ),
    "a default shell": (
        "\njobs:\n",
        "\ndefaults:\n  run:\n    shell: true {0}\n\njobs:\n",
        "a default of the workflow or the job reaches the step",
    ),
    "the failure not annotated": (
        '            echo "::error title=Web checks::webstatic ${WEBSTATIC}; '
        'webtests ${WEBTESTS}"\n',
        "",
        "the script's annotation is wrong",
    ),
}
"""Each way ``Web checks`` could pass without the whole, and the violation expected."""


@pytest.mark.parametrize("name", list(WEB_CHECKS_MUTANTS))
def test_the_check_of_web_checks_notices_each_way_it_weakens(name: str) -> None:
    old, new, expected = WEB_CHECKS_MUTANTS[name]
    violations = _web_checks_violations(_mutate(CI.read_text(), old, new))
    assert any(violation.startswith(expected) for violation in violations), violations


COMMENTS_OR_STRINGS = re.compile(
    r"""("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)|//[^\n]*|/\*.*?\*/""", re.S
)
"""A string of TypeScript (kept: an include's ``/**/`` is no comment), or a comment."""
INCLUDES = (
    ('name: "unit"', "tests/unit/**/*.test.{ts,tsx}"),
    ('name: "gates"', "tests/gates/**/*.test.ts"),
)
"""vitest's two projects, each by its name's text and its one include."""
NAMED_AS_A_TEST = re.compile(r"\.(?:test|spec)\.[cm]?[jt]sx?$")
"""The names vitest takes for a test by default."""


def _glob(pattern: str) -> re.Pattern[str]:
    """An include as a regular expression: ``**/`` any directories, ``*`` within a name, one
    ``{a,b}``; no part that ``*`` or ``**`` matches starts with a dot, as vitest's glob."""
    head, brace, rest = pattern.partition("{")
    if brace:
        options, _, tail = rest.partition("}")
        return re.compile("|".join(_glob(head + o + tail).pattern for o in options.split(",")))
    parts = {"**/": r"(?:(?!\.)[^/]+/)*", "*": r"(?!\.)[^/]*"}
    return re.compile(
        "".join(parts.get(p, re.escape(p)) for p in re.split(r"(\*\*/|\*)", pattern)) + r"\Z"
    )


def _include_violations(config: str, files: list[str]) -> list[str]:
    """What is wrong with what vitest runs: the config, its comments aside, gives each of the two
    projects its one include and excludes nothing; and each file under ``tests/`` that is named
    as a test is matched by exactly one of the two."""
    code = COMMENTS_OR_STRINGS.sub(lambda match: match.group(1) or " ", config)
    found: list[str] = []
    if re.search(r"\bexclude\b", code):
        found.append("the config excludes")
    includes = [
        (match.start(), match.group(1).strip())
        for match in re.finditer(r"\binclude\b\s*:\s*\[([^\]]*)\]", code)
    ]
    names = [code.find(name) for name, _ in INCLUDES]
    if (
        len(re.findall(r"\binclude\b", code)) != len(INCLUDES)
        or [given for _, given in includes] != [f'"{include}"' for _, include in INCLUDES]
        or not 0 <= names[0] < includes[0][0] < names[1] < includes[1][0]
    ):
        found.append("the projects' includes are not INCLUDES'")
    for file in files:
        if not NAMED_AS_A_TEST.search(file):
            continue
        matched = sum(_glob(include).match(file) is not None for _, include in INCLUDES)
        if matched != 1:
            found.append(f"{file} is included {matched} times, not once")
    return found


def _web_test_files() -> list[str]:
    return sorted(path.relative_to(ROOT / "web").as_posix() for path in WEB_TESTS.rglob("*"))


def test_vitest_includes_every_test_of_the_web_package_once() -> None:
    """What the shards share out is every test file of the package."""
    files = _web_test_files()
    assert sum(NAMED_AS_A_TEST.search(file) is not None for file in files) > 100
    assert _include_violations(VITEST_CONFIG.read_text(), files) == []


GATES_INCLUDE = 'include: ["tests/gates/**/*.test.ts"],'
INCLUDE_MUTANTS = {
    "an include narrowed, with an exclude (the reviewer's)": (
        GATES_INCLUDE,
        'include: ["tests/gates/**/[a-c]*.test.ts"],\n          exclude: ["**/display*"],',
        "the config excludes",
    ),
    "an include narrowed": (
        GATES_INCLUDE,
        'include: ["tests/gates/*-*.test.ts"],',
        "the projects' includes are not INCLUDES'",
    ),
    "an exclude alone": (
        GATES_INCLUDE,
        GATES_INCLUDE + '\n          exclude: ["**/display*"],',
        "the config excludes",
    ),
    "an exclude above the projects": (
        "  test: {\n    projects: [",
        '  test: {\n    exclude: ["**/display*"],\n    projects: [',
        "the config excludes",
    ),
    "a second include": (
        GATES_INCLUDE,
        'include: ["tests/gates/**/*.test.ts", "tests/gates/x.ts"],',
        "the projects' includes are not INCLUDES'",
    ),
    "the include in a comment alone": (
        GATES_INCLUDE,
        "// " + GATES_INCLUDE,
        "the projects' includes are not INCLUDES'",
    ),
    "a project renamed": (
        'name: "unit"',
        'name: "other"',
        "the projects' includes are not INCLUDES'",
    ),
}


@pytest.mark.parametrize("name", list(INCLUDE_MUTANTS))
def test_the_check_of_the_includes_notices_each_way_they_drift(name: str) -> None:
    old, new, expected = INCLUDE_MUTANTS[name]
    config = _mutate(VITEST_CONFIG.read_text(), old, new)
    assert expected in _include_violations(config, _web_test_files())


def test_a_reworded_comment_of_the_config_is_nothing() -> None:
    config = VITEST_CONFIG.read_text() + '\n// exclude: ["x"]\n/* include: [] */\n'
    assert _include_violations(config, _web_test_files()) == []


@pytest.mark.parametrize(
    ("file", "times"),
    [
        ("tests/x.test.ts", 0),
        ("tests/gates/x.test.tsx", 0),
        ("tests/unit/x.spec.ts", 0),
        ("tests/unit/.x.test.ts", 0),
        ("tests/unit/deep/x.test.tsx", 1),
    ],
)
def test_a_test_file_that_no_project_includes_is_found(file: str, times: int) -> None:
    found = _include_violations(VITEST_CONFIG.read_text(), [file])
    assert found == ([] if times == 1 else [f"{file} is included {times} times, not once"])
