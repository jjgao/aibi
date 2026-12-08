"""The pack keeps nothing past a call, by the routes these guards name (M4.2a-1b, D438): a
process-level cache or list would hold the cells and ids of an erased dataset for the server's life.

The guards are for trusted pack code that keeps a copy of a call's values by accident or
carelessness; a pack set on evading them is not their concern (D438). Four guards, none of which
names a module, a function or a column (D438 says what none holds, and which mutants of its
table, ``retention_mutants/table.py``, live):

- ``banned``, over **every** module under ``packs/onco`` (the whole tree, whatever is added to
  it): a **deny-list**. The AST holds no ``functools`` (every cache the standard library has), no
  ``global`` or ``nonlocal``, no ``globals()`` or ``__import__``, binds no mutable container made
  by a literal or by a named maker (``list()``, ``dict()``, ``set()``, ``deque()``...) at module
  level or in a class body, and gives no ``def`` or ``lambda`` a default argument of one. A
  frozen constant is allowed (a tuple, a ``frozenset``, a compiled regex, a ``MappingProxyType``,
  a number or a string, and ``__all__``), but so is every value the lists above do not name (a
  ``SimpleNamespace``, an ``io.StringIO``, an instance of a class of the pack), which the next
  guard refuses;
- the state guards (``retention_state.py``, run in the marker scan's child, before the first call
  and after each): an **allow-list** of what the pack's own state may be, by type identity
  (``RULES``, ``EXEMPT``), over every module value, class attribute, default, closure cell and
  instance the pack binds, and a **snapshot** of that state's content (the core's classes and
  functions too), digests alone, each compared with the one taken before the first call; they
  hold what carries no marker (a prefix, a digest, a count). Their own pins are in a child of
  their own (``retention_state_pins.py``: the clean pack by the rules, PR A's run-time cases,
  content and not representation, the order of the calls, each holder, a brute force of every
  container by every mutator in every holder, and hostile twins of every predicate);
- the sentinel retention test: each kind of column given many short distinct values, through
  ``clinical.read`` and through ``PACK.importer``, at two sizes; once the call has returned and
  its result is dropped, what ``tracemalloc`` still holds must not grow with the size. It sees
  what grows with the file. A retention that does not grow with it (a memo of the last 128
  values, the first file's reader, a dataset's first ids, a study's meta bytes) it does not see;
- the marker scan (``retention_scan.py``, run by ``test_nothing_of_a_file_is_reachable...``): in
  a fresh interpreter, nine calls (two imports, two reads, an import and a read that are refused,
  the validator, which accepts a release and refuses it with its ``type_of_cancer`` edited, the
  facet and the proposer), each with a marker of its own in every value (``FIELDS``, which
  ``test_every_value_of_a_call_carries_its_marker`` holds); **after each call** the heap is
  walked from ``gc.get_objects()`` and ``sys.modules`` and no holder it reads may hold a marker of
  a call made so far: a form's code points, contiguous and in order, in any case, reversed, in
  UTF-8, UTF-16 or UTF-32, as hex or base64 of UTF-8, in a ``str``, the bytes of a buffer or an
  ``int``, an ``array`` of any type code, an ``io.StringIO`` or ``io.BytesIO``, and the elements
  of a ``list``, a ``tuple``, a ``deque`` or a dict's keys or values. Its own reads are pinned in
  a child of their own (``retention_pins.py``: every holder in every encoding, each route, a
  value kept by one call and dropped by the next, and objects that raise on any read but the base
  type's own, which the walk must pass without running their code).
"""

import ast
import gc
import importlib
import importlib.util
import json
import os
import subprocess
import sys
import tracemalloc
from collections import deque
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

import aibi
from aibi.core.importers.confine import Confinement
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.pack_api import ImportOptions, Refused

MakeStudy = Callable[..., Path]
PACK = Path(__file__).resolve().parents[3] / "src" / "aibi" / "packs" / "onco"
MODULES = sorted(PACK.glob("**/*.py"))

FROZEN_MAKERS = frozenset({"tuple", "frozenset", "compile", "MappingProxyType"})
MUTABLE_MAKERS = frozenset(
    {"list", "dict", "set", "bytearray", "deque", "defaultdict", "OrderedDict", "Counter", "array"}
)
"""What a call that makes a mutable container is named: by the callee's own name, whatever it is
imported as (``collections.deque``, ``deque``)."""
BANNED_MODULES = frozenset({"functools", "weakref", "importlib"})
"""``functools`` holds every cache (``lru_cache``, ``cache``, ``cached_property``), and the other
two reach it, or hold a cell, without naming it."""
BANNED_NAMES = frozenset({"globals", "__import__", "eval", "exec", "lru_cache", "cache"})
"""``globals()`` reaches a module's state without a name, and the others reach a cache."""
LANGUAGE = frozenset({"__all__"})


def _callee(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _mutable(value: ast.expr) -> bool:
    """Whether an expression bound at module level makes a mutable container."""
    if isinstance(value, ast.List | ast.Dict | ast.Set | ast.ListComp | ast.DictComp | ast.SetComp):
        return True
    if isinstance(value, ast.Call):
        return _callee(value.func) in MUTABLE_MAKERS
    if isinstance(value, ast.Tuple):  # a tuple holding one is as mutable as the one it holds
        return any(_mutable(element) for element in value.elts)
    return False


def _bound(statements: list[ast.stmt]) -> Iterator[tuple[str, ast.expr]]:
    """The names bound, with their values, by the statements run at import: module level, the
    branches of an ``if`` or ``try`` there, and a class body (which is not a function's)."""
    for node in statements:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    yield target.id, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            if isinstance(node.target, ast.Name):
                yield node.target.id, node.value
        elif isinstance(node, ast.ClassDef):
            yield from _bound(node.body)
        elif isinstance(node, ast.If | ast.For | ast.While):
            yield from _bound(node.body + node.orelse)
        elif isinstance(node, ast.With):
            yield from _bound(node.body)
        elif isinstance(node, ast.Try):
            yield from _bound(
                node.body
                + node.orelse
                + node.finalbody
                + [s for h in node.handlers for s in h.body]
            )


def banned(source: str) -> list[str]:
    """What in ``source`` keeps state past a call: each item says what and where."""
    tree = ast.parse(source)
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [
                f"line {node.lineno}: imports {alias.name}"
                for alias in node.names
                if alias.name.split(".")[0] in BANNED_MODULES
            ]
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] in BANNED_MODULES:
                found.append(f"line {node.lineno}: imports from {node.module}")
        elif isinstance(node, ast.Global):
            found.append(f"line {node.lineno}: global {', '.join(node.names)}")
        elif isinstance(node, ast.Nonlocal):
            found.append(f"line {node.lineno}: nonlocal {', '.join(node.names)}")
        elif isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            found.append(f"line {node.lineno}: uses {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr in BANNED_NAMES:
            found.append(f"line {node.lineno}: uses {node.attr}")
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            defaults = [*node.args.defaults, *node.args.kw_defaults]
            found += [
                f"line {default.lineno}: a mutable default argument"
                for default in defaults
                if default is not None and _mutable(default)
            ]
    for name, value in _bound(tree.body):
        if name not in LANGUAGE and _mutable(value):
            found.append(f"line {value.lineno}: {name} is a mutable container")
    return found


@pytest.mark.parametrize("module", MODULES, ids=lambda path: str(path.relative_to(PACK)))
def test_no_module_of_the_pack_keeps_state_past_a_call(module: Path) -> None:
    assert banned(module.read_text(encoding="utf-8")) == []


def test_the_pack_s_tree_is_what_the_guard_reads() -> None:
    """The guard reads every file under the pack, the subpackages' too, and the pack has the
    modules the suite knows (a new file is read without a change here)."""
    assert len(MODULES) >= 16
    assert PACK / "clinical.py" in MODULES
    assert PACK / "attributes.py" in MODULES


CACHES = {
    "functools import": "import functools\n",
    "functools from-import": "from functools import lru_cache as memo\n",
    "functools aliased": "import functools as f\n",
    "a cache called through a module name": "import functools\n@functools.cache\ndef f(): ...\n",
    "cached_property": "from functools import cached_property\n",
    "weakref": "import weakref\n",
    "importlib reaching functools": "import importlib\nm = importlib.import_module('functools')\n",
    "dunder import": "m = __import__('functools')\n",
    "global": "X = 0\ndef f():\n    global X\n    X += 1\n",
    "globals()": "def f():\n    globals()['X'] = 1\n",
    "nonlocal": (
        "def f():\n    n = 0\n    def g():\n        nonlocal n\n        n += 1\n    return g\n"
    ),
    "a list": "SEEN = []\n",
    "a dict": "SEEN = {}\n",
    "a set": "SEEN = {1}\n",
    "a dict comprehension": "SEEN = {i: i for i in range(3)}\n",
    "list()": "SEEN = list()\n",
    "dict()": "SEEN = dict(a=1)\n",
    "set()": "SEEN = set()\n",
    "a deque": "import collections\nSEEN = collections.deque()\n",
    "a defaultdict": "from collections import defaultdict\nSEEN = defaultdict(list)\n",
    "an annotated list": "SEEN: list[str] = []\n",
    "a list in a tuple": "SEEN = (1, [])\n",
    "a list in a class body": "class C:\n    seen = []\n",
    "a list in a branch": "import sys\nif sys:\n    SEEN = []\n",
    "a list in a try": "try:\n    import x\nexcept ImportError:\n    SEEN = []\n",
    "a list default": "def f(x, seen=[]): ...\n",
    "a dict default": "def f(x, seen={}): ...\n",
    "a set default": "def f(x, seen={1}): ...\n",
    "a keyword-only default": "def f(x, *, seen={}): ...\n",
    "a default made by dict()": "def f(x, seen=dict()): ...\n",
    "a deque default": "import collections\ndef f(x, seen=collections.deque()): ...\n",
    "a defaultdict default": (
        "from collections import defaultdict\ndef f(x, seen=defaultdict(list)): ...\n"
    ),
    "a bytearray default": "def f(x, seen=bytearray()): ...\n",
    "a list comprehension default": "def f(x, seen=[i for i in range(3)]): ...\n",
    "a list in a tuple default": "def f(x, seen=(1, [])): ...\n",
    "a lambda default": "f = lambda x, seen=[]: seen\n",
    "a method default": "class C:\n    def f(self, seen=[]): ...\n",
    "an async default": "async def f(x, seen={}): ...\n",
    "a nested default": "def f():\n    def g(seen=[]): ...\n    return g\n",
}
FROZEN = (
    "import re\nfrom types import MappingProxyType\n"
    "A = (1, 2)\nB = frozenset({1})\nC = re.compile('x')\nD = MappingProxyType({'a': 1})\n"
    "E = 'x'\nF = 1\nG = frozenset(['a'])\nH = tuple([1])\n"
    "class K:\n    names = ('a',)\n"
    "__all__ = ['A', 'B']\n"
    "def f():\n    seen = []\n    return seen\n"
    "def g(a=(), b=None, c=1, d='x', e=frozenset(), f=(1, 2), *, h=0.5, i=b''): ...\n"
    "k = lambda x, y=(): x\n"
)


def test_the_source_guard_refuses_a_nonlocal_binding() -> None:
    """A closure's ``nonlocal`` counter holds an ``int``, which the allow-list admits: the source
    guard refuses every ``nonlocal``, as it does every ``global``."""
    assert banned(CACHES["nonlocal"]) == ["line 4: nonlocal n"]


@pytest.mark.parametrize("source", CACHES.values(), ids=CACHES.keys())
def test_the_guard_refuses_each_way_to_keep_state(source: str) -> None:
    assert banned(source) != []


def test_the_guard_allows_a_frozen_constant_and_a_local_list() -> None:
    assert banned(FROZEN) == []


# --- The leaf kind's source, by a whitelist (D455) -------------------------------------------

LEAF_MODULE = PACK / "genomic.py"
"""The ``onco.genomic`` leaf kind, which the marker scan does not drive
(``retention_scan.EXCLUDED``): its source is held by a whitelist of its own, on every branch,
and every line of it is driven under ``leaf_state_guard`` (``test_genomic``'s corpus)."""
LEAF_OWNERS = frozenset({"_Reader", "_RefusalError"})
"""The classes whose methods may store on their first parameter, ``self``: the parser's reader
(its position) and the refusal (its fields), both made and dropped within one call."""
LEAF_IMPORTS = frozenset(
    {
        ("collections.abc", "Iterable"),
        ("collections.abc", "Mapping"),
        ("collections.abc", "Sequence"),
        ("dataclasses", "dataclass"),
        ("itertools", "product"),
        ("types", "MappingProxyType"),
        ("typing", "Any"),
        ("pydantic", "JsonValue"),
        ("aibi.core.schema.document", "AnyClause"),
        ("aibi.core.schema.document", "Clause"),
        ("aibi.core.schema.document", "CoveredLeaf"),
        ("aibi.core.schema.document", "ExistsLeaf"),
        ("aibi.core.schema.document", "PackLeaf"),
        ("aibi.core.schema.jsonio", "canonical"),
        ("aibi.core.schema.limits", "MAX_LIST"),
        ("aibi.core.schema.output", "Segment"),
        ("aibi.core.schema.output", "TextSegment"),
        ("aibi.core.schema.output", "data"),
        ("aibi.core.schema.output", "text"),
        ("aibi.core.schema.pack_api", "JsonSchema"),
        ("aibi.core.schema.pack_api", "Refused"),
        ("aibi.core.schema.pack_api", "ReleaseView"),
        ("aibi.core.schema.refusals", "Refusal"),
        ("aibi.packs.onco.build", "CNA_CALLS"),
        ("aibi.packs.onco.build", "MUTATIONS"),
        ("aibi.packs.onco.build", "STRUCTURAL_VARIANT_SITES"),
        ("aibi.packs.onco.mutation", "CLASSIFICATION"),
        ("aibi.packs.onco.mutation", "HUGO"),
        ("aibi.packs.onco.mutation", "SKIP_DEFAULT"),
        ("aibi.packs.onco.mutation", "STATUS"),
        ("aibi.packs.onco.required", "FILTER"),
        ("aibi.packs.onco.required", "MUT_ASSESSED"),
        ("aibi.packs.onco.required", "Required"),
        ("aibi.packs.onco.required", "SV_ASSESSED"),
        ("aibi.packs.onco.required", "read"),
    }
)
"""Every name the module imports, each ``from <module> import <name>`` at its top level: no
``sys``, ``builtins``, ``operator``, ``functools``, ``gc``, ``importlib`` or ``ctypes``."""
LEAF_BUILTINS = frozenset(
    {
        "Exception", "ValueError", "all", "bool", "bytes", "dict", "float", "frozenset", "int",
        "isinstance", "len", "list", "object", "property", "set", "sorted", "str", "sum",
        "super", "tuple",
    }
)  # fmt: skip
"""Every built-in name the module reads: no ``setattr``, ``getattr``, ``delattr``, ``vars``,
``globals``, ``locals``, ``exec``, ``eval``, ``compile``, ``__import__``, ``type`` or ``id``."""
LEAF_REFLECTION = frozenset(
    {
        "setattr", "getattr", "delattr", "vars", "globals", "locals", "exec", "eval", "compile",
        "__import__", "__builtins__", "builtins", "modules", "type", "breakpoint",
    }
)  # fmt: skip
"""Names refused as a name or an attribute wherever they are written, whatever binds them."""
LEAF_MODEL_STATE = frozenset({"model_fields_set", "model_fields", "model_config"})
"""Pydantic's attributes of a model's own state, refused as attributes: a frozen model the
allow-list admits (``_ALTERNATIVES``' segments) still holds a mutable ``model_fields_set``."""


def _owner_use(node: ast.Name, parents: dict[int, ast.AST]) -> bool:
    """Whether a reference to an owner class is one the rule allows: an instantiation (``raise``
    included), a bare ``raise``, an ``except`` clause or an annotation; never a receiver or a
    value passed on (``_Reader.step(_Reader)``, ``x = _Reader``)."""
    parent = parents.get(id(node))
    if isinstance(parent, ast.Call) and parent.func is node:
        return True
    if isinstance(parent, ast.Raise) and parent.exc is node:
        return True
    if isinstance(parent, ast.ExceptHandler) and parent.type is node:
        return True
    child: ast.AST = node
    while parent is not None:
        if isinstance(parent, ast.arg | ast.AnnAssign) and parent.annotation is child:
            return True
        if isinstance(parent, ast.FunctionDef | ast.AsyncFunctionDef) and parent.returns is child:
            return True
        if not isinstance(parent, ast.Subscript | ast.Tuple | ast.BinOp | ast.Attribute):
            return False
        child, parent = parent, parents.get(id(parent))
    return False


LEAF_MUTATORS = frozenset({"add", "append", "pop", "setdefault", "update"})
"""The mutating methods the module calls, each on a container made in the same function."""
LEAF_METHODS = LEAF_MUTATORS | frozenset(
    {
        "__init__", "_stray", "endswith", "get", "items", "join", "lstrip", "maketrans",
        "model_dump", "model_validate", "mut_negated", "peek", "positive", "skip_space",
        "skipped", "startswith", "status_negated", "step", "translate", "values", "word",
    }
)  # fmt: skip
"""Every method name the module calls: a new one (``extend``, ``__setitem__``, ``write``) is
added here only with a reason, and a mutating one to ``LEAF_MUTATORS``."""
_FRESH_MAKERS = frozenset({"list", "dict", "set", "frozenset", "tuple", "sorted"})
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
_FRESH = (
    ast.List, ast.Dict, ast.Set, ast.Tuple, ast.ListComp, ast.SetComp, ast.DictComp,
    ast.GeneratorExp, ast.Constant,
)  # fmt: skip


def _scope_bindings(function: ast.AST) -> dict[str, list[ast.AST | None]]:
    """Each name ``function`` binds (its own scope and its comprehensions', not its nested
    functions'), with the values bound (``None`` for a parameter or a binding of no value)."""
    found: dict[str, list[ast.AST | None]] = {}

    def bind(target: ast.AST, value: ast.AST | None) -> None:
        for node in ast.walk(target):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                found.setdefault(node.id, []).append(
                    value if isinstance(target, ast.Name) else None
                )

    if isinstance(function, _FUNCTIONS):
        arguments = function.args
        for arg in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs):
            found.setdefault(arg.arg, []).append(None)
        for arg in (arguments.vararg, arguments.kwarg):
            if arg is not None:
                found.setdefault(arg.arg, []).append(None)
    todo = list(ast.iter_child_nodes(function))
    while todo:
        node = todo.pop()
        if isinstance(node, ast.Assign):
            for target in node.targets:
                bind(target, node.value)
        elif isinstance(node, ast.AnnAssign | ast.NamedExpr):
            bind(node.target, node.value)
        elif isinstance(node, ast.AugAssign):
            bind(node.target, None if not isinstance(node.target, ast.Name) else node.target)
        elif isinstance(node, ast.For | ast.comprehension):
            bind(node.target, None)
        elif isinstance(node, ast.withitem) and node.optional_vars is not None:
            bind(node.optional_vars, None)
        elif isinstance(node, ast.ExceptHandler) and node.name is not None:
            found.setdefault(node.name, []).append(None)
        elif isinstance(node, ast.Import | ast.ImportFrom):
            for alias in node.names:
                found.setdefault(alias.asname or alias.name, []).append(None)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            found.setdefault(node.name, []).append(None)
        if not isinstance(node, (*_FUNCTIONS, ast.ClassDef)):
            todo += ast.iter_child_nodes(node)
    return found


def _fresh(value: ast.AST | None, name: str) -> bool:
    """Whether a binding's value is a container (or a constant) made where it is bound."""
    if isinstance(value, ast.Name) and value.id == name:  # an augmented assignment to itself
        return True
    if isinstance(value, _FRESH):
        return True
    return (
        isinstance(value, ast.Call)
        and isinstance(value.func, ast.Name)
        and value.func.id in _FRESH_MAKERS
    )


def _root(node: ast.AST) -> ast.AST:
    """The object a chain of calls, attributes and subscripts is read from."""
    while True:
        if isinstance(node, ast.Call):
            node = node.func
        elif isinstance(node, ast.Attribute | ast.Subscript):
            node = node.value
        else:
            return node


def leaf_rule(source: str, owners: frozenset[str] = LEAF_OWNERS) -> list[str]:
    """Each place where ``source`` may keep a call's data past the call, by a whitelist: imports
    only ``LEAF_IMPORTS``, at the top level; no ``global`` or ``nonlocal``; reads only the
    built-ins of ``LEAF_BUILTINS`` and no name or attribute of ``LEAF_REFLECTION``; no dunder
    attribute but ``super().__init__``, and none of pydantic's ``LEAF_MODEL_STATE``; calls only
    the methods of ``LEAF_METHODS``, a mutating one (``LEAF_MUTATORS``) on a container made in
    the same function, as every subscript store and augmented assignment is; stores an attribute
    only on the first parameter, ``self``, of a method of one of ``owners``; and names an owner
    class only to make or raise one, to catch it or in an annotation (``_owner_use``), so that
    no owner's method is handed another receiver. Each item says what and where."""
    tree = ast.parse(source)
    found: list[str] = []
    parents = {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    module = _scope_bindings(tree)
    classes = {
        node.name: _scope_bindings(node)
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
    }
    scoped: dict[int, dict[str, list[ast.AST | None]]] = {}

    def bound_in(scope: ast.AST) -> dict[str, list[ast.AST | None]]:
        if id(scope) not in scoped:
            scoped[id(scope)] = _scope_bindings(scope)
        return scoped[id(scope)]

    def visit(
        node: ast.AST, scopes: list[ast.AST], owner: str | None, method: ast.AST | None
    ) -> None:
        where = f"line {getattr(node, 'lineno', 0)}"
        if isinstance(node, ast.ClassDef):
            for child in node.body:
                visit(child, scopes, node.name, None)
            for child in (*node.decorator_list, *node.bases, *node.keywords):
                visit(child, scopes, owner, method)
            return
        if isinstance(node, _FUNCTIONS):
            is_method = owner is not None and method is None and not isinstance(node, ast.Lambda)
            for child in ast.iter_child_nodes(node):
                visit(
                    child,
                    [*scopes, node],
                    owner if is_method else None,
                    node if is_method else None,
                )
            return
        names = bound_in(scopes[-1]) if scopes else module

        def fresh(target: ast.AST) -> bool:
            root = _root(target)
            if not isinstance(root, ast.Name) or not scopes:
                return False
            values = names.get(root.id, [])
            return bool(values) and all(_fresh(value, root.id) for value in values)

        if isinstance(node, ast.Import | ast.ImportFrom):
            pairs = {(getattr(node, "module", None) or "", a.name) for a in node.names}
            if (
                isinstance(node, ast.Import)
                or scopes
                or owner
                or node.level
                or any(a.asname for a in node.names)
                or not pairs <= LEAF_IMPORTS
            ):
                found.append(f"{where}: imports {ast.unparse(node)}")
        elif isinstance(node, ast.Global | ast.Nonlocal):
            found.append(f"{where}: {ast.unparse(node)}")
        elif isinstance(node, ast.Name):
            bound = (
                any(node.id in bound_in(scope) for scope in scopes)
                or node.id in module
                or (owner is not None and method is None and node.id in classes.get(owner, {}))
            )
            if node.id in LEAF_REFLECTION:
                found.append(f"{where}: uses {node.id}")
            elif isinstance(node.ctx, ast.Load) and not bound and node.id not in LEAF_BUILTINS:
                found.append(f"{where}: reads the built-in {node.id}")
            if node.id in owners and not _owner_use(node, parents):
                found.append(f"{where}: names the owner class {node.id}")
        elif isinstance(node, ast.Attribute):
            if node.attr in LEAF_REFLECTION:
                found.append(f"{where}: uses {node.attr}")
            if node.attr in LEAF_MODEL_STATE:
                found.append(f"{where}: reaches pydantic's {node.attr}")
            if node.attr.startswith("__") and not (
                node.attr == "__init__"
                and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Name)
                and node.value.func.id == "super"
            ):
                found.append(f"{where}: reaches {node.attr}")
            if isinstance(node.ctx, ast.Store | ast.Del):
                first = None
                if isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef):
                    params = [*method.args.posonlyargs, *method.args.args]
                    first = params[0].arg if params else None
                on_first = (
                    owner in owners
                    and first == "self"
                    and isinstance(node.value, ast.Name)
                    and node.value.id == first
                    and isinstance(method, ast.FunctionDef)
                    and not method.decorator_list
                )
                if not on_first:
                    found.append(f"{where}: stores the attribute {node.attr}")
        elif isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store | ast.Del):
            if not fresh(node):
                found.append(f"{where}: stores into {ast.unparse(node.value)}")
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            if not fresh(node.target):
                found.append(f"{where}: updates {node.target.id} in place")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr not in LEAF_METHODS:
                found.append(f"{where}: calls the method {node.func.attr}")
            elif node.func.attr in LEAF_MUTATORS and not fresh(node.func.value):
                found.append(f"{where}: {node.func.attr} on {ast.unparse(node.func.value)}")
        for child in ast.iter_child_nodes(node):
            visit(child, scopes, owner, method)

    visit(tree, [], None, None)
    return found


_GLOBAL_OPS = frozenset({"STORE_GLOBAL", "DELETE_GLOBAL"})
_NAME_OPS = frozenset({"STORE_NAME", "DELETE_NAME", "IMPORT_NAME", "IMPORT_FROM", "IMPORT_STAR"})
_ATTR_OPS = frozenset({"STORE_ATTR", "DELETE_ATTR"})
_DEREF_OPS = frozenset({"STORE_DEREF", "DELETE_DEREF"})


def leaf_opcodes(source: str, owners: frozenset[str] = LEAF_OWNERS) -> list[str]:
    """The same rule on ``source``'s compiled code, exhaustive for the direct stores: no code
    object stores or deletes a global; a function stores no cell of an enclosing scope (its own
    cells only); only the module's body imports; only the methods of ``owners`` store an
    attribute (a function, a lambda or a class body has the qualified name of its own, so one
    nested in an owner's method is not the owner's). Each item says what and where."""
    import dis
    import inspect

    found: list[str] = []
    todo = [(compile(source, "<leaf>", "exec"), "module")]
    while todo:
        code, kind = todo.pop()
        todo += [
            (c, "function" if c.co_flags & inspect.CO_OPTIMIZED else "class")
            for c in code.co_consts
            if inspect.iscode(c)
        ]
        owner = code.co_qualname.rpartition(".")[0]
        for op in dis.get_instructions(code):
            where = f"{code.co_qualname} line {op.positions.lineno if op.positions else 0}"
            refused = (
                op.opname in _GLOBAL_OPS
                or (op.opname in _DEREF_OPS and op.argval not in code.co_cellvars)
                or (op.opname in _NAME_OPS and kind != "module" and "IMPORT" in op.opname)
                or (op.opname in _ATTR_OPS and owner not in owners)
            )
            if refused:
                found.append(f"{where}: {op.opname} {op.argval}")
    return found


def test_the_leaf_kind_s_source_is_its_whitelist() -> None:
    """D438 for the leaf kind on every branch (M4.3-1, D455, round 3): ``genomic.py`` holds the
    whitelist ``leaf_rule`` states, and its compiled code the one ``leaf_opcodes`` states."""
    source = LEAF_MODULE.read_text(encoding="utf-8")
    assert leaf_rule(source) == []
    assert leaf_opcodes(source) == []


LEAF_CLASS = "class GenomicLeaf:\n    def compile(self, leaf):\n"
STORES = {
    # attribute stores
    "on the instance": LEAF_CLASS + "        self.last = leaf\n",
    "on the class": LEAF_CLASS + "        type(self).q = leaf\n",
    "on the class by name": "class GenomicLeaf: ...\ndef f(q):\n    GenomicLeaf.q = q\n",
    "augmented": LEAF_CLASS + "        self.n += 1\n",
    "annotated": LEAF_CLASS + "        self.n: int = 1\n",
    "a delete": LEAF_CLASS + "        del self.n\n",
    "a tuple target": "def f(a, q):\n    a.x, b = q, 1\n",
    "a for target": "def f(a, qs):\n    for a.x in qs: ...\n",
    "a with target": "def f(a, q):\n    with q as a.x: ...\n",
    "a core object": "from aibi.core.schema.output import text\ndef f(q):\n    text.q = q\n",
    "a module-level store": "from aibi.core.schema.output import data\ndata.z = 1\n",
    "self outside the owners": "class Other:\n    def f(self, q):\n        self.q = q\n",
    "self in an owner's nested function": (
        "class _Reader:\n    def f(self, q):\n        def g(self):\n            self.q = q\n"
    ),
    "self in an owner's lambda": "class _Reader:\n    f = lambda self, q: q\n    f.q = 1\n",
    "self in an owner's class body": "class _Reader:\n    self = None\n    self.q = 1\n",
    "another name in an owner's method": (
        "class GenomicLeaf: ...\nclass _Reader:\n    def f(self, q):\n        GenomicLeaf.q = q\n"
    ),
    "a parameter in an owner's method": (
        "class _Reader:\n    def f(self, other, q):\n        other.q = q\n"
    ),
    "an owner's method whose first parameter is not self": (
        "class _Reader:\n    def f(this, q):\n        this.q = q\n"
    ),
    "an owner's static method": (
        "class _Reader:\n    @staticmethod\n    def f(self):\n        self.x = 1\n"
    ),
    # module and closure scope
    "global": "Z = ''\ndef f(q):\n    global Z\n    Z = q\n",
    "global delete": "Z = ''\ndef f():\n    global Z\n    del Z\n",
    "nonlocal": (
        "def m():\n    n = []\n    def f(q):\n        nonlocal n\n        n = q\n    return f\n"
    ),
    "globals()": "def f(q):\n    globals()['Z'] = q\n",
    "locals()": "def f(q):\n    return locals()\n",
    "vars": "def f(a, q):\n    vars(a)['q'] = q\n",
    # reflection
    "setattr": "def f(a, q):\n    setattr(a, 'q', q)\n",
    "getattr of a dunder": "def f(a, q):\n    getattr(object, '__set' + 'attr__')(a, 'q', q)\n",
    "delattr": "def f(a):\n    delattr(a, 'q')\n",
    "builtins.setattr": "def f(a, q):\n    __builtins__.setattr(a, 'q', q)\n",
    "object.__setattr__": "def f(a, q):\n    object.__setattr__(a, 'q', q)\n",
    "a reflection attribute": "def f(a):\n    return a.modules\n",
    "an owner's method on its class (V9)": (
        "class _Reader:\n    def step(self):\n        self.at = 1\n"
        "def f(q):\n    _Reader.step(_Reader)\n"
    ),
    "an owner's method keeping q on its class (V10)": (
        "class _Reader:\n    def step(self, value):\n        self.q = value\n"
        "def f(q):\n    _Reader.step(_Reader, q)\n"
    ),
    "an owner class passed on": (
        "class _Reader:\n    def step(self):\n        self.at = 1\n"
        "class GenomicLeaf: ...\ndef f(q):\n    r = _Reader(q)\n    r.step.__func__(GenomicLeaf)\n"
        "    return _Reader\n"
    ),
    "an owner's method on another class": (
        "class GenomicLeaf: ...\nclass _Reader:\n    def step(self):\n        self.at = 1\n"
        "def f(q):\n    _Reader.step(GenomicLeaf)\n"
    ),
    "an owner class as an argument": (
        "class _Reader: ...\ndef g(c):\n    return c\ndef f(q):\n    g(_Reader)\n"
    ),
    "an owner class as an annotated value": (
        "class _Reader: ...\ndef f(q):\n    kept: object = _Reader\n    return kept\n"
    ),
    "pydantic's field set (V2)": (
        "from aibi.core.schema.output import text\nT = text('x')\n"
        "def f(q):\n    held = {}\n    held.setdefault(0, T.model_fields_set).add(q)\n"
    ),
    "pydantic's fields": "def f(a):\n    return a.model_fields\n",
    "pydantic's config": "def f(a):\n    return a.model_config\n",
    "__dict__": "def f(a, q):\n    a.__dict__['q'] = q\n",
    "__dict__ read": "def f(a):\n    return a.__dict__\n",
    "__delattr__": "def f(a):\n    a.__delattr__('q')\n",
    "__class__": "def f(a, q):\n    a.__class__.q = q\n",
    "an __init__ of another object": "def f(a, q):\n    a.__init__(q)\n",
    "exec": "def f(q):\n    exec('Z = q')\n",
    "eval": "def f(q):\n    return eval(q)\n",
    "compile": "def f(q):\n    return compile(q, 'x', 'exec')\n",
    "__import__": "def f(q):\n    __import__('sys').modules['x'] = q\n",
    "type": "def f(q):\n    return type('X', (), {'q': q})\n",
    "a built-in outside the list": "def f(q):\n    return id(q)\n",
    "sys.modules": "from sys import modules\ndef f(q):\n    modules['x'] = q\n",
    # imports
    "import sys": "import sys\ndef f(q):\n    sys.x = q\n",
    "from builtins import setattr": "from builtins import setattr as _s\n",
    "from operator import setitem": "from operator import setitem\n",
    "from functools import cache": "from functools import cache\n",
    "an import in a function": "def f(q):\n    from typing import Any\n",
    "a relative import": "from .typing import Any\n",
    "an alias": "from typing import Any as A\n",
    "an import in a class": "class X:\n    from typing import Any\n",
    # containers
    "a subscript store on a parameter": "def f(a, q):\n    a['q'] = q\n",
    "a subscript store on a module value": "Z = {}\ndef f(q):\n    Z['q'] = q\n",
    "a subscript store on an alias": "Z = {}\ndef f(q):\n    d = Z\n    d['q'] = q\n",
    "a subscript store on a call's result": (
        "Z = {}\ndef g():\n    return Z\ndef f(q):\n    d = g()\n    d['q'] = q\n"
    ),
    "a subscript delete": "def f(a):\n    del a['q']\n",
    "a mutator on a parameter": "def f(a, q):\n    a.append(q)\n",
    "a mutator on a module value": "Z = []\ndef f(q):\n    Z.append(q)\n",
    "a mutator on an attribute": "def f(a, q):\n    a.items.update(q)\n",
    "a mutator on a built-in": "def f(a, q):\n    dict.update(a, q)\n",
    "an in-place update of a parameter": "def f(a, q):\n    a |= q\n",
    "a method outside the list": "def f(a, q):\n    a.extend(q)\n",
    "__setitem__": "def f(a, q):\n    a.__setitem__('q', q)\n",
}
"""One twin a channel: each is refused by ``leaf_rule`` for its channel (``REASONS``)."""
REASONS = {
    "on the instance": "stores the attribute last",
    "on the class": "stores the attribute q",
    "on the class by name": "stores the attribute q",
    "augmented": "stores the attribute n",
    "annotated": "stores the attribute n",
    "a delete": "stores the attribute n",
    "a tuple target": "stores the attribute x",
    "a for target": "stores the attribute x",
    "a with target": "stores the attribute x",
    "a core object": "stores the attribute q",
    "a module-level store": "stores the attribute z",
    "self outside the owners": "stores the attribute q",
    "self in an owner's nested function": "stores the attribute q",
    "self in an owner's lambda": "stores the attribute q",
    "self in an owner's class body": "stores the attribute q",
    "another name in an owner's method": "stores the attribute q",
    "a parameter in an owner's method": "stores the attribute q",
    "an owner's method whose first parameter is not self": "stores the attribute q",
    "an owner's static method": "stores the attribute x",
    "global": "global Z",
    "global delete": "global Z",
    "nonlocal": "nonlocal n",
    "globals()": "uses globals",
    "locals()": "uses locals",
    "vars": "uses vars",
    "setattr": "uses setattr",
    "getattr of a dunder": "uses getattr",
    "delattr": "uses delattr",
    "builtins.setattr": "uses __builtins__",
    "object.__setattr__": "reaches __setattr__",
    "a reflection attribute": "uses modules",
    "an owner's method on its class (V9)": "names the owner class _Reader",
    "an owner's method keeping q on its class (V10)": "names the owner class _Reader",
    "an owner class passed on": "names the owner class _Reader",
    "an owner's method on another class": "names the owner class _Reader",
    "an owner class as an argument": "names the owner class _Reader",
    "an owner class as an annotated value": "names the owner class _Reader",
    "pydantic's field set (V2)": "reaches pydantic's model_fields_set",
    "pydantic's fields": "reaches pydantic's model_fields",
    "pydantic's config": "reaches pydantic's model_config",
    "__dict__": "reaches __dict__",
    "__dict__ read": "reaches __dict__",
    "__delattr__": "reaches __delattr__",
    "__class__": "reaches __class__",
    "an __init__ of another object": "reaches __init__",
    "exec": "uses exec",
    "eval": "uses eval",
    "compile": "uses compile",
    "__import__": "uses __import__",
    "type": "uses type",
    "a built-in outside the list": "reads the built-in id",
    "sys.modules": "imports from sys",
    "import sys": "imports import sys",
    "from builtins import setattr": "imports from builtins",
    "from operator import setitem": "imports from operator",
    "from functools import cache": "imports from functools",
    "an import in a function": "imports from typing",
    "a relative import": "imports from .typing",
    "an alias": "as A",
    "an import in a class": "imports from typing",
    "a subscript store on a parameter": "stores into a",
    "a subscript store on a module value": "stores into Z",
    "a subscript store on an alias": "stores into d",
    "a subscript store on a call's result": "stores into d",
    "a subscript delete": "stores into a",
    "a mutator on a parameter": "append on a",
    "a mutator on a module value": "append on Z",
    "a mutator on an attribute": "update on a.items",
    "a mutator on a built-in": "update on dict",
    "an in-place update of a parameter": "updates a in place",
    "a method outside the list": "calls the method extend",
    "__setitem__": "calls the method __setitem__",
}
"""What ``leaf_rule`` says of each twin of ``STORES``."""
OPCODE_STORES = {
    name: STORES[name]
    for name in (
        "on the instance",
        "on the class by name",
        "a delete",
        "a core object",
        "self outside the owners",
        "self in an owner's nested function",
        "self in an owner's lambda",
        "global",
        "global delete",
        "nonlocal",
        "import sys",
        "an import in a function",
        "an import in a class",
    )
}
"""The twins of direct stores, each refused by ``leaf_opcodes`` too."""
OWNED = (
    "from typing import Any\n"
    "class _Reader:\n    def __init__(self, q):\n        self.q = q\n        self.at = 0\n"
    "    def step(self):\n        self.at += 1\n"
    "class _RefusalError(Exception):\n    def __init__(self, code):\n"
    "        super().__init__(code)\n        self.code = code\n"
    "def f(reader, q):\n    reader.step()\n    found = {}\n    found['q'] = q\n"
    "    where = [q]\n    where.append(q)\n    union: set[str] = set()\n    union.update(q)\n"
    "    chosen = set()\n    chosen |= {q}\n"
    "    merged = {}\n    merged.setdefault(q, set()).update(q)\n"
    "    out = [x for x in q]\n    out[0] = q\n    return len(found), sorted(where), out, Any\n"
    "def g(q: str, readers: list[_Reader] | None) -> _RefusalError:\n"
    "    reader: _Reader = _Reader(q)\n    try:\n        reader.step()\n"
    "    except _RefusalError as error:\n        raise _RefusalError('x') from error\n"
    "    if q:\n        raise _RefusalError\n    return _RefusalError('y')\n"
)
"""What the rule allows: the owners' stores on ``self``, containers made in the function, and
an owner class made, raised, caught or named in an annotation."""


@pytest.mark.parametrize(("name", "source"), STORES.items(), ids=STORES.keys())
def test_the_leaf_rule_refuses_each_channel(name: str, source: str) -> None:
    assert any(REASONS[name] in found for found in leaf_rule(source, LEAF_OWNERS)), name


def test_each_twin_has_its_reason() -> None:
    assert set(REASONS) == set(STORES)


@pytest.mark.parametrize("source", OPCODE_STORES.values(), ids=OPCODE_STORES.keys())
def test_the_opcode_rule_refuses_each_direct_store(source: str) -> None:
    assert leaf_opcodes(source) != []


def test_the_rules_allow_their_owners_stores_on_self_and_local_containers() -> None:
    assert leaf_rule(OWNED, LEAF_OWNERS) == []
    assert leaf_opcodes(OWNED) == []
    assert leaf_rule(OWNED, frozenset()) != []
    assert leaf_opcodes(OWNED, frozenset()) != []


# --- What a call leaves behind, by the size of the file ---------------------------------------

SMALL, LARGE = 10_000, 100_000
GROWTH = {"blocks": 100, "bytes": 16 * 1024}
"""The most what a call retains may grow between the two sizes, by each measure: a few blocks, or
a few kilobytes, of the interpreter's and the test's own. A cache of a value of the file, a list of
its ids, holds a block (50 bytes or more) for each row or more: 90,000 blocks more at 10,000 and
100,000 rows, 225 kilobytes at 500 and 5,000."""


def blocks_retained(call: Callable[[], object]) -> int:
    """The memory blocks ``call`` still holds once it has returned, and its result, or the refusal
    it raised, is dropped (``sys.getallocatedblocks``, after ``gc.collect``): the short values of
    this test are blocks of their own, which nothing frees while something holds them. It costs
    nothing to count, so the sizes are large; it does not see an object of more than 512 bytes (a
    file's bytes, a long cell), which ``bytes_retained`` does."""
    gc.collect()
    before = sys.getallocatedblocks()
    try:
        call()
    except Refused as error:
        error.with_traceback(None)
    gc.collect()
    return sys.getallocatedblocks() - before


def bytes_retained(call: Callable[[], object]) -> int:
    """The bytes ``call`` still holds once it has returned and its result, or the refusal it
    raised, is dropped (``tracemalloc``, which sees every allocation, a file's bytes among them,
    and slows the call six times over, so the sizes are small)."""
    gc.collect()
    tracemalloc.start()
    try:
        before = tracemalloc.get_traced_memory()[0]
        try:
            call()
        except Refused as error:
            error.with_traceback(None)
        gc.collect()
        return tracemalloc.get_traced_memory()[0] - before
    finally:
        tracemalloc.stop()


MEASURES = {"blocks": blocks_retained, "bytes": bytes_retained}


def header(names: list[str], types: list[str]) -> str:
    """The four header rows and the names: every column's label and definition its own."""
    labels = "\t".join(f"Label {n}" for n in names)
    definitions = "\t".join(f"Definition of {n}" for n in names)
    rows = [labels, definitions, "\t".join(types), "\t".join("1" for _ in names)]
    return "".join(f"#{row}\n" for row in rows) + "\t".join(names) + "\n"


def base3(number: int, digits: int) -> str:
    """``number`` as ``digits`` characters of ``[``, ``]`` and ``|``: 3^``digits`` distinct."""
    marks = "[]|"
    out = []
    for _ in range(digits):
        number, rest = divmod(number, 3)
        out.append(marks[rest])
    return "".join(out)


def patients(rows: int, extra: int = 0, *, spellings: bool = False) -> bytes:
    """A patient file of ``rows`` rows, a short distinct value in every kind of column: the
    key (``P<i>``), a STRING (``n<i>``), a NUMBER, the OS and DFS status columns, an
    ``X_STATUS`` (its label ``<0 or 1>:L<i>``) beside its months, a BOOLEAN with missing
    spellings, and a STRING of missing spellings (40 distinct, or with ``spellings`` one for each
    row: more than a column may have, so the file is refused at its end), and ``extra`` more
    columns of their own names, labels and definitions."""
    names = [
        "PATIENT_ID", "NOTE", "AGE", "OS_STATUS", "DFS_STATUS", "PFS_STATUS", "PFS_MONTHS",
        "SMOKER", "MISS", *(f"W{k}" for k in range(extra)),
    ]  # fmt: skip
    types = ["STRING", "STRING", "NUMBER", "STRING", "STRING", "STRING", "NUMBER", "BOOLEAN",
             "STRING", *("STRING" for _ in range(extra))]  # fmt: skip
    out = [header(names, types)]
    for i in range(rows):
        missing = "N" + base3(i, 11) + "A" if spellings else "N" + "|" * (i % 40) + "A"
        smoker = ("TRUE", "FALSE", "[Not Available]", "NA")[i % 4]
        row = [
            f"P{i}", f"n{i}", f"{i}.{i % 7}", ("0:LIVING", "1:DECEASED")[i % 2],
            ("0:DiseaseFree", "1:Recurred")[i % 2], f"{i % 2}:L{i}", f"{i}.75", smoker, missing,
            *(f"w{i}" for _ in range(extra)),
        ]  # fmt: skip
        out.append("\t".join(row) + "\n")
    return "".join(out).encode()


def samples(rows: int) -> bytes:
    names = ["PATIENT_ID", "SAMPLE_ID", "TYPE", "TMB"]
    out = [header(names, ["STRING", "STRING", "STRING", "NUMBER"])]
    out += (f"P{i}\tS{i}\t{('a', 'b')[i % 2]}\t{i}.5\n" for i in range(rows))
    return "".join(out).encode()


META = {
    "meta_study.txt": (
        b"type_of_cancer: mixed\ncancer_study_identifier: m\nname: m\ndescription: m\n"
    ),
    "meta_clinical_patient.txt": (
        b"cancer_study_identifier: m\ngenetic_alteration_type: CLINICAL\n"
        b"datatype: PATIENT_ATTRIBUTES\ndata_filename: data_clinical_patient.txt\n"
    ),
    "meta_clinical_sample.txt": (
        b"cancer_study_identifier: m\ngenetic_alteration_type: CLINICAL\n"
        b"datatype: SAMPLE_ATTRIBUTES\ndata_filename: data_clinical_sample.txt\n"
    ),
}

Shape = tuple[int, int, bool]
"""A file's rows, its extra columns and whether its missing spellings overflow."""
WIDE: list[Shape] = [(20, 100, False), (20, 1_000, False)]
SIZES: dict[tuple[str, str], list[Shape]] = {
    ("blocks", "tall"): [(SMALL, 0, False), (LARGE, 0, False)],
    ("blocks", "wide"): WIDE,
    ("blocks", "spellings"): [(SMALL // 2, 0, True), (SMALL * 2, 0, True)],
}
IMPORTED: dict[tuple[str, str], list[Shape]] = {
    **SIZES,
    ("bytes", "tall"): [(SMALL // 20, 0, False), (SMALL // 2, 0, False)],
}
"""The shapes of the reader's test and the importer's: the importer's has the bytes ``tracemalloc``
sees too (the file's bytes, which no block counts, are read inside the call: a read is given
its bytes by its caller, so nothing it holds of them is new)."""
WARM: Shape = (200, 2, False)
HEAVY: dict[tuple[str, str], list[Shape]] = {
    ("blocks", "tall"): [(LARGE, 0, False), (1_000_000, 0, False)]
}


def _grown(held: Callable[[Shape], int], measure: str, shapes: list[Shape]) -> None:
    held((*WARM[:2], shapes[0][2]))  # a first call makes what the interpreter caches
    small, large = held(shapes[0]), held(shapes[1])
    assert large - small < GROWTH[measure], (measure, small, large)


def _read(measure: str) -> Callable[[Shape], int]:
    def held(shape: Shape) -> int:
        from aibi.packs.onco import clinical

        rows, extra, spellings = shape
        patient = patients(rows, extra, spellings=spellings)
        sample = samples(rows)
        limits = ImportLimits()

        def call() -> None:
            found = clinical.read(patient, "p.txt", "patient", limits)
            clinical.read(
                sample, "s.txt", "sample", limits, cells_before=found.cells, patient=found
            )

        return MEASURES[measure](call)

    return held


def _imported(make_study: MakeStudy, measure: str) -> Callable[[Shape], int]:
    def held(shape: Shape) -> int:
        rows, extra, spellings = shape
        files: Mapping[str | bytes, object] = {
            **META,
            "data_clinical_patient.txt": patients(rows, extra, spellings=spellings),
            "data_clinical_sample.txt": samples(rows),
        }
        study = make_study(files)
        reader = Confinement.of(study.parent)
        options = ImportOptions(
            dataset="m", reader=reader, limits=ImportLimits(), at="2026-01-01T00:00:00Z"
        )
        source = reader.confine(study)
        importer: Any = importlib.import_module("aibi.packs.onco").PACK.importer
        return MEASURES[measure](lambda: importer.import_source(source, options))

    return held


@pytest.mark.parametrize(("measure", "shape"), SIZES, ids=lambda key: key)
def test_a_read_retains_nothing_that_grows_with_the_file(measure: str, shape: str) -> None:
    _grown(_read(measure), measure, SIZES[(measure, shape)])


@pytest.mark.measurement
@pytest.mark.parametrize(("measure", "shape"), HEAVY, ids=lambda key: key)
def test_a_read_retains_nothing_that_grows_with_a_large_file(measure: str, shape: str) -> None:
    _grown(_read(measure), measure, HEAVY[(measure, shape)])


@pytest.mark.parametrize(("measure", "shape"), IMPORTED, ids=lambda key: key)
def test_an_import_retains_nothing_that_grows_with_the_study(
    make_study: MakeStudy, measure: str, shape: str
) -> None:
    _grown(_imported(make_study, measure), measure, IMPORTED[(measure, shape)])


@pytest.mark.measurement
@pytest.mark.parametrize(("measure", "shape"), HEAVY, ids=lambda key: key)
def test_an_import_retains_nothing_that_grows_with_a_large_study(
    make_study: MakeStudy, measure: str, shape: str
) -> None:
    _grown(_imported(make_study, measure), measure, HEAVY[(measure, shape)])


# --- The MAF and the case lists (M4.2b-1b, D444) -------------------------------------------------

MAF_COLUMNS = [
    "Hugo_Symbol", "Entrez_Gene_Id", "Tumor_Sample_Barcode", "Variant_Classification",
    "HGVSp_Short", "Start_Position", "End_Position", "t_alt_count", "Chromosome", "NOTE",
]  # fmt: skip


def maf_file(rows: int, extra: int = 0, kind: str = "valid", samples: int = 100) -> bytes:
    """A MAF of ``rows`` rows over ``samples`` samples, a short distinct value in every column
    (``extra`` more of their own names): every row validated (``valid``), every row a skip row
    (``silent``), or every count a token the core cannot parse (``unparsed``, ``1_<i>``)."""
    names = [*MAF_COLUMNS, *(f"X_{k}" for k in range(extra))]
    out = ["#version 2.4\n", "\t".join(names) + "\n"]
    classification = "Silent" if kind == "silent" else "Missense_Mutation"
    for i in range(rows):
        count = f"1_{i}" if kind == "unparsed" else str(i)
        row = [
            f"G{i}", str(i + 1), f"S{i % samples}", classification, f"p.R{i}H", str(i + 1),
            str(i + 1), count, str(i % 22 + 1), f"n{i}", *(f"x{i}" for _ in range(extra)),
        ]  # fmt: skip
        out.append("\t".join(row) + "\n")
    return "".join(out).encode()


def case_list_file(ids: int, suffix: str = "sequenced", study: str = "m") -> bytes:
    head = f"cancer_study_identifier: {study}\nstable_id: {study}_{suffix}\n"
    head += f"case_list_name: List {suffix}\ncase_list_description: Ids {suffix}\n"
    return (head + "case_list_ids: " + "\t".join(f"S{i}" for i in range(ids)) + "\n").encode()


MUTATION_META = (
    b"cancer_study_identifier: m\ngenetic_alteration_type: MUTATION_EXTENDED\ndatatype: MAF\n"
    b"stable_id: mutations\nshow_profile_in_analysis_tab: true\nprofile_name: p\n"
    b"profile_description: p\ndata_filename: data_mutations.txt\n"
)
MafShape = tuple[int, int, str]
MAF_SIZES: dict[tuple[str, str], list[MafShape]] = {
    ("blocks", "tall"): [(2_000, 0, "valid"), (20_000, 0, "valid")],
    ("blocks", "wide"): [(20, 100, "valid"), (20, 1_000, "valid")],
    ("blocks", "silent"): [(2_000, 0, "silent"), (20_000, 0, "silent")],
    ("blocks", "unparsed"): [(2_000, 0, "unparsed"), (20_000, 0, "unparsed")],
    ("bytes", "tall"): [(200, 0, "valid"), (2_000, 0, "valid")],
}
"""The MAF reader's shapes (review r2, M7): rows, columns, skip rows and unparseable cells."""
StudyShape = tuple[int, int, int]
"""A study's clinical samples, the ids of its one ``_sequenced`` list, and its further lists."""
STUDY_SIZES: dict[tuple[str, str], list[StudyShape]] = {
    ("blocks", "samples"): [(300, 100, 0), (3_000, 100, 0)],
    ("blocks", "ids"): [(25_000, 1_000, 0), (25_000, 25_000, 0)],
    ("bytes", "lists"): [(300, 100, 5), (300, 100, 200)],
    ("bytes", "ids"): [(2_000, 200, 0), (2_000, 2_000, 0)],
}
"""An import's shapes: the sample-id set behind a fixed MAF, SV file (D445), discrete CNA matrix
(D446) and gene panel matrix (D447), one list's ids, and many lists."""


SV_COLUMNS = [
    "Sample_Id", "SV_Status", "Site1_Hugo_Symbol", "Site1_Entrez_Gene_Id", "Site1_Position",
    "Site2_Hugo_Symbol", "Site2_Entrez_Gene_Id", "Site2_Position", "NCBI_Build", "Event_Info",
]  # fmt: skip
SV_META = (
    b"cancer_study_identifier: m\ngenetic_alteration_type: STRUCTURAL_VARIANT\ndatatype: SV\n"
    b"stable_id: structural_variants\nshow_profile_in_analysis_tab: true\nprofile_name: p\n"
    b"profile_description: p\ndata_filename: data_sv.txt\n"
)


def sv_file(rows: int, extra: int = 0, kind: str = "valid", samples: int = 100) -> bytes:
    """An SV file of ``rows`` rows over ``samples`` samples (M4.2b-4, D445), a short distinct value
    in every column (``extra`` more of their own names): every row valid (``valid``), or every
    position and Entrez id a token the core cannot parse (``unparsed``, ``1_<i>``), every row
    repeating the first's key (``repeated``: the reference's duplicate, kept)."""
    names = [*SV_COLUMNS, *(f"X_{k}" for k in range(extra))]
    out = ["\t".join(names) + "\n"]
    for i in range(rows):
        n = 0 if kind == "repeated" else i
        number = f"1_{n}" if kind == "unparsed" else str(n + 1)
        row = [
            f"S{n % samples}", ("SOMATIC", "GERMLINE")[n % 2], f"A{n}", number, number,
            f"B{n}", number, number, "GRCh37", f"e{n}", *(f"x{n}" for _ in range(extra)),
        ]  # fmt: skip
        out.append("\t".join(row) + "\n")
    return "".join(out).encode()


SV_SIZES: dict[tuple[str, str], list[MafShape]] = {
    ("blocks", "tall"): [(2_000, 0, "valid"), (20_000, 0, "valid")],
    ("blocks", "wide"): [(20, 100, "valid"), (20, 1_000, "valid")],
    ("blocks", "unparsed"): [(2_000, 0, "unparsed"), (20_000, 0, "unparsed")],
    ("blocks", "repeated"): [(2_000, 0, "repeated"), (20_000, 0, "repeated")],
    ("bytes", "tall"): [(200, 0, "valid"), (2_000, 0, "valid")],
}
"""The SV reader's shapes (D445): rows, columns, unparseable cells and repeated keys."""


CNA_META = (
    b"cancer_study_identifier: m\ngenetic_alteration_type: COPY_NUMBER_ALTERATION\n"
    b"datatype: DISCRETE\nstable_id: cna\nshow_profile_in_analysis_tab: true\nprofile_name: p\n"
    b"profile_description: p\ndata_filename: data_cna.txt\n"
)
CNA_TOKENS = ("-2", "-1.5", "0", "NA", "2", "-1", "1")


def cna_file(genes: int, samples: int = 100, kind: str = "mixed") -> bytes:
    """A discrete CNA matrix (M4.2b-3, D446) of ``genes`` rows over ``samples`` samples: every
    token in turn (``mixed``: calls, ``0`` and ``NA``, each sample's ``NA`` pattern its own, so as
    many groups as samples), every cell a call (``calls``: rows of calls), or every cell ``NA``
    (``na``: no group, no row)."""
    out = ["\t".join(["Hugo_Symbol", *(f"S{i}" for i in range(samples))]) + "\n"]
    for gene in range(genes):
        if kind == "calls":
            cells = ["2"] * samples
        elif kind == "na":
            cells = ["NA"] * samples
        else:
            cells = [CNA_TOKENS[(gene * 3 + i) % len(CNA_TOKENS)] for i in range(samples)]
        out.append("\t".join([f"G{gene}", *cells]) + "\n")
    return "".join(out).encode()


CNA_SIZES: dict[tuple[str, str], list[MafShape]] = {
    ("blocks", "tall"): [(200, 100, "mixed"), (2_000, 100, "mixed")],
    ("blocks", "wide"): [(20, 100, "mixed"), (20, 1_000, "mixed")],
    ("blocks", "calls"): [(200, 100, "calls"), (2_000, 100, "calls")],
    ("blocks", "na"): [(200, 100, "na"), (2_000, 100, "na")],
    ("bytes", "tall"): [(20, 100, "mixed"), (200, 100, "mixed")],
}
"""The discrete CNA reader's shapes (D446): genes, samples (the matrix's width, and with the mixed
tokens its groups), all calls (the rows it returns) and all ``NA`` (no coverage)."""


MATRIX_META = (
    b"cancer_study_identifier: m\ngenetic_alteration_type: GENE_PANEL_MATRIX\n"
    b"datatype: GENE_PANEL_MATRIX\ndata_filename: data_gene_panel_matrix.txt\n"
)
MATRIX_PROFILES = ("mutations", "cna", "structural_variants")


def matrix_file(rows: int, width: int = 3, kind: str = "panels", samples: int = 100) -> bytes:
    """A gene panel matrix (M4.2b-2a, D447) of ``rows`` rows (each a sample of its own, past
    ``samples`` the sample ids ``S<i>`` the reads are given) and ``width`` profile columns: a
    distinct panel a cell (``panels``) or every cell ``NA`` (``na``)."""
    names = ["SAMPLE_ID", *(MATRIX_PROFILES[k] if k < 3 else f"p{k}" for k in range(width))]
    out = ["\t".join(names) + "\n"]
    for i in range(rows):
        cells = ["NA" if kind == "na" else f"P{i}_{k}" for k in range(width)]
        out.append("\t".join([f"S{i}", *cells]) + "\n")
    return "".join(out).encode()


MATRIX_SIZES: dict[tuple[str, str], list[MafShape]] = {
    ("blocks", "tall"): [(2_000, 3, "panels"), (20_000, 3, "panels")],
    ("blocks", "wide"): [(200, 20, "panels"), (200, 200, "panels")],
    ("blocks", "na"): [(2_000, 3, "na"), (20_000, 3, "na")],
    ("bytes", "tall"): [(200, 3, "panels"), (2_000, 3, "panels")],
}
"""The gene panel matrix reader's shapes (D447): samples (its rows), profiles (its columns) and
all ``NA``."""


def _matrix_read(measure: str) -> Callable[[Shape], int]:
    def held(shape: Shape) -> int:
        from aibi.packs.onco import panels

        rows, width, kind = shape  # pyright: ignore[reportAssignmentType]
        data = matrix_file(int(rows), int(width), str(kind))
        samples = frozenset(f"S{i}" for i in range(int(rows)))
        names = data.split(b"\n", 1)[0].decode().split("\t")[1:]
        found = panels.Profiles(frozenset(names), frozenset(), False)
        limits = ImportLimits()
        return MEASURES[measure](
            lambda: panels.read(data, "g.txt", samples, limits, found=found, sequenced=samples)
        )

    return held


def _cna_read(measure: str) -> Callable[[Shape], int]:
    def held(shape: Shape) -> int:
        from aibi.packs.onco import cna

        genes, width, kind = shape  # pyright: ignore[reportAssignmentType]
        data = cna_file(int(genes), int(width), str(kind))
        samples = frozenset(f"S{i}" for i in range(int(width)))
        limits = ImportLimits()
        return MEASURES[measure](lambda: cna.read(data, "c.txt", samples, limits))

    return held


def _sv_read(measure: str) -> Callable[[Shape], int]:
    def held(shape: Shape) -> int:
        from aibi.packs.onco import structural

        rows, extra, kind = shape  # pyright: ignore[reportAssignmentType]
        data = sv_file(rows, extra, str(kind))
        samples = frozenset(f"S{i}" for i in range(100))
        fields = structural.StructuralFields(())
        limits = ImportLimits()
        return MEASURES[measure](lambda: structural.read(data, "v.txt", samples, fields, limits))

    return held


SITES_SIZES: dict[tuple[str, str], list[MafShape]] = {
    ("blocks", "tall"): [(2_000, 0, "valid"), (20_000, 0, "valid")],
    ("blocks", "wide"): [(20, 100, "valid"), (20, 1_000, "valid")],
    ("blocks", "refused"): [(2_000, 0, "refused"), (20_000, 0, "refused")],
    ("bytes", "tall"): [(200, 0, "valid"), (2_000, 0, "valid")],
}
"""The site pass's shapes (D452): events (two rows each), the columns it passes over, and a pass
refused at its last event (``TOO_MANY_CELLS``)."""


def _sites_read(measure: str) -> Callable[[Shape], int]:
    def held(shape: Shape) -> int:
        from aibi.packs.onco import structural, structural_sites

        rows, extra, kind = shape  # pyright: ignore[reportAssignmentType]
        data = sv_file(rows, extra)
        samples = frozenset(f"S{i}" for i in range(100))
        fields = structural.StructuralFields(())
        found = structural.read(data, "v.txt", samples, fields, ImportLimits())
        cells = 8 * rows - 1 if kind == "refused" else ImportLimits().import_cells
        limits = ImportLimits(import_cells=cells)
        return MEASURES[measure](lambda: structural_sites.read(found, limits))

    return held


def _maf_read(measure: str) -> Callable[[Shape], int]:
    def held(shape: Shape) -> int:
        from aibi.packs.onco import meta, mutation

        rows, extra, kind = shape  # pyright: ignore[reportAssignmentType]
        data = maf_file(rows, extra, str(kind))
        samples = frozenset(f"S{i}" for i in range(100))
        fields = meta.MutationFields(None, None, (), "GRCh37")
        limits = ImportLimits()
        return MEASURES[measure](lambda: mutation.read(data, "m.txt", samples, fields, limits))

    return held


def _maf_imported(make_study: MakeStudy, measure: str) -> Callable[[Shape], int]:
    def held(shape: Shape) -> int:
        clinical, ids, lists = shape  # pyright: ignore[reportAssignmentType]
        files: dict[str | bytes, object] = {
            **META,
            "data_clinical_patient.txt": patients(int(clinical)),
            "data_clinical_sample.txt": samples(int(clinical)),
            "meta_mutations.txt": MUTATION_META,
            "data_mutations.txt": maf_file(200),
            "meta_sv.txt": SV_META,
            "data_sv.txt": sv_file(200),
            "meta_cna.txt": CNA_META,
            "data_cna.txt": cna_file(50),
            "meta_gene_panel_matrix.txt": MATRIX_META,
            "data_gene_panel_matrix.txt": matrix_file(100),
            "case_lists": {
                "cases_sequenced.txt": case_list_file(int(ids)),
                "cases_cna.txt": case_list_file(int(ids), "cna"),
                **{f"cases_{k}.txt": case_list_file(50, f"l{k}") for k in range(int(lists))},
            },
        }
        study = make_study(files)
        importer: Any = importlib.import_module("aibi.packs.onco").PACK.importer

        def call() -> object:
            # The core's reader is made inside the call: it registers each entry it lists (its
            # identity check), which is the core's and is dropped with the reader, not the pack's.
            reader = Confinement.of(study.parent)
            options = ImportOptions(
                dataset="m", reader=reader, limits=ImportLimits(), at="2026-01-01T00:00:00Z"
            )
            return importer.import_source(reader.confine(study), options)

        return MEASURES[measure](call)

    return held


def _grown_from(held: Callable[[Shape], int], measure: str, shapes: list[Any]) -> None:
    held(shapes[0])  # a first call makes what the interpreter caches
    small, large = held(shapes[0]), held(shapes[1])
    assert large - small < GROWTH[measure], (measure, small, large)


@pytest.mark.parametrize(("measure", "shape"), MAF_SIZES, ids=lambda key: key)
def test_a_maf_read_retains_nothing_that_grows_with_the_file(measure: str, shape: str) -> None:
    _grown_from(_maf_read(measure), measure, MAF_SIZES[(measure, shape)])


@pytest.mark.parametrize(("measure", "shape"), SV_SIZES, ids=lambda key: key)
def test_an_sv_read_retains_nothing_that_grows_with_the_file(measure: str, shape: str) -> None:
    _grown_from(_sv_read(measure), measure, SV_SIZES[(measure, shape)])


@pytest.mark.parametrize(("measure", "shape"), SITES_SIZES, ids=lambda key: key)
def test_a_site_pass_retains_nothing_that_grows_with_the_file(measure: str, shape: str) -> None:
    _grown_from(_sites_read(measure), measure, SITES_SIZES[(measure, shape)])


@pytest.mark.parametrize(("measure", "shape"), CNA_SIZES, ids=lambda key: key)
def test_a_cna_read_retains_nothing_that_grows_with_the_file(measure: str, shape: str) -> None:
    _grown_from(_cna_read(measure), measure, CNA_SIZES[(measure, shape)])


@pytest.mark.parametrize(("measure", "shape"), MATRIX_SIZES, ids=lambda key: key)
def test_a_matrix_read_retains_nothing_that_grows_with_the_file(measure: str, shape: str) -> None:
    _grown_from(_matrix_read(measure), measure, MATRIX_SIZES[(measure, shape)])


@pytest.mark.parametrize(("measure", "shape"), STUDY_SIZES, ids=lambda key: key)
def test_an_import_with_a_maf_and_case_lists_retains_nothing_that_grows(
    make_study: MakeStudy, measure: str, shape: str
) -> None:
    _grown_from(_maf_imported(make_study, measure), measure, STUDY_SIZES[(measure, shape)])


# --- The marker scan: what of a file is reachable after each call -----------------------------

SCAN = Path(__file__).resolve().with_name("retention_scan.py")
SOURCE = Path(aibi.__file__).resolve().parents[1]
"""The ``src`` of the ``aibi`` this process imported: the scan's child imports the same tree."""
RUN = (
    "import runpy, sys; sys.path.insert(0, sys.argv[1]); sys.argv = sys.argv[2:]; "
    "runpy.run_path(sys.argv[0], run_name='__main__')"
)
"""A child's code that runs a script (``argv[2]``) with a tree's ``src`` (``argv[1]``) first on
its path: under ``-I`` the editable install would otherwise give the child the installed tree,
which a replay of D438's table, run against a copy, is not."""
PINS = Path(__file__).resolve().with_name("retention_pins.py")
TABLE = Path(__file__).resolve().parent / "retention_mutants" / "table.py"
OUTCOMES = [
    "ok", "ok", "ok", "ok", "EXCEL_DATE", "MISSING_FORM", "TYPE_OF_CANCER", "ok", "ok",
    "UNKNOWN_SAMPLE", "UNKNOWN_SAMPLE",
]  # fmt: skip
"""The scan's eleven calls: two imports, two reads, an import refused at its last patient row, a
read refused at its end, the validator (which refuses the dataset's edited ``type_of_cancer``),
the facet and the proposer, and from M4.2b-1b (D444) an import refused at its MAF's last row and
one refused at its case list's last id (each study has a MAF and a case list)."""


def test_nothing_of_a_file_is_reachable_after_any_call(scan: ModuleType) -> None:
    """The class: in a fresh interpreter, no holder the walk reads holds a value of any of nine
    calls, after any of them (the module's docstring has the design): one walk after each call,
    each seeing the canary, and the pack the one this process imported."""
    ran = subprocess.run(
        [sys.executable, "-I", "-c", RUN, str(SOURCE), str(SCAN)],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert ran.returncode == 0, ran.stderr[-2000:]
    report = scan.report_of(ran.stdout)
    assert report["pid"] != os.getpid()  # another process, whatever the test does
    assert report["fresh_start"] is True  # one that had not loaded the pack
    assert Path(report["pack"]) == PACK  # the pack of this tree
    assert report["outcomes"] == OUTCOMES  # every call did what the scan means it to
    assert report["walks"] == len(OUTCOMES)  # a walk after each call
    assert report["canary_seen"] is True  # and each walk sees a str key of a dict in this heap
    assert report["hits"] == []
    assert report["stores_ignored"] is True  # the walk skips the state guards' stores
    # the snapshot holds the pack's state and the core's classes: about 57,800 nodes whole, and
    # about 20,000 when it enters no instance (mutant D5), which the bound must lie between; the
    # core's growth moved the second from 19,864 to 20,034, past the bound that stood at 20,000
    assert report["nodes"] > 30_000
    assert report["rejects"] == []  # the allow-list, before the first call and after each
    assert report["differences"] == []  # each snapshot after a call, against the first


STATE_PINS = Path(__file__).resolve().with_name("retention_state_pins.py")


@pytest.fixture(scope="module")
def state_pins() -> Mapping[str, Any]:
    """``retention_state_pins.py``'s report, from a fresh interpreter with this tree's ``src``
    first (it imports the pack, and a replay's copy of it)."""
    ran = subprocess.run(
        [sys.executable, "-I", "-c", RUN, str(SOURCE), str(STATE_PINS)],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert ran.returncode == 0, ran.stderr[-2000:]
    found = json.loads(ran.stdout.strip().splitlines()[-1])
    assert isinstance(found, dict)
    assert found["fresh_start"] is True
    return found


def test_the_allow_list_admits_the_clean_pack_by_its_rules(
    state_pins: Mapping[str, Any], scan: ModuleType
) -> None:
    """``retention_state.RULES``: the allow-list refuses nothing of the clean pack (its false
    positives are 0, after the representation probes too), each rule admits something of the
    pack or of PR A's frozen module, and each member of the stop set, which applies inside a
    foreign holder alone, is met there (none is there for nothing)."""
    clean = state_pins["clean"]
    assert clean["rejects"] == []
    assert state_pins["representation"]["rejects"] == []
    assert clean["frozen rejects"] == []
    assert set(clean["admitted"]) | set(clean["frozen admitted"]) == set(clean["rules"])
    assert len(clean["rules"]) == len(set(clean["rules"])) == 26
    assert set(clean["stopped"]) == set(clean["stop set"])
    assert clean["exempt"] == 9  # the ninth from M4.3-1: the leaf kind (D455)


def test_the_allow_list_refuses_each_way_a_module_holds_state(
    state_pins: Mapping[str, Any],
) -> None:
    """PR A's run-time deny-list's cases (``STATES``), each a module of the pack's, and what that
    deny-list let through (a ``SimpleNamespace``, an underscored class attribute, a dunder of
    the module's own, a ``__slotnames__`` that is not ``copyreg``'s) and review round 1's (a
    module made as an attribute bag, a NamedTuple's default, a plain class's ``_fields``, a
    ``__hash__`` closing over a counter, a dataclass field's factory, a module dict's key, a
    function that says another module or is made with globals of its own, a stateful bound
    method met first in an alias's metadata): the allow-list refuses each (a ``nonlocal``
    counter holds an admitted ``int``: ``banned`` refuses it)."""
    states = state_pins["clean"]["states"]
    assert len(states) == 35
    assert [case for case, refused in states.items() if not refused] == []


def test_the_snapshot_reads_content_not_representation(state_pins: Mapping[str, Any]) -> None:
    """A third party's ``vars()``, ``inspect.signature``, ``typing.get_type_hints``, ``copy``,
    ``deepcopy`` and ``pickle`` (each the first on a class of its own, a class with
    ``__slots__`` among them) and an ``isinstance`` against an ABC of the pack's (which writes
    its cache), all between two snapshots taken before any allow-list pass, change no digest."""
    representation = state_pins["representation"]
    assert len(representation["probes"]) == 12
    assert representation["differences"] == 0


def test_the_state_guards_after_every_call_compare_with_the_first(
    state_pins: Mapping[str, Any],
) -> None:
    """``retention_state.Guard`` through ``drive``, the scan's own loop: a state set by the first
    call, kept by the second and reset by the third is found by both guards after the first
    two calls and not after the third (a snapshot after the last call alone, or one compared
    with the one before it, finds otherwise)."""
    assert state_pins["order"] == {
        "outcomes": ["ok", "ok", "ok"], "allow after": [1, 2], "snapshot after": [1, 2],
    }  # fmt: skip


def test_the_snapshot_sees_a_change_through_each_holder(state_pins: Mapping[str, Any]) -> None:
    """``ROUTES``: a value changed through each holder the snapshot enters, a core class and a
    core function the pack imports among them, changes a digest; and a snapshot holds digests
    alone (no path or digest holds a value's text or a key's)."""
    routes = state_pins["routes"]
    assert len(routes) == 17
    assert [route for route, seen in routes.items() if not seen] == []
    assert state_pins["digests"] == {"nodes": state_pins["digests"]["nodes"], "holding": 0,
                                     "digests": True}  # fmt: skip


def test_the_state_guards_hold_every_container_by_every_mutator_in_every_holder(
    state_pins: Mapping[str, Any],
) -> None:
    """The brute force: 10 mutable containers by their 24 mutating bound methods, bound in each
    of 7 holders (an attribute of the exempt importer among them, and ``Counter.update``, a bound
    method of a Python class): 168 cells, each refused by the allow-list and each method's call
    seen by the snapshot."""
    brute = state_pins["brute"]
    assert (brute["cells"], brute["mutations"], brute["methods"]) == (168, 168, 24)
    assert brute["containers"] == sorted(
        {"list", "dict", "set", "deque", "bytearray", "array", "namespace", "ordereddict"}
        | {"defaultdict", "counter"}
    )
    assert brute["holders"] == sorted(
        {"module", "class", "default", "kwdefault", "cell", "tuple", "exempt"}
    )
    assert (brute["allow missed"], brute["snapshot missed"]) == ([], [])


def test_every_rule_looks_into_what_it_admits_or_is_a_named_leaf(scan: ModuleType) -> None:
    """``retention_state.RULES``: each rule says what of an object it admits is judged in turn,
    or it is one of ``LEAVES``, each with why what it admits holds nothing a call writes; a rule
    added without either fails here."""
    state = scan.state_guards()
    leaves = {rule.name for rule in state.RULES if not rule.reads}
    assert leaves == set(state.LEAVES)
    assert all(state.LEAVES.values())
    assert all(rule.admits and rule.reason for rule in state.RULES)


def test_each_rule_refuses_what_lies_just_outside_it(state_pins: Mapping[str, Any]) -> None:
    """``retention_state_pins.RULE_TWINS``: for every rule of ``RULES``, its admission and each
    leg of what it reads (``Rule.reads``), objects just outside it (a str subclass, a module the
    pack made and registered, a model not frozen, a private dict holding a list, a static
    method's own dict, a builtin bound to a module made, a partial's ``__call__`` in an alias, a
    class's ``_abc_impl``...): every leg has a twin, and each twin is refused where it is, and
    nothing else of its module."""
    twins = state_pins["rule twins"]
    legs = state_pins["clean"]["legs"]
    assert {rule: sorted(found) for rule, found in twins.items()} == {
        rule: sorted(named) for rule, named in legs.items()
    }
    assert all(cases for found in twins.values() for cases in found.values())
    assert sum(len(cases) for found in twins.values() for cases in found.values()) == TWIN_COUNT
    wrong = {
        f"{rule}: {leg}: {case}"
        for rule, found in twins.items()
        for leg, cases in found.items()
        for case, counts in cases.items()
        if not counts["hit"] or counts["other"]
    }
    assert wrong == set()


def test_the_stop_set_is_looked_through_for_the_pack_s_objects(
    state_pins: Mapping[str, Any],
) -> None:
    """Each member of the stop set holding a stateful object of the pack's, in each foreign
    holder (an alias's metadata, a foreign frozen model's private dict, the exempt
    ``_ADAPTER``): each refused (``SkipJsonSchema`` holds nothing, and is named so)."""
    through = state_pins["stop through"]
    assert set(through["found"]) | set(through["empty"]) == set(state_pins["clean"]["stop set"])
    assert all(len(holders) == 3 for holders in through["found"].values())
    missed = [f"{m} in {h}" for m, hs in through["found"].items() for h, n in hs.items() if not n]
    assert missed == []


def test_the_snapshot_sees_each_leaf_replaced_by_one_of_its_size(
    state_pins: Mapping[str, Any],
) -> None:
    """Each leaf the snapshot reads (every atom type, each buffer and stream, a set's atom, a
    dict's key that is not a str, a str, list and dict subclass's own dict) in each of 7
    holders, replaced in place or anew by one of the same size, length and type, and a class's
    ``__slotnames__`` that is not ``copyreg``'s changed in place: the snapshot sees each."""
    assert state_pins["leaves"] == {"cases": 120, "missed": []}


def test_each_kind_of_module_is_refused_or_entered(state_pins: Mapping[str, Any]) -> None:
    """``retention_state_pins.MODULE_KINDS``: a module the pack made (not registered, registered
    under a foreign name or under the pack's own prefix, a module subclass's instance) is refused
    and a value a call sets on it seen; a core module's and a root's are seen; a library
    module's alone are neither (D438 names them unheld, another library's state)."""
    kinds = state_pins["module kinds"]
    assert len(kinds) == 10
    assert {kind: found["found"] for kind, found in kinds.items()} == {
        kind: found["expected"] for kind, found in kinds.items()
    }
    assert [kind for kind, found in kinds.items() if found["found"] == [False, False]] == [
        "a library module"
    ]


def test_no_reader_of_a_walked_object_runs_its_code(state_pins: Mapping[str, Any]) -> None:
    """``retention_state_pins.READERS``: every reader of a walked object's attributes in
    ``retention_state`` is covered, by a twin that sets what it reads to a hostile subclass of the
    type it reads it as (a function's defaults, keyword defaults, closure, dict, annotations,
    names and doc, a code object's file name, a class's names, an unset ``_DataclassParams``, a
    planted model slot, an instance's dict, and each name read from a class's, a module's or a
    model's dict and a mappingproxy's dict), or by why no other type can be there: armed, through
    the allow-list and the snapshot, nothing of theirs runs, nothing raises, and each is refused
    under its subject (a code object's file name, which is never judged, holds nothing)."""
    hostile = state_pins["hostile readers"]
    assert set(hostile["readers"]) <= set(hostile["covered"])
    twins = [found for twins in hostile["found"].values() for found in twins.values()]
    assert len(twins) == 34
    assert [t for t in twins if t["ran"] or t["error"] or t["refused"] != t["subject"]] == []
    assert sum(not t["subject"] for t in twins) == 1


def test_a_reject_s_path_is_stable(state_pins: Mapping[str, Any]) -> None:
    """Typing objects and an instance whose attributes 3.12 keeps inline, each holding something
    refused: their rejects' paths are the same before and after a third party's ``vars()`` (an
    object's dict is materialised before its referents are read), so that the guard, which
    compares each pass's rejects with the ones it had before the first call, never reports one of
    those again after a call."""
    assert state_pins["stable"] == {"rejects": 3, "same": True}


def test_a_reject_names_no_value(state_pins: Mapping[str, Any]) -> None:
    """A reject of an instance of a class made at call time and named by random text, held under
    a key of random text: neither text is in its path or its kind (a class is named only where
    its name is the pack's source's or binds it in its module, else by a digest), and a key's
    label is a digest under the process's own key, never the bare digest a short key is
    brute-forced from."""
    assert state_pins["disclosure"] == {"rejects": 1, "holding": 0, "keyed": True}


TWIN_COUNT = 81
"""How many rule twins ``RULE_TWINS`` holds."""


TWINS_REFUSED = frozenset(
    {"ARMED", "RAN", "TFakeModel.model_config", "TFakeModel2.model_config", "T_CONTAINERS[0]"}
    | {"T_CONTAINERS[1]", "T_DC_HOSTILE.a", "T_DICT_PROP", "T_FAKE_DC", "T_FAKE_MODEL"}
    | {"T_FAKE_MODEL2", "T_META_INSTANCE", "T_METHOD.__self__", "T_SPOOF", "T_STR", "_K1"}
    | {"t_defaults.__kwdefaults__.b", "TFakeDataclass.__dataclass_params__"}
)
"""What of the twins no rule admits: every one but the classes, the functions, the fake
NamedTuple (harmless: its items are judged) and the frozen dataclass (whose hostile field is
refused); a fake ``__dataclass_params__`` is refused as class machinery not of its shape."""


def test_the_state_guards_run_no_code_of_what_they_judge(state_pins: Mapping[str, Any]) -> None:
    """One hostile twin for each predicate of the rules (``retention_state_pins.TWINS``), armed,
    through the allow-list and the snapshot: no twin's code runs, nothing raises, and each twin no
    rule admits is refused by its type (a spoofed ``__class__`` among them, which ``isinstance``
    would read)."""
    twins = state_pins["twins"]
    assert (twins["ran"], twins["error"]) == ([], None)
    assert twins["nodes"] > 0
    prefix = "aibi.packs.onco._pins_twins:"
    assert {path.removeprefix(prefix) for path in twins["rejects"]} == TWINS_REFUSED


@pytest.fixture(scope="module")
def pins() -> Mapping[str, Any]:
    """``retention_pins.py``'s report, from a child of its own (a heap without the suite's)."""
    ran = subprocess.run(
        [sys.executable, "-I", str(PINS)],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert ran.returncode == 0, ran.stderr[-2000:]
    found = json.loads(ran.stdout.strip().splitlines()[-1])
    assert isinstance(found, dict)
    return found


KILLED_BY_THE_MATRIX = frozenset(
    {"NB03", "NB05", "NB06", "NB16", "C11", "C11i", "C12", "C13", "C15", "C16", "C17", "C18"}
    | {"C40", "C41", "C42", "C43", "C44", "C45", "C46", "C46b", "C47", "C48", "C49", "C50"}
)
"""The mutants of D438's table that keep a whole marker in one of the matrix's holders."""


def test_the_walk_reads_a_form_as_a_class_of_holders_and_encodings(pins: Mapping[str, Any]) -> None:
    """``retention_pins.CELLS``: every holder the walk reads, each holding each form in each
    encoding it can (text, UTF-8, UTF-16 and UTF-32 of either order, code points), and each
    transform the walk undoes, is found by its own read; the mutants that keep a marker so are
    each a cell of it, named."""
    matrix = pins["matrix"]
    assert matrix["missing"] == []
    assert len(matrix["cells"]) >= 320
    named = matrix["named"]
    assert set(named) == KILLED_BY_THE_MATRIX
    assert [name for name, cells in named.items() if len(cells) != 3] == []


def test_the_walk_finds_each_route_and_nothing_once_it_is_released(
    pins: Mapping[str, Any],
) -> None:
    """``retention_pins.ROUTES``, ``FOLLOWED``, ``PARTS`` and ``NAMES``: each way an object holds a
    marker is found, with the chain that holds it, and so is a marker behind an instance of each
    type the walk follows alone (its ``PLAIN`` and its three sequences: every one has such a
    route, or is named in ``UNFOLLOWED`` with why none can be its alone), in each part of a code
    object the walk reads (``CODE_READ``: every one has a route) alone, in a code object nested in
    another, in a class's name alone and in its qualified name alone, and in the names of a class
    a metaclass made; without the dict keys, which
    ``gc.get_referents`` does not give for a dict of str keys, the routes that hold a marker as
    such a key alone are missed, and the walk with them finds those; and once everything is
    released, nothing is found."""
    routes = pins["routes"]
    assert routes["found"] == routes["routes"]
    assert len(routes["routes"]) == 42
    assert routes["followed without a route"] == 0
    assert routes["code parts without a route"] == []
    assert routes["default chained"] is True
    assert routes["missed without keys"] == sorted(
        {"a dict's key", "a default argument", "a closure cell", "a module's name"}
        | {"a defaultdict's key"}
    )
    assert routes["after release"] == 0


def test_the_walk_s_leaves_are_the_atoms_alone(scan: ModuleType) -> None:
    """``LEAVES``, the types whose objects the walk neither reads nor follows, are the five atoms
    that hold nothing (a float, a bool, ``None``, a complex, ``Ellipsis``): no type it reads or
    follows is one."""
    atoms = (float, bool, type(None), complex, type(...))
    assert frozenset(id(kind) for kind in atoms) == scan.LEAVES
    followed = (tuple, list, dict, str, bytes, bytearray, int, memoryview, range, slice, deque)
    assert not scan.LEAVES & ({id(kind) for kind in followed} | set(scan.PLAIN))


def test_a_walk_after_each_call_finds_what_a_later_call_drops(pins: Mapping[str, Any]) -> None:
    """NB04d's shape through the scan's own loop (``drive``): a value kept by one call and dropped
    by the next is found by the walk after the first call, and by no walk after the last."""
    assert pins["order"] == {"outcomes": ["ok", "ok", "ok"], "walk after each": [1], "one walk": 0}


@pytest.fixture(scope="module")
def handed(scan: ModuleType, tmp_path_factory: pytest.TempPathFactory) -> tuple[Any, Any]:
    """``retention_scan.handed``: the scan's calls, every entry point of the pack recording what
    it receives; the fields, and the entry points called."""
    found: tuple[Any, Any] = scan.handed(tmp_path_factory.mktemp("handed"))
    return found


def test_every_value_of_a_call_carries_its_marker(
    scan: ModuleType, handed: tuple[Any, Any]
) -> None:
    """``FIELDS``: each value each of the nine calls hands the pack, as the pack's entry points
    receive it (every argument but the operator's reader and limits: the study's files and every
    option of an import, the bytes, names and roles of a read, every field of a release handed to
    a hook and every leaf of a descriptor in it that differs from the import's own, a code handed
    to an ontology system), carries the call's marker, but for the vocabulary, numbers and
    absences the table names; a field added, a value that loses its marker, or a call site that
    hands a value of its own (a fixed dataset id, a renamed descriptor), fails here."""
    assert handed[0] == scan.FIELDS


def test_the_scan_drives_every_entry_point_of_the_pack(
    scan: ModuleType, handed: tuple[Any, Any]
) -> None:
    """``retention_scan.entry_points``, derived from ``Pack``'s fields and the protocols they name
    (not listed by hand): each entry point of the pack is driven by the scan's calls (``DRIVEN``)
    or excluded with why (``EXCLUDED``), never both, and every one ``DRIVEN`` names is called."""
    pack = importlib.import_module("aibi.packs.onco").PACK
    points = set(scan.entry_points(pack))
    assert points == scan.DRIVEN | set(scan.EXCLUDED)
    assert not scan.DRIVEN & set(scan.EXCLUDED)
    assert all(reason for reason in scan.EXCLUDED.values())
    assert handed[1] - {"clinical.read"} == scan.DRIVEN


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_marker_table_notices_a_value_that_lost_its_marker(tmp_path: Path) -> None:
    """S12 of D438's table, a builder mutant: the study meta's ``name`` written without its marker
    is the one field the check reports."""
    [s12] = [m for m in _load(TABLE, "retention_table").MUTANTS if m.name == "S12"]
    [edit] = s12.edits
    source = SCAN.read_text(encoding="utf-8")
    assert source.count(edit.anchor) == 1
    mutated = tmp_path / "retention_scan.py"
    mutated.write_text(source.replace(edit.anchor, edit.replacement), encoding="utf-8")
    places = tmp_path / "places"
    places.mkdir()
    found = _load(mutated, "retention_scan_s12").unmarked(places)
    clean = _load(SCAN, "retention_scan_clean").FIELDS
    assert {k: v for k, v in found.items() if clean.get(k) != v} == {
        "meta_study.txt: name": frozenset({"Name"})
    }


def _refusal(label: str) -> Any:
    """A function that raises, naming what the walk called."""

    def refuse(*_: object, **__: object) -> Any:
        raise RuntimeError(f"the walk called {label}")

    return refuse


def test_the_walk_runs_no_code_of_an_object_it_walks(pins: Mapping[str, Any]) -> None:
    """The walk runs no code of what it walks, in ``retention_pins.py``'s child. ``twins``: the
    matrix again, every holder and every part of it a generated twin, a subclass of the walked
    base type that overrides every callable or data descriptor of its base, under a metaclass
    generated so from ``type`` (but what makes a class), and every holder under a twin module and
    a twin dict, which a hit's chain names; armed for the walk, each records that it ran and
    raises, so that a swallowed raise is still seen: every cell is found, by its own read, and
    nothing ran. The generator checks itself first: every slot of each base overridden, one slot
    of each twin recording and raising, every part of every cell a twin. ``HOSTILE``: objects
    that raise on what a walk could reach besides (a metaclass's attribute lookup, a module named
    by a ``str`` subclass, a key that collides with ``__name__``, a class named by one), each
    found, every step of each chain a plain ``str``; and holders whose read raises
    ``ValueError`` (closed, released, never initialised) are passed by. Issue #140 found such an
    object in the suite's own heap (``tests/core/schema/test_guards.py``'s ``_Owned``, whose
    metaclass raises in ``__hash__``), which these hold the class of. What this does not hold:
    ``gc.collect()`` may run a finalizer, and the interpreter's own traverse of an object is the
    interpreter's."""
    twins = pins["twins"]
    assert (twins["bare slots"], twins["silent twins"], twins["untwinned"]) == ([], [], [])
    assert (twins["error"], twins["ran"], twins["missing"], twins["armed"]) == (None, [], [], True)
    assert twins["cells"] == len(pins["matrix"]["cells"])
    hostile = pins["hostile"]
    assert hostile["found"] == hostile["held"]
    assert len(hostile["held"]) == 21
    assert hostile["plain chains"] is True


def test_the_walk_refuses_a_sys_modules_that_is_not_a_dict(
    scan: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``sys.modules`` is read through ``dict.values``, which is safe for a dict alone: any other
    mapping fails the walk, saying so, before one of its methods runs."""

    class _Rebound(dict):  # type: ignore[type-arg]
        values = items = keys = __iter__ = _refusal("sys.modules")

    monkeypatch.setattr(sys, "modules", _Rebound(sys.modules))
    with pytest.raises(RuntimeError, match=r"sys\.modules is a _Rebound, not a dict"):
        scan.reachable([scan.Marker.new()])


def test_the_walk_asks_no_module_but_asyncio_for_its_referents(
    scan: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The exception of issue #140 is as narrow as it says, on every interpreter: the ``_asyncio``
    module is walked through its dict alone, and every other module in ``sys.modules`` through
    ``gc.get_referents``, as before. A spy on ``gc.get_referents`` raises if it is asked for the
    ``_asyncio`` module, so that a regression fails here at once, and never hands the module's
    dead objects to this process (where, on CPython before 3.12.6, it would hang at exit)."""
    import _asyncio

    real = gc.get_referents

    def spy(*objects: object) -> list[object]:
        assert not any(o is _asyncio for o in objects), (
            "the walk asked the _asyncio module for its referents (issue #140)"
        )
        return real(*objects)

    monkeypatch.setattr(gc, "get_referents", spy)
    assert scan._referents(_asyncio) == [vars(_asyncio)]
    for name, module in list(sys.modules.items()):
        if isinstance(module, ModuleType) and module is not _asyncio:
            assert scan._referents(module) == real(module), name


def test_the_walk_survives_a_process_that_has_awaited_a_future() -> None:
    """Issue #140: on CPython before 3.12.6 (3.12.3 to 3.12.5 checked) the ``_asyncio`` module's
    traverse hands out the dead objects of its free list of ``FutureIter``, and a walk of the heap
    in a process that has awaited a future (the suite's ``asyncio`` tests) hangs or faults. The
    walk runs in a child that has, and must end; the child dumps its traceback and exits after 20
    s, so that a hang fails in 20 s and the failure names issue #140 and the interpreter (the dump
    proves only a hang: it is in finalization, with no Python frame)."""
    code = (
        "import faulthandler\n"
        "faulthandler.dump_traceback_later(20, exit=True)\n"
        "import asyncio, importlib.util, sys\n"
        "spec = importlib.util.spec_from_file_location('retention_scan', sys.argv[1])\n"
        "scan = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(scan)\n"
        "async def main():\n"
        "    loop = asyncio.get_running_loop()\n"
        "    for _ in range(3):\n"
        "        future = loop.create_future()\n"
        "        loop.call_soon(future.set_result, 1)\n"
        "        await future\n"
        "asyncio.run(main())\n"
        "assert scan.reachable([scan.Marker.new()]) == []\n"
        "asyncio.run(main())\n"
        "print('walked')\n"
    )
    ran = subprocess.run(
        [sys.executable, "-I", "-c", code, str(SCAN)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert ran.returncode == 0, f"issue #140 on CPython {sys.version}: {ran.stderr[-2000:]}"
    assert ran.stdout.strip() == "walked"
