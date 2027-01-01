"""What names each descriptor of a study that the oncology pack imports, held to what a change says
that takes it out (SPEC D487; ``tests/core/store/test_named_by.py`` has the oracle)."""

from typing import Any

from tests.core.store.test_named_by import agrees
from tests.packs.onco.test_sv_coverage_oracle import study_files, write

from aibi.core.schema.pack_api import PackRegistry
from aibi.core.store import sessions


def test_what_names_a_descriptor_of_a_study_is_what_its_removal_is_refused_at(
    world: Any, registry: PackRegistry
) -> None:
    world.publish("study", write(world, "study", study_files()), registry, pack="onco")
    opened = sessions.open_session(world.store, "study", "operator:ada")
    linked = (
        "mutations.tumor_sample_barcode",
        "samples.patient_id",
        "structural_variant_sites.sample_id",
    )
    assert agrees(world.store, "study", opened, registry) == {
        f"rel:{one}": [f"cov:{one}"] for one in linked
    }
