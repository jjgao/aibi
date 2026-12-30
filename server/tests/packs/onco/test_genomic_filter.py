"""The study's ``variant_classification_filter`` and the ``onco.genomic`` leaf's effective skip
set (SPEC D456, M4.3 slice 2a).

- the mutations table's member (``{"default": true}`` or ``{"listed": [...]}``), always written
  by the importer, as cBioPortal's loader reads the meta; the importer's refusals on the meta's
  cells; the extension schema and the validator's write check;
- the leaf's precedence: a ``skip`` over the study's filter over the loader's default, ``RNA``
  skipped in each; the TERT promoter by provenance (the default's alone); the filter compared
  exactly as written;
- class rule A: every member the leaf requires (``required.REQUIRED``: the filter and, D458, the
  two ``all_assessed`` flags) through every state of a release (written fresh; absent in a release
  of the pack before it, before and after a re-import;
  removed in a session, which a re-import does not undo; edited to an invalid value, which the
  session refuses; an operator's edit carried through a re-import while the importer's inference
  is unchanged), the leaf refusing only the terms that read it, with one text naming both
  remedies.
"""

import functools
import importlib
import importlib.util
import json
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from tests.core.importers.asking import given_up

from aibi.core.importers.errors import ImportRefused
from aibi.core.schema.document import PackLeaf
from aibi.core.schema.output import TextSegment
from aibi.core.schema.pack_api import PackRegistry, Refused

pytestmark = pytest.mark.usefixtures("leaf_state_guard")
"""D438's state guards around every test that calls the leaf (``conftest.leaf_state_guard``)."""

HERE = Path(__file__).resolve().parent
MODULE = "aibi.packs.onco.genomic"
MEMBER = "variant_classification_filter"
POINTER = f"/extensions/onco/{MEMBER}"
NAME = "meta_mutations.txt"
OPERATOR = "operator:Ada"


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def predictor() -> ModuleType:
    return _load("genomic_predictor_filter", HERE / "genomic_predictor.py")


@functools.cache
def oracle() -> ModuleType:
    return _load("genomic_oracle_filter", HERE / "genomic" / "test_genomic_oracle.py")


@functools.cache
def maf_corpus() -> ModuleType:
    return _load("mutation_corpus_filter", HERE / "mutation_corpus.py")


_M_MATRIX: Mapping[str, tuple[str, str]] = predictor().M_MATRIX


@pytest.fixture
def genomic() -> ModuleType:
    return importlib.import_module(MODULE)


def _files(name: str, **over: Any) -> dict[str, Any]:
    """The predictor's study ``name`` as files, its fields replaced where ``over`` says."""
    from dataclasses import replace

    return oracle().study_files(replace(predictor().STUDIES[name], **over))


def _publish(world: Any, registry: PackRegistry, name: str, **over: Any) -> Any:
    return _publish_as(world, registry, name, name, **over)


def _publish_as(world: Any, registry: PackRegistry, name: str, dataset: str, **over: Any) -> Any:
    """The predictor's study ``name`` imported as the dataset ``dataset``."""
    files = _files(name, **over)
    directory = oracle().write(world, dataset, files)
    published = world.publish(dataset, directory, registry, pack="onco")
    return world.store.load(published.manifest)


@pytest.fixture
def released(world: Any, registry: PackRegistry) -> dict[str, Any]:
    """The default ``a`` and ``c`` (no coverage), ``g`` (a filter of two classes) and ``k`` (no
    coverage, a filter) imported."""
    return {name: _publish(world, registry, name) for name in ("a", "c", "g", "k")}


def _member(release: Any) -> Any:
    (table,) = [d for d in release.descriptors if d.id == "mutations"]
    return table.extensions.get("onco", {}).get(MEMBER, "absent")


def _view(release: Any, edit: Any = None) -> Any:
    from pydantic import TypeAdapter

    from aibi.core.engine.resolve import PackView
    from aibi.core.schema.descriptors import Descriptor

    view = PackView.of(release)
    if edit is None:
        return view
    written = {k: d.model_dump(mode="json", by_alias=True) for k, d in view.descriptors.items()}
    edit(written)
    adapter: TypeAdapter[Any] = TypeAdapter(Descriptor)
    descriptors = {k: adapter.validate_python(d) for k, d in written.items()}
    return PackView(view.dataset, view.manifest, view.packs, descriptors)


def _set(value: Any) -> Any:
    def edit(written: dict[str, Any]) -> None:
        members = written["mutations"].setdefault("extensions", {}).setdefault("onco", {})
        if value is None:
            members.pop(MEMBER, None)
            written["mutations"]["curation"].pop(POINTER, None)
        else:
            members[MEMBER] = value

    return edit


def _compile(genomic: ModuleType, view: Any, q: str, skip: list[str] | None = None) -> Any:
    """The leaf's clause as JSON, or its refusal's (code, path, text)."""
    members: dict[str, Any] = {"kind": "onco.genomic", "q": q}
    if skip is not None:
        members["skip"] = skip
    try:
        (clause,) = genomic.GenomicLeaf().compile(PackLeaf.model_validate(members), view, "0.15.0")
    except Refused as refused:
        (refusal,) = refused.refusals
        said = "".join(s.text for s in refusal.message if isinstance(s, TextSegment))
        assert all(isinstance(s, TextSegment) for s in refusal.message)
        return (str(refusal.code), refusal.path, said)
    return clause.model_dump(mode="json", by_alias=True, exclude_defaults=True)


def _classes(found: Any) -> tuple[set[str], bool]:
    """The class conjunct of a single mutations ``exists``: its values and whether negated."""
    assert isinstance(found, dict), found
    (conjunct,) = [w for w in found["where"] if w["column"] == "mutations.variant_classification"]
    return set(conjunct["values"]), bool(conjunct.get("negate"))


# --- The member, as the importer writes it --------------------------------------------------------


def test_the_importer_always_writes_the_member(released: dict[str, Any]) -> None:
    """``{"default": true}`` where the meta has no filter, ``{"listed": [...]}`` its classes as the
    loader reads them, sorted, where it has one; ``imported`` by the pack; with or without the
    MAF's coverage."""
    assert _member(released["a"]) == {"default": True}
    assert _member(released["c"]) == {"default": True}
    assert _member(released["g"]) == {"listed": ["Missense_Mutation", "Nonsense_Mutation"]}
    assert _member(released["k"]) == {"listed": ["5'Flank", "Missense_Mutation", "Silent"]}
    (table,) = [d for d in released["g"].descriptors if d.id == "mutations"]
    entry = table.curation[POINTER]
    assert (entry.status, entry.by) == ("imported", "importer:onco@0.18.0")
    assert "loader" in (entry.evidence or "")


META_CELLS: dict[str, tuple[bytes, Any]] = {
    "no key": (b"", None),
    "a filter listing classes": (
        b"variant_classification_filter: Missense_Mutation, Nonsense_Mutation\n",
        ("Missense_Mutation", "Nonsense_Mutation"),
    ),
    "padded": (
        b"variant_classification_filter:  Silent ,Missense_Mutation\n",
        ("Missense_Mutation", "Silent"),
    ),
    "present and empty": (b"variant_classification_filter: \n", ()),
    "a lone comma": (b"variant_classification_filter: ,\n", ()),
    "a trailing comma": (b"variant_classification_filter: Silent,\n", ("Silent",)),
    "a repeated class": (b"variant_classification_filter: Silent,Silent\n", ("Silent",)),
    "an inner empty item": (b"variant_classification_filter: Silent,,IGR\n", ("IGR", "Silent")),
    "a class in another case": (b"variant_classification_filter: silent\n", ("silent",)),
    "64 classes": (
        b"variant_classification_filter: " + b",".join(b"C%02d" % i for i in range(64)) + b"\n",
        tuple(f"C{i:02d}" for i in range(64)),
    ),
    "64 characters": (b"variant_classification_filter: " + b"x" * 64 + b"\n", ("x" * 64,)),
    "65 classes": (
        b"variant_classification_filter: " + b",".join(b"C%02d" % i for i in range(65)) + b"\n",
        "onco.FILTER_ITEMS",
    ),
    "65 characters": (b"variant_classification_filter: " + b"x" * 65 + b"\n", "onco.FILTER_ITEM"),
    "a Kelvin sign": (
        "variant_classification_filter: 5'Flan\u212a\n".encode(),
        "onco.FILTER_READING",
    ),
    "a non-ASCII class": (
        "variant_classification_filter: Silent\u00e9\n".encode(),
        "onco.FILTER_READING",
    ),
    "a tab inside a class": (b"variant_classification_filter: Sil\tent\n", "onco.FILTER_ITEM"),
    "a DEL at a class's end": (b"variant_classification_filter: Silent\x7f\n", "onco.FILTER_ITEM"),
    "U+00A0 at an edge: Java's trim keeps it, strip does not": (
        "variant_classification_filter: Silent\u00a0\n".encode(),
        "onco.FILTER_READING",
    ),
    "U+0001 at an edge: Java's trim strips it, strip does not": (
        b"variant_classification_filter: \x01Silent\n",
        "onco.FILTER_READING",
    ),
    "a load that throws, the key absent": (
        b"profile_description: see C:\\users\\x\n",
        "onco.META_LOAD",
    ),
    "a load that throws, the key present": (
        b"profile_description: \\u12\nvariant_classification_filter: Silent\n",
        "onco.META_LOAD",
    ),
    "an escape the validator keeps": (
        b"variant_classification_filter: \\u0053ilent\n",
        "onco.FILTER_READING",
    ),
    "a continued line": (
        b"profile_name: Mutations\\\nvariant_classification_filter: Silent\n",
        "onco.FILTER_READING",
    ),
    "a padded key": (b"variant_classification_filter : Silent\n", "onco.FILTER_READING"),
}
"""The meta's cells (D456; the corpus's three, ``mutation_corpus.py``, and the new ones), each
appended to the corpus's mutation meta: the member's ``listed`` items, ``None`` for the default,
or the import's refusal code."""


@pytest.mark.parametrize("name", list(META_CELLS))
def test_the_meta_s_cells(name: str) -> None:
    from aibi.packs.onco import meta

    tail, want = META_CELLS[name]
    raw = maf_corpus().META.encode() + tail
    try:
        found: Any = meta.loader_filter(raw, meta.parse(raw, NAME), NAME)
    except Refused as refused:
        (refusal,) = refused.refusals
        found = str(refusal.code)
        said = json.dumps(refusal.model_dump(mode="json"))
        assert "Silent" not in said
        assert "x" * 20 not in said
        assert "C64" not in said
    assert found == want


def test_a_refused_meta_refuses_the_import(world: Any, registry: PackRegistry) -> None:
    """Through the importer: a meta the loader cannot load, and one whose filter the two readings
    disagree on, refuse the study; the meta's corpus cells (a filter listing a class, padded,
    present and empty) import with their member."""
    c = maf_corpus()
    for name, (tail, want) in META_CELLS.items():
        if name not in ("a load that throws, the key absent", "a padded key", "padded"):
            continue
        files = c.study(meta_mutations_DOT_txt=c.META.encode() + tail)
        directory = oracle().write(world, f"m{len(name)}", files)
        if isinstance(want, str):
            with pytest.raises(ImportRefused) as raised:
                world.publish(f"m{len(name)}", directory, registry, pack="onco")
            assert [str(r.code) for r in raised.value.refusals] == [want]
        else:
            published = world.publish(f"m{len(name)}", directory, registry, pack="onco")
            release = world.store.load(published.manifest)
            assert _member(release) == {"listed": list(want)}


# --- The effective skip set -----------------------------------------------------------------------


def test_skip_over_the_filter_over_the_default(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """A leaf's ``skip`` replaces the study's filter, which replaces the loader's default; the
    filter is not read when the leaf writes ``skip`` (a release without it answers then)."""
    a, g = _view(released["a"]), _view(released["g"])
    default, _ = _classes(_compile(genomic, a, "TP53: MUT"))
    assert {"Silent", "Intron", "RNA"}.isdisjoint(default)
    assert {"Missense_Mutation", "Nonsense_Mutation"} <= default
    listed, _ = _classes(_compile(genomic, g, "TP53: MUT"))
    assert {"Missense_Mutation", "Nonsense_Mutation", "RNA"}.isdisjoint(listed)
    assert {"Silent", "Intron", "5'Flank", "3'UTR", "IGR"} <= listed
    given, _ = _classes(_compile(genomic, g, "TP53: MUT", ["silent"]))
    assert {"Silent", "RNA"}.isdisjoint(given)
    assert {"Missense_Mutation", "Nonsense_Mutation", "Intron"} <= given
    absent = _view(released["g"], _set(None))
    assert _compile(genomic, absent, "TP53: MUT", ["silent"]) == _compile(
        genomic, g, "TP53: MUT", ["silent"]
    )
    assert _compile(genomic, absent, "TP53: MUT")[0] == "onco.GENOMIC_FILTER_UNKNOWN"


def test_a_present_empty_filter_is_no_filtering_never_the_default(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """``{"listed": []}`` (the meta's key present and empty: the loader skips no class) is read as
    that, in the default run: ``Silent`` and ``Intron`` are among the classes of ``MUT`` and the
    default's other skipped classes too, as they are not under the default's seven; ``RNA`` and the
    row kind are left out as ever."""
    skipped = {"Silent", "Intron", "3'UTR", "3'Flank", "5'UTR", "5'Flank", "IGR", "RNA", "Fusion"}
    default, negated = _classes(_compile(genomic, _view(released["a"]), "TP53: MUT"))
    assert not negated
    assert skipped.isdisjoint(default)
    empty = _view(released["a"], _set({"listed": []}))
    values, negated = _classes(_compile(genomic, empty, "TP53: MUT"))
    assert not negated
    assert skipped - {"RNA", "Fusion"} <= values
    assert {"RNA", "Fusion"}.isdisjoint(values)
    assert default < values


def test_rna_is_skipped_whatever_the_skip_set(genomic: ModuleType) -> None:
    """``RNA`` in any case is skipped under the default, a leaf's ``skip`` that omits it (slice 1
    loaded such rows) and a study filter that omits it or lists another case of it."""
    regimes = [
        genomic.DEFAULT_SKIP,
        genomic.Skip(()),
        genomic.Skip(("Silent",)),
        genomic.Skip((), exact=True),
        genomic.Skip(("rna",), exact=True),
    ]
    for skip in regimes:
        for value in genomic.every_form("RNA"):
            assert skip.skipped(value)
            assert not genomic.selects("MUT", value, "TP53", skip)
            assert not genomic.selects("TRUNC", value, "TP53", skip)
        negated = genomic.Lists(skip).mut_negated("TP53")
        assert set(genomic.every_form("RNA")) <= set(negated)
        assert not set(genomic.every_form("RNA")) & set(genomic.Lists(skip).positive("TRUNC", "X"))


def test_the_tert_promoter_is_kept_by_provenance(genomic: ModuleType) -> None:
    """Under the loader's default the TERT promoter is counted though ``5'Flank`` is skipped; a
    leaf ``skip`` equal to the default, and a study filter of the default's seven classes, skip it
    as the loader's study branch does; a filter that does not list ``5'Flank`` keeps it, and keeps
    every gene's ``5'Flank`` (an ``other`` class)."""
    seven = ("Silent", "Intron", "3'UTR", "3'Flank", "5'UTR", "5'Flank", "IGR")
    assert genomic.selects("PROMOTER", "5'Flank", "TERT", genomic.DEFAULT_SKIP)
    assert genomic.selects("MUT", "5'FLANK", "TERT", genomic.DEFAULT_SKIP)
    assert not genomic.selects("MUT", "5'Flank", "KRAS", genomic.DEFAULT_SKIP)
    for skip in (genomic.Skip(genomic.SKIP_DEFAULT), genomic.Skip(seven, exact=True)):
        assert not skip.tert
        for term in ("MUT", "TRUNC", "PROMOTER"):
            assert not genomic.selects(term, "5'Flank", "TERT", skip), (term, skip)
    exact = genomic.Skip(seven, exact=True)
    assert genomic.selects("PROMOTER", "5'FLANK", "TERT", exact)
    kept = genomic.Skip(("Silent",), exact=True)
    assert genomic.selects("PROMOTER", "5'Flank", "TERT", kept)
    assert genomic.selects("TRUNC", "5'Flank", "KRAS", kept)
    assert not genomic.selects("PROMOTER", "5'Flank", "KRAS", kept)


def test_the_tert_lists_follow_provenance(genomic: ModuleType, released: dict[str, Any]) -> None:
    """The no-coverage lists on ``TERT``: under the default ``MUT``'s ``negate`` list leaves the
    promoter's forms out and ``PROMOTER`` lists them, though ``5'Flank`` is skipped; a leaf's
    ``skip`` of the default's seven, or a study filter listing ``5'Flank``, puts them in the
    ``negate`` list and empties ``PROMOTER``; a ``skip`` written is never read with the default's
    TERT rule."""
    flank = set(genomic.every_form("5'Flank"))
    default = genomic.Lists(genomic.DEFAULT_SKIP)
    assert not flank & set(default.mut_negated("TERT"))
    assert flank <= set(default.mut_negated("KRAS"))
    assert flank <= set(default.positive("PROMOTER", "TERT"))
    seven = ("Silent", "Intron", "3'UTR", "3'Flank", "5'UTR", "5'Flank", "IGR")
    folded, exact = genomic.Skip(genomic.SKIP_DEFAULT), genomic.Skip(seven, exact=True)
    assert flank <= set(genomic.Lists(folded).mut_negated("TERT"))
    assert not flank & set(genomic.Lists(folded).positive("PROMOTER", "TERT"))
    assert "5'Flank" in genomic.Lists(exact).mut_negated("TERT")
    assert set(genomic.Lists(exact).positive("PROMOTER", "TERT")) == flank - {"5'Flank"}
    c = _view(released["c"])
    values, negated = _classes(_compile(genomic, c, "TERT: MUT"))
    assert negated
    assert not flank & values
    values, negated = _classes(_compile(genomic, c, "TERT: MUT", list(seven)))
    assert negated
    assert flank <= values
    assert _compile(genomic, c, "TERT: PROMOTER", list(seven))[0] == "onco.GENOMIC_EMPTY_CLASS"


def test_the_filter_compares_as_written(genomic: ModuleType, released: dict[str, Any]) -> None:
    """The study's filter skips its classes exactly as written, on both paths: with no coverage the
    ``MUT`` list is the classes as written and every case form of ``RNA`` and ``Fusion``
    (N + 72 values, no case explosion: the corpus's own two-class filter no longer reaches
    ``TooManyFormsError``), and another case of a listed class is TRUE for a positive term."""
    k = _view(released["k"])
    values, negated = _classes(_compile(genomic, k, "TP53: MUT"))
    assert negated
    assert values == {"5'Flank", "Missense_Mutation", "Silent"} | set(
        genomic.every_form("RNA")
    ) | set(genomic.every_form("Fusion"))
    corpus = genomic.Skip(("Missense_Mutation", "Nonsense_Mutation"), exact=True)
    assert len(genomic.Lists(corpus).mut_negated("TP53")) == 2 + 72
    values, negated = _classes(_compile(genomic, k, "TP53: MISSENSE"))
    assert not negated
    assert "Missense_Mutation" not in values
    assert "MISSENSE_MUTATION" in values
    tert, _ = _classes(_compile(genomic, k, "TERT: PROMOTER"))
    assert tert == set(genomic.every_form("5'Flank")) - {"5'Flank"}


def test_a_filter_s_refusal_names_the_study_s_filter(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """A term the study's filter empties is refused at ``/q``, naming the filter; no class of the
    filter is echoed."""
    flank = _view(released["a"], _set({"listed": ["5'Flank", "ZQITEM"]}))
    code, path, said = _compile(genomic, flank, "TERT: PROMOTER")
    assert (code, path) == ("onco.GENOMIC_EMPTY_CLASS", "/q")
    assert "variant_classification_filter" in said
    assert "ZQITEM" not in said
    code, _, said = _compile(genomic, _view(released["a"]), "KRAS: PROMOTER")
    assert code == "onco.GENOMIC_EMPTY_CLASS"
    assert "variant_classification_filter" not in said


UNKNOWN_TEXT = (
    "The release does not say which classes the study's loader skips: its mutations table has no "
    "variant_classification_filter member the pack writes (imported before pack 0.15.0, or "
    "removed in a session), so a mutation term cannot be answered: re-import with the pack that "
    "writes it, or, after a removal in a session, re-add the member"
)
INVALID: tuple[Any, ...] = (
    "Silent",
    {"listed": "Silent"},
    {"default": False},
    {"default": 1},
    {"default": True, "listed": []},
    {},
    {"listed": [" Silent"]},
    {"listed": ["Silent", "Silent"]},
    {"listed": [""]},
    {"listed": ["x" * 65]},
    {"listed": ["Silent\u00e9"]},
    {"listed": ["Sil\tent"]},
    {"listed": [f"C{i}" for i in range(65)]},
    {"listed": [1]},
)
"""Values an operator's session might write that the pack never would."""


def test_without_the_member_only_mutation_terms_are_refused(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """A release without the member, or with a value the pack would not write, refuses every
    mutation term with no ``skip`` (``GENOMIC_FILTER_UNKNOWN`` at ``/q``, one text naming both
    remedies), and answers ``FUSION``, copy number and a ``skip`` given as before."""
    a = _view(released["a"])
    for value in (None, *INVALID):
        view = _view(released["a"], _set(value))
        for q in (
            "TP53: MUT",
            "TERT: PROMOTER",
            "TP53: MISSENSE; ALK: FUSION",
            "ERBB2: AMP; KRAS: MUT",
        ):
            assert _compile(genomic, view, q) == (
                "onco.GENOMIC_FILTER_UNKNOWN",
                "/q",
                UNKNOWN_TEXT,
            ), (value, q)
        for q in ("ALK: FUSION", "ERBB2: AMP", "ERBB2: AMP; ALK: FUSION"):
            assert _compile(genomic, view, q) == _compile(genomic, a, q), (value, q)
        assert _compile(genomic, view, "TP53: MUT", []) == _compile(genomic, a, "TP53: MUT", [])


# --- The write check ------------------------------------------------------------------------------


def test_the_validator_refuses_the_member_off_its_table_or_ill_formed(
    released: dict[str, Any],
) -> None:
    from aibi.packs.onco.validators import OncoValidator

    validator = OncoValidator()
    assert validator.validate_descriptors(_view(released["g"])) == []
    for value in INVALID:
        refusals = validator.validate_descriptors(_view(released["a"], _set(value)))
        assert [(str(r.code), r.path) for r in refusals] == [
            ("onco.FILTER_MEMBER", f"/mutations{POINTER}")
        ], value

    def elsewhere(written: dict[str, Any]) -> None:
        written["samples"].setdefault("extensions", {}).setdefault("onco", {})[MEMBER] = {
            "default": True
        }
        written["samples"]["curation"][POINTER] = written["mutations"]["curation"][POINTER]

    refusals = validator.validate_descriptors(_view(released["a"], elsewhere))
    assert [(str(r.code), r.path) for r in refusals] == [
        ("onco.FILTER_MEMBER", f"/samples{POINTER}")
    ]


# --- One item rule: the session's write check and the importer ----------------------------------


def _written_by_the_importer(items: list[str]) -> tuple[str, Any]:
    """What the importer makes of a meta whose filter is ``items`` joined by commas: ``("accepted",
    items as it would write them)``, or the refusal's code (``parse`` or ``loader_filter``)."""
    from aibi.packs.onco import meta

    raw = maf_corpus().META.encode() + b"variant_classification_filter: " + ",".join(items).encode()
    try:
        found = meta.parse(raw, NAME)
    except Refused as refused:
        return ("refused", str(refused.refusals[0].code))
    try:
        return ("accepted", meta.loader_filter(raw, found, NAME))
    except Refused as refused:
        return ("refused", str(refused.refusals[0].code))


def _would_write(items: list[str]) -> bool:
    """Whether the importer writes exactly ``items`` as the member's ``listed``."""
    outcome, found = _written_by_the_importer(items)
    return outcome == "accepted" and found == tuple(items)


def _items_at_the_edges() -> list[str]:
    """Every code point U+0000 to U+0080 and some above (U+00A0, U+0085, the Latin-1 and BMP
    edges, U+3000, the BOM, an astral one) at an item's start, middle and end and alone, at
    lengths 1, 2, 64 and 65, and the lengths 0, 1, 64 and 65 of an item of the plain letter."""
    points = [*range(0x81), 0x85, 0xA0, 0xFF, 0x100, 0x3000, 0xFEFF, 0x1F600]
    found = ["", "a", "a" * 64, "a" * 65]
    for point in points:
        c = chr(point)
        found += [c, c + "ab", "a" + c + "b", "ab" + c, "a" * 63 + c, c + "a" * 63]
        found += ["a" * 64 + c, c + "a" * 64, "a" * 62 + c + "a"]
    return found


def test_the_session_check_takes_an_item_iff_the_importer_writes_it() -> None:
    """One predicate (``meta.filter_item``) for the importer and the session's write check: for an
    item at every code point's edge and middle position, the check (``required.filter_checked``)
    takes ``{"listed": [item]}`` iff the importer, given a meta carrying the item, writes exactly
    that list, for every item, ``,`` and a backslash included (the importer never writes one, so
    the check refuses it). Inner spaces are valid, one at an edge is not."""
    from aibi.packs.onco import required

    seen: dict[tuple[bool, bool], int] = {}
    for item in _items_at_the_edges():
        taken = required.filter_checked({"listed": [item]})
        written = _would_write([item])
        assert taken == written, repr(item)
        seen[(taken, written)] = seen.get((taken, written), 0) + 1
    assert seen[(True, True)] > 100
    assert seen[(False, False)] > 100
    assert required.filter_checked({"listed": ["Splice Region"]})
    assert _would_write(["Splice Region"])
    for edged in ("Silent ", " Silent", "Silent\x7f", "Silent\x00"):
        assert not required.filter_checked({"listed": [edged]}), repr(edged)
        assert not _would_write([edged]), repr(edged)
    for unwritable in (",", "\\", "a,b", "a\\b", ",a", "a\\"):
        assert not required.filter_checked({"listed": [unwritable]}), repr(unwritable)
        assert not _would_write([unwritable]), repr(unwritable)


def _stated(item: str) -> bool:
    """D456's rule for an item, transcribed from its sentence and nothing else: 1 to 64 characters,
    each printable ASCII (U+0020 to U+007E), none of them ``,`` or a backslash, and no space at
    either edge (inner spaces are allowed)."""
    if not 1 <= len(item) <= 64:
        return False
    for character in item:
        if not 0x20 <= ord(character) <= 0x7E:
            return False
        if character in {",", "\\"}:
            return False
    return item[0] != " " and item[-1] != " "


def _items_of_the_rule() -> list[str]:
    """Every code point U+0000 to U+00FF at an item's start, middle, end and alone, at lengths 1,
    2, 3, 64 and 65, the plain letter and ``~`` at the lengths 0 to 66, and the edges' own."""
    found = list(_items_at_the_edges())
    for point in range(0x100):
        c = chr(point)
        found += [c, c + "ab", "a" + c + "b", "ab" + c, c * 64, c * 65, " " + c, c + " "]
        found += ["a" * 62 + c + "a", "a" * 63 + c, c + "a" * 63, " a" + c + "b "]
    for length in range(67):
        found += ["a" * length, "~" * length, " " * length, "a b" * length]
    return found


def test_the_item_rule_is_d456_s_over_every_latin_1_code_point() -> None:
    """The content of the one predicate (``meta.filter_item``), which the importer and the check
    share, so that the iff above cannot hold it: both are held to ``_stated`` over every code point
    U+0000 to U+00FF at an item's edges and middle and the lengths 0 to 66 (a predicate that
    refuses ``~``, ``<``, ``"``, ``&`` or ``%`` is wrong), and the items D456 names as taken."""
    from aibi.packs.onco import meta, required

    items = _items_of_the_rule()
    taken = 0
    for item in items:
        want = _stated(item)
        assert meta.filter_item(item) == want, repr(item)
        assert required.filter_checked({"listed": [item]}) == want, repr(item)
        taken += want
    assert taken > 1_000
    assert taken < len(items)
    for kept in ("~x", "x~", "a~b", "~", "~" * 64, "<", '"', "&", "%", "'", "5'Flank", "a b"):
        assert meta.filter_item(kept), repr(kept)
        assert required.filter_checked({"listed": [kept]}), repr(kept)
        assert _would_write([kept]), repr(kept)
    for refused in ("~" * 65, "", " ", "a ", " a", "\x7f", "\xa0", "\u3000", "a,b", "a\\b"):
        assert not meta.filter_item(refused), repr(refused)
    for not_text in (None, 1, b"a", ["a"], ("a",)):
        assert not meta.filter_item(not_text), repr(not_text)


def _distinct(count: int) -> list[str]:
    return [f"C{i:02d}" for i in range(count)]


def test_the_session_check_takes_a_list_iff_the_importer_writes_it() -> None:
    """The member's lists, at counts 0, 1, 64 and 65, with and without a repeat, in and out of
    order: the check takes a list iff the importer writes exactly it (sorted, no repeat, at most
    64 items). 65 items that repeat to 64 distinct are accepted, written as the 64; 65 distinct
    are refused ``FILTER_ITEMS``."""
    from aibi.packs.onco import required

    for count in (0, 1, 64, 65):
        listed = _distinct(count)
        shapes = {
            "distinct": listed,
            "reversed": listed[::-1],
            "repeated": [*listed, *listed[:1]],
            "repeated, sorted": sorted([*listed, *listed[:1]]),
        }
        for name, items in shapes.items():
            taken = required.filter_checked({"listed": items})
            assert taken == _would_write(items), (count, name)
    repeated = [*_distinct(64), "C00"]
    assert len(repeated) == 65
    assert _written_by_the_importer(repeated) == ("accepted", tuple(_distinct(64)))
    assert required.filter_checked({"listed": _distinct(64)})
    assert _written_by_the_importer(_distinct(65)) == ("refused", "onco.FILTER_ITEMS")
    assert not required.filter_checked({"listed": _distinct(65)})
    inner_empties = ",".join(_distinct(64)) + ",,"
    assert _written_by_the_importer([inner_empties]) == ("accepted", tuple(_distinct(64)))


def test_every_member_the_importer_writes_over_the_mutation_corpus_passes_the_validator(
    world: Any, registry: PackRegistry
) -> None:
    """The member the importer makes of every mutation meta of ``mutation_corpus.py`` (each one
    the importer accepts) is one the session's write check takes: ``validate_descriptors`` over a
    release holding it returns no refusal."""
    from aibi.packs.onco import build, meta, required
    from aibi.packs.onco.validators import OncoValidator

    metas = {
        content
        for files in maf_corpus().CELLS.values()
        for name, content in files.items()
        if name.startswith("meta_mutations") and isinstance(content, bytes)
    }
    assert len(metas) > 30
    base = _publish(world, registry, "a")
    validator = OncoValidator()
    members: list[Any] = []
    for raw in sorted(metas):
        try:
            member = build.skip_member(meta.loader_filter(raw, meta.parse(raw, NAME), NAME))
        except Refused:
            continue
        members.append(member)
        assert required.filter_checked(member), raw
        assert validator.validate_descriptors(_view(base, _set(member))) == [], raw
    assert {"default": True} in members
    assert any("listed" in member for member in members)


def test_the_extension_schema(registry: PackRegistry) -> None:
    """The member's schema: two states, at most 64 distinct classes of 1 to 64 characters."""
    from aibi.packs.onco.schemas import TABLE

    found = json.loads(json.dumps(dict(TABLE)))["properties"][MEMBER]
    listed = found["oneOf"][1]["properties"]["listed"]
    assert found["oneOf"][0]["properties"] == {"default": {"const": True}}
    assert (listed["maxItems"], listed["uniqueItems"]) == (64, True)
    assert (listed["items"]["minLength"], listed["items"]["maxLength"]) == (1, 64)


# --- Class rule A: the required members through every state --------------------------------------


ASSESSED = "all_assessed"
FLAG_INVALID: tuple[Any, ...] = ("true", 1, 0, [], {}, {"value": True}, "")
"""Flag values an operator's session might write that the pack never would (a boolean only)."""


def _flag(value: bool) -> str:
    """What a profiled term answers under a flag of ``value`` (its coverage declared)."""
    return "answered" if value else "onco.GENOMIC_NOT_ASSESSED"


STATES: Mapping[tuple[str, str], Mapping[str, Any]] = {
    ("mutations", MEMBER): {
        "study": "g",
        "fresh": {"listed": ["Missense_Mutation", "Nonsense_Mutation"]},
        "other": {"listed": ["Silent"]},
        "changed": {"filter": ("Intron",)},
        "changed_value": {"listed": ["Intron"]},
        "reading": "TP53: MUT",
        "not_reading": ("ALK: FUSION", "ERBB2: AMP"),
        "elsewhere": "samples",
        "invalid": INVALID,
        "outcome": lambda value: "answered",
        "before": "0.14.0",
    },
    ("mutations", ASSESSED): {
        "study": "m",
        "fresh": True,
        "other": False,
        "changed": {"matrix": {**_M_MATRIX, "S5": ("NA", "P2")}},
        "changed_value": False,
        "reading": "TP53: MUT_PROFILED",
        "not_reading": ("ALK: SV_PROFILED", "TP53: MUT", "ALK: FUSION"),
        "elsewhere": "samples",
        "invalid": FLAG_INVALID,
        "outcome": _flag,
        "before": "0.16.0",
    },
    ("structural_variant_sites", ASSESSED): {
        "study": "m",
        "fresh": True,
        "other": False,
        "changed": {"matrix": {**_M_MATRIX, "S5": ("P2", "WXS")}},
        "changed_value": False,
        "reading": "ALK: SV_PROFILED",
        "not_reading": ("TP53: MUT_PROFILED", "TP53: MUT", "ALK: FUSION"),
        "elsewhere": "patients",
        "invalid": FLAG_INVALID,
        "outcome": _flag,
        "before": "0.16.0",
    },
}
CLAIMS: Mapping[tuple[str, str], Mapping[str, Any]] = {
    ("mutations", ASSESSED): {
        **STATES[("mutations", ASSESSED)],
        "study": "n",
        "fresh": False,
        "other": True,
        "changed": {"matrix": _M_MATRIX},
        "changed_value": True,
        "moved": {"matrix": {**_M_MATRIX, "S6": ("NA", "P1")}},
        "tag": "mut_all_claim",
    },
    ("structural_variant_sites", ASSESSED): {
        **STATES[("structural_variant_sites", ASSESSED)],
        "study": "m",
        "base": {"matrix": {**_M_MATRIX, "S2": ("P2", "NA")}},
        "fresh": False,
        "other": True,
        "changed": {"matrix": _M_MATRIX},
        "changed_value": True,
        "moved": {"matrix": {**_M_MATRIX, "S6": ("P1", "NA")}},
        "tag": "sv_all_claim",
    },
}
"""Rule A for a flag whose fresh value is false and whose operator's value is the claim (D458): the
operator sets it true, a re-import whose inference stays false carries it (D241), even where the
set of samples left out changed (``moved``: ``n``'s sample fixed, another left out), and one whose
inference turns true agrees with it, so that the claim is asked for when it turns false again."""


"""Per required member, by its table and name: the predictor's study that writes it, its fresh
value, another value an operator may write, a change of the source that changes the importer's
inference and the value it then writes, a question that reads it and questions that do not, another
table, the values a session refuses, what the reading question answers under a value the check
accepts, and the pack version before the member. A member joins ``required.REQUIRED`` with an
entry here (D456, D458: the two flags, one member name on two tables, join by registration)."""


def _as_older(monkeypatch: pytest.MonkeyPatch, table: str, member: str, version: str) -> None:
    """The pack as ``version`` wrote ``table``: without ``member``."""
    build = importlib.import_module("aibi.packs.onco.build")
    importer = importlib.import_module("aibi.packs.onco.importer")
    plain = build._plain_table

    def without(*args: Any, **kwargs: Any) -> Any:
        found = list(args)
        if found[1] == table and len(found) > 8:
            found[8] = {k: v for k, v in found[8].items() if k != member}
        return plain(*found, **kwargs)

    monkeypatch.setattr(build, "_plain_table", without)
    monkeypatch.setattr(importer, "BY", f"importer:onco@{version}")


def test_every_required_member_through_every_state(
    genomic: ModuleType, world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Class rule A (D456, D458), for each member of ``required.REQUIRED``: written fresh, the leaf
    answers as the value says; absent (a release of the pack before it) only the terms that read
    it are refused, and a re-import by this pack writes it; removed in a session it is refused, and
    a re-import whose inference is unchanged does not restore it (a tombstone, D240) while one
    whose inference changed does; a session re-adds it; a session refuses an invalid value and the
    member on another table; an operator's value is carried through a re-import while the
    importer's inference is unchanged, and asked for and replaced where it changes to another value
    (what is set there claims that the data hold what is not there, D482; and it stays the
    importer's after: a second change brings the inference back). Where it changes to the
    operator's own value nothing is asked, and the change back is what asks."""
    from aibi.packs.onco import required

    assert set(STATES) == {(r.table, r.member) for r in required.REQUIRED}
    assert len(required.REQUIRED) == 3
    for entry in required.REQUIRED:
        _through_every_state(
            entry, STATES[(entry.table, entry.member)], genomic, world, registry, monkeypatch
        )
    flags = {(r.table, r.member) for r in required.REQUIRED if r.check is required.assessed_checked}
    assert len(flags) == 2
    assert set(CLAIMS) == flags, "every boolean member of REQUIRED has an operator's claim"
    for entry in required.REQUIRED:
        if (entry.table, entry.member) in CLAIMS:
            _through_every_state(
                entry, CLAIMS[(entry.table, entry.member)], genomic, world, registry, monkeypatch
            )


def _through_every_state(
    entry: Any,
    state: Mapping[str, Any],
    genomic: ModuleType,
    world: Any,
    registry: PackRegistry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One required member through every state of rule A's class test."""
    from aibi.core.schema.curation import ChangeRequest
    from aibi.core.store import sessions
    from aibi.core.store.edits import EditRefused

    study = state["study"]
    base = state.get("base", {})
    pointer = f"/extensions/onco/{entry.member}"
    code = f"onco.{entry.absent}"
    tag = state.get("tag", f"{entry.table[:3]}_{entry.member[:3]}")

    def latest(dataset: str) -> Any:
        found = world.store.latest(dataset)
        assert found is not None
        return world.store.load(found.manifest)

    def value(release: Any, table: str = entry.table) -> Any:
        (descriptor,) = [d for d in release.descriptors if d.id == table]
        return descriptor.extensions.get("onco", {}).get(entry.member, "absent")

    def outcome(release: Any) -> str:
        """What the term that reads the member gives (the others always answer): ``answered`` or
        the refusal's code; held to the state's rule for the member's value."""
        view = _view(release)
        others = [_compile(genomic, view, q) for q in state["not_reading"]]
        reading = _compile(genomic, view, state["reading"])
        found = reading[0] if isinstance(reading, tuple) else "answered"
        held = value(release)
        want = code if held == "absent" else state["outcome"](held)
        assert found == want, (entry.table, entry.member, held, reading)
        assert all(isinstance(o, dict) for o in others), others
        return found

    asked: list[dict[str, set[str]]] = []
    """What each re-import asked for and was given up (D482)."""
    ended = {entry.table: {f"extensions/onco/{entry.member}"}}

    def reimport(dataset: str, files: Mapping[str, Any]) -> Any:
        directory = oracle().write(world, f"{dataset}_{len(list(world.root.iterdir()))}", files)
        again = functools.partial(world.reimport, dataset, directory, registry, pack="onco")
        _, found = given_up(world.store, dataset, again)
        asked.append(found)
        return latest(dataset)

    def refused_edit(dataset: str, edit: Mapping[str, Any]) -> list[str]:
        """The codes a session's change refuses ``edit`` with; the session discarded."""
        opened = sessions.open_session(world.store, dataset, OPERATOR)
        request = ChangeRequest.model_validate({"edits": [edit]})
        try:
            with pytest.raises(EditRefused) as raised:
                sessions.change(
                    world.store,
                    dataset,
                    opened.handle,
                    opened.draft,
                    request,
                    OPERATOR,
                    registry=registry,
                )
        finally:
            sessions.discard(world.store, dataset, opened.handle, opened.draft, OPERATOR)
        return [str(r.code) for r in raised.value.refusals]

    def set_to(member: Any) -> dict[str, Any]:
        return {"op": "set", "descriptor": entry.table, "pointer": pointer, "value": member}

    unchanged = _files(study, **base)
    changed = _files(study, **{**base, **state["changed"]})
    changed_value = state["changed_value"]

    # Written fresh.
    fresh_name = f"{study}_{tag}"
    fresh = _publish_as(world, registry, study, fresh_name, **base)
    assert value(fresh) == state["fresh"]
    assert outcome(fresh) == state["outcome"](state["fresh"])
    # Absent: a release of the pack before the member, before and after a re-import by this one.
    old = f"{tag}_old"
    with monkeypatch.context() as patched:
        _as_older(patched, entry.table, entry.member, state["before"])
        world.publish(old, oracle().write(world, old, _files(study, **base)), registry, pack="onco")
    assert value(latest(old)) == "absent"
    assert outcome(latest(old)) == code
    upgraded = reimport(old, _files(study, **base))
    assert value(upgraded) == state["fresh"]
    assert outcome(upgraded) == state["outcome"](state["fresh"])
    # Removed in a session: refused; kept out by an unchanged inference; back on a change.
    world.curate(
        fresh_name, registry, {"op": "remove", "descriptor": entry.table, "pointer": pointer}
    )
    assert value(latest(fresh_name)) == "absent"
    assert outcome(latest(fresh_name)) == code
    assert value(reimport(fresh_name, unchanged)) == "absent"
    assert outcome(latest(fresh_name)) == code
    assert asked == [{}] * len(asked)
    assert value(reimport(fresh_name, changed)) == changed_value
    assert asked[-1] == ended
    outcome(latest(fresh_name))
    # Removed again, then re-added by a session.
    world.curate(
        fresh_name, registry, {"op": "remove", "descriptor": entry.table, "pointer": pointer}
    )
    assert outcome(latest(fresh_name)) == code
    world.curate(fresh_name, registry, set_to(state["other"]))
    assert value(latest(fresh_name)) == state["other"]
    outcome(latest(fresh_name))
    # An invalid value, or the member on another table: the session refuses it.
    elsewhere = {**set_to(state["other"]), "descriptor": state["elsewhere"]}
    for edit in [*(set_to(wrong) for wrong in state["invalid"]), elsewhere]:
        assert refused_edit(fresh_name, edit), edit
    assert f"onco.{entry.invalid}" in refused_edit(fresh_name, elsewhere)
    assert value(latest(fresh_name)) == state["other"]
    # Carried: an operator's value survives an unchanged inference, not a changed one, and the
    # importer's value stands after it (a change back brings the fresh inference).
    carried = f"{tag}_carried"
    world.publish(
        carried, oracle().write(world, carried, _files(study, **base)), registry, pack="onco"
    )
    world.curate(carried, registry, set_to(state["other"]))
    assert value(reimport(carried, unchanged)) == state["other"]
    if "moved" in state:
        # The claim outlives a change of what it was made about while the inference is unchanged.
        assert (
            value(reimport(carried, _files(study, **{**base, **state["moved"]}))) == state["other"]
        )
        outcome(latest(carried))
        assert asked[-1] == {}
    assert value(reimport(carried, changed)) == changed_value
    # What the source gives as the operator does stays the operator's, and when it gives again what
    # it did when they set it, that is what they had in view: nothing is asked.
    agrees = state["other"] == changed_value
    assert asked[-1] == ({} if agrees else ended)
    assert value(reimport(carried, unchanged)) == state["other" if agrees else "fresh"]
    assert asked[-1] == {}
    outcome(latest(carried))
