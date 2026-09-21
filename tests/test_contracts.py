from __future__ import annotations

from copy import deepcopy

import pytest

from icrh.canonical import ContractRefusal
from icrh.contracts import manifest_digest, validate_manifest, validate_profile
from icrh.telemetry import inspect_telemetry_session


def test_profile_and_harness_manifest_are_valid(profile, session, session_bytes):
    assert validate_profile(profile)["profile_id"] == "icrh.telemetry-to-state.v1"
    inspection = inspect_telemetry_session(profile, session, subject_bytes=session_bytes)
    manifest = inspection["manifest"]
    assert validate_manifest(manifest, profile, subject_bytes=session_bytes) == manifest
    assert "repository_root" not in manifest["runtime_pins"]["gsie"]
    assert "python_executable" not in manifest["runtime_pins"]["gsie"]
    assert manifest["subject_ref"] == session["bundle_digest"]


@pytest.mark.parametrize("mutate", [
    lambda p: p.__setitem__("command", "python arbitrary.py"),
    lambda p: p.__setitem__("engine_id", "artifact-selected.module"),
    lambda p: p.__setitem__("required_runtime_roles", ["ppda", "gsie", "stfe", "set"]),
    lambda p: p["ordered_steps"][1].__setitem__("operation_id", "stfe.alias.v1"),
    lambda p: p["runtime_requirements"]["gsie"].__setitem__("revision", "main"),
    lambda p: p["runtime_requirements"]["gsie"].__setitem__("revision", "0" * 40),
])
def test_profile_refuses_executable_or_graph_drift(profile, mutate):
    changed = deepcopy(profile)
    mutate(changed)
    with pytest.raises(ContractRefusal):
        validate_profile(changed)


def test_manifest_refuses_subject_bytes_mismatch(profile, session, session_bytes):
    manifest = inspect_telemetry_session(profile, session, subject_bytes=session_bytes)["manifest"]
    with pytest.raises(ContractRefusal, match="subject bytes"):
        validate_manifest(manifest, profile, subject_bytes=session_bytes + b" ")


def test_manifest_refuses_host_path(profile, session, session_bytes):
    manifest = inspect_telemetry_session(profile, session, subject_bytes=session_bytes)["manifest"]
    manifest = deepcopy(manifest)
    manifest["runtime_pins"]["gsie"]["repository_root"] = "/tmp/forbidden"
    manifest["manifest_id"] = manifest_digest(manifest | {"manifest_id": ""})
    with pytest.raises(ContractRefusal, match="host executable paths"):
        validate_manifest(manifest, profile, subject_bytes=session_bytes)
