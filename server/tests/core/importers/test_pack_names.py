"""A pack's importer that names its tables from the source keeps their ids by what they were read
from (SPEC §5.1, D238): ``Previous`` with ``kept_ids`` and ``normalise_names``, for a pack of
orchard plots, two tables of which are laid out on one source."""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import JsonValue, TypeAdapter

import aibi
from aibi.core.importers.errors import ImportRefused
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.ids import Rows, kept_ids, normalise_names
from aibi.core.schema.pack_api import (
    ConfinedPath,
    ImportOptions,
    ImportResult,
    Pack,
    PackManifest,
    PackRegistry,
)
from aibi.core.store.blobs import digest_of
from aibi.core.store.build import Layout
from aibi.core.store.sources import TypedSource, encode

Lifecycle = Any
Roots = Any
Plot = tuple[str, str]
"""A plot's name and what its rows hold."""

_DESCRIPTOR: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)


class PlotImporter:
    """Reads ``[name, crop]`` of each plot. A plot's trees are one source, and two tables: one of
    the plot's name, and one of its grafts, which every plot names alike."""

    def import_source(self, source: ConfinedPath, options: ImportOptions) -> ImportResult:
        plots = json.loads(options.reader.read(source, options.limits.import_bytes))
        entry = {"status": "imported", "by": "importer:orchard@1.0.0", "at": options.at}

        def declared(kind: str, id: str, label: str, fields: dict[str, JsonValue]) -> Descriptor:
            curation = {"/label": {**entry, "inferred": label}}
            curation |= {f"/fields/{name}": entry for name in fields}
            written = {"kind": kind, "id": id, "version": 1, "label": label or id}
            return _DESCRIPTOR.validate_python({**written, "fields": fields, "curation": curation})

        sources: dict[str, TypedSource] = {}
        labels: list[str] = []
        read: list[str] = []
        for number, (name, crop) in enumerate(plots):
            rows = tuple((f"t{n}", crop) for n in range(1, 25))
            sources[f"plot_{number}"] = TypedSource(("Tree No", "Crop"), rows)
            labels += [name, "Grafts"]
            read += [f"plot_{number}"] * 2

        def read_from(index: int) -> Rows:
            source = sources[read[index]]
            return Rows("rows", digest_of(encode(source)), source.columns)

        kept = None
        if (previous := options.previous) is not None:
            kept = kept_ids(labels, previous.tables, previous.rows, read_from)
        ids = normalise_names(labels, "table", kept=kept)
        descriptors = [
            declared("dataset", "dataset", "Orchard", {"name": "Orchard", "packs": ["orchard"]})
        ]
        layouts: dict[str, Layout] = {}
        for table, label, held in zip(ids, labels, read, strict=True):
            names = sources[held].columns
            descriptors.append(declared("table", table, label, {"role": "entity"}))
            columns = normalise_names(names, "column")
            layouts[table] = Layout(held, tuple(zip(columns, names, strict=True)))
            for column, name in zip(columns, names, strict=True):
                fields: dict[str, JsonValue] = {"datatype": "string"}
                descriptors.append(declared("column", f"{table}.{column}", name, fields))
        return ImportResult(sources, layouts, descriptors)


_PACK = Pack(
    manifest=PackManifest(
        id="orchard", version="1.0.0", results_version=1, requires_core=">=0.0.1"
    ),
    importer=PlotImporter(),
)


def test_a_pack_s_tables_of_one_name_keep_the_ids_of_what_they_were_read_from(
    lifecycle: Lifecycle, roots: Roots
) -> None:
    registry = PackRegistry([_PACK], core_version=aibi.__version__)

    def write(name: str, *plots: Plot) -> Path:
        path: Path = roots.write(name, json.dumps(plots).encode())
        return path

    def crops(manifest: str) -> dict[str, str]:
        loaded = lifecycle.store.load(manifest).tables
        return {name: str(table.rows[0]["crop"].value) for name, table in loaded.items()}

    first = write("1.json", ("Plot", "apple"), ("Plot", "pear"))
    released = lifecycle.import_(first, registry=registry, pack="orchard").manifest
    before = {"plot": "apple", "grafts": "apple", "plot_2": "pear", "grafts_2": "pear"}
    assert crops(released) == before
    with pytest.raises(ImportRefused) as refused:
        lifecycle.reimport(first, registry=registry, pack="orchard")
    assert [refusal.code for refusal in refused.value.refusals] == ["NO_CHANGE"]
    # One put before them, and the two exchanged: each stays with its rows.
    second = write("2.json", ("Plot", "plum"), ("Plot", "pear"), ("Plot", "apple"))
    after = lifecycle.reimport(second, registry=registry, pack="orchard").manifest
    assert crops(after) == {**before, "plot_3": "plum", "grafts_3": "plum"}
