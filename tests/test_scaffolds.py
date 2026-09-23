from copy import deepcopy

import pytest

from icrh.canonical import ContractRefusal, bounded_json, identity_digest
from icrh.contracts import validate_profile
from icrh.scaffolds import scaffold_spec, validate_scaffold, workload_catalog

from .conftest import ROOT


SCAFFOLDS = ["icrh.calibrated-balance.v1", "icrh.circle-reconciliation.v1", "icrh.candidate-evidence-binding.v1"]


@pytest.mark.parametrize("workload_id", SCAFFOLDS)
def test_scaffold_is_metadata_only_and_cannot_be_used_as_a_profile(workload_id):
    spec = scaffold_spec(workload_id)
    assert validate_scaffold(spec) == spec
    assert spec["status"] == "NOT_IMPLEMENTED"
    assert spec["profile_available"] is False
    assert spec["blocking_requirements"]
    assert spec["authority_limits"]["canonical_admission"] == "not_performed"
    with pytest.raises(ContractRefusal):
        validate_profile(spec)


@pytest.mark.parametrize("mutation", [
    lambda value: value.update(status="IMPLEMENTED"),
    lambda value: value.update(profile_available=True),
    lambda value: value.update(profile_available=0),
    lambda value: value.update(blocking_requirements=[]),
    lambda value: value.update(command="python arbitrary.py"),
    lambda value: value["authority_limits"].update(canonical_admission="performed"),
    lambda value: value["source_references"][0].update(revision="main"),
])
def test_resealed_spec_cannot_change_maturity_authority_or_sources(mutation):
    spec = scaffold_spec(SCAFFOLDS[0])
    mutation(spec)
    spec["scaffold_id"] = identity_digest(spec["schema"], spec, "scaffold_id")
    with pytest.raises(ContractRefusal):
        validate_scaffold(spec)


@pytest.mark.parametrize("value", [None, [], {}, 7, "arbitrary.module", "icrh.telemetry-to-state.v1"])
def test_unknown_or_implemented_ids_do_not_resolve_as_scaffolds(value):
    with pytest.raises(ContractRefusal):
        scaffold_spec(value)


def test_catalog_profiles_are_present_and_validated_by_the_compiled_engine():
    catalog = workload_catalog()
    files = {"icrh.telemetry-to-state.v1": "telemetry-to-state.v1.json", "icrh.telemetry-reconciled.v1": "telemetry-reconciled.v1.json",
             "icrh.calibrated-observable-telemetry.v1": "calibrated-observable-telemetry.v1.json",
             "icrh.identified-budgeted-observation.v1": "identified-budgeted-observation.v1.json",
             "icrh.calibrated-window-to-state.v1": "calibrated-window-to-state.v1.json",
             "icrh.schematic-assessment.v1": "schematic-assessment.v1.json", "icrh.numerical-heat.v1": "numerical-heat.v1.json"}
    from icrh.integrated_profiles import PINS
    files.update({"icrh." + kind + ".v1": kind + ".v1.json" for kind in PINS})
    from icrh.stream_profiles import KINDS
    files.update({"icrh." + kind + ".v1": kind + ".v1.json" for kind in KINDS})
    from icrh.geodesic_profiles import PINS as GEODESIC_PINS
    files.update({"icrh." + kind + ".v1": kind + ".v1.json" for kind in GEODESIC_PINS})
    for item in catalog["profiles"]:
        profile = bounded_json((ROOT / "profiles" / files[item["profile_id"]]).read_bytes())
        assert validate_profile(profile)["profile_id"] == item["profile_id"]
    assert len(catalog["scaffolds"]) == 3
    assert len(catalog["deferred_research"]) == 3
    assert catalog["claim_scope"] == "package-capability-metadata-only"
    assert catalog["validation_suites"][0]["profile_available"] is False


def test_catalog_and_spec_are_detached_copies():
    first = workload_catalog()
    saved = deepcopy(first)
    first["scaffolds"][0]["owners"].append("injected")
    first["authority_limits"]["execution"] = "performed"
    assert workload_catalog() == saved


def test_committed_scaffolds_match_compiled_specifications():
    for workload_id in SCAFFOLDS:
        name = workload_id.removeprefix("icrh.") + ".json"
        spec = bounded_json((ROOT / "scaffolds" / name).read_bytes())
        assert validate_scaffold(spec) == scaffold_spec(workload_id)
