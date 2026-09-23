"""Actual native stream artifacts, with resealed adversarial mutations."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

from jsonschema import Draft202012Validator
import pytest

from icrh.canonical import ContractRefusal, canonical, domain_digest
from icrh.contracts import validate_profile
from icrh.declared import _digest, _without
from icrh.stream import compare_stream_replay, inspect_stream_session
from icrh.stream_profiles import KINDS, profile_spec
from icrh import acquired_stream
from icrh.stream_math import close

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures/acquired-stream"


def test_scalar_oracle_does_not_erase_tiny_variance_or_accept_booleans():
    close(1e-30, 1e-30, "tiny variance")
    for value in (0.0, 1e-15, True):
        with pytest.raises(ContractRefusal): close(value, 1e-30, "tiny variance")


def fixture(kind, name="original"):
    return json.loads((FIXTURES / kind / (name + ".json")).read_bytes())


def monitor_steps(value):
    return value["steps"][0], value["verification"]["reproduction"]


def reseal(value):
    value.pop("replay_receipts", None)
    if value["schema"] == "ciw.residual-monitor-session.v1":
        for step in monitor_steps(value):
            step["result"]["result_id"] = _digest(_without(step["result"], "result_id"))
            step["result_id"] = step["result"]["result_id"]
            step["request_sha256"] = _digest(step["request"])
            step["result_sha256"] = _digest(step["result"])
            step["numerical_result"] = {"operation_id": step["operation_id"], "data": deepcopy(step["result"]["data"])}
            step["numerical_result_id"] = _digest(step["numerical_result"])
    value["bundle_digest"] = _digest(_without(value, "bundle_digest", "verification", "replay_receipts"))
    if value["schema"] == "ciw.residual-monitor-session.v1":
        proof = value["verification"]
        proof.update(subject_ref=value["bundle_digest"], runtime_digest=_digest(value["runtimes"]))
        proof["verification_id"] = domain_digest(proof["schema"], _without(proof, "verification_id"))
    else:
        value["verification"] = acquired_stream.verification(value)


def change_source(value, mutate):
    item = value["source"]["evidence"][0]
    source = json.loads(base64.b64decode(item["bytes_b64"]))
    mutate(source)
    raw = canonical(source)
    from icrh.canonical import bytes_digest
    item.update(bytes_b64=base64.b64encode(raw).decode(), artifact_ref=bytes_digest(raw), sha256=bytes_digest(raw))
    value["source"]["experiment_digest"] = _digest(source)
    return source


@pytest.mark.parametrize("kind", KINDS)
def test_native_original_replay_and_fault(kind):
    profile = profile_spec(kind)
    assert validate_profile(json.loads((ROOT / "profiles" / (kind + ".v1.json")).read_bytes())) == profile
    Draft202012Validator(json.loads((ROOT / "schemas/instrument-profile.v1.json").read_bytes())).validate(profile)
    old, new = fixture(kind), fixture(kind, "replay")
    assert (FIXTURES / kind / "source.json").read_bytes() == base64.b64decode(old["source"]["evidence"][0]["bytes_b64"])
    report = inspect_stream_session(profile, old, subject_bytes=canonical(old))
    assert report["status"] == "CONFORMANT"
    assert report["authority"]["state_admission"] == "not_performed"
    assert compare_stream_replay(profile, old, canonical(old), new, canonical(new))["replay_receipt"]["outcome"] == "REPLAY_PASSED"
    with pytest.raises(ContractRefusal): inspect_stream_session(profile, fixture(kind, "fault"))


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("field,value", [("claim_scope", "physical_truth"), ("limits", {"max_session_bytes": 2**30}), ("engine_id", "untrusted.run")])
def test_fixed_profiles_cannot_select_code_or_expand_authority(kind, field, value):
    profile = profile_spec(kind)
    profile[field] = value
    with pytest.raises(ContractRefusal): validate_profile(profile)


@pytest.mark.parametrize("fault", ["row-index", "snapshot", "record", "calibration", "raw-override", "child-steps", "child-runtime", "binding", "child-verification"])
def test_resealed_acquisition_mapping_faults(fault):
    value = fixture(KINDS[0])
    if fault in {"row-index", "snapshot", "record", "calibration", "raw-override"}:
        def mutate(source):
            if fault == "row-index": source["selections"][0]["row_index"] += 1
            if fault == "snapshot": source["selections"][0]["snapshot_index"] += 1
            if fault == "record": source["selections"][0]["record_id"] = "0" * 64
            if fault == "calibration": source["declaration"]["calibration_profile"]["artifact_id"] = "different-profile"
            if fault == "raw-override": source["selections"][0]["raw_value"] = 123.0
        change_source(value, mutate)
    if fault == "child-steps": value["steps"][0]["result"]["data"]["samples"][0]["event_time"] += 1
    if fault == "child-runtime": value["runtimes"]["gsie"]["revision"] = "0" * 40
    if fault == "binding": value["acquisition_binding"]["selected_records"][0]["snapshot_sha256"] = "sha256:" + "0" * 64
    if fault == "child-verification": value["child_window"]["verification"]["independent"] = True
    reseal(value)
    with pytest.raises(ContractRefusal): inspect_stream_session(profile_spec(KINDS[0]), value)


@pytest.mark.parametrize("fault", ["scope", "independence", "subject", "child-verifier"])
def test_mapping_verification_never_becomes_set_verification(fault):
    value = fixture(KINDS[0])
    proof = value["verification"]
    if fault == "scope": proof["scope"] = "native_numerical_replay_of_all_acquisition_and_mapping"
    if fault == "independence": proof["independent"] = True
    if fault == "subject": proof["subject_ref"] = value["child_window"]["bundle_digest"]
    if fault == "child-verifier": proof["child_verification_id"] = "sha256:" + "0" * 64
    proof["verification_id"] = domain_digest(proof["schema"], _without(proof, "verification_id"))
    with pytest.raises(ContractRefusal): inspect_stream_session(profile_spec(KINDS[0]), value)


@pytest.mark.parametrize("fault", ["source-tree", "oit-pin", "covariance", "innovation", "nis", "rank", "condition", "cusum", "cusum-count", "final-state", "isolation", "overlaps", "authority", "reproduction", "time-order"])
def test_resealed_monitor_faults(fault):
    value = fixture(KINDS[1])
    if fault == "source-tree": value["runtimes"]["fdir"]["source_tree"] = "0" * 40
    if fault == "oit-pin": value["runtimes"]["fdir"]["companions"]["oit"]["revision"] = "0" * 40
    if fault == "reproduction": value["verification"]["reproduction"] = deepcopy(value["steps"][0])
    if fault == "time-order": change_source(value, lambda source: source["window_bundle_ids"].reverse())
    for step in monitor_steps(value):
        data = step["result"]["data"]
        row = data["rows"][0]
        if fault == "covariance": row["detection"]["innovation_covariance"][0][0] += 1.0
        if fault == "innovation": row["detection"]["raw_residual"][0] += 1.0
        if fault == "nis": row["detection"]["nis"] += 1.0
        if fault == "rank": row["observability"]["diagnostics"]["rank"] = True
        if fault == "condition": row["observability"]["diagnostics"]["condition_number"] = 2.0
        if fault == "cusum": row["cusum"]["observed_state"]["positive"] += 1.0
        if fault == "cusum-count": row["cusum"]["next_state"]["sample_count"] = True
        if fault == "final-state": data["final_state"]["sample_count"] += 1
        if fault == "isolation": row["isolability"].update(status="isolated", isolated_fault="sensor.bias")
        if fault == "overlaps": data["overlaps"][0]["residual_cross_covariance"] = "declared_zero"
        if fault == "authority": step["result"]["authority"]["state_admission"] = "performed"
    reseal(value)
    with pytest.raises(ContractRefusal): inspect_stream_session(profile_spec(KINDS[1]), value)


def test_held_oit_preserves_state_and_refuses_informative_promotion():
    value = fixture(KINDS[1], "held")
    assert inspect_stream_session(profile_spec(KINDS[1]), value)["status"] == "CONFORMANT"
    rows = value["steps"][0]["result"]["data"]["rows"]
    assert all(row["cusum"] is None and row["monitor_state_before"] == row["monitor_state_after"] for row in rows)
    assert value["steps"][0]["result"]["data"]["final_state"]["sample_count"] == 0
    for step in monitor_steps(value): step["result"]["data"]["rows"][0]["interpretation"]["diagnostic_drift_candidate"] = True
    reseal(value)
    with pytest.raises(ContractRefusal): inspect_stream_session(profile_spec(KINDS[1]), value)


def test_monitor_replay_cannot_reuse_original_verification_occurrence():
    old, new = fixture(KINDS[1]), fixture(KINDS[1], "replay")
    receipt = deepcopy(new["replay_receipts"][0])
    step = new["steps"][0]
    step["execution_id"] = old["verification"]["reproduction"]["execution_id"]
    step["result"]["execution_ref"] = step["execution_id"]
    reseal(new)
    receipt["replayed_bundle_digest"] = new["bundle_digest"]
    receipt["verification"]["reproduction"] = deepcopy(step)
    receipt["verification"]["verification_id"] = domain_digest(receipt["verification"]["schema"], _without(receipt["verification"], "verification_id"))
    receipt["replay_id"] = _digest(_without(receipt, "replay_id"))
    new["replay_receipts"] = [receipt]
    profile = profile_spec(KINDS[1])
    assert inspect_stream_session(profile, new)["status"] == "CONFORMANT"
    with pytest.raises(ContractRefusal): compare_stream_replay(profile, old, canonical(old), new, canonical(new))


@pytest.mark.parametrize("kind", KINDS)
def test_transport_bytes_and_replay_source_must_bind(kind):
    old, new = fixture(kind), fixture(kind, "replay")
    assert inspect_stream_session(profile_spec(kind), old, subject_bytes=json.dumps(old, indent=3).encode())["status"] == "CONFORMANT"
    wrong = deepcopy(old)
    wrong["session_id"] = "session-" + "0" * 32
    reseal(wrong)
    with pytest.raises(ContractRefusal): compare_stream_replay(profile_spec(kind), wrong, canonical(wrong), new, canonical(new))
    with pytest.raises(ContractRefusal): inspect_stream_session(profile_spec(kind), old, subject_bytes=canonical(wrong))


@pytest.mark.parametrize("kind", KINDS)
def test_cli_native_inspect_and_compare(kind):
    args = ["--profile", str(ROOT / "profiles" / (kind + ".v1.json")), "--session", str(FIXTURES / kind / "original.json")]
    for action in ("inspect", "compare"):
        command = [sys.executable, "-m", "icrh.cli", "workbench", action, *args]
        if action == "compare": command += ["--replayed-session", str(FIXTURES / kind / "replay.json")]
        result = subprocess.run(command, check=True, capture_output=True, timeout=30)
        assert json.loads(result.stdout)
