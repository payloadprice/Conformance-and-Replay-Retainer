"""Portable shapes remain consistent with normative compiled validators."""

from copy import deepcopy

from jsonschema import Draft202012Validator, ValidationError
import pytest

from icrh.canonical import bounded_json
from icrh.scaffolds import workload_catalog
from icrh.telemetry import compare_telemetry_replay

from .conftest import ROOT, load_json


@pytest.mark.parametrize("path", sorted((ROOT / "schemas").glob("*.json")), ids=lambda p: p.name)
def test_schema_documents_are_valid_draft_2020_12(path):
    Draft202012Validator.check_schema(bounded_json(path.read_bytes()))


def test_both_compiled_profiles_and_scaffolds_match_portable_shapes():
    profiles = Draft202012Validator(load_json("schemas/instrument-profile.v1.json"))
    for name in ("telemetry-to-state", "telemetry-reconciled", "calibrated-observable-telemetry", "identified-budgeted-observation", "calibrated-window-to-state"):
        profiles.validate(load_json(f"profiles/{name}.v1.json"))
    scaffolds = Draft202012Validator(load_json("schemas/workload-scaffold.v1.json"))
    for spec in workload_catalog()["scaffolds"]:
        scaffolds.validate(spec)


@pytest.mark.parametrize("status", ["base", "accepted", "held", "refused"])
def test_generated_reports_and_replays_match_their_profile_shapes(status):
    if status == "base":
        profile = load_json("profiles/telemetry-to-state.v1.json")
        source_path = ROOT / "fixtures/telemetry/telemetry-session.v1.json"
        replay_path = ROOT / "fixtures/telemetry/telemetry-replayed-session.v1.json"
    else:
        profile = load_json("profiles/telemetry-reconciled.v1.json")
        source_path = ROOT / f"fixtures/telemetry-reconciled/{status}-session.v1.json"
        replay_path = ROOT / f"fixtures/telemetry-reconciled/{status}-replayed-session.v1.json"
    raw, replay_raw = source_path.read_bytes(), replay_path.read_bytes()
    result = compare_telemetry_replay(profile, bounded_json(raw), raw, bounded_json(replay_raw), replay_raw)
    replay_validator = Draft202012Validator(load_json("schemas/replay-receipt.v1.json"))
    replay_validator.validate(result["replay_receipt"])
    for view in (result["source"], result["replayed"]):
        Draft202012Validator(load_json("schemas/harness-manifest.v1.json")).validate(view["manifest"])
        Draft202012Validator(load_json("schemas/harness-report.v1.json")).validate(view["report"])
    Draft202012Validator(load_json("schemas/harness-report.v1.json")).validate(result["report"])
    wrong_shape = deepcopy(result["replay_receipt"])
    if status == "base":
        wrong_shape["reconciliation"] = {"source_status": "accepted", "replayed_status": "accepted", "status_match": True, "state_identity_match": True}
    else:
        wrong_shape.pop("reconciliation")
    with pytest.raises(ValidationError):
        replay_validator.validate(wrong_shape)
