"""The calibrated profile is compiled, bounded and non-executable."""

from copy import deepcopy

import pytest

from icrh.calibrated_profile import PROFILE_ID, profile_spec
from icrh.canonical import ContractRefusal, bounded_json
from icrh.contracts import validate_profile

from .conftest import ROOT


def test_calibrated_profile_matches_reviewed_specification():
    profile = bounded_json((ROOT / "profiles/calibrated-observable-telemetry.v1.json").read_bytes())
    assert validate_profile(profile) == profile_spec()
    assert profile["profile_id"] == PROFILE_ID
    assert len(profile["ordered_steps"]) == 7
    assert profile["required_runtime_roles"][-1] == "set"


@pytest.mark.parametrize("mutate", [
    lambda item: item.update(engine_id="arbitrary.module"),
    lambda item: item["runtime_requirements"]["oit"].update(revision="a" * 40),
    lambda item: item["ordered_steps"].reverse(),
    lambda item: item["limits"].update(max_steps=8),
    lambda item: item["required_checks"].remove("observability-gate"),
    lambda item: item.update(claim_scope="physical-truth-established"),
])
def test_calibrated_profile_cannot_relax_pins_or_authority(mutate):
    profile = deepcopy(profile_spec())
    mutate(profile)
    with pytest.raises(ContractRefusal):
        validate_profile(profile)
