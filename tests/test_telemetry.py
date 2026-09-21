from __future__ import annotations

import base64
from copy import deepcopy

import pytest

from icrh.canonical import ContractRefusal, bounded_json, canonical, content_digest, domain_digest, identity_digest
from icrh.faults import apply_fault, validate_fault_scenario
from icrh.telemetry import compare_telemetry_replay, inspect_telemetry_session

from .conftest import ROOT, reseal_bundle, reseal_verification


def test_static_inspection_binds_real_ciw_telemetry_fixture(profile, session, session_bytes):
    view = inspect_telemetry_session(profile, session, subject_bytes=session_bytes)
    assert view["report"]["outcome"] == "CONFORMANCE_PASSED"
    assert view["report"]["replay_status"] == "REPLAY_INDETERMINATE"
    assert view["report"]["authority_limits"]["canonical_state_admission"] == "not_performed"
    feature = session["steps"][1]["result"]["result_artifact"]
    estimate = session["steps"][2]["result"]["result_artifact"]
    assert feature["components"][0]["value"] == 3.0
    assert feature["covariance"]["matrix"] == [[0.625]]
    assert estimate["components"][0]["value"] == pytest.approx(24 / 13)
    assert estimate["covariance"]["matrix"][0][0] == pytest.approx(5 / 13)


def test_real_fresh_ciw_occurrence_replay_compares_cleanly(profile, session, session_bytes, replayed, replayed_bytes):
    result = compare_telemetry_replay(profile, session, session_bytes, replayed, replayed_bytes)
    receipt = result["replay_receipt"]
    assert receipt["outcome"] == "REPLAY_PASSED"
    assert receipt["fresh_execution_ids"] is True
    assert receipt["occurrence_result_identity_match"] is True
    assert receipt["numerical_match"] is True
    assert receipt["state_occurrence_identity_fresh"] is True
    assert receipt["predecessor_state_identity_match"] is True
    assert receipt["admission"] == "not_performed"


@pytest.mark.parametrize("name", [
    "raw-evidence-mutation.v1.json",
    "runtime-pin-drift.v1.json",
    "verification-independence-upgrade.v1.json",
    "unknown-crosscovariance.v1.json",
])
def test_allowlisted_faults_are_refused_before_any_replay(profile, session, session_bytes, name):
    scenario = validate_fault_scenario(bounded_json((ROOT / "fixtures/faults" / name).read_bytes()))
    changed = apply_fault(session, scenario)
    with pytest.raises(ContractRefusal):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_rehashed_native_result_metadata_tamper_is_refused(profile, session, session_bytes):
    changed = deepcopy(session)
    artifact = changed["steps"][2]["result"]["result_artifact"]
    artifact["applicability"] = "invented external claim"
    changed["steps"][2]["result_sha256"] = content_digest(changed["steps"][2]["result"])
    reseal_bundle(changed)
    with pytest.raises(ContractRefusal, match="native result_id"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_rehashed_outer_numerical_projection_tamper_is_refused(profile, session, session_bytes):
    changed = deepcopy(session)
    changed["steps"][2]["numerical_result"]["components"][0]["value"] = 999.0
    changed["steps"][2]["numerical_result_id"] = content_digest(changed["steps"][2]["numerical_result"])
    reseal_bundle(changed)
    with pytest.raises(ContractRefusal, match="numerical projection"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_reordered_or_unbound_operation_graph_is_refused(profile, session, session_bytes):
    changed = deepcopy(session)
    changed["steps"][1]["input_refs"] = ["unbound:evidence"]
    reseal_bundle(changed)
    with pytest.raises(ContractRefusal, match="input graph"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_replay_detects_valid_fresh_numerical_mismatch(profile, session, session_bytes, replayed, replayed_bytes):
    changed = deepcopy(replayed)
    artifact = changed["steps"][2]["result"]["result_artifact"]
    artifact["components"][0]["value"] = 999.0
    diagnostics = artifact["diagnostics"]
    artifact["numerical_result_id"] = domain_digest(
        "geometric-state-inference.numerical-result.v1",
        {
            "time": artifact["observation_binding"]["elapsed_seconds"],
            "mean": [artifact["components"][0]["value"]],
            "covariance": artifact["covariance"]["matrix"],
            "frame_id": artifact["covariance"]["frame"]["id"],
            "units": artifact["covariance"]["units"],
            "innovation": diagnostics["innovation"],
            "innovation_covariance": diagnostics["innovation_covariance"],
            "residual": diagnostics["posterior_residual"],
            "nis": diagnostics["normalized_innovation_squared"],
        },
    )
    artifact["state_id"] = domain_digest(
        "geometric-state-inference.state-transition.v1",
        {
            "configuration": artifact["replay_binding"]["snapshot"],
            "mean": [artifact["components"][0]["value"]],
            "covariance": artifact["covariance"]["matrix"],
        },
    )
    artifact["result_id"] = identity_digest(artifact["schema"], artifact | {"result_id": ""}, "result_id")
    changed["steps"][2]["result_id"] = artifact["result_id"]
    changed["steps"][2]["result_sha256"] = content_digest(changed["steps"][2]["result"])
    changed["steps"][2]["numerical_result"] = {
        "components": artifact["components"],
        "covariance": artifact["covariance"]["matrix"],
        "frame": artifact["covariance"]["frame"],
        "diagnostics": artifact["diagnostics"],
        "time": artifact["observation_binding"]["elapsed_seconds"],
    }
    changed["steps"][2]["numerical_result_id"] = content_digest(changed["steps"][2]["numerical_result"])
    reseal_bundle(changed)
    reseal_verification(changed)
    changed_bytes = canonical(changed)
    outcome = compare_telemetry_replay(profile, session, session_bytes, changed, changed_bytes)
    assert outcome["replay_receipt"]["outcome"] == "REPLAY_FAILED"
    assert any("numerical projection differs" in item for item in outcome["replay_receipt"]["mismatches"])


def test_canonical_session_rejects_unsupported_cbsr_in_base_profile(profile, session, session_bytes):
    changed = deepcopy(session)
    changed["configuration"]["cbsr"] = {"not": "this profile"}
    reseal_bundle(changed)
    with pytest.raises(ContractRefusal, match="does not include a reconciliation stage"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_subject_bytes_must_encode_the_checked_session(profile, session):
    with pytest.raises(ContractRefusal, match="do not encode"):
        inspect_telemetry_session(profile, session, subject_bytes=b"{}")


@pytest.mark.parametrize("mutation, expected", [
    (lambda value: value.pop("verification"), "requires a retained SET"),
    (lambda value: value["verification"].__setitem__("outcome", "failed"), "requires a passed SET"),
])
def test_set_verification_is_mandatory_and_must_pass(profile, session, mutation, expected):
    changed = deepcopy(session)
    mutation(changed)
    if "verification" in changed:
        changed["verification"]["verification_id"] = identity_digest(
            changed["verification"]["schema"], changed["verification"] | {"verification_id": ""}, "verification_id"
        )
    with pytest.raises(ContractRefusal, match=expected):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


@pytest.mark.parametrize(
    "mutation, expected",
    [
        (
            lambda verification: verification["checks"][0].__setitem__("basis", "unconditional claim"),
            "checks differ from the fixed replay verifier",
        ),
        (
            lambda verification: verification.__setitem__("limitations", ["no limitations"]),
            "limitations differ from the fixed replay verifier",
        ),
    ],
)
def test_set_replay_binding_verifier_text_is_fixed(profile, session, mutation, expected):
    changed = deepcopy(session)
    mutation(changed["verification"])
    reseal_verification(changed)
    with pytest.raises(ContractRefusal, match=expected):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_resealed_configuration_drift_cannot_detach_stfe_request(profile, session):
    changed = deepcopy(session)
    changed["configuration"]["window"]["decision_time"] = 3.0
    reseal_bundle(changed)
    reseal_verification(changed)
    with pytest.raises(ContractRefusal, match="STFE request differs"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_native_operation_metadata_cannot_be_relabelled(profile, session):
    changed = deepcopy(session)
    changed["steps"][1]["result"]["operation_id"] = "stfe.alias.v1"
    changed["steps"][1]["result_sha256"] = content_digest(changed["steps"][1]["result"])
    reseal_bundle(changed)
    reseal_verification(changed)
    with pytest.raises(ContractRefusal, match="STFE native result"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_stfe_companion_window_cannot_detach_from_its_request(profile, session):
    changed = deepcopy(session)
    changed["steps"][1]["result"]["window"]["source_batch_ref"] = "batch:forged"
    changed["steps"][1]["result_sha256"] = content_digest(changed["steps"][1]["result"])
    reseal_bundle(changed)
    reseal_verification(changed)
    with pytest.raises(ContractRefusal, match="STFE receipt provenance"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_stfe_execution_python_version_must_match_declared_runtime(profile, session):
    changed = deepcopy(session)
    step = changed["steps"][1]
    execution = step["result"]["execution"]
    artifact = step["result"]["result_artifact"]
    execution["python_version"] = "forged-interpreter"
    artifact["execution_binding"]["python_version"] = "forged-interpreter"
    artifact["result_id"] = identity_digest(artifact["schema"], artifact | {"result_id": ""}, "result_id")
    step["result_id"] = artifact["result_id"]
    step["result_sha256"] = content_digest(step["result"])
    changed["steps"][2]["input_refs"] = [step["result_id"]]
    reseal_bundle(changed)
    reseal_verification(changed)
    with pytest.raises(ContractRefusal, match="pinned STFE python version"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_resealed_negative_stfe_propagated_variance_is_refused(profile, session):
    changed = deepcopy(session)
    step = changed["steps"][1]
    numerical = step["result"]["numerical_result"]
    numerical["variance"] = -1.0
    step["result"]["numerical_result_id"] = "stfe-numerical:" + content_digest(numerical).split(":", 1)[1]
    step["numerical_result"] = deepcopy(numerical)
    step["numerical_result_id"] = content_digest(step["numerical_result"])
    step["result_sha256"] = content_digest(step["result"])
    reseal_bundle(changed)
    reseal_verification(changed)
    with pytest.raises(ContractRefusal, match="STFE propagated variance is negative"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_gsie_predecessor_cannot_detach_from_declared_prior(profile, session):
    changed = deepcopy(session)
    artifact = changed["steps"][2]["result"]["result_artifact"]
    artifact["predecessor_state_id"] = "sha256:" + "0" * 64
    artifact["result_id"] = identity_digest(artifact["schema"], artifact | {"result_id": ""}, "result_id")
    changed["steps"][2]["result_id"] = artifact["result_id"]
    changed["steps"][2]["result_sha256"] = content_digest(changed["steps"][2]["result"])
    reseal_bundle(changed)
    reseal_verification(changed)
    with pytest.raises(ContractRefusal, match="predecessor state identity"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_gsie_typed_scalar_output_cannot_be_replaced_with_text(profile, session):
    changed = deepcopy(session)
    artifact = changed["steps"][2]["result"]["result_artifact"]
    artifact["components"][0]["value"] = "not-a-number"
    artifact["result_id"] = identity_digest(artifact["schema"], artifact | {"result_id": ""}, "result_id")
    changed["steps"][2]["result_id"] = artifact["result_id"]
    changed["steps"][2]["result_sha256"] = content_digest(changed["steps"][2]["result"])
    changed["steps"][2]["numerical_result"]["components"] = artifact["components"]
    changed["steps"][2]["numerical_result_id"] = content_digest(changed["steps"][2]["numerical_result"])
    reseal_bundle(changed)
    reseal_verification(changed)
    with pytest.raises(ContractRefusal, match="state component value"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_resealed_singular_gsie_innovation_covariance_is_refused(profile, session):
    changed = deepcopy(session)
    step = changed["steps"][2]
    artifact = step["result"]["result_artifact"]
    diagnostics = artifact["diagnostics"]
    diagnostics["innovation_covariance"] = [[0.0]]
    artifact["numerical_result_id"] = domain_digest(
        "geometric-state-inference.numerical-result.v1",
        {
            "time": artifact["observation_binding"]["elapsed_seconds"],
            "mean": [artifact["components"][0]["value"]],
            "covariance": artifact["covariance"]["matrix"],
            "frame_id": artifact["covariance"]["frame"]["id"],
            "units": artifact["covariance"]["units"],
            "innovation": diagnostics["innovation"],
            "innovation_covariance": diagnostics["innovation_covariance"],
            "residual": diagnostics["posterior_residual"],
            "nis": diagnostics["normalized_innovation_squared"],
        },
    )
    artifact["result_id"] = identity_digest(artifact["schema"], artifact | {"result_id": ""}, "result_id")
    step["result_id"] = artifact["result_id"]
    step["result_sha256"] = content_digest(step["result"])
    step["numerical_result"] = {
        "components": artifact["components"],
        "covariance": artifact["covariance"]["matrix"],
        "frame": artifact["covariance"]["frame"],
        "diagnostics": diagnostics,
        "time": artifact["observation_binding"]["elapsed_seconds"],
    }
    step["numerical_result_id"] = content_digest(step["numerical_result"])
    reseal_bundle(changed)
    reseal_verification(changed)
    with pytest.raises(ContractRefusal, match="innovation covariance must be strictly positive"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_session_timestamp_must_match_set_utc_grammar(profile, session):
    changed = deepcopy(session)
    changed["created_at"] = "2026-09-21T00:00Z"
    reseal_bundle(changed)
    with pytest.raises(ContractRefusal, match="explicit UTC date and time"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_same_step_result_and_execution_identity_cannot_alias(profile, session):
    changed = deepcopy(session)
    changed["steps"][0]["execution_id"] = changed["steps"][0]["result_id"]
    reseal_bundle(changed)
    reseal_verification(changed)
    with pytest.raises(ContractRefusal, match="result identity"):
        inspect_telemetry_session(profile, changed, subject_bytes=canonical(changed))


def test_replay_requires_a_fresh_session_identity(profile, session, session_bytes, replayed):
    changed = deepcopy(replayed)
    changed["session_id"] = session["session_id"]
    reseal_bundle(changed)
    reseal_verification(changed)
    result = compare_telemetry_replay(profile, session, session_bytes, changed, canonical(changed))
    assert result["replay_receipt"]["outcome"] == "REPLAY_FAILED"
    assert result["replay_receipt"]["fresh_session_identity"] is False
    assert "session identity was reused" in result["replay_receipt"]["mismatches"]
