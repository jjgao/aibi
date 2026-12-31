"""Whether a leg of the flagsweep job ran every test of its files of ``tests/core/flagsweep``
(D451): its junit report, from ``server/``, holds at least one passing case of every test function of the
files named after it (they are parametrised) and no case skipped, failed or in error, so that no
step's edit (a shell that swallows the exit, a selection, a skip) can leave the job green without
them, and a run that selects no test fails, as does a path that is no test module there, or no path.
That the legs' files are the directory's is ``tests/core/test_package.py``'s to hold."""

import ast
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

TESTS = Path("tests/core/flagsweep")


def modules() -> set[Path]:
    """The directory's test modules."""
    return {
        module
        for module in TESTS.rglob("*.py")
        if module.name not in ("conftest.py", "__init__.py")
    }


def expected(paths: list[str]) -> set[str]:
    """The test functions of the given modules, by name as pytest collects them."""
    found: set[str] = set()
    for path in paths:
        tree = ast.parse(Path(path).read_text())
        found |= {
            node.name
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
        }
    return found


def main(report: str, paths: list[str]) -> int:
    known = modules()
    other = [path for path in paths if Path(path) not in known]
    if other:
        given = ", ".join(other)
        print(f"::error title=Flag sweep tests incomplete::not test modules of {TESTS}: {given}")
        return 1
    cases = list(ET.parse(report).iter("testcase"))
    passed = [
        case
        for case in cases
        if not any(case.findall(kind) for kind in ("failure", "error", "skipped"))
    ]
    want = expected(paths)
    ran = {case.get("name", "").split("[", 1)[0] for case in passed}
    if not want or len(passed) != len(cases) or not want <= ran:
        missing = ", ".join(sorted(want - ran)) or "none"
        print(
            f"::error title=Flag sweep tests incomplete::{len(passed)} of {len(cases)} cases passed "
            f"in {report}; {len(want)} test functions are in the leg's files; not run: {missing}"
        )
        return 1
    print(f"{len(passed)} cases of {len(want)} flag sweep tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2:]))
