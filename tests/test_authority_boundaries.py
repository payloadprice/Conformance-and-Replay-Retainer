"""Resealed provider artifacts cannot upgrade the pinned authority boundary."""

from copy import deepcopy

import pytest

from icrh.canonical import ContractRefusal, canonical, content_digest, domain_digest, identity_digest
from icrh.telemetry import inspect_telemetry_session

from .conftest import reseal_bundle, reseal_verification


def _replace_strings(value, replacements):
    if isinstance(value, str):
        return replacements.get(value, value)
    if isinstance(value, list):
        return [_replace_strings(item, replacements) for item in value]
    if isinstance(value, dict):
        return {key: _replace_strings(item, replacements) for key, item in value.items()}
    return value


def _reseal_provider_chain(session):
    """Refresh all affected links so refusal must concern meaning, not stale IDs.

    This helper creates hostile records only. It recalculates identity formulas,
    not STFE/GSIE numerical output, and never asserts that a provider ran.
    """
    artifact = session["steps"][1]["result"]["result_artifact"]
    old_feature_id = artifact["result_id"]
    new_feature_id = identity_digest(artifact["schema"], artifact, "result_id")
    artifact["result_id"] = new_feature_id
    session = _replace_strings(session, {
        old_feature_id: new_feature_id,
        "feature-observation:" + old_feature_id.split(":", 1)[1]:
            "feature-observation:" + new_feature_id.split(":", 1)[1],
    })

    artifact = session["steps"][2]["result"]["result_artifact"]
    old_estimate_id = artifact["result_id"]
    observation = artifact["observation_binding"]
    observation["canonical_json_digest"] = content_digest(observation["source_snapshot"])
    replay = artifact["replay_binding"]
    replay["canonical_json_digest"] = content_digest(replay["snapshot"])
    artifact["state_id"] = domain_digest("geometric-state-inference.state-transition.v1", {
        "configuration": replay["snapshot"],
        "mean": [artifact["components"][0]["value"]],
        "covariance": artifact["covariance"]["matrix"],
    })
    artifact["result_id"] = identity_digest(artifact["schema"], artifact, "result_id")
    session = _replace_strings(session, {old_estimate_id: artifact["result_id"]})
    for step in session["steps"]:
        step["request_sha256"] = content_digest(step["request"])
        step["result_sha256"] = content_digest(step["result"])
    reseal_bundle(session)
    reseal_verification(session)
    return session


def test_authority_reseal_helper_preserves_an_unchanged_reference(profile, session):
    changed = _reseal_provider_chain(deepcopy(session))
    assert canonical(changed) == canonical(session)
    assert inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))["report"]["outcome"] == "CONFORMANCE_PASSED"


@pytest.mark.parametrize("role,field,changes,expected", [
    ("stfe", "authority", {"may_authorize": True}, "STFE artifact authority"),
    ("stfe", "authority", {"may_authorize": 0}, "STFE artifact authority"),
    ("stfe", "authority", {"independent_verification": "performed"}, "STFE artifact authority"),
    ("stfe", "authority", {"canonical_admission": "granted"}, "STFE artifact authority"),
    ("stfe", "source_binding", {"status": "source_authenticated_and_admitted"}, "STFE artifact source binding"),
    ("stfe", "source_binding", {"authenticated": True}, "STFE artifact source binding"),
    ("gsie", "authority", {"may_authorize": True}, "GSIE artifact authority"),
    ("gsie", "authority", {"may_authorize": 0}, "GSIE artifact authority"),
    ("gsie", "authority", {"independent_verification": "performed"}, "GSIE artifact authority"),
    ("gsie", "authority", {"source_admission": "admitted"}, "GSIE artifact authority"),
])
def test_fully_resealed_provider_claims_cannot_upgrade_authority(profile, session, role, field, changes, expected):
    changed = deepcopy(session)
    index = 1 if role == "stfe" else 2
    changed["steps"][index]["result"]["result_artifact"][field].update(changes)
    changed = _reseal_provider_chain(changed)
    with pytest.raises(ContractRefusal, match=expected):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_fully_resealed_stfe_applicability_cannot_become_a_physical_claim(profile, session):
    changed = deepcopy(session)
    changed["steps"][1]["result"]["result_artifact"]["applicability"] = "physical state accepted"
    changed = _reseal_provider_chain(changed)
    with pytest.raises(ContractRefusal, match="STFE artifact applicability"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))
