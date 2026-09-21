"""Actual connected occurrences and independently resealed hostile records."""

import base64
from copy import deepcopy
from hashlib import sha256

from jsonschema import Draft202012Validator
import pytest

from icrh.canonical import (ContractRefusal, bounded_json, bytes_digest, canonical, content_digest, identity_digest)
from icrh.contracts import validate_profile
from icrh.identified import (compare_identified_replay, expected_request, expected_result,
                             inspect_identified_session, numerical_projection)
from icrh.identified_profile import profile_spec
from icrh.identified_semantics import _native_digest

from .conftest import ROOT, load_json, reseal_bundle


def _fixture(name="original"):
    raw = (ROOT / f"fixtures/identified-design/{name}-session.v1.json").read_bytes()
    return raw, bounded_json(raw)


def _inspect(session):
    return inspect_identified_session(profile_spec(), session, subject_bytes=canonical(session))


def _reseal(session):
    evidence = session["source"]["evidence"][0]
    raw = base64.b64decode(evidence["bytes_b64"])
    source = bounded_json(raw)
    evidence["sha256"] = evidence["artifact_ref"] = bytes_digest(raw)
    session["source"]["configuration_digest"] = content_digest(source)
    session["configuration"] = deepcopy(source)
    for index, step in enumerate(session["steps"]):
        role, operation = step["runtime_ref"], step["operation_id"]
        request, refs = expected_request(index, source, session["upstream"], session["steps"], step["execution_id"], evidence["artifact_ref"])
        data = step["result"]["data"]
        if role == "sidt":
            data["inputs"] = deepcopy(source["identification"])
            data["input_digest"] = "sha256:" + _native_digest(data["inputs"])
            data["numerical_id"] = "sidt:numerical:sha256:" + _native_digest(data["numerical_result"])
            data["result_id"] = "sidt:result:sha256:" + _native_digest({key: value for key, value in data.items() if key != "result_id"})
        elif role == "ywir":
            value = {key: value for key, value in data.items() if key != "result_content_id"}
            data["result_content_id"] = "ywir:token-admission:" + sha256(b"ywir:token-admission\0" + canonical(value)).hexdigest()
        step["request"], step["input_refs"] = request, refs
        step["result"] = expected_result(role, operation, step["execution_id"], refs, data, source, session["created_at"])
        step["result_id"] = step["result"]["result_id"]
        step["request_sha256"] = content_digest(request)
        step["result_sha256"] = content_digest(step["result"])
        step["numerical_result"] = numerical_projection(role, step["result"])
        step["numerical_result_id"] = content_digest(step["numerical_result"])
    reseal_bundle(session)
    session["verification"]["subject_ref"] = session["bundle_digest"]
    session["verification"]["verification_id"] = identity_digest(
        session["verification"]["schema"], session["verification"], "verification_id")


def test_compiled_identified_profile_matches_reviewed_file():
    profile = load_json("profiles/identified-budgeted-observation.v1.json")
    assert validate_profile(profile) == profile_spec()
    assert len(profile["required_runtime_roles"]) == 11
    assert len(profile["ordered_steps"]) == 5


@pytest.mark.parametrize("mutate", [
    lambda p: p.update(engine_id="arbitrary.execute"),
    lambda p: p["runtime_requirements"]["sidt"].update(revision="a" * 40),
    lambda p: p["ordered_steps"].reverse(),
    lambda p: p["required_checks"].remove("conditional-model-uncertainty"),
    lambda p: p.update(claim_scope="physical-truth-established"),
])
def test_profile_cannot_relax_pins_graph_or_authority(mutate):
    profile = profile_spec()
    mutate(profile)
    with pytest.raises(ContractRefusal):
        validate_profile(profile)


def test_actual_identified_occurrences_replay_with_fresh_result_and_verification_identities():
    raw, original = _fixture()
    replay_raw, replay = _fixture("replayed")
    result = compare_identified_replay(profile_spec(), original, raw, replay, replay_raw)
    assert result["source"]["report"]["replay_status"] == "REPLAY_INDETERMINATE"
    receipt = result["replay_receipt"]
    assert receipt["outcome"] == "REPLAY_PASSED"
    assert receipt["fresh_verification_identity"] is True
    assert receipt["fresh_upstream_replay"] is True
    assert original["decision"]["uncertainty_scope"] == "conditional_on_identified_point_model"
    assert original["decision"]["acquisition"] == "not_performed"
    assert original["steps"][0]["result"]["data"]["numerical_result"]["parameter_covariance"]["status"] == "unknown"
    Draft202012Validator(load_json("schemas/identified-design-replay-receipt.v1.json")).validate(receipt)
    for key in ("source", "replayed"):
        Draft202012Validator(load_json("schemas/harness-manifest.v1.json")).validate(result[key]["manifest"])


def test_hostile_reseal_helper_preserves_actual_original():
    _, original = _fixture()
    resealed = deepcopy(original)
    _reseal(resealed)
    assert canonical(resealed) == canonical(original)
    assert _inspect(resealed)["report"]["outcome"] == "CONFORMANCE_PASSED"


@pytest.mark.parametrize("mutate", [
    lambda s: s["steps"][0]["result"]["data"]["numerical_result"]["parameter_covariance"].update(status="known", matrix=[[0, 0], [0, 0]]),
    lambda s: s["steps"][1]["result"]["data"]["candidates"][0].update(status="ill_conditioned"),
    lambda s: s["steps"][1]["result"]["data"].update(eligible_candidate_ids=["undeclared-sensor"]),
    lambda s: s["steps"][1]["result"]["data"]["candidates"][0]["observation_matrix"][0].__setitem__(0, True),
    lambda s: s["steps"][1]["result"]["data"]["candidates"][0]["assessment"]["diagnostics"].update(rank=True),
    lambda s: s["steps"][2]["result"]["data"].update(parameter_covariance_status="known"),
    lambda s: s["steps"][3]["result"]["data"].update(available_budget=9999),
    lambda s: s["steps"][3]["result"]["data"].update(prior_representation="precision"),
    lambda s: s["steps"][4]["result"]["data"].update(selected_candidate_id="NONEXISTENT-CANDIDATE"),
    lambda s: s["steps"][4]["result"]["data"].update(authority_scope="acquisition_authorized"),
    lambda s: s["steps"][4]["result"]["data"].update(support_code="BUDGET_CLOSED"),
    lambda s: s["runtimes"]["edspt"].update(revision="a" * 40),
    lambda s: s["verification"].update(independent=True),
    lambda s: s.update(session_id=s["source"]["evidence"][0]["artifact_ref"]),
    lambda s: s.update(session_id=s["upstream"]["session_id"]),
])
def test_deeply_resealed_semantic_faults_are_refused(mutate):
    _, session = _fixture()
    mutate(session)
    _reseal(session)
    with pytest.raises(ContractRefusal):
        _inspect(session)


def test_boolean_alias_cannot_replace_retained_numeric_configuration():
    _, session = _fixture()
    session["configuration"]["prediction"]["next_input"][0] = False
    reseal_bundle(session)
    session["verification"]["subject_ref"] = session["bundle_digest"]
    session["verification"]["verification_id"] = identity_digest(session["verification"]["schema"], session["verification"], "verification_id")
    with pytest.raises(ContractRefusal, match="configuration"):
        _inspect(session)


@pytest.mark.parametrize("mutate", [
    lambda source: source["prediction"].update(prior_process_crosscov_policy="unknown"),
    lambda source: source["design"]["candidates"][0].update(prior_cross_covariance_policy="unknown"),
    lambda source: source["design"].update(cost_unit="inference_token"),
    lambda source: source["prediction"].update(uncertainty_scope="total_predictive_uncertainty"),
    lambda source: source["design"]["candidates"][0].update(evidence_refs=["ywir.observation-design-token-admission.v1"]),
])
def test_resealed_source_cannot_upgrade_missing_knowledge_or_conflate_budgets(mutate):
    _, session = _fixture()
    evidence = session["source"]["evidence"][0]
    source = bounded_json(base64.b64decode(evidence["bytes_b64"]))
    mutate(source)
    evidence["bytes_b64"] = base64.b64encode(canonical(source)).decode()
    _reseal(session)
    with pytest.raises(ContractRefusal):
        _inspect(session)


def test_embedded_upstream_requires_fresh_replay_pair():
    _, session = _fixture()
    session["upstream_replay"]["session"] = deepcopy(session["upstream"])
    _reseal(session)
    with pytest.raises(ContractRefusal, match="fresh occurrences"):
        _inspect(session)


def test_reusing_original_occurrence_fails_replay():
    raw, session = _fixture()
    receipt = compare_identified_replay(profile_spec(), session, raw, session, raw)["replay_receipt"]
    assert receipt["outcome"] == "REPLAY_FAILED"
    assert receipt["fresh_execution_ids"] is False
    assert receipt["fresh_verification_identity"] is False


def test_reusing_embedded_upstream_replay_fails_connected_comparison():
    raw, original = _fixture()
    _, replayed = _fixture("replayed")
    replayed["upstream_replay"] = deepcopy(original["upstream_replay"])
    _reseal(replayed)
    result = compare_identified_replay(profile_spec(), original, raw, replayed, canonical(replayed))
    assert result["replay_receipt"]["outcome"] == "REPLAY_FAILED"
    assert result["replay_receipt"]["fresh_upstream_replay"] is False


def test_subject_bytes_must_match_inspected_object():
    raw, session = _fixture()
    session["decision"]["token_admitted"] = not session["decision"]["token_admitted"]
    with pytest.raises(ContractRefusal, match="subject bytes"):
        inspect_identified_session(profile_spec(), session, subject_bytes=raw)


def test_closed_token_budget_retains_measurement_selection_and_replays():
    raw, original = _fixture("token-closed")
    fresh_raw, fresh = _fixture("token-closed-replayed")
    result = compare_identified_replay(profile_spec(), original, raw, fresh, fresh_raw)
    assert result["replay_receipt"]["outcome"] == "REPLAY_PASSED"
    assert original["decision"]["selected_candidate_id"] is not None
    assert original["decision"]["token_admitted"] is False
    assert original["steps"][4]["result"]["data"]["advisory_token_cap"] == 0


def test_closed_token_capacity_rejects_boolean_alias():
    _, original = _fixture("token-closed")
    original["steps"][4]["result"]["data"]["advisory_token_cap"] = False
    _reseal(original)
    with pytest.raises(ContractRefusal, match="integer"):
        _inspect(original)


@pytest.mark.parametrize("name", ["unknown-parameter-covariance", "wrong-selected-candidate", "token-acquisition-authority"])
def test_committed_rehashed_fault_corpus_is_refused(name):
    value = load_json(f"fixtures/identified-design/fault-{name}.v1.json")
    with pytest.raises(ContractRefusal):
        _inspect(value)


@pytest.mark.parametrize("name", ["unknown-process-crosscovariance", "unknown-measurement-crosscovariance", "conflated-budget"])
def test_recorded_source_refusals_bind_exact_bytes_and_upstream(name):
    from icrh.identified import _validate_source
    record = load_json(f"fixtures/identified-design/{name}.refusal.v1.json")
    Draft202012Validator(load_json("schemas/identified-source-refusal.v1.json")).validate(record)
    _, original = _fixture()
    raw = base64.b64decode(record["source_bytes_b64"], validate=True)
    assert record["source_sha256"] == bytes_digest(raw)
    assert record["case_id"] == name
    assert record["upstream_bundle_digest"] == original["upstream"]["bundle_digest"]
    assert record["expected_exception"] == record["observed_exception"] == "ValueError"
    assert record["claim_scope"] == "recorded-executor-refusal-only"
    with pytest.raises(ContractRefusal):
        _validate_source(bounded_json(raw), original["upstream"])
