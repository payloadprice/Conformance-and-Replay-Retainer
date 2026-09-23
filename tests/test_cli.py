from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from .conftest import ROOT


def _run(*arguments: str):
    return subprocess.run(
        [sys.executable, "-m", "icrh.cli", *arguments],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        timeout=20,
    )


def test_cli_validates_profile_and_inspects_fixture():
    profile = str(ROOT / "profiles/telemetry-to-state.v1.json")
    session = str(ROOT / "fixtures/telemetry/telemetry-session.v1.json")
    profile_result = _run("validate-profile", "--profile", profile)
    assert profile_result.returncode == 0, profile_result.stderr
    assert json.loads(profile_result.stdout)["status"] == "conformant"
    result = _run("telemetry", "inspect", "--profile", profile, "--session", session)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["report"]["replay_status"] == "REPLAY_INDETERMINATE"


def test_cli_compare_and_fault_refusal(tmp_path):
    profile = str(ROOT / "profiles/telemetry-to-state.v1.json")
    session = str(ROOT / "fixtures/telemetry/telemetry-session.v1.json")
    replayed = str(ROOT / "fixtures/telemetry/telemetry-replayed-session.v1.json")
    result = _run("telemetry", "compare", "--profile", profile, "--session", session, "--replayed-session", replayed)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["replay_receipt"]["outcome"] == "REPLAY_PASSED"
    output = tmp_path / "faulted.json"
    fault = str(ROOT / "fixtures/faults/runtime-pin-drift.v1.json")
    result = _run("fault", "apply", "--session", session, "--scenario", fault, "--output", str(output))
    assert result.returncode == 0, result.stderr
    result = _run("telemetry", "inspect", "--profile", profile, "--session", str(output))
    assert result.returncode == 2
    assert json.loads(result.stderr)["status"] == "refused"


def test_cli_refuses_pathological_integer_json_without_a_traceback(tmp_path):
    malformed_profile = tmp_path / "pathological-profile.json"
    malformed_profile.write_bytes(b'{"integer":' + b"9" * 5_000 + b"}")
    result = _run("validate-profile", "--profile", str(malformed_profile))
    assert result.returncode == 2
    payload = json.loads(result.stderr)
    assert payload["status"] == "refused"
    assert "Traceback" not in result.stderr


def test_cli_catalog_and_scaffold_make_no_conformance_claim():
    result = _run("catalog")
    assert result.returncode == 0, result.stderr
    catalog = json.loads(result.stdout)
    assert len(catalog["profiles"]) == 14
    assert catalog["read_only_projections"][0]["provider_execution"] == "not_performed"
    assert all(item["status"] == "NOT_IMPLEMENTED" for item in catalog["scaffolds"])
    result = _run("scaffold", "--id", "icrh.circle-reconciliation.v1")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["profile_available"] is False
    result = _run("validate-scaffold", "--spec", str(ROOT / "scaffolds/circle-reconciliation.v1.json"))
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "METADATA_VALID"
    assert json.loads(result.stdout)["conformance"] == "not_evaluated"


def test_cli_cannot_run_a_scaffold_as_a_telemetry_profile():
    result = _run("telemetry", "inspect", "--profile", str(ROOT / "scaffolds/circle-reconciliation.v1.json"),
                  "--session", str(ROOT / "fixtures/telemetry/telemetry-session.v1.json"))
    assert result.returncode == 2
    assert json.loads(result.stderr)["status"] == "refused"


def test_cli_replay_mismatch_is_not_a_success_exit(tmp_path):
    profile = str(ROOT / "profiles/telemetry-to-state.v1.json")
    source = str(ROOT / "fixtures/telemetry/telemetry-session.v1.json")
    result = _run("telemetry", "compare", "--profile", profile, "--session", source, "--replayed-session", source)
    assert result.returncode == 1
    assert json.loads(result.stdout)["replay_receipt"]["outcome"] == "REPLAY_FAILED"


def test_cli_malformed_profile_id_is_a_structured_refusal(tmp_path):
    profile = json.loads((ROOT / "profiles/telemetry-reconciled.v1.json").read_text())
    profile["profile_id"] = []
    path = tmp_path / "malformed-profile.json"
    path.write_text(json.dumps(profile))
    result = _run("validate-profile", "--profile", str(path))
    assert result.returncode == 2
    assert json.loads(result.stderr)["status"] == "refused"


@pytest.mark.parametrize("status", ["accepted", "held", "refused"])
def test_cli_reconciled_fixture_branches(status):
    result = _run("telemetry", "compare", "--profile", str(ROOT / "profiles/telemetry-reconciled.v1.json"),
                  "--session", str(ROOT / f"fixtures/telemetry-reconciled/{status}-session.v1.json"),
                  "--replayed-session", str(ROOT / f"fixtures/telemetry-reconciled/{status}-replayed-session.v1.json"))
    assert result.returncode == 0, result.stderr
    receipt = json.loads(result.stdout)["replay_receipt"]
    assert receipt["outcome"] == "REPLAY_PASSED"
    assert receipt["reconciliation"]["source_status"] == status
