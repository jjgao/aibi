"""The command that the CLI prints where a re-import asks (SPEC D476), read back by the CLI's own
parser: whatever was given is in it, so that it sends the same request with the answers added; but
``--json``, which no line that is printed repeats (D471). Where a word that was given is not printed
as it is, no command is, and it says what to add to the one that was run, and what to leave out.

The options are those of ``aibi reimport``, by its parser, so that one that is added is here at
once; each is given alone, with every other, and with values that begin with a dash, are a dash or
two, or hold what a shell or the parser would read. Those of ``aibi`` are in ``test_command_lines``.

Mutants: any one option left out; a value after its option as a word of its own; the source before
the options, or without ``--``; an id that was refused as not asked for kept, or one that was not
dropped; what can be kept given up, or not, in either command (D482)."""

import argparse
import subprocess
from collections.abc import Sequence
from typing import Any

import pytest
from tests.core.importers.asking import OF

from aibi.core.operator import cli
from aibi.core.schema.output import data, text
from aibi.core.schema.refusals import Refusal, RefusalCode, blank

RELEASE, READ = "sha256:" + "0" * 64, "sha256:" + "1" * 64
ODD = ("plain", "-dash", "--json", "--", "-", "a b", "a=b", "=", "it's; $(x) \\", "")
UNSAFE = ("a\u202eb", "a\x9bb", "a\nb")
"""What a terminal would not show as it is."""
LONG = "courses_" + "a" * 44
"""A longer word that holds a handle's shape: a name or an id (D265), which blanking changes."""
ENCODED = "x%73es_" + "a" * 43
"""The same shape once percent-decoded, which is blanked too."""
OF_SOURCE = (text("expected"), data(RELEASE), text("read"), data(READ))
"""What each question ends with: the release and the source that it is of (D488)."""
PARSER = cli._parser()  # pyright: ignore[reportPrivateUsage]


def _flag(name: str) -> str:
    return OPTIONS[name].option_strings[0]


def _reimport() -> argparse.ArgumentParser:
    [commands] = [
        each
        for each in PARSER._actions  # pyright: ignore[reportPrivateUsage]
        if isinstance(each, argparse._SubParsersAction)  # pyright: ignore[reportPrivateUsage]
    ]
    found: argparse.ArgumentParser = commands.choices["reimport"]
    return found


def _options() -> list[argparse.Action]:
    return [
        each
        for each in _reimport()._actions  # pyright: ignore[reportPrivateUsage]
        if each.option_strings and each.dest != "help"
    ]


OPTIONS = {each.dest: each for each in _options()}
IDS = {
    "gives_up": "gives_up/tables",
    "same": "same",
    "gives_up_settings": "gives_up/settings",
    "keeps": "keeps",
}
ANSWERS = (*IDS, "gives_up_disclosure")
BY_ID = ("gives_up_settings", "keeps")
"""The options that name ids, with their members of the request."""
WORDS = ("source", "pack", "original_name", "name")
"""What is given in words of a person's own, and is no answer."""


def test_the_options_are_those_that_are_known_here() -> None:
    """One that is added is given a value here by what it is, and is in the command or fails."""
    assert {*OPTIONS} == {
        *("upload", "connection", "pack", "original_name", "name", "expected"),
        *("gives_up", "gives_up_disclosure", "same", "gives_up_settings", "keeps", "read"),
    }


def _args(given: dict[str, Any], source: str) -> argparse.Namespace:
    every = {name: action.default for name, action in OPTIONS.items()}
    return argparse.Namespace(
        **{"command": "reimport", "dataset": "d", "source": source, **every, **given}
    )


def _asked(code: RefusalCode, path: str, member: str = "", *ended: str) -> Refusal:
    return Refusal(
        code=code,
        path=path,
        message=[text("asked")],
        alternatives=[*([text(member)] if member else []), *map(data, ended), *OF_SOURCE],
    )


SAME = _asked(RefusalCode.CURATION_MOVED, "/descriptors/t", "same")
LEFT = _asked(RefusalCode.CURATION_MOVED, "/descriptors/t.c", "gives_up.settings", "all")
FIELDS = _asked(
    RefusalCode.CURATION_MOVED, "/descriptors/t.d", "gives_up.settings", "/fields/a", "/fields/b"
)


MOVED = Refusal(
    code=RefusalCode.CURATION_MOVED,
    path="/descriptors/t.e",
    message=[text("asked")],
    alternatives=[
        *(text("keeps"), data("/fields/a"), data("/fields/b")),
        *(text("gives_up.settings"), data("/fields/a"), data("/fields/b"), data("/fields/c")),
        *OF_SOURCE,
    ],
)
"""Two fields that can be kept, and one that cannot."""
KEEPS = MOVED.alternatives[:4]
KEPT = MOVED.model_copy(update={"alternatives": [*KEEPS, data("/fields/c"), *OF_SOURCE]})
"""The same once both are kept."""


def _others(*may: str, tried: Sequence[str] = ()) -> Refusal:
    """The refusal of a release that does not hold."""
    said = [text("gives_up.settings, any one of"), *map(data, may)] if may else []
    if tried:
        said += [text("given up already, and not enough"), *map(data, tried)]
    return Refusal(
        code=RefusalCode.CURATION_MOVED,
        path=None,
        message=[text("asked")],
        alternatives=[*said, *OF_SOURCE],
    )


LATER = "Where the release does not hold so either, the rest that may be why is listed then."
NO_MORE = "What was given up already was not enough, and nothing else is listed that may be why."
REFUSED = _asked(RefusalCode.DANGLING_REFERENCE, "/descriptors/rel:t.d/fields/child_columns")
"""A release that could not be built."""


def _printed(args: argparse.Namespace, *refusals: Refusal, keeps: bool = False) -> dict[str, Any]:
    """The command as a shell reads it, and then the parser: the one that keeps, or the last."""
    lines = cli._answering(args, refusals)  # pyright: ignore[reportPrivateUsage]
    line = [each for each in lines if each.startswith("    aibi ")][0 if keeps else -1]
    read = subprocess.run(
        ["bash", "-c", f"printf '%s\\0' {line.strip()}"],
        capture_output=True,
        check=True,
        env={"LC_ALL": "C.UTF-8"},
    )
    [name, *words, _] = read.stdout.decode().split("\0")
    assert name == "aibi"
    found = vars(PARSER.parse_args(words))
    return {name: each for name, each in found.items() if name in vars(args)}


def _given(name: str, value: str) -> Any:
    action = OPTIONS[name]
    if action.nargs == 0:
        return True
    typed = action.type(value) if callable(action.type) else value
    return [typed, "other"] if name in IDS else typed


@pytest.mark.parametrize("value", ODD)
def test_every_option_that_was_given_is_in_the_command(value: str) -> None:
    alone = [{name: _given(name, value)} for name in OPTIONS]
    every = {name: _given(name, value) for name in OPTIONS}
    together = [{**every, "upload": False}, {**every, "connection": False}]
    for given in ({}, *alone, *together):
        args = _args(given, value or "x")
        # An answer that names no source, or another than is asked about, is none (D488).
        ids, of_this = {"same": "t", "gives_up_settings": "t.c"}, {**given, "read": READ}
        expected = {**vars(args), "expected": RELEASE, "read": READ}
        none = {name: OPTIONS[name].default for name in ANSWERS}
        none |= {name: [each] for name, each in ids.items()}
        assert _printed(args, SAME, LEFT) == {**expected, **none}, given
        added = {name: [*(given.get(name) or []), each] for name, each in ids.items()}
        found = _printed(_args(of_this, value or "x"), SAME, LEFT)
        assert found == {**expected, **added}, given


def test_every_answer_is_of_the_source_that_was_asked_about() -> None:
    """``--read`` is beside each answer, whatever it is, and stated; and what was said of another
    source, or of none, is in no command."""
    end = f"--expected={RELEASE} --read={READ}"
    for asked, answer in (
        (SAME, "--same=t"),
        (MOVED, "--keeps=t.e/fields/a --keeps=t.e/fields/b"),
        (LEFT, "--gives-up-settings=t.c"),
    ):
        for name in ANSWERS:
            value = OPTIONS[name].nargs == 0 or ["o"]
            for read in (None, RELEASE):
                found = _lines(_args({name: value, "read": read}, "x"), asked)[0]
                assert found[0] == f"{end} {answer} -- d x", (name, read)
            lines = cli._answering(_args({name: value, "read": READ}, "x"), [asked])  # pyright: ignore[reportPrivateUsage]
            held = f"{_flag(name)}{'' if value is True else '=o'}"
            assert held in lines[1].split(), name
            assert OF in lines[0]


def test_the_fields_that_end_take_the_place_of_what_was_given_of_the_id() -> None:
    """All of them, once each, where the file ends more, less or others than before (D482)."""
    for before in ([], ["t.d"], ["t.d/fields/a"], ["t.d/fields/z", "t.d/fields/a"]):
        args = _args({"gives_up_settings": ["t.e/fields/a", *before], "read": READ}, "x")
        assert _printed(args, FIELDS)["gives_up_settings"] == [
            *("t.e/fields/a", "t.d/fields/a", "t.d/fields/b"),
        ]


def test_there_is_a_command_that_keeps_what_can_be_and_one_that_gives_all_up() -> None:
    """The first keeps, and gives up what cannot be only once that was tried: it may hold then.
    Each has all that was given of other ids, and what is named of an id in the place of what was
    given of it."""
    for before in ({}, {"keeps": ["t.e/fields/z"]}, {"gives_up_settings": ["t.e"]}):
        given = {"keeps": ["o"], "gives_up_settings": ["n"], "read": RELEASE}
        for name in before:
            given[name] = [*given[name], *before[name]]
        for of, other in ((READ, ["o"]), (RELEASE, [])):
            # What was kept of another source than was read now is no answer about this one.
            args = _args({**given, "read": of}, "x")
            first, last = (_printed(args, MOVED, LEFT, keeps=k) for k in (True, False))
            assert first["keeps"] == [*other, "t.e/fields/a", "t.e/fields/b"]
            assert first["gives_up_settings"] == (["n"] if other else None)
            assert last["keeps"] == (other or None)
            assert last["gives_up_settings"] == [
                *(["n"] if other else []),
                *("t.e/fields/a", "t.e/fields/b", "t.e/fields/c", "t.c"),
            ]
            assert (first["read"], last["read"]) == (READ, READ)
            assert first["expected"] == last["expected"] == RELEASE
    for had in (["t.e"], ["t.e/fields/b", "t.e/fields/a"]):
        found = _printed(_args({"keeps": had, "read": READ}, "x"), KEPT, LEFT, keeps=True)
        assert found["keeps"] == ["t.e/fields/a", "t.e/fields/b"]
        assert found["gives_up_settings"] == ["t.e/fields/c", "t.c"], "both were tried"
        # Of another source, of which nothing was kept.
        found = _printed(_args({"keeps": had, "read": RELEASE}, "x"), MOVED, LEFT, keeps=True)
        assert found["keeps"] == ["t.e/fields/a", "t.e/fields/b"]
        assert found["gives_up_settings"] is None
    found = _printed(_args({}, "x"), MOVED)
    assert (found["keeps"], found["read"]) == (None, READ)
    lines = cli._answering(_args({}, "x"), [LEFT])  # pyright: ignore[reportPrivateUsage]
    assert len(lines) == 2, "nothing can be kept"


def _lines(args: argparse.Namespace, *refusals: Refusal) -> tuple[list[str], list[str]]:
    """The commands, by what follows ``reimport``, and the options."""
    lines = cli._answering(args, refusals)  # pyright: ignore[reportPrivateUsage]
    commands = [each.partition(" reimport ")[2] for each in lines if each.startswith("    aibi ")]
    return commands, [each.strip() for each in lines if each.startswith(("    --", "    and "))]


def test_what_may_be_why_is_added_to_what_was_answered_and_nothing_else() -> None:
    """Once all that can be kept is kept or given up in the request, and not before, since no
    command gives up by itself what nobody did; without what was tried; and one that gives up all
    that would end is printed only where a release was built."""
    end = f"--expected={RELEASE} --read={READ}"
    keeps = "--keeps=t.e/fields/a --keeps=t.e/fields/b"
    others = _others("t.d/fields/a", "rel:t.d", tried=("t.b/fields/z",))
    given = {"gives_up_settings": ["t.b/fields/z", "t.b/fields/y"], "read": READ}
    had = "--gives-up-settings=t.b/fields/y"
    options = [f"--gives-up-settings={at}" for at in ("t.d/fields/a", "rel:t.d", "t.b/fields/z")]
    keep = f"{had} {end} {keeps} -- d x"
    for some in ({}, {"gives_up_settings": ["t.e/fields/a"]}, {"keeps": ["t.e/fields/a"]}):
        now = {**given, **some, "gives_up_settings": [*given["gives_up_settings"]]}
        now["gives_up_settings"] += some.get("gives_up_settings", [])
        assert _lines(_args(now, "x"), others, MOVED, REFUSED) == ([keep], []), "one is open"
        said = cli._answering(_args(now, "x"), [others, MOVED, REFUSED])  # pyright: ignore[reportPrivateUsage]
        assert said[2:] == [LATER]
    assert LATER not in cli._answering(_args(given, "x"), [MOVED]), "it holds"  # pyright: ignore[reportPrivateUsage]
    ups = "--gives-up-settings=t.e/fields/a --gives-up-settings=t.e/fields/b"
    found = _lines(_args(given, "x"), others, MOVED)
    assert found == ([keep, f"{had} {end} {ups} --gives-up-settings=t.e/fields/c -- d x"], [])
    of_it = ["t.e/fields/a", "t.e/fields/b"]
    both = {**given, "gives_up_settings": [*given["gives_up_settings"], *of_it]}
    found = _lines(_args(both, "x"), others, MOVED, REFUSED)
    assert found == ([keep, f"{had} {end} {ups} -- d x"], options), "they gave it up"
    one = {"gives_up_settings": [*given["gives_up_settings"], of_it[0]], "keeps": [of_it[1]]}
    found = _lines(_args({**one, "read": READ}, "x"), others, MOVED, REFUSED)
    last = f"{had} {end} --keeps={of_it[1]} --gives-up-settings={of_it[0]} -- d x"
    assert found == ([keep, last], options), "each as it was answered"
    given["keeps"] = of_it
    others = _others("t.d/fields/a", "rel:t.d", "t.e/fields/a", tried=("t.b/fields/z",))
    options.insert(2, "--gives-up-settings=t.e/fields/a (in place of its --keeps)")
    found, listed = _lines(_args(given, "x"), others, KEPT)
    last = f"{had} {end} {keeps} --gives-up-settings=t.e/fields/c -- d x"
    assert (found, listed) == ([keep, last], options), "it is kept already"
    fell = MOVED.model_copy(update={"alternatives": [*KEEPS, data("/fields/a"), *OF_SOURCE]})
    found, _ = _lines(_args(given, "x"), others, fell)
    last = f"{had} {end} --keeps=t.e/fields/b --gives-up-settings=t.e/fields/a -- d x"
    assert found == [keep, last], "what was kept, and fell with something else"
    assert _lines(_args({}, "x"), MOVED, REFUSED)[0] == [f"{end} {keeps} -- d x"]
    assert _lines(_args({"keeps": ["t.e"], "read": READ}, "x"), _others("t"), REFUSED) == (
        [f"--keeps=t.e {end} -- d x"],
        ["--gives-up-settings=t"],
    )


def test_that_it_is_the_same_is_said_before_there_is_a_command_to_add_to() -> None:
    """An id that is asked about by ``same`` is open as what can be kept is: no command says so for
    the operator but under the sentence that states it, and there is none to add to before."""
    fell = _asked(RefusalCode.CURATION_MOVED, "/descriptors/cov:t", "gives_up.settings", "all")
    others = _others("t.d/fields/a", tried=("t.b/fields/z",))
    had = {"gives_up_settings": ["t.b/fields/z", "t.b/fields/y"], "read": READ}
    same = f"--gives-up-settings=t.b/fields/y --expected={RELEASE} --read={READ}"
    found = _lines(_args(had, "x"), others, fell, SAME)
    assert found == (
        [f"{same} --same=t -- d x", f"{same} --same=t --gives-up-settings=cov:t -- d x"],
        [],
    )
    said = cli._answering(_args(had, "x"), [others, fell, SAME])  # pyright: ignore[reportPrivateUsage]
    assert said[2] == LATER
    assert all("says that every id after --same" in each for each in (said[0], said[3]))
    keep = f"{same} --same=t --keeps=t.e/fields/a --keeps=t.e/fields/b -- d x"
    assert _lines(_args(had, "x"), others, MOVED, SAME)[0][0] == keep
    last = _lines(_args({**had, "same": ["t"], "read": READ}, "x"), others, fell)
    assert last[0][0] == f"--same=t {same} -- d x", "they said so"
    assert last[1] == ["--gives-up-settings=t.d/fields/a", "--gives-up-settings=t.b/fields/z"]


def test_what_was_tried_is_listed_only_where_there_is_a_command_to_add_it_to() -> None:
    args = _args({"gives_up_settings": ["t.b/fields/z"]}, "x")
    lines = cli._answering(args, [_others(tried=("t.b/fields/z",)), REFUSED])  # pyright: ignore[reportPrivateUsage]
    assert lines == [NO_MORE]


def test_what_is_kept_stays_where_the_id_is_asked_for_by_another_member() -> None:
    given = {"keeps": ["t/fields/role"], "read": READ}
    found = _printed(_args(given, "x"), SAME)
    assert (found["keeps"], found["read"], found["same"]) == (["t/fields/role"], READ, ["t"])


def test_the_first_of_many_options_are_printed_and_how_many_more_there_are() -> None:
    for count, more in ((20, []), (21, ["and 1 more, all named in the alternatives above"])):
        names = [f"t.c{at:02}/fields/role" for at in range(count)]
        _, listed = _lines(_args({}, "x"), _others(*names), REFUSED)
        assert listed == [*(f"--gives-up-settings={at}" for at in names[:20]), *more]


@pytest.mark.parametrize("name", IDS)
def test_an_id_that_was_refused_as_not_asked_for_is_left_out(name: str) -> None:
    """Of each option alone, and the others keep what they were given."""
    at = "-b" if name in BY_ID else 1
    ids = {each: ["a", "-b", "c"] for each in IDS}
    refused = _asked(RefusalCode.INVALID_VALUE, f"/{IDS[name]}/{at}")
    ids_ = {**ids, "gives_up_disclosure": True, "read": READ}
    found = _printed(_args(ids_, "x"), SAME, refused)
    left = {each: [one for one in ids[each] if each != name or one != "-b"] for each in IDS}
    assert found["gives_up_disclosure"]
    assert {each: found[each] for each in IDS} == {**left, "same": [*left["same"], "t"]}
    of = _asked(RefusalCode.INVALID_VALUE, "/gives_up/disclosure")
    found = _printed(_args(ids_, "x"), SAME, of)
    assert not found["gives_up_disclosure"]
    assert {each: found[each] for each in IDS} == {**ids, "same": [*ids["same"], "t"]}


@pytest.mark.parametrize("value", [*UNSAFE, LONG, ENCODED])
@pytest.mark.parametrize("where", WORDS)
def test_a_word_that_is_not_shown_as_it_is_gives_no_command(where: str, value: str) -> None:
    """But what to add to the one that was run, and what to leave out."""
    given = {"same": ["a", "b"], "gives_up_disclosure": True, "read": READ}
    hostile: dict[str, Any] = {} if where == "source" else {where: value}
    args = _args({**given, **hostile}, value if where == "source" else "x")
    of = [SAME, LEFT, _asked(RefusalCode.INVALID_VALUE, "/same/1")]
    lines = cli._answering(args, of)  # pyright: ignore[reportPrivateUsage]
    said = f"    the same command, with --expected={RELEASE} --same=t --gives-up-settings=t.c"
    assert lines[1:] == [f"{said}, and without --same=b"]
    of = [SAME, _asked(RefusalCode.INVALID_VALUE, "/gives_up/disclosure")]
    [_, line] = cli._answering(args, of)  # pyright: ignore[reportPrivateUsage]
    said = f"    the same command, with --expected={RELEASE} --same=t"
    assert line == f"{said}, and without --gives-up-disclosure"
    [_, line] = cli._answering(args, [SAME])  # pyright: ignore[reportPrivateUsage]
    assert line == said
    args = _args({**given, **hostile, "gives_up_settings": ["t.c"]}, args.source)
    lines = cli._answering(args, [SAME, LEFT])  # pyright: ignore[reportPrivateUsage]
    assert lines[1] == said, "it has the other option already"
    # And where it has all of them, and the release too, there is nothing to change of it.
    had = {"keeps": ["t.e/fields/a"], "read": READ, "expected": RELEASE}
    lines = cli._answering(_args({**had, **hostile}, args.source), [_others("t.d"), REFUSED])  # pyright: ignore[reportPrivateUsage]
    assert lines[1] == "    the same command"
    # What the command would have no more: another source's keep, and what an id's fields replace.
    had = {"keeps": ["t.e", "o"], "read": RELEASE, "gives_up_settings": ["t.d"]}
    lines = cli._answering(_args({**had, **hostile}, args.source), [MOVED, FIELDS])  # pyright: ignore[reportPrivateUsage]
    left = f", and without --keeps=t.e --keeps=o --gives-up-settings=t.d --read={RELEASE}"
    assert [each.endswith(left) for each in lines if each.startswith("    the same")] == [True] * 2
    had = {"keeps": ["t.e/fields/a"], "read": READ}
    lines = cli._answering(_args({**had, **hostile}, args.source), [MOVED])  # pyright: ignore[reportPrivateUsage]
    assert "without" not in lines[1], "it is in the command again"


UNASKED = Refusal(code=RefusalCode.CONFLICT, path="/read", message=[text("refused")])
WITHOUT = "Without the answer, for the release that --expected names:"


@pytest.mark.parametrize("value", ODD)
def test_an_answer_that_nothing_is_asked_about_is_left_out_of_the_command(value: str) -> None:
    """All of it, and nothing else of what was given (D488)."""
    every = {name: _given(name, value) for name in OPTIONS}
    every |= {"expected": RELEASE, "read": READ}
    none = {name: OPTIONS[name].default for name in (*ANSWERS, "read")}
    for given in ({**every, "upload": False}, {**every, "connection": False}):
        args = _args(given, value or "x")
        assert cli._answering(args, [UNASKED])[0] == WITHOUT  # pyright: ignore[reportPrivateUsage]
        assert _printed(args, UNASKED) == {**vars(args), **none}
    for where in WORDS:
        args = _args({**every, **dict.fromkeys(WORDS[1:], "p"), where: UNSAFE[0]}, "x")
        [_, line] = cli._answering(args, [UNASKED])  # pyright: ignore[reportPrivateUsage]
        assert line.startswith("    the same command, without --gives-up="), where
        for name in ANSWERS:
            assert _flag(name) in line
        assert line.endswith(f"--read={READ} --gives-up-disclosure")
    for other in ({"code": RefusalCode.INVALID_VALUE}, {"path": None}):
        lines = cli._answering(_args(every, "x"), [UNASKED.model_copy(update=other)])  # pyright: ignore[reportPrivateUsage]
        assert lines == [], "read with no answer, and another release than was named"


@pytest.mark.parametrize("name", IDS)
def test_what_was_answered_is_shown_escaped(name: str) -> None:
    args = _args({name: ["a", UNSAFE[0]]}, "x")
    [line] = cli._answered(args)  # pyright: ignore[reportPrivateUsage]
    assert line.endswith(f" a, {cli.escaped(UNSAFE[0])}")


@pytest.mark.parametrize("value", UNSAFE)
@pytest.mark.parametrize("name", IDS)
def test_an_id_to_leave_out_is_shown_escaped(name: str, value: str) -> None:
    """Where no command is printed, the ids to leave out are words that the terminal is given."""
    args = _args({name: ["a", value], "read": READ}, value)
    at = value if name in BY_ID else 1
    refused = _asked(RefusalCode.INVALID_VALUE, f"/{IDS[name]}/{at}")
    [_, line] = cli._answering(args, [SAME, refused])  # pyright: ignore[reportPrivateUsage]
    assert value not in line
    option = OPTIONS[name].option_strings[0]
    assert line.endswith(f", and without {option}={cli.escaped(value)}")
    # One that stays in the command is not shown by it either.
    args = _args({name: [value], "read": READ}, "x")
    [line] = cli._answering(args, [LEFT])[1:]  # pyright: ignore[reportPrivateUsage]
    assert line.startswith("    the same command, with ")
    assert value not in line


IN_FULL = " (<secret> stands for what is not printed here: give that in full)"


@pytest.mark.parametrize("value", [LONG, "t<secret>"])
def test_an_id_that_is_not_printed_as_it_is_is_to_be_given_in_full(value: str) -> None:
    """One that blanking would change here, and one that the server blanked in its refusal: no
    command has it, and what is to be added by hand says that it is not whole."""
    asked = _asked(RefusalCode.CURATION_MOVED, f"/descriptors/{value}", "same")
    [_, line] = cli._answering(_args({"read": READ}, "x"), [asked])  # pyright: ignore[reportPrivateUsage]
    assert line == f"    the same command, with --expected={RELEASE} --same={value}{IN_FULL}"
    had = {"same": [value], "gives_up_disclosure": True, "read": READ}
    refused = _asked(RefusalCode.INVALID_VALUE, "/same/0")
    [_, line] = cli._answering(_args(had, "a\nb"), [SAME, refused])  # pyright: ignore[reportPrivateUsage]
    assert line.endswith(f", and without --same={value}{IN_FULL}")
    others = _others(f"{value}/fields/a", "t/fields/a")
    lines = cli._answering(_args({}, "x"), [others, REFUSED])  # pyright: ignore[reportPrivateUsage]
    [blanked, whole] = [each for each in lines if "--gives-up-settings=" in each]
    assert value in blanked
    assert blanked.endswith(IN_FULL)
    assert whole == "    --gives-up-settings=t/fields/a"


def _answer(table: str, case: int) -> list[str]:
    """What is said, as standard error has it, where the person gives ids of ``table`` in full and
    the server names them as it blanks them. The source is printed as no command, in each."""
    at = f"{table}.e"
    given, refusals = [
        (
            {"gives_up_settings": [f"{table}.b/fields/z", f"{table}.b/fields/y"]},
            [_others(f"{table}.d/fields/a", tried=(f"{table}.b/fields/z",)), REFUSED],
        ),
        (
            {"gives_up_settings": [f"{table}.age", f"{table}.c"]},
            [
                _asked(RefusalCode.CURATION_MOVED, f"/descriptors/{table}.c", "same"),
                _asked(RefusalCode.INVALID_VALUE, f"/gives_up/settings/{table}.age"),
            ],
        ),
        (
            {"keeps": [f"{at}/fields/a"]},
            [_others(f"{at}/fields/a", f"{table}.d/fields/a"), REFUSED],
        ),
        (
            {"gives_up_settings": [f"{table}.d/fields/z"]},
            [FIELDS.model_copy(update={"path": f"/descriptors/{table}.d"})],
        ),
        (
            {"same": [table], "keeps": [f"{at}/fields/a"]},
            [
                _asked(RefusalCode.CURATION_MOVED, f"/descriptors/{table}", "same"),
                MOVED.model_copy(update={"path": f"/descriptors/{at}"}),
            ],
        ),
    ][case]
    served = [
        each.model_copy(
            update={
                "path": None if each.path is None else blank(each.path),
                "alternatives": [
                    one if one.model_dump().get("data") is None else data(blank(one.data))  # pyright: ignore
                    for one in each.alternatives
                ],
            }
        )
        for each in refusals
    ]
    lines = cli._answering(_args({**given, "read": READ}, "a\nb"), served)  # pyright: ignore[reportPrivateUsage]
    return [blank(line).replace(IN_FULL, "").replace("'", "") for line in lines]


@pytest.mark.parametrize("case", range(5))
def test_an_id_given_in_full_is_the_one_that_the_server_blanked(case: int) -> None:
    """What to change is said as it is of a short id."""
    said = _answer("zzz", case)
    assert any("zzz" in line for line in said)
    assert _answer(LONG, case) == [line.replace("zzz", blank(LONG)) for line in said]


RENAMED = (
    "The file's name names its table. If it had another name when it was imported last, "
    "--original-name can give that one."
)


def test_where_a_file_s_name_may_be_why_a_table_is_gone_it_is_said_first() -> None:
    """Of an upload under its name here, whose name names its table, asked whether all that is set
    on a table ends."""

    def whole(at: str, member: str = "gives_up.settings", said: str = "all") -> Refusal:
        return _asked(RefusalCode.CURATION_MOVED, f"/descriptors/{at}", member, said)

    upload = {"upload": True, "read": READ}
    for source in ("x.csv", "x.TSV", "x.txt", "x.parquet"):
        for at in ("t", "diagno<secret>_v2"):
            assert cli._answering(_args(upload, source), [whole(at)])[0] == RENAMED  # pyright: ignore[reportPrivateUsage]
    others: list[tuple[dict[str, Any], str, Refusal]] = [
        *((upload, source, whole("t")) for source in ("x.xlsx", "x.xlsm", "x.ods", "x.zip", "x")),
        ({**upload, "original_name": "t.csv"}, "x.csv", whole("t")),
        ({**upload, "pack": "p"}, "x.csv", whole("t")),
        ({"read": READ}, "x.csv", whole("t")),
        ({"connection": True, "read": READ}, "x.csv", whole("t")),
        *((upload, "x.csv", whole(at)) for at in ("t.c", "rel:t", "cov:t", "ep:t")),
        (upload, "x.csv", whole("t", "keeps", "/fields/primary_key")),
        (upload, "x.csv", whole("t", said="/fields/primary_key")),
        (upload, "x.csv", SAME),
        (upload, "x.csv", _others("t")),
    ]
    for given, source, refusal in others:
        said = cli._answering(_args(given, source), [refusal])  # pyright: ignore[reportPrivateUsage]
        assert RENAMED not in said, (given, source, refusal.path)


def test_the_help_says_what_is_not_asked_about() -> None:
    said = " ".join(_reimport().format_help().split())
    assert "It does not ask of a column that is still there: hide postcode, and send" in said
    assert "as zip, a copy of it, and zip is shown." in said
