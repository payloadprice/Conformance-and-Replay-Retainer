"""Native retained fixtures, independent formulas, and resealed adverse claims."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

from jsonschema import Draft202012Validator
import pytest

from icrh.canonical import ContractRefusal, canonical
from icrh.contracts import validate_profile
from icrh.declared import _digest, _hash, _without
from icrh.geodesic import compare_geodesic_replay, inspect_geodesic_session
from icrh.geodesic_math import source_contract
from icrh.geodesic_profiles import PINS, profile_spec

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures/geodesic-reference"


def fixture(kind, name="original"):
    return json.loads((FIXTURES / kind / (name + ".json")).read_bytes())


def steps(value):
    return value["steps"][0], value["verification"]["reproduction"]


def reseal_step(step):
    result = step["result"]
    result["result_id"] = _digest(_without(result, "result_id"))
    step["result_id"] = result["result_id"]
    step["request_sha256"] = _digest(step["request"])
    step["result_sha256"] = _digest(result)
    step["numerical_result"] = {"operation_id": step["operation_id"], "data": deepcopy(result["data"])}
    step["numerical_result_id"] = _digest(step["numerical_result"])


def reseal(value):
    for step in steps(value): reseal_step(step)
    value["bundle_digest"] = _digest(_without(value, "bundle_digest", "verification", "replay_receipts"))
    v = value["verification"]
    v["subject_ref"] = value["bundle_digest"]
    v["runtime_digest"] = _digest(value["runtimes"])
    v["verification_id"] = _hash(v["schema"].encode() + b"\0" + canonical(_without(v, "verification_id")))


@pytest.mark.parametrize("kind", PINS)
def test_native_pairs_conform_without_claiming_provider_execution(kind, monkeypatch):
    def forbid(*args, **kwargs): raise AssertionError("a retained inspection must not execute a process")
    monkeypatch.setattr(subprocess, "run", forbid)
    profile = profile_spec(kind)
    assert validate_profile(json.loads((ROOT / "profiles" / (kind + ".v1.json")).read_bytes())) == profile
    Draft202012Validator(json.loads((ROOT / "schemas/instrument-profile.v1.json").read_bytes())).validate(profile)
    old, new = fixture(kind), fixture(kind, "replay")
    assert (FIXTURES / kind / "source.json").read_bytes() == base64.b64decode(old["source"]["evidence"][0]["bytes_b64"])
    report = inspect_geodesic_session(profile, old, subject_bytes=canonical(old))
    assert report["status"] == "CONFORMANT"
    assert report["execution_performed"] is False
    assert report["replay_status"] == "REPLAY_INDETERMINATE"
    assert report["numerical_replay"] == "not_performed_by_inspection"
    assert report["authority"]["physical_truth"] == "not_established"
    comparison = compare_geodesic_replay(profile, old, canonical(old), new, canonical(new))
    assert comparison["replay_receipt"]["outcome"] == "REPLAY_PASSED"
    assert comparison["replay_receipt"]["execution_performed"] is False
    assert comparison["replayed"]["replay_source_binding"] == "requires_original_bundle"


@pytest.mark.parametrize("kind", PINS)
@pytest.mark.parametrize("fault", ["revision", "tree", "adapter", "python", "numpy", "dependencies", "authority", "independence", "execution-reuse", "evidence", "request"])
def test_resealed_identity_and_authority_faults(kind, fault):
    value = fixture(kind)
    runtime = next(iter(value["runtimes"].values()))
    if fault == "revision": runtime["revision"] = "0" * 40
    if fault == "tree": runtime["source_tree"] = "0" * 40
    if fault == "adapter": runtime["adapter_version"] = "invented"
    if fault == "python": runtime["python_version"] = "0.0.0"
    if fault == "numpy": runtime["dependencies"]["numpy"] = None
    if fault == "dependencies": runtime["dependencies"]["command"] = "arbitrary"
    if fault == "independence": value["verification"]["independent"] = True
    if fault == "execution-reuse": value["verification"]["reproduction"] = deepcopy(value["steps"][0])
    if fault == "evidence": value["source"]["evidence"][0]["bytes_b64"] += "IA=="
    for step in steps(value):
        if fault == "authority": step["result"]["authority"]["state_admission"] = "performed"
        if fault == "request": step["request"]["provider_path"] = "/arbitrary/code"
    reseal(value)
    with pytest.raises(ContractRefusal): inspect_geodesic_session(profile_spec(kind), value)


@pytest.mark.parametrize("kind", PINS)
def test_transport_and_replay_source_bindings_are_separate(kind):
    old, new = fixture(kind), fixture(kind, "replay")
    pretty = json.dumps(old, indent=2).encode()
    compact = canonical(old)
    first = inspect_geodesic_session(profile_spec(kind), old, subject_bytes=pretty)
    second = inspect_geodesic_session(profile_spec(kind), old, subject_bytes=compact)
    assert first["subject_ref"] == second["subject_ref"]
    assert first["report_id"] != second["report_id"]
    assert first["subject_bytes_sha256"] == _hash(pretty)
    wrong = deepcopy(old)
    wrong["session_id"] = "session-" + "0" * 32
    reseal(wrong)
    with pytest.raises(ContractRefusal): inspect_geodesic_session(profile_spec(kind), old, subject_bytes=canonical(wrong))
    with pytest.raises(ContractRefusal): compare_geodesic_replay(profile_spec(kind), wrong, canonical(wrong), new, canonical(new))
    with pytest.raises(ContractRefusal): compare_geodesic_replay(profile_spec(kind), old, compact, old, compact)


@pytest.mark.parametrize("kind", PINS)
def test_profile_cannot_widen_the_compiled_budget(kind):
    profile = profile_spec(kind)
    profile["limits"]["max_steps"] = 3
    with pytest.raises(ContractRefusal): validate_profile(profile)


@pytest.mark.parametrize("kind", PINS)
def test_replay_can_relocate_paths_but_receipt_binds_original_runtime(kind):
    old, new = fixture(kind), fixture(kind, "replay")
    for runtime in new["runtimes"].values():
        runtime["repository_root"] = "/relocated/provider"
        runtime["python_executable"] = "/relocated/python"
    reseal(new)
    receipt = new["replay_receipts"][0]
    receipt["replayed_bundle_digest"] = new["bundle_digest"]
    receipt["replay_id"] = _digest(_without(receipt, "replay_id"))
    assert compare_geodesic_replay(profile_spec(kind), old, canonical(old), new, canonical(new))["replay_receipt"]["outcome"] == "REPLAY_PASSED"
    receipt["verification"]["runtime_digest"] = _digest(new["runtimes"])
    v = receipt["verification"]
    v["verification_id"] = _hash(v["schema"].encode() + b"\0" + canonical(_without(v, "verification_id")))
    receipt["replay_id"] = _digest(_without(receipt, "replay_id"))
    with pytest.raises(ContractRefusal): compare_geodesic_replay(profile_spec(kind), old, canonical(old), new, canonical(new))


@pytest.mark.parametrize("fault", ["length", "cover", "crossing", "winding", "physical", "covariance"])
def test_flat_analytic_and_quotient_faults_even_after_rehash(fault):
    value = fixture("flat-torus-reference")
    for step in steps(value):
        data = step["result"]["data"]
        geometry = data["reference"]["geometry"]
        if fault == "length": geometry["length"] += .1
        if fault == "cover": data["trajectory"]["cover_points"][-1]["re"] += .1
        if fault == "crossing": data["trajectory"]["crossings"].pop()
        if fault == "winding": geometry["winding"][0] += 1
        if fault == "physical": data["reference"]["claim_scope"] = "physical-geometry"
        if fault == "covariance": data["covariance"] = [[1, 0], [0, 1]]
        data["reference"]["geometry_digest"] = _digest(geometry)[7:]
    reseal(value)
    with pytest.raises(ContractRefusal): inspect_geodesic_session(profile_spec("flat-torus-reference"), value)


@pytest.mark.parametrize("fault", ["transfer", "covariance", "units", "frame", "measured", "validity", "convergence", "embedding", "source-digest"])
def test_curved_analytic_covariance_and_scope_faults_even_after_rehash(fault):
    value = fixture("curved-path-transfer")
    for step in steps(value):
        data = step["result"]["data"]
        record = data["record"]
        if fault == "transfer": record["a"][-1] += .1
        if fault == "covariance": data["propagated_covariance"][-1][0][1] += .01
        if fault == "units": record["units"]["length"] = "mm" if record["units"]["length"] != "mm" else "m"
        if fault == "frame": record["frame"] = "world"
        if fault == "measured": record["covariance"]["basis"] = "measured"
        if fault == "validity": record["validity"]["directions"].append("lateral")
        if fault == "convergence": record["resolution"]["convergence"]["established"] = True
        if fault == "embedding": record["geometry"] = {"physical": True}
        if fault == "source-digest": record["source_digest"] = "sha256:" + "0" * 32
    reseal(value)
    with pytest.raises(ContractRefusal): inspect_geodesic_session(profile_spec("curved-path-transfer"), value)


@pytest.mark.parametrize("kind", PINS)
def test_numeric_projection_requires_canonical_types(kind):
    value = fixture(kind)
    numerical = value["steps"][0]["numerical_result"]
    if kind == "flat-torus-reference": numerical["data"]["reference"]["geometry"]["area"] = 1
    else: numerical["data"]["record"]["arclength"][0] = 0
    value["steps"][0]["numerical_result_id"] = _digest(numerical)
    value["bundle_digest"] = _digest(_without(value, "bundle_digest", "verification", "replay_receipts"))
    with pytest.raises(ContractRefusal, match="numerical projection"): inspect_geodesic_session(profile_spec(kind), value)


@pytest.mark.parametrize("kind", PINS)
@pytest.mark.parametrize("number", [True, "0.1", 9007199254740993, float("inf")])
def test_source_refuses_non_numeric_or_lossy_number(kind, number):
    source = fixture(kind, "source")
    if kind == "flat-torus-reference": source["tau"][0] = number
    else: source["initial_perturbation"][0] = number
    with pytest.raises(ContractRefusal): source_contract(kind, source)


def test_curved_source_refuses_unresolved_grid_and_indefinite_covariance():
    source = fixture("curved-path-transfer", "source")
    source.update(arclength=[0.0, 1.0], gaussian_curvature=1.0)
    with pytest.raises(ContractRefusal): source_contract("curved-path-transfer", source)
    source = fixture("curved-path-transfer", "source")
    source["starting_covariance"]["matrix"] = [[1.0, 2.0], [2.0, 1.0]]
    with pytest.raises(ContractRefusal): source_contract("curved-path-transfer", source)


def test_curved_decimal_step_boundary_and_covariance_magnitude():
    source = fixture("curved-path-transfer", "source")
    source.update(arclength=[i / 10 for i in range(11)], gaussian_curvature=1.0)
    source_contract("curved-path-transfer", source)
    source["starting_covariance"]["matrix"] = [[2.0, 0.0], [0.0, 2.0]]
    with pytest.raises(ContractRefusal): source_contract("curved-path-transfer", source)


@pytest.mark.parametrize("case,kind", [("curved-zero", "curved-path-transfer"), ("curved-negative", "curved-path-transfer"),
                                     ("flat-oblique", "flat-torus-reference")])
def test_native_zero_negative_curvature_and_oblique_quotient_pairs(case, kind):
    old, new = fixture(case), fixture(case, "replay")
    result = compare_geodesic_replay(profile_spec(kind), old, canonical(old), new, canonical(new))
    assert result["replay_receipt"]["outcome"] == "REPLAY_PASSED"


def test_initial_identity_is_exact_even_inside_solver_allowance():
    value = fixture("curved-path-transfer")
    for step in steps(value):
        data = step["result"]["data"]
        record = data["record"]
        scale = 1.00001
        record["a"][0] = scale
        data["separation"][0] *= scale
        data["determinant"][0] = scale
        data["propagated_covariance"][0][0][0] *= scale * scale
        data["propagated_covariance"][0][0][1] *= scale
        data["propagated_covariance"][0][1][0] *= scale
        record["validity"]["max_heading"] /= scale
    reseal(value)
    with pytest.raises(ContractRefusal, match="initial condition"):
        inspect_geodesic_session(profile_spec("curved-path-transfer"), value)


@pytest.mark.parametrize("kind", PINS)
def test_source_byte_budget_includes_whitespace(kind):
    value = fixture(kind)
    evidence = value["source"]["evidence"][0]
    raw = base64.b64decode(evidence["bytes_b64"]) + b" " * 32768
    evidence.update(artifact_ref=_hash(raw), sha256=_hash(raw), bytes_b64=base64.b64encode(raw).decode())
    for step in steps(value):
        step["input_refs"] = [_hash(raw)]
        step["result"]["input_refs"] = [_hash(raw)]
    reseal(value)
    with pytest.raises(ContractRefusal): inspect_geodesic_session(profile_spec(kind), value)


@pytest.mark.parametrize("kind", PINS)
def test_workbench_cli_uses_geodesic_profile(kind):
    command = [sys.executable, "-m", "icrh.cli", "workbench", "compare", "--profile", str(ROOT / "profiles" / (kind + ".v1.json")),
        "--session", str(FIXTURES / kind / "original.json"), "--replayed-session", str(FIXTURES / kind / "replay.json")]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["replay_receipt"]["outcome"] == "REPLAY_PASSED"
