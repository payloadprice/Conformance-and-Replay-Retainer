"""Actual native fixtures and resealed adversarial integration cases."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import struct
import sys

import pytest
from jsonschema import Draft202012Validator

from icrh.canonical import ContractRefusal, canonical
from icrh.companions import numerical_projection
from icrh.contracts import validate_profile
from icrh.declared import _digest, _hash, _without
from icrh.integrated import inspect_integrated_session, compare_integrated_replay
from icrh.integrated_profiles import PINS, profile_spec
from icrh.spatial import inspect_spatial_view

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures/integrated-modules"


def fixture(kind, name="original"):
    return json.loads((FIXTURES / kind / (name + ".json")).read_bytes())


def steps(bundle):
    return bundle["steps"][0], bundle["verification"]["reproduction"]


def reseal_step(step):
    result = step["result"]
    result["result_id"] = _digest(_without(result, "result_id"))
    step["result_id"] = result["result_id"]
    step["request_sha256"] = _digest(step["request"])
    step["result_sha256"] = _digest(result)
    step["numerical_result"] = numerical_projection(result["data"]) if step["operation_id"] == "ciw.schematic-companions.v1" else {"operation_id": step["operation_id"], "data": deepcopy(result["data"])}
    step["numerical_result_id"] = _digest(step["numerical_result"])


def reseal(bundle):
    for step in steps(bundle): reseal_step(step)
    bundle["bundle_digest"] = _digest(_without(bundle, "bundle_digest", "verification", "replay_receipts"))
    v = bundle["verification"]
    v["subject_ref"] = bundle["bundle_digest"]
    v["runtime_digest"] = _digest(bundle["runtimes"])
    v["verification_id"] = _hash(v["schema"].encode() + b"\0" + canonical(_without(v, "verification_id")))


@pytest.mark.parametrize("kind", PINS)
def test_native_fixtures_independently_conform_and_replay(kind):
    profile = profile_spec(kind)
    assert validate_profile(json.loads((ROOT / "profiles" / (kind + ".v1.json")).read_bytes())) == profile
    Draft202012Validator(json.loads((ROOT / "schemas/instrument-profile.v1.json").read_bytes())).validate(profile)
    old, new = fixture(kind), fixture(kind, "replay")
    assert (FIXTURES / kind / "source.json").read_bytes() == base64.b64decode(old["source"]["evidence"][0]["bytes_b64"])
    report = inspect_integrated_session(profile, old, subject_bytes=canonical(old))
    assert report["status"] == "CONFORMANT"
    assert report["subject_bytes_sha256"] == _hash(canonical(old))
    assert report["authority"]["state_admission"] == "not_performed"
    assert compare_integrated_replay(profile, old, canonical(old), new, canonical(new))["replay_receipt"]["outcome"] == "REPLAY_PASSED"
    with pytest.raises(ContractRefusal): inspect_integrated_session(profile, fixture(kind, "fault"))


@pytest.mark.parametrize("kind", PINS)
@pytest.mark.parametrize("fault", ["runtime", "authority", "independence", "execution-reuse", "evidence-bytes", "request-injection"])
def test_resealed_integrity_and_authority_faults(kind, fault):
    value = fixture(kind)
    if fault == "runtime": next(iter(value["runtimes"].values()))["revision"] = "0" * 40
    if fault == "independence": value["verification"]["independent"] = True
    if fault == "execution-reuse": value["verification"]["reproduction"] = deepcopy(value["steps"][0])
    if fault == "evidence-bytes": value["source"]["evidence"][0]["bytes_b64"] += "IA=="
    for step in steps(value):
        if fault == "authority": step["result"]["authority"]["state_admission"] = "performed"
        if fault == "request-injection": step["request"]["engine_path"] = "/untrusted/provider"
    reseal(value)
    with pytest.raises(ContractRefusal): inspect_integrated_session(profile_spec(kind), value)


@pytest.mark.parametrize("kind", PINS)
def test_replay_transport_and_source_are_separate_identities(kind):
    old, new = fixture(kind), fixture(kind, "replay")
    pretty = json.dumps(old, indent=3).encode()
    compact = canonical(old)
    assert inspect_integrated_session(profile_spec(kind), old, subject_bytes=pretty)["subject_ref"] == old["bundle_digest"]
    assert _hash(pretty) != _hash(compact)
    wrong = deepcopy(old)
    wrong["session_id"] = "session-" + "0" * 32
    reseal(wrong)
    with pytest.raises(ContractRefusal):
        compare_integrated_replay(profile_spec(kind), wrong, canonical(wrong), new, canonical(new))
    with pytest.raises(ContractRefusal): inspect_integrated_session(profile_spec(kind), old, subject_bytes=canonical(wrong))


@pytest.mark.parametrize("kind", PINS)
def test_replay_runtime_paths_may_relocate_but_original_receipt_stays_bound(kind):
    old, new = fixture(kind), fixture(kind, "replay")
    def relocate(value):
        if isinstance(value, dict):
            if value.get("schema") == "ciw.subprocess-runtime.v1":
                value["repository_root"] = "/relocated/provider"
                value["python_executable"] = "/relocated/python"
            for child in value.values(): relocate(child)
    relocate(new["runtimes"])
    reseal(new)
    receipt = new["replay_receipts"][0]
    receipt["replayed_bundle_digest"] = new["bundle_digest"]
    receipt["replay_id"] = _digest(_without(receipt, "replay_id"))
    profile = profile_spec(kind)
    assert inspect_integrated_session(profile, new)["replay_source_binding"] == "requires_original_bundle"
    assert compare_integrated_replay(profile, old, canonical(old), new, canonical(new))["replay_receipt"]["outcome"] == "REPLAY_PASSED"
    v = receipt["verification"]
    v["runtime_digest"] = "sha256:" + "0" * 64
    v["verification_id"] = _hash(v["schema"].encode() + b"\0" + canonical(_without(v, "verification_id")))
    receipt["replay_id"] = _digest(_without(receipt, "replay_id"))
    assert inspect_integrated_session(profile, new)["replay_source_binding"] == "requires_original_bundle"
    with pytest.raises(ContractRefusal): compare_integrated_replay(profile, old, canonical(old), new, canonical(new))


@pytest.mark.parametrize("kind", PINS)
def test_fixed_profile_cannot_select_code_or_widen_limits(kind):
    for field, replacement in (("engine_id", "custom.execute"), ("limits", {"max_session_bytes": 2**30}), ("claim_scope", "physical_truth")):
        profile = profile_spec(kind)
        profile[field] = replacement
        with pytest.raises(ContractRefusal): validate_profile(profile)


@pytest.mark.parametrize("fault", ["derivative", "dependent-binding", "covariance", "covariance-shape", "basis", "boolean-rank", "eligibility", "lyapunov", "topology", "scope", "native-reuse", "upstream", "upstream-input", "companion-pin"])
def test_resealed_schematic_companion_faults(fault):
    value = fixture("schematic-companions")
    if fault == "upstream": value["upstream_binding"]["result_id"] = "sha256:" + "0" * 64
    if fault == "companion-pin": value["runtimes"]["sra"]["companions"]["jspt"]["revision"] = "0" * 40
    if fault == "native-reuse": value["verification"]["reproduction"]["result"]["data"] = deepcopy(value["steps"][0]["result"]["data"])
    for step in steps(value):
        data = step["result"]["data"]
        nodes = {n["id"]: n["attrs"] for n in data["schematic"]["nodes"]}
        target = data["function_id"]
        if fault == "derivative": nodes["cert:jspt:" + target]["A"] = [[-99.0]]
        if fault == "dependent-binding": nodes["cert:jspt.cov:" + target]["source_result_ref"] = "sha256:" + "0" * 64
        if fault == "covariance":
            nodes["cert:jspt.cov:" + target]["sigma_y"] = [[999.0]]
            data["events"][2]["detail"]["sigma_y"] = [[999.0]]
        if fault == "covariance-shape":
            nodes["cert:jspt.cov:" + target]["sigma_y"][0].append(99.0)
            data["events"][2]["detail"]["sigma_y"][0].append(99.0)
        if fault == "basis": nodes["cert:jspt.structure:" + target]["visible"] = [[0.0]]
        if fault == "boolean-rank": data["events"][1]["detail"]["rank"] = True
        if fault == "eligibility": data["decisions_before"] = data["decisions_after"] = []
        if fault == "lyapunov":
            nodes["cert:lyapunov:" + target]["V"] = 999.0
            data["events"][3]["detail"]["V"] = 999.0
        if fault == "topology": data["schematic"]["edges"].pop(0)
        if fault == "scope": data["scope"]["equilibrium_status"] = "established"
        if fault == "upstream-input":
            step["input_refs"] = step["input_refs"][:1]
            step["result"]["input_refs"] = step["input_refs"][:]
    reseal(value)
    with pytest.raises(ContractRefusal): inspect_integrated_session(profile_spec("schematic-companions"), value)


@pytest.mark.parametrize("name", ["held", "refused"])
def test_bim_unusable_observation_preserves_native_world(name):
    value = fixture("bim-quantity", name)
    assert inspect_integrated_session(profile_spec("bim-quantity"), value)["status"] == "CONFORMANT"
    data = value["steps"][0]["result"]["data"]
    assert data["status"] == name and data["prior"] == data["posterior"]
    for step in steps(value): step["result"]["data"].update(status="accepted", reason="conditioned")
    reseal(value)
    with pytest.raises(ContractRefusal): inspect_integrated_session(profile_spec("bim-quantity"), value)


@pytest.mark.parametrize("fault", ["mean", "covariance", "ledger-provenance", "verification", "world", "target", "frame"])
def test_bim_resealed_native_bindings(fault):
    value = fixture("bim-quantity")
    for step in steps(value):
        data = step["result"]["data"]
        if fault == "mean": data["posterior"]["mean"][0] += .1
        if fault == "covariance": data["posterior"]["covariance"][0][0] += .1
        if fault == "world": data["posterior"]["world_digest"] = "0" * 64
        if fault == "target": data["target"]["quantity"] = "AnotherQuantity"
        if fault == "frame": data["model_frame"] = "invented_frame"
        if fault in ("ledger-provenance", "verification"):
            event = data["ledger"]["events"][1]
            if fault == "ledger-provenance": event["provenance"]["cross_covariance_policy"] = "unknown"
            else: event["verification"]["results"][0]["status"] = "FAIL"
            event["event_hash"] = _hash(canonical(_without(event, "event_hash")))[7:]
            data["ledger"]["integrity"]["head"] = event["event_hash"]
            data["ledger_replay"]["head"] = event["event_hash"]
    reseal(value)
    with pytest.raises(ContractRefusal): inspect_integrated_session(profile_spec("bim-quantity"), value)


@pytest.mark.parametrize("fault", ["content", "null", "checkpoint", "fingerprint", "native-version", "vendor"])
def test_acquisition_resealed_lineage_faults(fault):
    value = fixture("acquired-dataset")
    if fault == "vendor": value["runtimes"]["ppda"]["vendor"]["revision"] = "0" * 40
    for step in steps(value):
        data = step["result"]["data"]
        if fault == "content": data["evidence"]["observations"][0]["content"]["sequence"] = 99
        if fault == "null":
            candidates = [o for o in data["evidence"]["observations"] if "raw_value" in o["content"] and o["content"]["raw_value"] is None]
            assert candidates
            candidates[0]["content"]["raw_value"] = 0.0
        if fault == "checkpoint": data["runs"][1]["checkpoint_before"]["position"] = "000000000999"
        if fault == "fingerprint": data["restored_pool_fingerprint"] = "0" * 64
        if fault == "native-version": data["adapter_version"] = "0" * 64
    reseal(value)
    with pytest.raises(ContractRefusal): inspect_integrated_session(profile_spec("acquired-dataset"), value)


def reseal_bim_native(data):
    module = data["ledger"]["events"][0]["operation"]["module_digest"]
    pack = lambda values: struct.pack("<" + "d" * len(values), *values)
    for state in (data["prior"], data["posterior"]):
        raw = [i for i, q in enumerate(state["quantities"]) if q["role"] == "raw"]
        state["belief_digest"] = _hash(pack([state["mean"][i] for i in raw]) + pack([state["covariance"][i][j] for i in raw for j in raw]))[7:]
        state["world_digest"] = _hash(module.encode() + pack(state["mean"]) + pack([v for row in state["covariance"] for v in row]))[7:]
    previous = "0" * 64
    for index, event in enumerate(data["ledger"]["events"]):
        event["prior_world_digest"] = data["prior"]["world_digest"]
        event["result_world_digest"] = data["prior" if index == 0 else "posterior"]["world_digest"]
        if index == 0: event["operation"]["belief_digest"] = data["prior"]["belief_digest"]
        event["previous_hash"] = previous
        event["event_hash"] = _hash(canonical(_without(event, "event_hash")))[7:]
        previous = event["event_hash"]
    data["ledger"]["integrity"]["head"] = previous
    data["ledger_replay"].update(head=previous, world_digest=data["posterior"]["world_digest"])


def test_native_and_outer_resealing_cannot_hide_indefinite_raw_covariance():
    value = fixture("bim-quantity", "held")
    for step in steps(value):
        data = step["result"]["data"]
        data["prior"]["covariance"][0][1] = data["prior"]["covariance"][1][0] = 1.0
        data["posterior"] = deepcopy(data["prior"])
        reseal_bim_native(data)
    reseal(value)
    with pytest.raises(ContractRefusal, match="positive semidefinite"):
        inspect_integrated_session(profile_spec("bim-quantity"), value)


def test_native_and_outer_resealing_cannot_hide_wrong_scalar_conditioning():
    value = fixture("bim-quantity")
    for step in steps(value):
        data = step["result"]["data"]
        data["posterior"]["mean"][0] += .1
        reseal_bim_native(data)
    reseal(value)
    with pytest.raises(ContractRefusal, match="independent oracle"):
        inspect_integrated_session(profile_spec("bim-quantity"), value)


def test_spatial_view_does_not_fabricate_execution():
    value = fixture("geographic-context", "spatial-view")
    report = inspect_spatial_view(value, subject_bytes=canonical(value))
    assert report["status"] == "CONFORMANT" and report["authority"]["execution"] == "not_performed"
    assert report["replay"] == "not_applicable_read_only_projection"
    for field in ("execution_id", "verification_id", "result_id"):
        wrong = deepcopy(value)
        wrong[field] = "invented"
        with pytest.raises(ContractRefusal): inspect_spatial_view(wrong)


@pytest.mark.parametrize("fault", ["coordinates", "frame-ref", "validity", "status", "dynamic", "bytes"])
def test_resealed_spatial_source_faults(fault):
    value = fixture("geographic-context", "spatial-view")
    descriptor = value["source"]
    source = json.loads(base64.b64decode(descriptor["bytes_b64"]))
    if fault == "coordinates": source["snapshot"]["nodes"][0]["geometry"]["coordinates"][1] = 91
    if fault == "frame-ref": source["snapshot"]["nodes"][0]["provenance"]["evidence"] = ["different-reference"]
    if fault == "validity": source["snapshot"]["nodes"][0]["provenance"]["validTo"] = source["snapshot"]["timeRange"]["end"]
    if fault == "status": source["states"][0]["status"] = "invented"
    if fault == "dynamic": source["snapshot"]["routes"] = [{"id": "fabricated"}]
    raw = canonical(source)
    descriptor.update(bytes_b64=base64.b64encode(raw).decode(), evidence_id=_hash(raw), byte_count=len(raw))
    descriptor["source_id"] = "source:" + _digest(_without(descriptor, "source_id", "bytes_b64"))
    if fault == "bytes": descriptor["bytes_b64"] += "IA=="
    with pytest.raises(ContractRefusal): inspect_spatial_view(value)


@pytest.mark.parametrize("kind", PINS)
def test_installed_command_interface(kind):
    common = ["--profile", str(ROOT / "profiles" / (kind + ".v1.json")), "--session", str(FIXTURES / kind / "original.json")]
    for action in ("inspect", "compare"):
        command = [sys.executable, "-m", "icrh.cli", "workbench", action] + common
        if action == "compare": command += ["--replayed-session", str(FIXTURES / kind / "replay.json")]
        result = subprocess.run(command, capture_output=True, check=True, timeout=30)
        assert json.loads(result.stdout)
