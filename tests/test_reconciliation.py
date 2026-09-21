"""Real CIW reconciliation fixtures and resealed hostile-record regressions."""

from copy import deepcopy
from hashlib import sha256
import json

import pytest

from icrh.canonical import ContractRefusal, bounded_json, canonical, content_digest
from icrh.contracts import validate_profile
from icrh.reconciliation import (
    CBSR_OPERATION, NATIVE_NUMERICAL_EXCLUSIONS, SCIENTIFIC_FIELDS,
    _normalized_numbers, cbsr_numerical_projection, native_digest,
)
from icrh.telemetry import compare_telemetry_replay, inspect_telemetry_session

from .conftest import ROOT, load_json, reseal_bundle, reseal_verification


@pytest.fixture
def reconciled_profile():
    return load_json("profiles/telemetry-reconciled.v1.json")


def _fixture(status, *, replayed=False):
    kind = "replayed-session" if replayed else "session"
    raw = (ROOT / f"fixtures/telemetry-reconciled/{status}-{kind}.v1.json").read_bytes()
    return raw, bounded_json(raw)


def _inspect(profile, session):
    return inspect_telemetry_session(profile, session, subject_bytes=canonical(session))


def _reseal_hostile_record(session, *, native_numerical=True, accepted_state=False):
    """Rehash a negative fixture deeply so tests exercise semantics, not stale hashes.

    Successful fixtures are actual CIW bundles; none are made by stripping a
    reconciliation stage and manufacturing a three-step session/verification.
    """
    step = session["steps"][3]
    result = step["result"]
    result["request_digest"] = native_digest(result["request"]).removeprefix("sha256:")
    if native_numerical:
        mathematical_input = {key: value for key, value in result["request"].items()
                              if key not in NATIVE_NUMERICAL_EXCLUSIONS}
        mathematical_input["constraints"] = {key: value for key, value in result["request"]["constraints"].items()
                                             if key != "constraint_id"}
        result["numerical_result_id"] = native_digest(_normalized_numbers({
            "operation_id": CBSR_OPERATION, "input": mathematical_input,
            "output": {key: result[key] for key in SCIENTIFIC_FIELDS},
        }))
    if accepted_state:
        result["output_state_id"] = native_digest({
            "parent_state_id": result["input_state_id"], "numerical_result_id": result["numerical_result_id"],
        })
    result["result_id"] = native_digest({key: value for key, value in result.items() if key != "result_id"})
    step["request_sha256"] = content_digest(step["request"])
    step["result_id"] = result["result_id"]
    step["result_sha256"] = content_digest(result)
    step["numerical_result"] = cbsr_numerical_projection(result)
    step["numerical_result_id"] = content_digest(step["numerical_result"])
    reseal_bundle(session)
    reseal_verification(session)


@pytest.mark.parametrize("status", ["accepted", "held", "refused"])
def test_real_reconciliation_statuses_are_conformant_not_admitted(reconciled_profile, status):
    raw, session = _fixture(status)
    view = inspect_telemetry_session(reconciled_profile, session, subject_bytes=raw)
    receipt = session["steps"][3]["result"]
    gsie = session["steps"][2]["result"]["result_artifact"]
    assert receipt["status"] == status
    assert receipt["candidate"] == {
        "estimate": [row["value"] for row in gsie["components"]], "covariance": gsie["covariance"]["matrix"],
    }
    assert receipt["request"]["source_result_digest"] == content_digest(gsie)
    assert view["report"]["outcome"] == "CONFORMANCE_PASSED"
    assert view["report"]["replay_status"] == "REPLAY_INDETERMINATE"
    assert view["report"]["authority_limits"]["canonical_state_admission"] == "not_performed"
    assert receipt["source_binding_verification"] == "caller_assertion_only"
    if status == "accepted":
        assert receipt["reconciled"] == {"estimate": [2.0], "covariance": [[0.0]]}
        assert receipt["output_state_id"] != receipt["input_state_id"]
    else:
        assert receipt["reconciled"] is None
        assert receipt["output_state_id"] is None


@pytest.mark.parametrize("status", ["accepted", "held", "refused"])
def test_real_reconciliation_replays_have_fresh_occurrences(reconciled_profile, status):
    raw, session = _fixture(status)
    replayed_raw, replayed = _fixture(status, replayed=True)
    receipt = compare_telemetry_replay(reconciled_profile, session, raw, replayed, replayed_raw)["replay_receipt"]
    assert receipt["outcome"] == "REPLAY_PASSED"
    assert receipt["reconciliation"] == {
        "source_status": status, "replayed_status": status, "status_match": True, "state_identity_match": True,
    }
    assert session["steps"][3]["result"]["numerical_result_id"] == replayed["steps"][3]["result"]["numerical_result_id"]
    assert session["steps"][3]["result_id"] != replayed["steps"][3]["result_id"]
    assert receipt["admission"] == "not_performed"


def test_profiles_are_separately_compiled_and_cannot_be_relaxed(reconciled_profile, profile, session):
    assert validate_profile(reconciled_profile) == reconciled_profile
    _, reconciled = _fixture("accepted")
    with pytest.raises(ContractRefusal, match="base telemetry-to-state"):
        _inspect(profile, reconciled)
    with pytest.raises(ContractRefusal, match="requires its CBSR"):
        _inspect(reconciled_profile, session)
    changed = deepcopy(reconciled_profile)
    changed["runtime_requirements"]["cbsr"]["revision"] = "a" * 40
    with pytest.raises(ContractRefusal, match="immutable pins"):
        validate_profile(changed)
    changed = deepcopy(profile)
    changed["ordered_steps"] = deepcopy(reconciled_profile["ordered_steps"])
    with pytest.raises(ContractRefusal, match="compiled telemetry graph"):
        validate_profile(changed)


@pytest.mark.parametrize("value", [[], {}, None, True, 1])
def test_profile_identity_is_typed_before_dispatch(reconciled_profile, value):
    reconciled_profile["profile_id"] = value
    with pytest.raises(ContractRefusal, match="profile identity"):
        validate_profile(reconciled_profile)


@pytest.mark.parametrize("field,value", [
    ("state_labels", ["other-state"]), ("state_units", ["kg"]), ("frame_ref", "different-frame"),
])
def test_reconciliation_cannot_relabel_gsie_even_after_rehash(reconciled_profile, field, value):
    _, session = _fixture("accepted")
    session["configuration"]["cbsr"][field] = value
    session["steps"][3]["request"][field] = value
    session["steps"][3]["result"]["request"][field] = value
    _reseal_hostile_record(session, accepted_state=True)
    with pytest.raises(ContractRefusal, match="labels, units, or frame"):
        _inspect(reconciled_profile, session)


@pytest.mark.parametrize("field,value", [
    ("source_result_id", "sha256:" + "1" * 64), ("source_result_digest", "sha256:" + "2" * 64),
    ("state_id", "sha256:" + "3" * 64), ("evidence_refs", ["sha256:" + "4" * 64]),
    ("estimate", [999.0]), ("covariance", [[999.0]]), ("max_normalized_residual", 100.0),
])
def test_rehashed_request_cannot_detach_from_candidate_or_declaration(reconciled_profile, field, value):
    _, session = _fixture("accepted")
    session["steps"][3]["request"][field] = value
    session["steps"][3]["result"]["request"][field] = value
    _reseal_hostile_record(session, accepted_state=True)
    with pytest.raises(ContractRefusal, match="request differs.*candidate, source, or declaration"):
        _inspect(reconciled_profile, session)


@pytest.mark.parametrize("status", ["held", "refused"])
@pytest.mark.parametrize("field,value", [
    ("reconciled", {"estimate": [2.0], "covariance": [[0.0]]}),
    ("output_state_id", "sha256:" + "5" * 64), ("correction", [1.0]),
    ("rational_constraint_residual_zero", True), ("output_constraint_residual_zero", True),
])
def test_held_and_refused_cannot_promote_states(reconciled_profile, status, field, value):
    _, session = _fixture(status)
    session["steps"][3]["result"][field] = value
    _reseal_hostile_record(session)
    with pytest.raises(ContractRefusal, match="must not promote"):
        _inspect(reconciled_profile, session)


@pytest.mark.parametrize("field,value", [
    ("claims", {"physical_validity": True, "fault_isolation": False, "evidence_admission": False, "stability": False}),
    ("claims", {"physical_validity": 0, "fault_isolation": False, "evidence_admission": False, "stability": False}),
    ("source_binding_verification", "independently_verified"),
    ("candidate", {"estimate": [2.0], "covariance": [[0.0]]}),
    ("normalized_residual", True), ("residual_rank", True), ("feasible", 1),
    ("arithmetic", "silent-covariance-repair"), ("output_constraint_residual_zero", 1),
    ("reconciled", {"estimate": [2.0], "covariance": [[-1.0]]}),
])
def test_resealed_native_claims_and_types_are_checked(reconciled_profile, field, value):
    _, session = _fixture("accepted")
    session["steps"][3]["result"][field] = value
    _reseal_hostile_record(session, accepted_state=True)
    with pytest.raises(ContractRefusal):
        _inspect(reconciled_profile, session)


@pytest.mark.parametrize("value", [0, -1, True, "10"])
def test_reconciliation_threshold_must_be_positive_typed_binary64(reconciled_profile, value):
    _, session = _fixture("accepted")
    session["configuration"]["cbsr"]["max_normalized_residual"] = value
    session["steps"][3]["request"]["max_normalized_residual"] = value
    session["steps"][3]["result"]["request"]["max_normalized_residual"] = value
    _reseal_hostile_record(session, accepted_state=True)
    with pytest.raises(ContractRefusal, match="max_normalized_residual"):
        _inspect(reconciled_profile, session)


def test_reconciliation_does_not_widen_to_multiple_constraint_rows(reconciled_profile):
    _, session = _fixture("accepted")
    for declaration in (session["configuration"]["cbsr"], session["steps"][3]["request"],
                        session["steps"][3]["result"]["request"]):
        declaration["constraints"].update(coefficients=[[1.0], [1.0]], rhs=[2.0, 2.0], row_units=["m", "m"])
    _reseal_hostile_record(session, accepted_state=True)
    with pytest.raises(ContractRefusal, match="exactly one scalar exact affine row"):
        _inspect(reconciled_profile, session)


def test_rehashed_numerical_id_and_parent_state_are_independently_bound(reconciled_profile):
    _, session = _fixture("accepted")
    session["steps"][3]["result"]["numerical_result_id"] = "sha256:" + "6" * 64
    _reseal_hostile_record(session, native_numerical=False, accepted_state=True)
    with pytest.raises(ContractRefusal, match="native numerical identity"):
        _inspect(reconciled_profile, session)
    _, session = _fixture("accepted")
    session["steps"][3]["result"]["output_state_id"] = session["steps"][3]["result"]["input_state_id"]
    _reseal_hostile_record(session)
    with pytest.raises(ContractRefusal, match="output state identity"):
        _inspect(reconciled_profile, session)


def test_cbsr_ascii_hash_and_numeric_normalization_remain_native():
    payload = {"label": "déclaration", "number": -0.0}
    expected = "sha256:" + sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                            ensure_ascii=True, allow_nan=False).encode()).hexdigest()
    assert native_digest(payload) == expected
    assert native_digest(payload) != content_digest(payload)
    assert _normalized_numbers({"integer": 1, "negative_zero": -0.0, "flag": False}) == {
        "integer": 1.0, "negative_zero": 0.0, "flag": False,
    }


def test_replay_execution_ids_must_be_disjoint_from_entire_source_cohort(profile, session, session_bytes, replayed):
    changed = deepcopy(replayed)
    # PPDA has an evidence-derived result identity. Reusing a different old
    # step's occurrence leaves its input/result contracts valid but is not fresh.
    changed["steps"][0]["execution_id"] = session["steps"][1]["execution_id"]
    reseal_bundle(changed)
    reseal_verification(changed)
    _inspect(profile, changed)
    compared = compare_telemetry_replay(profile, session, session_bytes, changed, canonical(changed))
    assert compared["replay_receipt"]["outcome"] == "REPLAY_FAILED"
    assert compared["replay_receipt"]["fresh_execution_ids"] is False
    assert "ppda execution identity was reused from the source session" in compared["replay_receipt"]["mismatches"]


def test_cbsr_cannot_reuse_an_old_upstream_occurrence(reconciled_profile):
    raw, session = _fixture("accepted")
    _, changed = _fixture("accepted", replayed=True)
    old_ppda_execution = session["steps"][0]["execution_id"]
    step = changed["steps"][3]
    step["execution_id"] = old_ppda_execution
    step["request"]["execution_id"] = old_ppda_execution
    step["result"]["execution_id"] = old_ppda_execution
    step["result"]["request"]["execution_id"] = old_ppda_execution
    _reseal_hostile_record(changed)
    _inspect(reconciled_profile, changed)
    compared = compare_telemetry_replay(reconciled_profile, session, raw, changed, canonical(changed))
    assert compared["replay_receipt"]["outcome"] == "REPLAY_FAILED"
    assert compared["replay_receipt"]["fresh_execution_ids"] is False


@pytest.mark.parametrize("status", ["accepted", "held"])
def test_scalar_rank_cannot_disagree_with_retained_covariance(reconciled_profile, status):
    _, session = _fixture(status)
    session["steps"][3]["result"].update(residual_rank=0, condition_inf_independent_rows=None)
    _reseal_hostile_record(session, accepted_state=status == "accepted")
    with pytest.raises(ContractRefusal, match="rank contradicts"):
        _inspect(reconciled_profile, session)


@pytest.mark.parametrize("status", ["accepted", "held"])
def test_zero_rank_cannot_retain_disagreement_or_hold(reconciled_profile, status):
    _, session = _fixture(status)
    session["steps"][3]["result"].update(residual_rank=0, condition_inf_independent_rows=None,
                                        residual_covariance_pre=[[0.0]])
    _reseal_hostile_record(session, accepted_state=status == "accepted")
    with pytest.raises(ContractRefusal, match="zero-rank result"):
        _inspect(reconciled_profile, session)


@pytest.mark.parametrize("field,value", [
    ("residual_pre", [1.0]), ("residual_covariance_pre", [[1.0]]), ("normalized_residual", 1.0),
    ("residual_rank", 1), ("condition_inf_independent_rows", 1.0),
])
def test_infeasible_refusal_cannot_claim_later_diagnostics(reconciled_profile, field, value):
    _, session = _fixture("refused")
    session["steps"][3]["result"][field] = value
    _reseal_hostile_record(session)
    with pytest.raises(ContractRefusal, match="infeasible-declaration refusal.*later-stage"):
        _inspect(reconciled_profile, session)


@pytest.mark.parametrize("field,value", [
    ("feasible", True), ("residual_pre", [1.0]), ("residual_covariance_pre", [[1.0]]),
    ("normalized_residual", 1.0), ("residual_rank", 1), ("condition_inf_independent_rows", 1.0),
])
def test_unknown_policy_refusal_cannot_claim_later_diagnostics(reconciled_profile, field, value):
    _, session = _fixture("refused")
    step = session["steps"][3]
    for declaration in (session["configuration"]["cbsr"], step["request"], step["result"]["request"]):
        declaration["crosscov_policy"] = "unknown"
    step["result"].update(feasible=None, reason="unknown_or_unsupported_crosscovariance")
    step["result"][field] = value
    _reseal_hostile_record(session)
    with pytest.raises(ContractRefusal, match="unknown-policy refusal.*later-stage"):
        _inspect(reconciled_profile, session)


def test_nullspace_refusal_cannot_retain_positive_rank_and_a_completed_statistic(reconciled_profile):
    _, session = _fixture("accepted")
    result = session["steps"][3]["result"]
    result.update(status="refused", reason="constraint_conflicts_with_exact_covariance_nullspace",
                  output_state_id=None, reconciled=None, correction=None, residual_post=None,
                  residual_covariance_post=None, rational_constraint_residual_zero=False,
                  output_constraint_residual_zero=False)
    _reseal_hostile_record(session)
    with pytest.raises(ContractRefusal, match="nullspace refusal.*diagnostic stage"):
        _inspect(reconciled_profile, session)


@pytest.mark.parametrize("reason", ["rounded_output_covariance_not_psd", "rounded_output_covariance_lost_positive_direction"])
def test_scalar_profile_refuses_impossible_rounded_covariance_branches(reconciled_profile, reason):
    _, session = _fixture("refused")
    session["steps"][3]["result"]["reason"] = reason
    _reseal_hostile_record(session)
    with pytest.raises(ContractRefusal, match="incompatible.*scalar upstream"):
        _inspect(reconciled_profile, session)
