"""Every whole served surface of a dataset, for the class tests of a table withheld under *k*
(SPEC D451, D452, D453): the core's queue class test (``tests/core/catalog/test_withheld_notes.
py``, the domain job's grid) and the site table's (``tests/packs/onco/siteclass``). A library, as
``tests.core.catalog.world`` is; it loads no pack.

``surfaces`` serves ``describe_dataset`` and its page, ``search_catalog`` and its page,
``describe_column`` and ``read_resource`` of every descriptor, the whole ``curation_queue`` and
``list_analyses`` under a floor, masked of the dataset's name, hashes and times, so that two
datasets the same rows would serve alike compare equal; ``split`` counts the surfaces that serve
two members of a group differently.
"""

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from aibi.core.schema.descriptors import ColumnDescriptor
from aibi.core.schema.pack_api import PackRegistry
from aibi.core.store.store import Store


def mask(found: str, dataset: str) -> str:
    """``found`` without the dataset's name, its hashes and its times."""
    found = found.replace(dataset, "<ds>")
    found = re.sub(r"[0-9a-f]{64}", "<h>", found)
    return re.sub(r"\d{4}-\d\d-\d\dT[0-9:.]+(Z|\+00:00)", "<at>", found)


def surfaces(
    store: Store,
    registry: PackRegistry | None,
    dataset: str,
    k: int | None,
    release: int | Literal["draft"] | None = None,
) -> dict[str, str]:
    """Every whole served surface of the dataset under the floor ``k``, masked of its name, its
    hashes and its times: of its latest published release, or of the label ``release``, which
    every tool that takes a release is given (the catalogue's search and its page serve the
    latest alone), or of the open session's ``draft``, which has no queue."""
    pinned: dict[str, Any] = {} if release is None else {"release": release}
    from aibi.core.api.page import catalogue_page, dataset_page
    from aibi.core.catalog.service import Catalog
    from aibi.core.schema.catalog import (
        DescribeColumn,
        DescribeDataset,
        ListAnalyses,
        QueueRequest,
        SearchCatalog,
    )

    catalog = Catalog(store, floor=k, registry=registry)
    out: dict[str, Any] = {}
    described = catalog.describe_dataset(
        DescribeDataset.model_validate({"dataset": dataset, "columns_limit": 500, **pinned})
    )
    out["describe_dataset"] = described.model_dump(mode="json")
    out["dataset_page"] = dataset_page("", described, 0).decode()
    hits = catalog.search_catalog(SearchCatalog.model_validate({"text": dataset}))
    out["search_catalog"] = hits.model_dump(mode="json")
    out["catalogue_page"] = catalogue_page("", hits, 0).decode()
    if release is None:
        latest = store.latest(dataset)
        assert latest is not None
        label, manifest = latest.label, latest.manifest
    else:
        label, manifest = release, store.resolve(dataset, release).manifest
    for descriptor in store.descriptors(manifest):
        if isinstance(descriptor, ColumnDescriptor):
            column = DescribeColumn.model_validate(
                {"dataset": dataset, "column": descriptor.id, **pinned}
            )
            out["column " + descriptor.id] = catalog.describe_column(column).model_dump(mode="json")
        resource = f"aibi://dataset/{dataset}@{label}/{descriptor.id}"
        out["resource " + descriptor.id] = catalog.read_resource(resource)
    if release != "draft":
        queue = catalog.curation_queue(QueueRequest.model_validate({"dataset": dataset, **pinned}))
        out["curation_queue"] = json.loads(queue.model_dump_json())
    listed = catalog.list_analyses(ListAnalyses.model_validate({"dataset": dataset, **pinned}))
    out["list_analyses"] = listed.model_dump(mode="json")
    return {key: mask(json.dumps(value, sort_keys=True), dataset) for key, value in out.items()}


def split(
    groups: Sequence[Sequence[str]], served: Mapping[str, Mapping[str, str]]
) -> dict[str, int]:
    """The surfaces that serve two worlds of a group differently, with how often."""
    broken: dict[str, int] = {}
    for group in groups:
        first = served[group[0]]
        for other in group[1:]:
            for key in set(first) | set(served[other]):
                if first.get(key) != served[other].get(key):
                    broken[key] = broken.get(key, 0) + 1
    return broken


__all__ = ["mask", "split", "surfaces"]
