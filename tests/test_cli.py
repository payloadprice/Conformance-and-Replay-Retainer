from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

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
