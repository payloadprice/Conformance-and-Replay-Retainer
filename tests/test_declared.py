"""Immutable profiles, actual-provider fixtures and independently resealed faults."""
from copy import deepcopy
import json
from pathlib import Path
import struct
import subprocess
import sys

import pytest
from jsonschema import Draft202012Validator

from icrh.canonical import ContractRefusal, canonical
from icrh.contracts import validate_profile
from icrh.declared import inspect_declared_session, compare_declared_replay, _commit, _digest, _hash, _without
from icrh.declared_profiles import PINS, profile_spec

ROOT = Path(__file__).resolve().parents[1]


def fixture(kind, name="original"):
    return json.loads((ROOT / "fixtures/declared-workloads" / kind / (name + ".json")).read_bytes())


def reseal_step(step):
    step["result"]["result_id"] = _digest(_without(step["result"], "result_id"))
    step["result_id"] = step["result"]["result_id"]
    step["result_sha256"] = _digest(step["result"])
    step["numerical_result"] = {"operation_id": step["operation_id"], "data": deepcopy(step["result"]["data"])}
    step["numerical_result_id"] = _digest(step["numerical_result"])


def reseal(bundle):
    bundle["bundle_digest"] = _digest(_without(bundle, "bundle_digest", "verification", "replay_receipts"))
    v = bundle["verification"]
    v["subject_ref"] = bundle["bundle_digest"]
    v["runtime_digest"] = _digest(bundle["runtimes"])
    v["verification_id"] = _hash(v["schema"].encode() + b"\0" + canonical(_without(v, "verification_id")))


@pytest.mark.parametrize("kind", PINS)
def test_native_fixtures_conform_and_replay(kind):
    profile = profile_spec(kind)
    committed = json.loads((ROOT / "profiles" / (kind + ".v1.json")).read_bytes())
    assert validate_profile(committed) == profile
    Draft202012Validator(json.loads((ROOT / "schemas/instrument-profile.v1.json").read_bytes())).validate(profile)
    old, new = fixture(kind), fixture(kind, "replay")
    report = inspect_declared_session(profile, old, subject_bytes=canonical(old))
    assert report["status"] == "CONFORMANT" and report["authority"]["sensor_fusion"] == "not_performed"
    compared = compare_declared_replay(profile, old, canonical(old), new, canonical(new))
    assert compared["replay_receipt"]["outcome"] == "REPLAY_PASSED"
    with pytest.raises(ContractRefusal):
        inspect_declared_session(profile, fixture(kind, "fault"))


@pytest.mark.parametrize("kind", PINS)
@pytest.mark.parametrize("fault", ["runtime", "independence", "reused-reproduction", "source-bytes", "fusion", "program-injection"])
def test_resealed_authority_identity_and_input_faults(kind, fault):
    value = fixture(kind)
    if fault == "runtime": next(iter(value["runtimes"].values()))["revision"] = "0" * 40
    if fault == "independence": value["verification"]["independent"] = True
    if fault == "reused-reproduction": value["verification"]["reproduction"] = deepcopy(value["steps"][0])
    if fault == "source-bytes": value["source"]["evidence"][0]["bytes_b64"] += "IA=="
    for step in (value["steps"][0], value["verification"]["reproduction"]):
        if fault == "fusion": step["result"]["authority"]["sensor_fusion"] = "performed"
        if fault == "program-injection": step["request"]["engine"] = "/untrusted/engine"
        step["request_sha256"] = _digest(step["request"])
        reseal_step(step)
    reseal(value)
    with pytest.raises(ContractRefusal): inspect_declared_session(profile_spec(kind), value)


def test_resealed_numerically_wrong_native_output_is_refused_by_oracle():
    value = fixture("numerical-heat")
    for step in (value["steps"][0], value["verification"]["reproduction"]):
        data = step["result"]["data"]
        data["values"][2] = 999
        raw = struct.pack("<5q", *data["values"])
        data["output"] = raw.hex()
        data["output_identity"] = _commit("output", raw)
        data["computation_identity"] = _commit("computation", *(bytes.fromhex(data[k]) for k in ("program_identity", "input_identity", "output_identity")), struct.pack("<I", 0))
        reseal_step(step)
    reseal(value)
    with pytest.raises(ContractRefusal, match="oracle"):
        inspect_declared_session(profile_spec("numerical-heat"), value)


def test_resealed_schematic_topology_and_retrieval_change_is_refused():
    for field in ("edges", "neighborhoods", "certificate"):
        value = fixture("schematic-assessment")
        for step in (value["steps"][0], value["verification"]["reproduction"]):
            data = step["result"]["data"]
            if field == "edges": data["schematic"]["edges"].pop()
            if field == "neighborhoods": data["neighborhoods"]["x"] = ["x"]
            if field == "certificate": data["schematic"]["nodes"][0]["attrs"]["result"] = "SAMPLED"
            reseal_step(step)
        reseal(value)
        with pytest.raises(ContractRefusal): inspect_declared_session(profile_spec("schematic-assessment"), value)


@pytest.mark.parametrize("kind", PINS)
def test_wrong_replay_source_or_runtime_refuses(kind):
    old, new = fixture(kind), fixture(kind, "replay")
    old["session_id"] = "session-" + "0" * 32
    reseal(old)
    with pytest.raises(ContractRefusal):
        compare_declared_replay(profile_spec(kind), old, canonical(old), new, canonical(new))


@pytest.mark.parametrize("kind", PINS)
def test_profile_cannot_enable_new_engine_or_widen_budget(kind):
    for field, value in [("engine_id", "arbitrary.execute"), ("claim_scope", "physical_truth"), ("limits", {"max_session_bytes": 2**30})]:
        profile = profile_spec(kind)
        profile[field] = value
        with pytest.raises(ContractRefusal): validate_profile(profile)


@pytest.mark.parametrize("kind", PINS)
def test_cli_inspection_and_comparison(kind):
    base = [sys.executable, "-m", "icrh.cli", "workbench"]
    paths = ["--profile", str(ROOT / "profiles" / (kind + ".v1.json")), "--session", str(ROOT / "fixtures/declared-workloads" / kind / "original.json")]
    inspected = subprocess.run(base + ["inspect"] + paths, check=True, capture_output=True, timeout=20)
    assert json.loads(inspected.stdout)["status"] == "CONFORMANT"
    compared = subprocess.run(base + ["compare"] + paths + ["--replayed-session", str(ROOT / "fixtures/declared-workloads" / kind / "replay.json")], check=True, capture_output=True, timeout=20)
    assert json.loads(compared.stdout)["replay_receipt"]["outcome"] == "REPLAY_PASSED"
