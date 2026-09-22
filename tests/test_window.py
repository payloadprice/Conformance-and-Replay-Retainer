"""Actual installed CIW fixtures and semantically resealed window faults."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import pytest
from jsonschema import Draft202012Validator

from icrh.canonical import ContractRefusal, bounded_json, bytes_digest, canonical, content_digest
from icrh.contracts import validate_profile
from icrh.window import compare_window_replay, inspect_window_session
from icrh.window_profile import profile_spec
from .conftest import ROOT, reseal_bundle, reseal_verification

DIRECTORY = ROOT / "fixtures/calibrated-window"
CASES = bounded_json((DIRECTORY / "fault-scenarios.json").read_bytes())["cases"]


def fixture(name="original"):
    raw = (DIRECTORY / (name + "-session.v1.json")).read_bytes()
    return raw, bounded_json(raw)


def inspect(value):
    return inspect_window_session(profile_spec(), value, subject_bytes=canonical(value))


def test_profile_original_and_real_fresh_replay():
    profile = profile_spec()
    assert validate_profile(profile) == bounded_json((ROOT / "profiles/calibrated-window-to-state.v1.json").read_bytes())
    raw, original = fixture()
    fresh_raw, fresh = fixture("replayed")
    result = compare_window_replay(profile, original, raw, fresh, fresh_raw)
    assert result["source"]["report"]["outcome"] == "CONFORMANCE_PASSED"
    assert result["source"]["report"]["replay_status"] == "REPLAY_INDETERMINATE"
    assert result["replay_receipt"]["outcome"] == "REPLAY_PASSED"
    Draft202012Validator(bounded_json((ROOT / "schemas/calibrated-window-replay.v1.json").read_bytes())).validate(result["replay_receipt"])
    assert original["steps"][2]["numerical_result"]["mean"] == 7
    assert original["steps"][2]["numerical_result"]["variance"] == 5.25


def reseal(value):
    """Rehash changed content, without pretending to execute a native provider."""
    for item in value["steps"]:
        result = item["result"]
        if item["runtime_ref"] in {"tbrt", "mcur"}:
            result["result_id"] = content_digest({k: v for k, v in result.items() if k != "result_id"})
            item["result_id"] = result["result_id"]
            item["numerical_result"] = {"operation_id": item["operation_id"], "data": deepcopy(result["data"])}
        item["numerical_result_id"] = content_digest(item["numerical_result"])
        item["request_sha256"] = content_digest(item["request"])
        item["result_sha256"] = content_digest(result)
    reseal_bundle(value)
    reseal_verification(value)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["case"])
def test_resealed_faults_refuse_for_declared_semantics(case):
    _, value = fixture()
    name = case["case"]
    evidence = value["source"]["evidence"][0]
    source = bounded_json(base64.b64decode(evidence["bytes_b64"]))
    if name == "unknown-crosscovariance": source["joint_covariance"]["cross_covariance_policy"] = "unknown"
    elif name == "nonlinear-mean-order": source["configuration"]["composition"]["transformation"] = "quadratic"
    elif name == "missing-synchronization": source["clock_model"]["synchronization_evidence_ids"] = []
    elif name == "expired-calibration": source["calibration_profile"]["valid_until"] = source["epoch"]
    elif name == "drop-shared-covariance": value["steps"][1]["result"]["data"]["temporal_covariance"][0][1] = 0
    elif name == "replace-time-value-covariance": value["steps"][1]["result"]["data"]["joint_time_value_covariance"][0][2] = 0
    elif name == "rewrite-raw-value": value["steps"][1]["result"]["data"]["samples"][0]["raw_value"] = 5
    elif name == "false-compatibility": value["steps"][1]["result"]["data"]["compatibility"]["uncertainty_commutes"] = False
    elif name == "substitute-window-covariance": value["steps"][2]["request"]["uncertainty"]["matrix"][0][1] = 0
    elif name == "false-verification-independence": value["verification"]["independent"] = True
    elif name == "runtime-pin-substitution": value["runtimes"]["mcur"]["revision"] = "a" * 40
    else: raise AssertionError("unimplemented fixed fault case")
    raw = canonical(source)
    evidence.update(bytes_b64=base64.b64encode(raw).decode(), artifact_ref=bytes_digest(raw), sha256=bytes_digest(raw))
    value["source"]["experiment_digest"] = content_digest(source)
    value["configuration"] = deepcopy(source["configuration"])
    # Preserve the original byte representation for output-only faults so the
    # expected request still binds the same source reference.
    if name not in {"unknown-crosscovariance", "nonlinear-mean-order", "missing-synchronization", "expired-calibration"}:
        _, original = fixture()
        value["source"] = deepcopy(original["source"])
    reseal(value)
    with pytest.raises(ContractRefusal, match=case["refusal"]): inspect(value)


def test_replay_must_bind_the_supplied_original_and_fresh_occurrences():
    raw, original = fixture()
    fresh_raw, fresh = fixture("replayed")
    fresh["replay_receipts"][0]["source_bundle_digest"] = "sha256:" + "0" * 64
    receipt = fresh["replay_receipts"][0]
    receipt["replay_id"] = content_digest({k: v for k, v in receipt.items() if k != "replay_id"})
    with pytest.raises(ContractRefusal, match="supplied original"):
        compare_window_replay(profile_spec(), original, raw, fresh, canonical(fresh))
    with pytest.raises(ContractRefusal, match="supplied original"):
        compare_window_replay(profile_spec(), original, raw, original, raw)


def test_cli_compares_window_profile():
    result = subprocess.run([sys.executable, "-m", "icrh.cli", "telemetry", "compare", "--profile",
        str(ROOT / "profiles/calibrated-window-to-state.v1.json"), "--session", str(DIRECTORY / "original-session.v1.json"),
        "--replayed-session", str(DIRECTORY / "replayed-session.v1.json")], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["replay_receipt"]["outcome"] == "REPLAY_PASSED"
