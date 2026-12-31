import ast
import importlib.util
import os
import re
import string
import subprocess
import tomllib
from importlib.metadata import version
from pathlib import Path

import pytest
import yaml

import aibi

SERVER = Path(__file__).parents[2]
CI = SERVER.parent / ".github" / "workflows" / "ci.yml"
CORE_RUN = "uv run pytest ${{ matrix.tests }} "
"""How the step of CI's ``core`` job that runs the tests begins: pytest on the shard's paths."""


def test_version_comes_from_the_package_metadata() -> None:
    assert aibi.__version__ == version("aibi")


def test_the_specs_status_is_its_newest_changelog_entry() -> None:
    """The status line names the version of the changelog's newest entry, which are listed newest
    first, each once (a change to the spec bumps both in the same commit)."""
    text = (SERVER.parent / "SPEC.md").read_text(encoding="utf-8")
    (status,) = re.findall(r"^\*\*Status:\*\* Draft v(\S+) \u00b7 \d{4}-\d{2}-\d{2}$", text, re.M)
    entries = re.findall(r"^- \*\*v(\d+\.\d+\.\d+)\*\* \u2014 ", text, re.M)
    assert entries
    assert entries[0] == status
    order = [tuple(int(part) for part in entry.split(".")) for entry in entries]
    assert order == sorted(set(order), reverse=True)


def _marked(module: Path, marker: str = "million") -> bool:
    """Whether a module assigns ``pytestmark = pytest.mark.<marker>`` at its top level."""
    for node in ast.parse(module.read_text()).body:
        if isinstance(node, ast.Assign) and [ast.unparse(t) for t in node.targets] == [
            "pytestmark"
        ]:
            return ast.unparse(node.value) == f"pytest.mark.{marker}"
    return False


def _steps(ci: str, job: str) -> list[list[str]]:
    """The steps of a job of the CI workflow, each as its lines, and the job's own lines first."""
    lines = ci.splitlines()
    start = lines.index(f"  {job}:")
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"  \S", lines[i])), len(lines))
    found: list[list[str]] = [[]]
    for line in lines[start + 1 : end]:
        if line.startswith("      - "):
            found.append([])
        found[-1].append(line)
    return found


def test_the_million_row_tests_are_deselected_by_default_and_run_by_a_ci_job_of_their_own() -> None:
    """D372: ``addopts`` deselects the ``million`` marker (and D422's ``measurement``, a run by
    hand, and D438's ``mutation``, D449's ``domain``, D451's ``flagsweep``, D452's ``siteclass``,
    D455's ``genomic``
    and D453's ``histories``, which jobs of their own run), which is
    registered; every module
    under ``tests/core/determinism`` but its conftests carries it at its top level (pytest
    collects ``*_test.py`` too, and subdirectories); CI's ``determinism`` job runs them with
    ``-m million`` in a step that always runs and fails the job, and a later step checks its
    report holds every test passed (``determinism_report.py``); and the step of the ``core`` job
    that runs a shard's tests passes no ``-m``, ``addopts`` or environment of its own, any of
    which could replace ``addopts``' ``-m`` (the shards' paths pass no option either:
    ``test_every_core_test_runs_in_exactly_one_shard``)."""
    options = tomllib.loads((SERVER / "pyproject.toml").read_text())["tool"]["pytest"]
    given = options["ini_options"]["addopts"]
    assert (
        given[given.index("-m") + 1]
        == "not million and not measurement and not mutation and not domain and not flagsweep"
        " and not siteclass and not histories and not genomic"
    )
    assert any(marker.startswith("million:") for marker in options["ini_options"]["markers"])
    modules = sorted((SERVER / "tests" / "core" / "determinism").rglob("*.py"))
    tests = [module for module in modules if module.name not in ("conftest.py", "__init__.py")]
    assert tests
    assert [module.name for module in tests if not _marked(module)] == []
    ci = CI.read_text()
    [job, *steps] = _steps(ci, "determinism")
    assert not any(re.match(r"    (if|continue-on-error):", line) for line in job)
    [step] = [
        step
        for step in steps
        if any(
            line.strip().startswith("uv run pytest tests/core/determinism -m million")
            for line in step
        )
    ]
    assert not any(re.match(r"\s+-?\s*(if|continue-on-error|shell):", line) for line in step)
    assert not any("||" in line for line in step)
    after = steps[steps.index(step) + 1 :]
    [checked] = [
        step
        for step in after
        if any("python3 ../.github/scripts/determinism_report.py reports/" in line for line in step)
    ]
    assert not any(re.match(r"\s+-?\s*(if|continue-on-error|shell):", line) for line in checked)
    [core] = [
        step
        for step in yaml.safe_load(ci)["jobs"]["core"]["steps"]
        if str(step.get("run", "")).startswith(CORE_RUN)
    ]
    assert not re.search(r"\s-m|addopts", core["run"])
    assert not {"env", "shell"} & set(core)


@pytest.mark.parametrize(
    ("name", "tests", "paths"),
    [
        ("domain", "tests/core/domain", "${{ matrix.tests }}"),
        ("flagsweep", "tests/core/flagsweep", "${{ matrix.tests }}"),
        ("siteclass", "tests/packs/onco/siteclass", "tests/packs/onco/siteclass"),
        ("histories", "tests/core/histories", "tests/core/histories"),
        ("genomic", "tests/packs/onco/genomic", "tests/packs/onco/genomic"),
    ],
)
def test_the_domain_and_flag_sweep_tests_are_deselected_and_run_by_ci_jobs_of_their_own(
    name: str, tests: str, paths: str
) -> None:
    """D449 (``domain``), D451 (``flagsweep``), D453 (``histories``), D452 (``siteclass``, a pack's
    class test, read here as files alone) and D455 (``genomic``, the pack's leaf oracle):
    ``addopts`` deselects the marker, which is registered; every module under ``tests`` but its
    conftests carries it at its top level; CI's job of that name runs them (the two legs of the
    first two their files, ``test_the_legs_of_a_job_run_each_of_its_modules_once``) with ``-m
    <name>`` in a step that always runs and fails the job, and a later step checks its report holds
    a passing case of every test function there and nothing else (``<name>_report.py``, so that a
    run selecting none fails); and ``Server checks`` needs it."""
    options = tomllib.loads((SERVER / "pyproject.toml").read_text())["tool"]["pytest"]
    given = options["ini_options"]["addopts"]
    assert f"not {name}" in given[given.index("-m") + 1].split(" and ")
    assert any(marker.startswith(f"{name}:") for marker in options["ini_options"]["markers"])
    modules = sorted((SERVER / tests).rglob("*.py"))
    found = [module for module in modules if module.name not in ("conftest.py", "__init__.py")]
    assert found
    assert [module.name for module in found if not _marked(module, name)] == []
    ci = CI.read_text()
    [job, *steps] = _steps(ci, name)
    assert not any(re.match(r"    (if|continue-on-error):", line) for line in job)
    [step] = [
        step
        for step in steps
        if any(line.strip().startswith(f"uv run pytest {paths} -m {name}") for line in step)
    ]
    assert not any(re.match(r"\s+-?\s*(if|continue-on-error|shell):", line) for line in step)
    assert not any("||" in line for line in step)
    after = steps[steps.index(step) + 1 :]
    [checked] = [
        step
        for step in after
        if any(f"python3 ../.github/scripts/{name}_report.py reports/" in line for line in step)
    ]
    assert not any(re.match(r"\s+-?\s*(if|continue-on-error|shell):", line) for line in checked)
    assert name in yaml.safe_load(ci)["jobs"]["server"]["needs"]
    report = (SERVER.parent / ".github" / "scripts" / f"{name}_report.py").read_text()
    assert f'TESTS = Path("{tests}")' in report


HISTORIES_REPORT = SERVER.parent / ".github" / "scripts" / "histories_report.py"
HISTORIES_TEST = "test_no_label_history_splits_a_served_surface"


def test_the_histories_job_s_report_check_refuses_all_but_a_whole_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``histories_report.py``, run from ``server/`` as the job runs it (D453, the shape of
    ``siteclass_report.py``'s test): it expects every test function of ``tests/core/histories``,
    and passes a report of it passed; it fails (exit 1) on a skipped, failed or errored case, a
    pass with a teardown error, an empty report, another test's name or the name with a suffix,
    and a missing report."""
    spec = importlib.util.spec_from_file_location("histories_report", HISTORIES_REPORT)
    assert spec is not None
    assert spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.chdir(SERVER)
    assert script.expected() == {HISTORIES_TEST}

    def report(name: str, cases: list[tuple[str, str]]) -> str:
        body = "".join(
            f"<testcase classname='x' name='{test}'>{inner}</testcase>" for test, inner in cases
        )
        path = tmp_path / name
        path.write_text(f"<testsuites><testsuite>{body}</testsuite></testsuites>")
        return str(path)

    passed = (HISTORIES_TEST, "")
    assert script.main(report("pass.xml", [passed])) == 0
    broken = {
        "skipped": [(HISTORIES_TEST, "<skipped/>")],
        "failed": [(HISTORIES_TEST, "<failure/>")],
        "errored": [(HISTORIES_TEST, "<error/>")],
        "a pass and a teardown error": [passed, (HISTORIES_TEST, "<error/>")],
        "empty": [],
        "another test": [("test_something_else", "")],
        "a suffix": [(HISTORIES_TEST + "_suffix", "")],
    }
    for name, cases in broken.items():
        assert script.main(report("broken.xml", cases)) == 1, name
    ran = subprocess.run(
        ["python3", str(HISTORIES_REPORT), str(tmp_path / "missing.xml")],
        cwd=SERVER,
        capture_output=True,
        check=False,
    )
    assert ran.returncode == 1


WORDING_RUN = {
    "mkdir": 'mkdir -p "${RUNNER_TEMP}/wording-base"',
    "verify": 'git rev-parse --verify "origin/${BASE_REF}^{commit}"',
    "exists": 'git cat-file -e "origin/${BASE_REF}:${path}"',
    "show": (
        'git show "origin/${BASE_REF}:${path}" '
        '> "${RUNNER_TEMP}/wording-base/$(basename "${path}")"'
    ),
    "export": 'echo "AIBI_WORDING_BASE=${RUNNER_TEMP}/wording-base" >> "${GITHUB_ENV}"',
}
"""The lines of the base's wording step, as the step's script must have them."""


def _wording_step_violations(ci: str) -> list[str]:
    """What the core job's step that hands the base branch's wording to the tests must still be,
    read from the workflow as YAML: where the base ref reaches the shell, what makes the step fail,
    and what carries its directory to the test step (each shard's: the job is a matrix)."""
    steps = yaml.safe_load(ci)["jobs"]["core"]["steps"]
    found: list[str] = []
    checkout = steps[0]
    if not str(checkout.get("uses", "")).startswith("actions/checkout@"):
        found.append("the first step is not the checkout")
    if (checkout.get("with") or {}).get("fetch-depth") != 0:
        found.append("the checkout does not fetch every branch (fetch-depth: 0)")
    named = [step for step in steps if "AIBI_WORDING_BASE" in str(step.get("run", ""))]
    if len(named) != 1:
        return [*found, f"{len(named)} steps hand on AIBI_WORDING_BASE, not one"]
    [step] = named
    if step.get("if") != "github.event_name == 'pull_request'":
        found.append("the step does not run exactly on a pull request")
    if set(step) - {"name", "if", "env", "working-directory", "run"}:
        found.append(f"the step has keys beyond the ones read: {sorted(step)}")
    if step.get("env") != {"BASE_REF": "${{ github.base_ref }}"}:
        found.append("the base ref does not reach the step by env BASE_REF alone")
    run = str(step.get("run", ""))
    lines = [line.strip() for line in run.splitlines() if line.strip()]
    if "${{" in run:
        found.append("an expression is interpolated into the script")
    if not lines or lines[0] != "set -eu":
        found.append("the script does not begin with set -eu")
    if any(token in run for token in ("||", "set +e", "; true", "&& true", "continue-on-error")):
        found.append("a failure of the script is tolerated")
    for line in WORDING_RUN.values():
        if run.count(line) != 1:
            found.append(f"the script lacks the line {line!r}")
    if "HEAD" in run or "git checkout" in run or "git merge" in run:
        found.append("the script reads something other than origin/<base>")
    for match in re.finditer(r"\$\{?BASE_REF\}?", run):
        if match.group() != "${BASE_REF}" or run[: match.start()].count('"') % 2 != 1:
            found.append("a use of the base ref is not ${BASE_REF} inside double quotes")
    if re.search(r"\bBASE_REF\b", re.sub(r"\$\{BASE_REF\}", "", run)):
        found.append("BASE_REF is named other than as ${BASE_REF}")
    for name in ("wording.json", "text_projection.json"):
        if name not in run:
            found.append(f"the script does not copy {name}")
    core = [i for i, other in enumerate(steps) if CORE_RUN in str(other.get("run", ""))]
    if len(core) != 1 or steps.index(step) > core[0]:
        found.append("the step does not come before the core tests")
    elif "env" in steps[core[0]] or "shell" in steps[core[0]]:
        found.append("the core tests step sets an environment of its own")
    return found


def test_ci_hands_the_base_branchs_wording_to_the_tests_of_a_pull_request() -> None:
    """D374, D399: each shard of the core job reads the base's history (the whole of it), writes
    the base's ``wording.json`` and ``text_projection.json`` to the directory
    ``AIBI_WORDING_BASE`` names (before the core tests that compare with them), and fails when
    the base cannot be found, so that the check is not skipped in silence on a pull request. The
    base ref reaches the shell by ``env`` alone, quoted: an expression in the script is a shell
    injection by a branch name."""
    ci = CI.read_text()
    assert _wording_step_violations(ci) == []


WORDING_STEP_MUTANTS = {
    "the head ref for the base ref": (
        "BASE_REF: ${{ github.base_ref }}",
        "BASE_REF: ${{ github.head_ref }}",
    ),
    "the base ref interpolated into the script": (
        WORDING_RUN["verify"],
        'git rev-parse --verify "origin/${{ github.base_ref }}^{commit}"',
    ),
    "no fetch-depth": ("          fetch-depth: 0\n", ""),
    "a missing base passes": (WORDING_RUN["verify"], WORDING_RUN["verify"] + " || true"),
    "a missing base passes, by :": (WORDING_RUN["verify"], WORDING_RUN["verify"] + " || :"),
    "not handed on": (WORDING_RUN["export"], WORDING_RUN["export"].split(" >> ")[0]),
    "handed on to another name": (
        "AIBI_WORDING_BASE=${RUNNER_TEMP}",
        "AIBI_WORDING_BASE_DIR=${RUNNER_TEMP}",
    ),
    "the copy is of HEAD": (
        WORDING_RUN["show"],
        WORDING_RUN["show"].replace("origin/${BASE_REF}", "HEAD"),
    ),
    "the ref is not quoted": (
        'git show "origin/${BASE_REF}:${path}"',
        "git show origin/${BASE_REF}:${path}",
    ),
    "the ref is without braces": (
        'git show "origin/${BASE_REF}:${path}"',
        'git show "origin/$BASE_REF:${path}"',
    ),
    "the step runs on every event": (
        "if: github.event_name == 'pull_request'\n        env:",
        "if: always()\n        env:",
    ),
    "the script does not stop on an error": ("          set -eu\n", "          set -u\n"),
    "a failure is continued": (
        "        working-directory: .\n        run: |",
        "        working-directory: .\n        continue-on-error: true\n        run: |",
    ),
    "a copy is dropped": (
        "server/tests/core/analyses/golden/text_projection.json; do",
        "; do",
    ),
}
"""Each way the step has been found to weaken, as a change of the workflow's text."""


@pytest.mark.parametrize(
    ("old", "new"), list(WORDING_STEP_MUTANTS.values()), ids=list(WORDING_STEP_MUTANTS)
)
def test_the_check_of_the_wording_step_notices_each_way_it_weakens(old: str, new: str) -> None:
    ci = CI.read_text()
    assert ci.count(old) == 1
    assert _wording_step_violations(ci.replace(old, new))


TOP_LEVEL = "tests/core/test_*.py"
"""The core's test modules outside its directories, as a shard names them (the shell's glob)."""


def _core_units() -> list[str]:
    """What the core shards must run between them, each once: every directory of ``tests/core``
    that holds a test module (but ``determinism``, ``domain``, ``flagsweep`` and ``histories``,
    their jobs'),
    and the modules
    at its top level."""
    core = SERVER / "tests" / "core"

    def holds_tests(directory: Path) -> bool:
        return any(directory.rglob("test_*.py")) or any(directory.rglob("*_test.py"))

    units = [
        f"tests/core/{directory.name}"
        for directory in sorted(core.iterdir())
        if directory.is_dir()
        and directory.name not in ("determinism", "domain", "flagsweep", "histories")
        and holds_tests(directory)
    ]
    return [*units, TOP_LEVEL] if any(core.glob("test_*.py")) else units


PATH = re.compile(r"(?:[A-Za-z0-9_./-]|\*(?!\*)|\[(?:[a-z]-[a-z]|[0-9]-[0-9])\])+")
"""The grammar of a leg's path."""


def _leg_paths(tests: str, server: Path = SERVER) -> tuple[list[tuple[str, list[str]]], list[str]]:
    """A leg's paths, each with what it matches under ``server``, and what is wrong with them.

    The job gives a leg's text to bash, unquoted, and the holders read it with pathlib, which
    disagree: pathlib's ``**`` spans any depth and bash's (``globstar`` off) one level, and
    ``[^a-m]`` is a negation to bash and a literal ``^`` to pathlib, so a holder could count a
    module that the job never runs. A path is therefore held to a closed grammar that both read
    alike, and anything else is refused before it is expanded: the characters ``A-Z a-z 0-9 _ . /
    -``, a ``*`` that is never beside another, and a class ``[x-y]`` of one ascending range of
    lowercase letters or of digits; it does not begin with ``-`` (an option), and no component of
    it is empty, ``.`` or ``..`` (pathlib drops one bash keeps). As in bash, a name that begins
    with a dot is matched only by a component that begins with one."""
    paths: list[tuple[str, list[str]]] = []
    found: list[str] = []
    for path in tests.split():
        ascending = all(low < high for low, high in re.findall(r"\[(.)-(.)\]", path))
        parts = path.split("/")
        plain = not {"", ".", ".."} & set(parts)
        if path.startswith("-") or not PATH.fullmatch(path) or not ascending or not plain:
            found.append(f"a leg is given {path}, which bash and pathlib may not read alike")
            continue
        matched = [one.relative_to(server).as_posix() for one in sorted(server.glob(path))]
        read = [
            one
            for one in matched
            if all(
                part.startswith(".") or not name.startswith(".")
                for part, name in zip(parts, one.split("/"), strict=True)
            )
        ]
        paths.append((path, read))
    return paths, found


def _core_violations(ci: str) -> list[str]:
    """What CI's ``core`` job gets wrong as a matrix of shards (the test below says what)."""
    job = yaml.safe_load(ci)["jobs"]["core"]
    found: list[str] = []
    strategy = job["strategy"]
    if set(strategy) != {"fail-fast", "matrix"} or strategy["fail-fast"] is not False:
        found.append("the matrix is not one whose shards all run")
    if set(strategy["matrix"]) != {"include"}:
        found.append("the matrix has keys beyond its shards")
    shards = strategy["matrix"]["include"]
    if [shard.get("shard") for shard in shards] != list(range(1, len(shards) + 1)):
        found.append("the shards are not numbered 1 to n")
    given: list[str] = []
    for shard in shards:
        if set(shard) != {"shard", "tests"}:
            found.append(f"a shard is not a number and its tests: {sorted(shard)}")
        if not str(shard.get("tests", "")).split():
            found.append("a shard has no tests")
        paths, wrong = _leg_paths(str(shard.get("tests", "")))
        found += wrong
        given += [path for path, _ in paths]
    if sorted(given) != sorted(_core_units()):
        found.append("the shards' paths are not the core's units, each once")
    return found


def test_every_core_test_runs_in_exactly_one_shard() -> None:
    """CI's ``core`` job is a matrix of shards ``1`` to ``n``, none of which cancels the others,
    each a list of paths given to pytest (``_leg_paths``' grammar, so no option: ``-k``,
    ``--ignore`` or a deselection would turn D422's pin guard off, or make it ask for another
    shard's pins, and P8's check of a session that loaded a pack needs every argument under
    ``tests/core``); every directory of ``tests/core`` that holds tests, and its top-level
    modules, is in exactly one shard, so that a new directory runs somewhere, and nothing else
    is."""
    assert _core_violations(CI.read_text()) == []
    core = SERVER / "tests" / "core"
    assert not list(core.glob("*_test.py"))
    # A directory named test_* would be run by the top-level glob's shard and by its own unit.
    assert not [directory for directory in core.glob("test_*") if directory.is_dir()]


CORE_LAST = "            tests: tests/core/api tests/core/store\n"
CORE_FIRST = (
    "      matrix:\n        include:\n          - shard: 1\n            tests: tests/core/analyses"
)
CORE_MUTANTS = {
    "a shard excluded": (
        CORE_FIRST,
        CORE_FIRST.replace("include:", "exclude:\n          - shard: 2\n        include:"),
        "the matrix has keys beyond its shards",
    ),
    "a shard numbered again": (
        "          - shard: 5\n" + CORE_LAST,
        "          - shard: 4\n" + CORE_LAST,
        "the shards are not numbered 1 to n",
    ),
    "the shards cancel each other": (
        "    timeout-minutes: 40\n    strategy:\n      fail-fast: false\n",
        "    timeout-minutes: 40\n    strategy:\n      fail-fast: true\n",
        "the matrix is not one whose shards all run",
    ),
    "an empty shard, which would run pytest's own testpaths": (
        CORE_LAST,
        CORE_LAST + '          - shard: 6\n            tests: ""\n',
        "a shard has no tests",
    ),
}
"""Each way the core shards' matrix could drift, as ``LEG_MUTANTS``."""


@pytest.mark.parametrize("name", list(CORE_MUTANTS))
def test_the_check_of_the_core_shards_notices_each_way_their_matrix_drifts(name: str) -> None:
    old, new, expected = CORE_MUTANTS[name]
    ci = CI.read_text()
    assert ci.count(old) == 1
    assert expected in _core_violations(ci.replace(old, new))


LEG_RUNS = {
    **{
        name: f"uv run pytest ${{{{ matrix.tests }}}} -m {name} --durations=0 --tb=short"
        f" -o junit_family=xunit1 --junitxml=reports/{name}-${{{{ matrix.shard }}}}.xml"
        for name in ("domain", "flagsweep")
    },
    "other": "uv run pytest ${{ matrix.tests }} --tb=short -o junit_family=xunit1"
    " --junitxml=reports/other-${{ matrix.shard }}.xml",
}
"""The command of the tests' step of each job in legs of files."""
OWN_JOBS = {
    "tests/core": "core",
    "tests/packs/onco/siteclass": "siteclass",
    "tests/packs/onco/genomic": "genomic",
}
"""The directories whose tests other jobs than ``other`` run, each with its job, which is also the
directory's marker (``core`` has none: its shards are ``_core_violations``' to hold)."""


def _leg_modules(job: str, server: Path = SERVER) -> list[str]:
    """What the legs of ``domain``, ``flagsweep`` or ``other`` must run between them, each once:
    every test module of ``tests/core/<job>``, or, for ``other``, every test module of ``tests``
    outside ``OWN_JOBS``, in any directory and whatever its name begins with."""
    root = server / ("tests" if job == "other" else f"tests/core/{job}")
    found = {*root.rglob("test_*.py"), *root.rglob("*_test.py")}
    names = sorted(path.relative_to(server).as_posix() for path in found)
    if job != "other":
        return names
    return [name for name in names if not name.startswith(tuple(f"{own}/" for own in OWN_JOBS))]


def _leg_violations(ci: str, job: str, server: Path = SERVER) -> list[str]:
    """What CI's ``domain``, ``flagsweep`` or ``other`` job gets wrong as a matrix of legs ``1`` to
    ``n``, none of which cancels the others, each a list of paths (the shell's globs, no option)
    given to pytest (``_leg_paths``) by the one command of ``LEG_RUNS``: every module of
    ``_leg_modules`` is in exactly one leg, and nothing else is."""
    parsed = yaml.safe_load(ci)["jobs"][job]
    strategy = parsed["strategy"]
    found: list[str] = []
    if set(strategy) != {"fail-fast", "matrix"} or strategy["fail-fast"] is not False:
        found.append("the matrix is not one whose legs all run")
    if set(strategy["matrix"]) != {"include"}:
        found.append("the matrix has keys beyond its legs")
    legs = strategy["matrix"]["include"]
    if [leg.get("shard") for leg in legs] != list(range(1, len(legs) + 1)):
        found.append("the legs are not numbered 1 to n")
    given: list[str] = []
    for leg in legs:
        if set(leg) != {"shard", "tests"}:
            found.append(f"a leg is not a shard and its tests: {sorted(leg)}")
        if not str(leg.get("tests", "")).split():
            found.append("a leg has no tests")
        paths, wrong = _leg_paths(str(leg.get("tests", "")), server)
        found += wrong
        for path, matched in paths:
            if not matched:
                found.append(f"a leg is given {path}, which is no test module")
            given += matched
    wanted = _leg_modules(job, server)
    found += [f"{name} is in no leg" for name in wanted if name not in given]
    found += [f"{name} is in {given.count(name)} legs" for name in wanted if given.count(name) > 1]
    found += [f"a leg runs {name}" for name in sorted(set(given) - set(wanted))]
    runs = [step.get("run") for step in parsed["steps"] if step.get("id") == job]
    if runs != [LEG_RUNS[job]]:
        found.append("the tests' step does not run exactly its stated command")
    return found


@pytest.mark.parametrize("job", list(LEG_RUNS))
def test_the_legs_of_a_job_run_each_of_its_modules_once(job: str) -> None:
    """D340: the domain's, the flag sweep's and the other tests' jobs are each a matrix of legs
    that between them run every module they stand for exactly once."""
    assert _leg_modules(job)
    assert _leg_violations(CI.read_text(), job) == []


def test_the_domain_and_other_tests_modules_are_those_the_legs_are_held_to() -> None:
    """The holder's domain is not empty where it matters: the packs' top-level and the pack's
    modules are the other tests', and no module of a directory with a job of its own is."""
    others = _leg_modules("other")
    assert "tests/packs/test_imports.py" in others
    assert "tests/packs/onco/test_study.py" in others
    assert not [name for name in others if name.startswith(tuple(f"{own}/" for own in OWN_JOBS))]
    for job in ("domain", "flagsweep"):
        assert all(name.startswith(f"tests/core/{job}/") for name in _leg_modules(job))


DOMAIN_UNIT = "              tests/core/domain/test_unit_answers.py\n"
DOMAIN_NOTES = "              tests/core/domain/test_repointed_notes.py\n"
FIRST_LEG = "tests: tests/packs/onco/test_[a-m]*.py\n"
SECOND_LEG = "tests: tests/packs/onco/test_[n-z]*.py tests/packs/test_*.py\n"
SWEEP_MOVES = "              tests/core/flagsweep/test_moves_wide.py\n"
SWEEP_KEEPS = "            tests: tests/core/flagsweep/test_keep_hiding_wide.py\n"
LEG_MUTANTS: dict[str, tuple[str, str, str, str]] = {
    "a flag sweep file dropped from its leg": (
        "flagsweep",
        SWEEP_MOVES,
        "",
        "tests/core/flagsweep/test_moves_wide.py is in no leg",
    ),
    "a flag sweep leg dropped": (
        "flagsweep",
        "          - shard: 2\n" + SWEEP_KEEPS,
        "",
        "tests/core/flagsweep/test_keep_hiding_wide.py is in no leg",
    ),
    "the flag sweep's step runs one leg's files in both": (
        "flagsweep",
        "uv run pytest ${{ matrix.tests }} -m flagsweep",
        "uv run pytest tests/core/flagsweep/test_moves_wide.py -m flagsweep",
        "the tests' step does not run exactly its stated command",
    ),
    "a domain file dropped from its leg": (
        "domain",
        DOMAIN_UNIT,
        "",
        "tests/core/domain/test_unit_answers.py is in no leg",
    ),
    "a domain file in both legs": (
        "domain",
        DOMAIN_UNIT,
        DOMAIN_UNIT + DOMAIN_NOTES,
        "tests/core/domain/test_repointed_notes.py is in 2 legs",
    ),
    "a domain leg's -k": (
        "domain",
        DOMAIN_UNIT,
        DOMAIN_UNIT + "              -k unit\n",
        "a leg is given -k, which bash and pathlib may not read alike",
    ),
    "a domain leg's --ignore": (
        "domain",
        DOMAIN_UNIT,
        DOMAIN_UNIT + "              --ignore=tests/core/domain/test_unit_answers.py\n",
        "a leg is given --ignore=tests/core/domain/test_unit_answers.py, which bash and pathlib"
        " may not read alike",
    ),
    "a domain step's -k": (
        "domain",
        "--junitxml=reports/domain-${{ matrix.shard }}.xml\n",
        "--junitxml=reports/domain-${{ matrix.shard }}.xml -k unit\n",
        "the tests' step does not run exactly its stated command",
    ),
    "a domain leg that cancels the other": (
        "domain",
        "    timeout-minutes: 35\n    strategy:\n      fail-fast: false\n      matrix:\n"
        "        include:\n          - shard: 1\n            tests: >-\n",
        "    timeout-minutes: 35\n    strategy:\n      fail-fast: true\n      matrix:\n"
        "        include:\n          - shard: 1\n            tests: >-\n",
        "the matrix is not one whose legs all run",
    ),
    "a pattern that leaves modules out": (
        "other",
        FIRST_LEG,
        "tests: tests/packs/onco/test_[a-l]*.py\n",
        "tests/packs/onco/test_meta.py is in no leg",
    ),
    "a module in both legs": (
        "other",
        FIRST_LEG,
        "tests: tests/packs/onco/test_[a-n]*.py tests/packs/test_imports.py\n",
        "tests/packs/test_imports.py is in 2 legs",
    ),
    "the packs' own modules dropped": (
        "other",
        SECOND_LEG,
        "tests: tests/packs/onco/test_[n-z]*.py\n",
        "tests/packs/test_imports.py is in no leg",
    ),
    "a leg's -k": (
        "other",
        FIRST_LEG,
        "tests: tests/packs/onco/test_[a-m]*.py -k study\n",
        "a leg is given -k, which bash and pathlib may not read alike",
    ),
    "a leg's --ignore": (
        "other",
        FIRST_LEG,
        "tests: tests/packs/onco/test_[a-m]*.py --ignore=tests/packs/onco/test_cna.py\n",
        "a leg is given --ignore=tests/packs/onco/test_cna.py, which bash and pathlib may not"
        " read alike",
    ),
    "a leg given a directory of another job": (
        "other",
        SECOND_LEG,
        "tests: tests/packs/onco/test_[n-z]*.py tests/packs/test_*.py tests/packs/onco/genomic\n",
        "a leg runs tests/packs/onco/genomic",
    ),
    "the legs cancel each other": (
        "other",
        "    timeout-minutes: 35\n    strategy:\n      fail-fast: false\n      matrix:\n"
        "        include:\n          - shard: 1\n            tests: tests/packs",
        "    timeout-minutes: 35\n    strategy:\n      fail-fast: true\n      matrix:\n"
        "        include:\n          - shard: 1\n            tests: tests/packs",
        "the matrix is not one whose legs all run",
    ),
    "a key of a leg's own": (
        "other",
        FIRST_LEG,
        FIRST_LEG + "            python: 3\n",
        "a leg is not a shard and its tests: ['python', 'shard', 'tests']",
    ),
    "a leg numbered again": (
        "other",
        "          - shard: 2\n            " + SECOND_LEG,
        "          - shard: 1\n            " + SECOND_LEG,
        "the legs are not numbered 1 to n",
    ),
    "a leg excluded": (
        "other",
        "      matrix:\n        include:\n          - shard: 1\n            tests: tests/packs",
        "      matrix:\n        exclude:\n          - shard: 2\n        include:\n"
        "          - shard: 1\n            tests: tests/packs",
        "the matrix has keys beyond its legs",
    ),
    "an empty leg, which would run pytest's own testpaths": (
        "other",
        SECOND_LEG,
        SECOND_LEG + '          - shard: 3\n            tests: ""\n',
        "a leg has no tests",
    ),
}
"""Each way a job's legs could stop running its modules, each once, as a change of the workflow's
text, and the violation expected."""


@pytest.mark.parametrize("name", list(LEG_MUTANTS))
def test_the_check_of_the_legs_notices_each_way_they_drift(name: str) -> None:
    job, old, new, expected = LEG_MUTANTS[name]
    ci = CI.read_text()
    assert ci.count(old) == 1
    assert expected in _leg_violations(ci.replace(old, new), job)


UNREAD = {
    "a double star": ("**/", "test_*.py"),
    "a double star in a name": ("", "test_**.py"),
    "a class negated by a caret": ("", "test_[^a-m]*.py"),
    "a class negated by a bang": ("", "test_[!a-m]*.py"),
    "braces": ("", "test_{a,b}*.py"),
    "a question mark": ("", "test_?*.py"),
    "a class of more than one range": ("", "test_[a-mz]*.py"),
    "a range that descends": ("", "test_[m-a]*.py"),
    "a tilde": ("~/", "test_*.py"),
    "a variable": ("$HOME/", "test_*.py"),
    "a quote": ("", "'test_*.py'"),
    "a comment sign": ("", "test_#.py"),
    "a semicolon": ("", "test_;.py"),
    "an ampersand": ("", "test_&.py"),
    "a pipe": ("", "test_|.py"),
    "parentheses": ("", "test_(a).py"),
    "a backslash": ("", "test_\\*.py"),
    "a backquote": ("", "test_`a`.py"),
    "a dot component": ("./", "test_*.py"),
    "a last dot component": ("", "test_*.py/."),
    "a parent component": ("../", "test_*.py"),
    "an empty component": ("/", "test_*.py"),
    "a last slash": ("", "test_*.py/"),
}
"""Paths outside the grammar of a leg's, as a directory to put after the job's and a name."""
LEG_PATHS = {
    "core": ("tests/core/test_*.py", "tests/core/"),
    "domain": ("tests/core/domain/test_unit_answers.py", "tests/core/domain/"),
    "flagsweep": ("tests/core/flagsweep/test_moves_wide.py", "tests/core/flagsweep/"),
    "other": ("tests/packs/onco/test_[a-m]*.py", "tests/packs/onco/"),
}
"""A path of each job's legs, and the directory an ``UNREAD`` one is written under."""


@pytest.mark.parametrize("job", list(LEG_PATHS))
@pytest.mark.parametrize("name", list(UNREAD))
def test_a_path_that_bash_and_pathlib_may_read_apart_is_refused(name: str, job: str) -> None:
    old, directory = LEG_PATHS[job]
    before, module = UNREAD[name]
    path = f"{directory}{before}{module}"
    ci = CI.read_text()
    assert ci.count(f"{old}\n") == 1
    changed = ci.replace(f"{old}\n", f"{path}\n")
    violations = _core_violations(changed) if job == "core" else _leg_violations(changed, job)
    assert f"a leg is given {path}, which bash and pathlib may not read alike" in violations


def test_a_leg_s_path_matches_no_hidden_name(tmp_path: Path) -> None:
    """Bash's ``*`` matches no name that begins with a dot, and pathlib's does."""
    for name in (".hidden/test_a.py", "seen/test_b.py", "seen/.test_c.py"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).touch()
    assert _leg_paths("*/*.py", tmp_path) == ([("*/*.py", ["seen/test_b.py"])], [])


TREE_NAMES = (
    "a/test_b.py",
    "a/test_B.py",
    "a/Test_c.py",
    "a/test_2.py",
    "a/.test_h.py",
    "a/b/test_e.py",
    "A/test_a.py",
    ".h/test_a.py",
    "d/test_d.py/test_f.py",
    "n1/test_g.py",
    "test_top.py",
)
"""Files with hidden, upper-case and digit names, and a directory named as a module."""


def _patterns() -> list[str]:
    """Paths made of a few components each, and every printable character put in one."""
    directories = ["a", "A", ".h", "d", "n1", "*", ".*", "a*", "*1", "[a-b]", "n[0-9]", ".", ".."]
    names = [
        *("test_b.py", "test_B.py", ".test_h.py", "test_d.py", "b", "*", ".*", "*.py"),
        *("test_*.py", "test_[0-9].py", "test_[a-z].py", "[a-z]*", "*/*.py", ".", ""),
    ]
    found = [*names, *(f"{directory}/{name}" for directory in directories for name in names)]
    for character in string.printable:
        if not character.isspace():
            found += [f"{character}a/test_*.py", f"a/test_*{character}", f"a/{character}"]
    return found


def test_every_path_the_grammar_accepts_is_expanded_as_bash_expands_it(tmp_path: Path) -> None:
    """``_leg_paths`` against bash itself: each accepted path, unquoted in a command as the job
    writes it, gives the files the holder counts, and leaves the rest of the command."""
    for name in TREE_NAMES:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).touch()
    accepted = 0
    for pattern in _patterns():
        paths, refused = _leg_paths(pattern, tmp_path)
        if refused or not paths:
            continue
        accepted += 1
        ran = subprocess.run(
            ["bash", "--noprofile", "--norc", "-c", f"printf '%s\\0' {pattern} END"],
            cwd=tmp_path,
            env={"PATH": os.environ["PATH"], "LC_ALL": "C.UTF-8"},
            capture_output=True,
            check=False,
        )
        words = ran.stdout.decode().split("\0")
        assert words[-2:] == ["END", ""], pattern
        # A word bash matched nothing for is left as it was written, and names no file.
        given = sorted(word for word in words[:-2] if (tmp_path / word).exists())
        assert [(pattern, sorted(paths[0][1]))] == [(pattern, given)]
    assert accepted > 200


def _names_alone(tmp_path: Path) -> Path:
    """A tree with an empty file for each module under ``tests``: all the legs' holder reads."""
    for module in (SERVER / "tests").rglob("*.py"):
        copy = tmp_path / module.relative_to(SERVER)
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.touch()
    return tmp_path


@pytest.mark.parametrize(
    ("job", "module"),
    [
        ("domain", "tests/core/domain/sub/test_deep.py"),
        ("domain", "tests/core/domain/answers_test.py"),
        ("flagsweep", "tests/core/flagsweep/test_new_wide.py"),
        ("other", "tests/packs/onco/answers_test.py"),
        ("other", "tests/packs/onco/test_Upper.py"),
        ("other", "tests/packs/onco/test_2.py"),
        ("other", "tests/packs/onco/new/test_deep.py"),
        ("other", "tests/packs/bio/test_top.py"),
        ("other", "tests/new/test_top.py"),
        ("other", "tests/test_top.py"),
    ],
)
def test_a_new_module_that_no_leg_runs_is_found(tmp_path: Path, job: str, module: str) -> None:
    server = _names_alone(tmp_path)
    assert _leg_violations(CI.read_text(), job, server) == []
    (server / module).parent.mkdir(parents=True, exist_ok=True)
    (server / module).touch()
    assert _leg_violations(CI.read_text(), job, server) == [f"{module} is in no leg"]


def _own_job_violations(ci: str, own: dict[str, str]) -> list[str]:
    """What is wrong with leaving ``own``'s directories out of the other tests: each has its job,
    which runs on no condition and which ``Server checks`` needs, and the job's tests' step gives
    pytest that directory with ``-m`` and the job's name (``core``: its shards' paths, all under
    the directory)."""
    jobs = yaml.safe_load(ci)["jobs"]
    found: list[str] = []
    for directory, name in own.items():
        job = jobs.get(name)
        if job is None:
            found.append(f"{directory}: there is no job {name}")
            continue
        if "if" in job or name not in jobs["server"]["needs"]:
            found.append(f"{directory}: the job {name} may not run, or is not needed")
        runs = [str(step.get("run", "")) for step in job["steps"] if step.get("id") == name]
        if name == "core":
            legs = job["strategy"]["matrix"]["include"]
            runs_it = [run.startswith(CORE_RUN) for run in runs] == [True] and all(
                path.startswith(f"{directory}/") for leg in legs for path in leg["tests"].split()
            )
        else:
            runs_it = [run.startswith(f"uv run pytest {directory} -m {name} ") for run in runs] == [
                True
            ]
        if not runs_it:
            found.append(f"{directory}: the job {name} does not run it")
    return found


def test_each_directory_the_other_tests_leave_out_is_run_by_its_job() -> None:
    assert _own_job_violations(CI.read_text(), OWN_JOBS) == []


@pytest.mark.parametrize(
    ("directory", "job", "expected"),
    [
        ("tests/packs/new", "new", "tests/packs/new: there is no job new"),
        ("tests/packs/new", "genomic", "tests/packs/new: the job genomic does not run it"),
        ("tests/packs/new", "core", "tests/packs/new: the job core does not run it"),
    ],
)
def test_a_directory_left_out_without_a_job_is_found(
    directory: str, job: str, expected: str
) -> None:
    assert expected in _own_job_violations(CI.read_text(), {**OWN_JOBS, directory: job})


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        (
            "uv run pytest tests/packs/onco/genomic -m genomic",
            "uv run pytest tests/packs/onco/test_cna.py -m genomic",
            "tests/packs/onco/genomic: the job genomic does not run it",
        ),
        (
            "uv run pytest tests/packs/onco/siteclass -m siteclass",
            "uv run pytest tests/packs/onco/siteclass -m genomic",
            "tests/packs/onco/siteclass: the job siteclass does not run it",
        ),
        (
            "siteclass, histories, genomic]",
            "siteclass, histories]",
            "tests/packs/onco/genomic: the job genomic may not run, or is not needed",
        ),
        (
            "    name: The onco.genomic leaf's oracle\n",
            "    name: The onco.genomic leaf's oracle\n    if: false\n",
            "tests/packs/onco/genomic: the job genomic may not run, or is not needed",
        ),
    ],
)
def test_a_job_that_stops_running_its_directory_is_found(old: str, new: str, expected: str) -> None:
    ci = CI.read_text()
    assert ci.count(old) == 1
    assert expected in _own_job_violations(ci.replace(old, new), OWN_JOBS)


def _deselected() -> set[str]:
    """The markers ``addopts`` deselects."""
    options = tomllib.loads((SERVER / "pyproject.toml").read_text())["tool"]["pytest"]
    given = options["ini_options"]["addopts"]
    terms = given[given.index("-m") + 1].split(" and ")
    assert all(term.startswith("not ") for term in terms)
    return {term.removeprefix("not ") for term in terms}


BY_HAND = {"measurement"}
"""The deselected markers no job runs (D422: run by hand)."""


def _marks(source: str) -> set[str]:
    """The markers a module's source names as ``<mark>.<name>``, on itself or on a test, where
    ``<mark>`` is ``pytest.mark`` or a name an import or an assignment binds to it. A marker
    reached by ``getattr`` or through another module is not seen."""
    nodes = list(ast.walk(ast.parse(source)))
    bound = {
        alias.asname or alias.name
        for node in nodes
        if isinstance(node, ast.ImportFrom) and node.module == "pytest"
        for alias in node.names
        if alias.name == "mark"
    }
    bound |= {
        target.id
        for node in nodes
        if isinstance(node, ast.Assign) and ast.unparse(node.value).endswith(".mark")
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    return {
        node.attr
        for node in nodes
        if isinstance(node, ast.Attribute)
        and (ast.unparse(node.value).split(".")[-1] == "mark" or ast.unparse(node.value) in bound)
    }


def _unrun_marked(ci: str, modules: dict[str, str]) -> list[str]:
    """The modules, each given as its path and source, with a deselected marker that no job runs
    them under: none of the jobs' ``uv run pytest <paths> -m <marker>`` steps gives a path that
    holds the module (``${{ matrix.tests }}`` standing for the paths of every leg)."""
    run_under: dict[str, set[str]] = {}
    for job in yaml.safe_load(ci)["jobs"].values():
        for step in job["steps"]:
            command = str(step.get("run", ""))
            if "${{ matrix.tests }}" in command:
                legs = job["strategy"]["matrix"]["include"]
                command = command.replace(
                    "${{ matrix.tests }}", " ".join(str(leg["tests"]) for leg in legs)
                )
            given = re.match(r"uv run pytest ([^-].*?) -m (\w+) ", command)
            if given:
                paths, _ = _leg_paths(given[1])
                run_under.setdefault(given[2], set()).update(
                    one for _, matched in paths for one in matched
                )
    run_by_a_job = _deselected() - BY_HAND
    return [
        f"{module}: no job runs it with -m {marker}"
        for module, source in modules.items()
        for marker in sorted(_marks(source) & run_by_a_job)
        if not any(
            module == path or module.startswith(f"{path}/") for path in run_under.get(marker, ())
        )
    ]


def _test_modules() -> dict[str, str]:
    root = SERVER / "tests"
    return {
        path.relative_to(SERVER).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted({*root.rglob("test_*.py"), *root.rglob("*_test.py")})
    }


def test_every_module_with_a_deselected_marker_is_run_under_it() -> None:
    """``addopts`` deselects a marked test from every run that names no ``-m``, so a module that
    carries a job's marker outside what that job gives pytest runs nowhere."""
    modules = _test_modules()
    assert any("domain" in _marks(source) for source in modules.values())
    assert _unrun_marked(CI.read_text(), modules) == []


@pytest.mark.parametrize(
    ("module", "source", "marker"),
    [
        ("tests/core/engine/test_moved.py", "pytestmark = pytest.mark.domain\n", "domain"),
        ("tests/packs/onco/test_moved.py", "@pytest.mark.genomic\ndef test_a(): ...\n", "genomic"),
        ("tests/core/test_moved.py", "pytestmark = [mark.million]\n", "million"),
        (
            "tests/packs/onco/test_moved.py",
            "@pytest.mark.mutation\ndef test_a(): ...\n",
            "mutation",
        ),
        (
            "tests/core/test_moved.py",
            "from pytest import mark as m\npytestmark = m.domain\n",
            "domain",
        ),
        (
            "tests/core/test_moved.py",
            "import pytest\nm = pytest.mark\npytestmark = m.domain\n",
            "domain",
        ),
    ],
)
def test_a_marked_module_outside_its_job_s_paths_is_found(
    module: str, source: str, marker: str
) -> None:
    assert _unrun_marked(CI.read_text(), {module: source}) == [
        f"{module}: no job runs it with -m {marker}"
    ]


NEEDED = ("static", "core", "other", "domain", "flagsweep", "siteclass", "histories", "genomic")
"""The jobs the ``Server checks`` job stands for."""
RESULTS = ("success", "failure", "cancelled", "skipped")
"""What a job the ``Server checks`` job needs can end as (``needs.<job>.result``)."""


def _aggregate_violations(ci: str) -> list[str]:
    """What CI's ``server`` job (``Server checks``, one check for the static checks, the core
    shards and the other tests) must still be: run whatever the jobs it needs did, and fail
    unless each succeeded, read from the workflow and run by ``bash`` with and without ``-e``
    (GitHub's default shell has it, and a ``shell`` of the step, the job or the workflow, by
    ``defaults``, is refused), which annotates each job's result when it fails (D334)."""
    workflow = yaml.safe_load(ci)
    jobs = workflow["jobs"]
    job = jobs.get("server") or {}
    found: list[str] = []
    if "defaults" in workflow or "defaults" in job:
        found.append("a default of the workflow or the job reaches the step (a shell)")
    if job.get("name") != "Server checks":
        found.append("the job is not named Server checks")
    if sorted(job.get("needs") or []) != sorted(NEEDED) or not set(NEEDED) <= set(jobs):
        found.append(f"the job does not need exactly {', '.join(NEEDED)}")
    if job.get("if") != "always()":
        found.append("the job does not run whatever the jobs it needs did")
    if "continue-on-error" in job:
        found.append("the job's failure is tolerated")
    steps = job.get("steps") or []
    if len(steps) != 1:
        return [*found, f"the job has {len(steps)} steps, not one"]
    [step] = steps
    if set(step) - {"name", "env", "run"}:
        found.append(f"the step has keys beyond the ones read: {sorted(step)}")
    if step.get("env") != {name.upper(): f"${{{{ needs.{name}.result }}}}" for name in NEEDED}:
        found.append("the step does not read each needed job's result, by env alone")
    run = str(step.get("run", ""))
    if "${{" in run:
        found.append("an expression is interpolated into the script")
    for name in NEEDED:
        if run.count(f'test "${{{name.upper()}}}" = success') != 1:
            found.append(f"the script does not test that {name} succeeded")
    success = dict.fromkeys(NEEDED, "success")
    cases = [success] + [
        {**success, name: result} for name in NEEDED for result in RESULTS if result != "success"
    ]
    for results, errexit in [(results, e) for results in cases for e in (["-e"], [])]:
        ran = subprocess.run(
            ["bash", "--noprofile", "--norc", *errexit, "-c", run],
            env={"PATH": os.environ["PATH"], **{key.upper(): v for key, v in results.items()}},
            capture_output=True,
            check=False,
        )
        if (ran.returncode == 0) != (results == success):
            found.append(
                f"the script exits {ran.returncode} ({errexit}) when the jobs' results are "
                f"{results}"
            )
        said = "::error title=Server checks::" + "; ".join(
            f"{name} {results[name]}" for name in NEEDED
        )
        if (said in ran.stdout.decode().splitlines()) == (results == success):
            found.append(f"the script's annotation is wrong when the results are {results}")
    return found


def test_the_server_checks_stand_for_every_server_job() -> None:
    """``Server checks``, the check the single server job was, runs after the static checks, the
    core shards and the other tests whatever they did (a failed job skips a job that needs it,
    and a skipped check passes) and fails unless each succeeded: failed, cancelled (a job over
    its time limit, D340) or skipped fails it."""
    assert _aggregate_violations(CI.read_text()) == []


AGGREGATE_MUTANTS = {
    "the job is skipped when one it needs failed": (
        "genomic]\n    if: always()\n",
        "genomic]\n",
    ),
    "the job runs on success alone": (
        "genomic]\n    if: always()\n",
        "genomic]\n    if: success()\n",
    ),
    "a job is not needed": (
        "needs: [static, core, other, domain, flagsweep, siteclass, histories, genomic]",
        "needs: [static, core, other, domain, flagsweep, siteclass, histories]",
    ),
    "the domain's result is not tested": (' && test "${DOMAIN}" = success', ""),
    "the flag sweep's result is not tested": (' && test "${FLAGSWEEP}" = success', ""),
    "the site class test's result is not tested": (' && test "${SITECLASS}" = success', ""),
    "the histories' result is not tested": (' && test "${HISTORIES}" = success', ""),
    "the genomic oracle's result is not tested": (' && test "${GENOMIC}" = success', ""),
    "a result is not tested": (' && test "${OTHER}" = success', ""),
    "a failure is tolerated": ('test "${CORE}" = success', 'test "${CORE}" = success || true'),
    "a cancelled shard passes": ('test "${CORE}" = success', 'test "${CORE}" != failure'),
    "another job's result is read": (
        "CORE: ${{ needs.core.result }}",
        "CORE: ${{ needs.static.result }}",
    ),
    "the check is renamed": ("    name: Server checks\n", "    name: Server\n"),
    "the step's failure is continued": (
        "      - name: Every server job succeeded\n",
        "      - name: Every server job succeeded\n        continue-on-error: true\n",
    ),
    "the failure branch passes": (
        'genomic ${GENOMIC}"\n            exit 1\n',
        'genomic ${GENOMIC}"\n            exit 0\n',
    ),
    "the failure is not annotated": (
        '            echo "::error title=Server checks::static ${STATIC}; core ${CORE}; '
        "other ${OTHER}; domain ${DOMAIN}; flagsweep ${FLAGSWEEP}; siteclass ${SITECLASS}; "
        'histories ${HISTORIES}; genomic ${GENOMIC}"\n',
        "",
    ),
    "the tests run one a line": (' && test "${CORE}"', '\n          test "${CORE}"'),
    "the job's default shell passes everything": (
        "    name: Server checks\n",
        "    name: Server checks\n    defaults:\n      run:\n        shell: true {0}\n",
    ),
    "the workflow's default shell passes everything": (
        "\njobs:\n",
        "\ndefaults:\n  run:\n    shell: true {0}\n\njobs:\n",
    ),
}
"""Each way the ``Server checks`` job could weaken, as a change of the workflow's text."""


@pytest.mark.parametrize(
    ("old", "new"), list(AGGREGATE_MUTANTS.values()), ids=list(AGGREGATE_MUTANTS)
)
def test_the_check_of_the_server_checks_notices_each_way_it_weakens(old: str, new: str) -> None:
    ci = CI.read_text()
    assert ci.count(old) == 1
    assert _aggregate_violations(ci.replace(old, new))


STATIC_RUNS = (
    "uv run ruff check .",
    "uv run ruff format --check .",
    "uv run pyright",
    "uv run lint-imports",
)
"""The static job's commands, each a step of its own."""
ANNOTATIONS = "python3 ../.github/scripts/annotations.py"


def _needed_job_violations(ci: str) -> list[str]:
    """What the jobs ``Server checks`` stands for must still be, as the determinism and mutation
    jobs are: no job or step whose failure is tolerated or skipped (``if`` but on the base's
    wording step and D334's annotations step, ``continue-on-error``, ``||`` in a script), no
    ``env``, ``defaults`` or ``shell`` of the workflow or a job but the
    working directory, and the static job's four commands."""
    workflow = yaml.safe_load(ci)
    found: list[str] = []
    if "env" in workflow or "defaults" in workflow:
        found.append("the workflow has an env or defaults of its own")
    for name in NEEDED:
        job = workflow["jobs"].get(name) or {}
        if {"if", "continue-on-error", "env"} & set(job):
            found.append(f"{name}: the job has an if, continue-on-error or env")
        if job.get("defaults") != {"run": {"working-directory": "server"}}:
            found.append(f"{name}: the job's defaults are other than its working directory")
        for step in job.get("steps") or []:
            run = str(step.get("run", ""))
            label = step.get("name") or step.get("uses")
            if {"continue-on-error", "shell"} & set(step):
                found.append(f"{name}: {label} has continue-on-error or a shell")
            allowed = (
                {"github.event_name == 'pull_request'"} if "AIBI_WORDING_BASE" in run else set()
            )
            if run == ANNOTATIONS:
                allowed = {"failure()"}
            if "if" in step and step["if"] not in allowed:
                found.append(f"{name}: {label} runs under a condition")
            if "||" in run:
                found.append(f"{name}: {label} tolerates a failure (||)")
    runs = [str(step.get("run", "")) for step in workflow["jobs"]["static"].get("steps") or []]
    found += [f"static: no step runs {run}" for run in STATIC_RUNS if runs.count(run) != 1]
    return found


def test_the_jobs_the_server_checks_stand_for_fail_when_their_steps_do() -> None:
    """The static checks, the core shards and the other tests fail when a step does: their
    failure is what ``Server checks`` reads."""
    assert _needed_job_violations(CI.read_text()) == []


NEEDED_JOB_MUTANTS = {
    "the core job's failure is continued": (
        "    timeout-minutes: 40\n    strategy:",
        "    timeout-minutes: 40\n    continue-on-error: true\n    strategy:",
    ),
    "the static job's failure is continued": (
        "of it (D340).\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    defaults:",
        "of it (D340).\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n"
        "    continue-on-error: true\n    defaults:",
    ),
    "the core step's failure is continued": (
        "        id: core\n",
        "        id: core\n        continue-on-error: true\n",
    ),
    "the core step does not run": ("        id: core\n", "        id: core\n        if: false\n"),
    "the core step tolerates a failure": (
        "--junitxml=reports/core-${{ matrix.shard }}.xml",
        "--junitxml=reports/core-${{ matrix.shard }}.xml || true",
    ),
    "the other step tolerates any failure": (
        "--junitxml=reports/other-${{ matrix.shard }}.xml",
        "--junitxml=reports/other-${{ matrix.shard }}.xml || true",
    ),
    "the other step tolerates an empty collection": (
        "--junitxml=reports/other-${{ matrix.shard }}.xml",
        "--junitxml=reports/other-${{ matrix.shard }}.xml || test $? -eq 5",
    ),
    "pyright does not run": ("run: uv run pyright", 'run: "true"'),
    "the other job's default shell": (
        "tests/packs/test_*.py\n    defaults:\n      run:\n        working-directory: server\n",
        "tests/packs/test_*.py\n    defaults:\n      run:\n        working-directory: server\n"
        "        shell: true {0}\n",
    ),
    "the workflow's env": ("\njobs:\n", "\nenv:\n  PYTEST_ADDOPTS: -x\n\njobs:\n"),
    "the static job does not run": (
        "    name: Static checks\n",
        "    name: Static checks\n    if: false\n",
    ),
}
"""Each way a job ``Server checks`` stands for could pass with a failed step, as a change of the
workflow's text (the cold review's M6, M21, M7, M16, M12, M23 and M11, and others)."""


@pytest.mark.parametrize(
    ("old", "new"), list(NEEDED_JOB_MUTANTS.values()), ids=list(NEEDED_JOB_MUTANTS)
)
def test_the_check_of_the_needed_jobs_notices_each_way_they_weaken(old: str, new: str) -> None:
    ci = CI.read_text()
    assert ci.count(old) == 1
    assert _needed_job_violations(ci.replace(old, new))


def test_every_module_of_the_application_but_those_that_mount_the_router_is_kept_from_changes() -> (
    None
):
    """D463: the operator router alone serves what a draft changes. A module added to
    ``aibi.core.api`` joins the contract that says so."""
    contracts = tomllib.loads((SERVER / "pyproject.toml").read_text())["tool"]["importlinter"]
    [found] = [
        contract
        for contract in contracts["contracts"]
        if contract["forbidden_modules"] == ["aibi.core.store.changes"]
    ]
    api = {f"aibi.core.api.{path.stem}" for path in (SERVER / "src/aibi/core/api").glob("*.py")}
    mounting = {f"aibi.core.api.{name}" for name in ("__init__", "app", "openapi", "serve")}
    named = {name for name in found["source_modules"] if name.startswith("aibi.core.api.")}
    assert mounting <= api
    assert named == api - mounting


def _imports(module: str, source: str, *, package: bool = False) -> set[str]:
    """Every module and name that a module's source imports, a relative one resolved, and every
    text in it that has the form of a module's name (what ``import_module`` is given)."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = module.split(".")
                kept = parts[: len(parts) - node.level + package]
                base = ".".join([*kept, *([node.module] if node.module else [])])
            found |= {base, *(f"{base}.{alias.name}" for alias in node.names)}
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and re.fullmatch(r"\w+(\.\w+)+", node.value)
        ):
            found.add(node.value)
    return found


CHANGES = "aibi.core.store.changes"
PROTECTION = "aibi.core.store.protection"
MOVES = "aibi.core.store.moves"
KEEPING = "aibi.core.store.keeping"


def _importers_of_changes(root: Path, wanted: str = CHANGES) -> set[str]:
    found: set[str] = set()
    for path in sorted(root.rglob("*.py")):
        package = path.name == "__init__.py"
        module = ".".join(path.relative_to(root.parent).with_suffix("").parts)
        name = module.removesuffix(".__init__")
        if any(
            given == wanted or given.startswith(f"{wanted}.")
            for given in _imports(name, path.read_text(encoding="utf-8"), package=package)
        ):
            found.add(name)
    return found


def test_the_operator_router_alone_imports_what_a_draft_changes() -> None:
    """D463, for every module there is: a contract names the modules it keeps out, so a package or
    a module that is added is kept out by none until somebody names it. What a re-import loses is
    told by the same comparison, in a module that the re-import and the router alone import
    (D472); what has moved, and what is kept, in two that the re-import alone does (D476, D482)."""
    src = SERVER / "src/aibi"
    assert _importers_of_changes(src) == {"aibi.core.operator.router", PROTECTION}
    assert _importers_of_changes(src, PROTECTION) == {
        "aibi.core.operator.router",
        "aibi.core.importers.run",
    }
    for module in (MOVES, KEEPING):
        assert _importers_of_changes(src, module) == {"aibi.core.importers.run"}


@pytest.mark.parametrize("path", ["api/extra/__init__.py", "assistant.py", "store/more.py"])
@pytest.mark.parametrize(
    "line",
    [
        "from aibi.core.store.changes import draft_changes",
        "from aibi.core.store import blobs, changes as other",
        "def f():\n    import aibi.core.store.changes",
        "from importlib import import_module\nimport_module('aibi.core.store.changes')",
        "RELATIVE",
    ],
)
def test_an_importer_of_what_a_draft_changes_is_found_wherever_it_is(
    tmp_path: Path, path: str, line: str
) -> None:
    module = tmp_path / "aibi/core" / path
    module.parent.mkdir(parents=True)
    relative = {
        "api/extra/__init__.py": "from ...store.changes import x",
        "assistant.py": "from .store import changes",
        "store/more.py": "from . import changes",
    }[path]
    module.write_text(relative if line == "RELATIVE" else line)
    assert len(_importers_of_changes(tmp_path / "aibi")) == 1
