"""Actual CIW occurrences and deeply resealed hostile process records."""

import base64
from copy import deepcopy

from jsonschema import Draft202012Validator
import pytest

from icrh.calibrated import (
    _expected_request, compare_calibrated_replay, inspect_calibrated_session,
    numerical_projection,
)
from icrh.calibrated_profile import profile_spec
from icrh.canonical import (
    ContractRefusal, bounded_json, bytes_digest, canonical, content_digest,
    domain_digest,
)
from icrh.reconciliation import native_digest

from .conftest import ROOT, load_json, reseal_bundle, reseal_verification


def _fixture(name="original"):
    raw = (ROOT / f"fixtures/calibrated-observable/{name}-session.v1.json").read_bytes()
    return raw, bounded_json(raw)


def _inspect(session):
    return inspect_calibrated_session(profile_spec(), session, subject_bytes=canonical(session))


def _reseal(session):
    """Rebind hostile content so checks must reject meaning, not stale hashes.

    This never runs science and is never used to manufacture successful fixtures.
    """
    evidence = session["source"]["evidence"][0]
    raw = base64.b64decode(evidence["bytes_b64"])
    experiment = bounded_json(raw)
    evidence["artifact_ref"] = evidence["sha256"] = bytes_digest(raw)
    session["source"]["experiment_digest"] = content_digest(experiment)
    session["configuration"] = deepcopy(experiment["configuration"])
    for index, step in enumerate(session["steps"]):
        request, refs = _expected_request(index, experiment, session["steps"], step["execution_id"], evidence["artifact_ref"])
        step["request"], step["input_refs"] = request, refs
        result = step["result"]
        if index == 0:
            result["experiment_digest"] = domain_digest(experiment["schema"], experiment)
            result["result_id"] = domain_digest(result["schema"], {key: value for key, value in result.items() if key != "result_id"})
        else:
            result["input_refs"] = refs
            if step["runtime_ref"] == "cbsr":
                native = result["data"]
                native["request"] = deepcopy(request["inputs"])
                native["request_digest"] = native_digest(native["request"]).removeprefix("sha256:")
                native["evidence_refs"] = refs
                native["result_id"] = native_digest({key: value for key, value in native.items() if key != "result_id"})
            if step["runtime_ref"] == "fdir":
                for kind in ("detection", "isolability"):
                    result["data"][kind]["source_ids"] = refs
            result["result_id"] = content_digest({key: value for key, value in result.items() if key != "result_id"})
        step["result_id"] = result["result_id"]
        step["numerical_result"] = numerical_projection(step["runtime_ref"], result)
        step["numerical_result_id"] = content_digest(step["numerical_result"])
        step["request_sha256"] = content_digest(request)
        step["result_sha256"] = content_digest(result)
    session["verification"]["binding"]["evidence_digests"] = {evidence["artifact_ref"]: evidence["sha256"]}
    reseal_bundle(session)
    reseal_verification(session)


def test_actual_process_occurrences_replay_with_fresh_results_and_stable_states():
    raw, source = _fixture()
    replay_raw, replay = _fixture("replayed")
    view = inspect_calibrated_session(profile_spec(), source, subject_bytes=raw)
    assert view["report"]["outcome"] == "CONFORMANCE_PASSED"
    assert view["report"]["replay_status"] == "REPLAY_INDETERMINATE"
    result = compare_calibrated_replay(profile_spec(), source, raw, replay, replay_raw)
    receipt = result["replay_receipt"]
    assert receipt["outcome"] == "REPLAY_PASSED"
    assert receipt["fresh_execution_ids"] is True
    assert receipt["fresh_result_ids"] is True
    assert receipt["content_bound_state_identity_match"] is True
    assert source["steps"][1]["result"]["data"]["target_time"] == 5.0
    assert source["steps"][2]["result"]["data"]["values"] == [52.0, 46.0]
    assert source["steps"][3]["result"]["data"]["status"] == "observable"
    assert source["steps"][4]["result"]["data"]["innovation_covariance"] == [[1.25, 0.25], [0.25, 1.25]]
    assert source["steps"][5]["result"]["data"]["reconciled"]["estimate"] == [50.75, 49.25]
    assert source["steps"][6]["result"]["data"]["isolability"]["isolated_fault"] == "sensor:tank-2:bias"
    assert result["report"]["authority_limits"]["canonical_state_admission"] == "not_performed"
    Draft202012Validator(load_json("schemas/calibrated-replay-receipt.v1.json")).validate(receipt)
    for key in ("source", "replayed"):
        Draft202012Validator(load_json("schemas/harness-manifest.v1.json")).validate(result[key]["manifest"])


def test_hostile_reseal_helper_does_not_change_actual_successful_source():
    _, source = _fixture()
    changed = deepcopy(source)
    _reseal(changed)
    assert canonical(changed) == canonical(source)
    assert _inspect(changed)["report"]["outcome"] == "CONFORMANCE_PASSED"


@pytest.mark.parametrize("mutation,expected", [
    (lambda s: s["steps"][1]["result"]["data"]["channels"][0]["reconciliation"]["observation"].update(device_time=1006.0), "clock result"),
    (lambda s: s["steps"][2]["result"]["data"]["channels"][0]["calibration"].update(raw_value=999.0), "raw observation"),
    (lambda s: s["steps"][3]["result"]["data"].update(status="ill_conditioned"), "observability gate"),
    (lambda s: s["steps"][3]["result"]["data"].update(condition_number=1e10), "observability gate"),
    (lambda s: s["steps"][4]["result"]["data"]["replay_snapshot"]["observation"].update(values=[52.0, 47.0]), "calibrated observation/model"),
    (lambda s: s["steps"][6]["result"]["data"]["detection"].update(innovation_covariance=[[1.0, 0.0], [0.0, 1.0]]), "retained GSIE residual covariance"),
    (lambda s: s["steps"][6]["result"]["data"]["isolability"].update(isolated_fault="sensor:tank-1:bias"), "unique fault"),
])
def test_deeply_resealed_semantic_faults_are_refused(mutation, expected):
    _, source = _fixture()
    mutation(source)
    _reseal(source)
    with pytest.raises(ContractRefusal, match=expected):
        _inspect(source)


def test_resealed_runtime_pin_is_refused():
    _, source = _fixture()
    source["runtimes"]["mcur"]["revision"] = "a" * 40
    _reseal(source)
    with pytest.raises(ContractRefusal, match="profile pin"):
        _inspect(source)


@pytest.mark.parametrize("mutate,expected", [
    (lambda e: e["channels"][0]["clock_model"].update(synchronization_evidence_ids=[]), "synchronization evidence"),
    (lambda e: e["channels"][0]["observation"]["clock_frame"].update(clock_id="foreign-clock"), "raw clock frame"),
    (lambda e: e["channels"][0]["calibration_joint_covariance"].update(cross_covariance_policy="unknown"), "unknown calibration"),
    (lambda e: e["calibrated_covariance"].update(cross_covariance_policy="unknown"), "unknown combined"),
    (lambda e: e["channels"][0]["calibration_profile"].update(valid_until="2026-01-01T00:00:05Z"), "outside validity"),
])
def test_resealed_raw_declarations_cannot_erase_refusal_conditions(mutate, expected):
    _, source = _fixture()
    evidence = source["source"]["evidence"][0]
    experiment = bounded_json(base64.b64decode(evidence["bytes_b64"]))
    mutate(experiment)
    evidence["bytes_b64"] = base64.b64encode(canonical(experiment)).decode()
    _reseal(source)
    with pytest.raises(ContractRefusal, match=expected):
        _inspect(source)


def test_resealed_false_independence_is_refused():
    _, source = _fixture()
    source["verification"]["independent"] = True
    _reseal(source)
    with pytest.raises(ContractRefusal, match="independent verification"):
        _inspect(source)


def test_reused_occurrences_cannot_pass_replay():
    raw, source = _fixture()
    compared = compare_calibrated_replay(profile_spec(), source, raw, source, raw)
    assert compared["replay_receipt"]["outcome"] == "REPLAY_FAILED"
    assert compared["replay_receipt"]["fresh_execution_ids"] is False


def test_unknown_fdir_dependence_remains_ambiguous():
    raw, source = _fixture("ambiguous")
    view = inspect_calibrated_session(profile_spec(), source, subject_bytes=raw)
    result = source["steps"][6]["result"]["data"]["isolability"]
    assert view["report"]["outcome"] == "CONFORMANCE_PASSED"
    assert result["cross_covariance_policy"] == "unknown"
    assert result["status"] == "ambiguous"
    assert result["isolated_fault"] is None
    result.update(status="isolated", isolated_fault="sensor:tank-2:bias")
    _reseal(source)
    with pytest.raises(ContractRefusal, match="unknown dependence"):
        _inspect(source)


def test_ambiguity_is_replayable_without_sensor_nomination():
    raw, source = _fixture("ambiguous")
    replayed_raw, replayed = _fixture("ambiguous-replayed")
    compared = compare_calibrated_replay(profile_spec(), source, raw, replayed, replayed_raw)
    assert compared["replay_receipt"]["outcome"] == "REPLAY_PASSED"


def test_held_balance_retains_residual_evidence_without_corrected_state():
    raw, source = _fixture("held")
    assert inspect_calibrated_session(profile_spec(), source, subject_bytes=raw)["report"]["outcome"] == "CONFORMANCE_PASSED"
    balance = source["steps"][5]["result"]["data"]
    assert balance["status"] == "held"
    assert balance["reconciled"] is None
    assert balance["output_state_id"] is None
    assert source["steps"][6]["result"]["data"]["cbsr_status"] == "held"


@pytest.mark.parametrize("path", sorted((ROOT / "fixtures/calibrated-observable").glob("*.refusal.v1.json")), ids=lambda p: p.name)
def test_recorded_source_refusals_preserve_bytes_without_claiming_verification(path):
    record = bounded_json(path.read_bytes())
    Draft202012Validator(load_json("schemas/calibrated-source-refusal.v1.json")).validate(record)
    raw = base64.b64decode(record["source_bytes_b64"], validate=True)
    assert bytes_digest(raw) == record["source_sha256"]
    assert record["expected_refusal_code"] == record["observed_refusal_code"]
    assert bounded_json(raw)["schema"] == "fsrt.calibrated-observable-two-channel.v1"
    assert "verification" not in record


def test_all_ten_recorded_refusal_cases_are_retained():
    cases = {path.name.removesuffix(".refusal.v1.json") for path in
             (ROOT / "fixtures/calibrated-observable").glob("*.refusal.v1.json")}
    assert cases == {"unknown-calibration-crosscovariance", "unknown-combined-crosscovariance",
                     "missing-synchronization-evidence", "wrong-source-clock-frame", "lossy-clock-scalar",
                     "expired-calibration", "ill-conditioned-model", "unobservable-model",
                     "unresolved-conditioning", "contradictory-zero-residual-crosscovariance"}
