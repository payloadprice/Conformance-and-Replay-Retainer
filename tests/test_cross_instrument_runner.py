from __future__ import annotations

from copy import deepcopy
import hashlib
import importlib.util
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "icrh_cross_instrument_runner", ROOT / "scripts/check_pinned_cross_instrument.py"
)
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _report(tmp_path, *, names=None, outcome=None):
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite")
    for name in names if names is not None else sorted(runner.EXPECTED_CASES):
        case = ET.SubElement(suite, "testcase", name=name)
        if outcome is not None:
            ET.SubElement(case, outcome)
    path = tmp_path / "report.xml"
    ET.ElementTree(root).write(path)
    return path


def test_cross_case_manifest_accepts_only_fixed_reviewed_pins():
    manifest = {"schema": "cbsr.cross-instrument-pins.v1", **deepcopy(runner.PROVIDERS)}
    runner._assert_manifest(manifest)
    manifest["fsrt"]["commit"] = "a" * 40
    with pytest.raises(RuntimeError, match="reviewed cross-instrument pin set"):
        runner._assert_manifest(manifest)


def test_cross_case_manifest_refuses_added_executable_selector():
    manifest = {"schema": "cbsr.cross-instrument-pins.v1", **deepcopy(runner.PROVIDERS)}
    manifest["command"] = "arbitrary command"
    with pytest.raises(RuntimeError, match="reviewed cross-instrument pin set"):
        runner._assert_manifest(manifest)


def test_cross_case_cited_file_hash_is_enforced(tmp_path):
    path = tmp_path / "fixture.json"
    path.write_bytes(b"reviewed fixture")
    expected = {"fixture.json": hashlib.sha256(path.read_bytes()).hexdigest()}
    runner._verify_files(tmp_path, expected)
    path.write_bytes(b"changed fixture")
    with pytest.raises(RuntimeError, match="cited file hash differs"):
        runner._verify_files(tmp_path, expected)


def test_cross_case_checkout_refuses_wrong_revision(monkeypatch, tmp_path):
    monkeypatch.setattr(runner.subprocess, "check_output", lambda *args, **kwargs: "b" * 40 + "\n")
    with pytest.raises(RuntimeError, match="source revision differs"):
        runner._verify_checkout(tmp_path, "a" * 40)


def test_cross_case_checkout_refuses_dirty_worktree(monkeypatch, tmp_path):
    outputs = iter(["a" * 40 + "\n", "?? unreviewed.py\n"])
    monkeypatch.setattr(runner.subprocess, "check_output", lambda *args, **kwargs: next(outputs))
    with pytest.raises(RuntimeError, match="checkout is not clean"):
        runner._verify_checkout(tmp_path, "a" * 40)


def test_cross_case_report_requires_four_exact_passes(tmp_path):
    assert runner._verify_report(_report(tmp_path)) == sorted(runner.EXPECTED_CASES)


@pytest.mark.parametrize("outcome", ["skipped", "failure", "error"])
def test_cross_case_report_refuses_nonpass_outcome(tmp_path, outcome):
    with pytest.raises(RuntimeError, match=outcome):
        runner._verify_report(_report(tmp_path, outcome=outcome))


@pytest.mark.parametrize("names", [[], ["unreviewed_case"],
                                     sorted(runner.EXPECTED_CASES) + ["extra_case"],
                                     [sorted(runner.EXPECTED_CASES)[0]] * 4])
def test_cross_case_report_refuses_missing_extra_or_duplicate_cases(tmp_path, names):
    with pytest.raises(RuntimeError, match="exactly the four reviewed cases"):
        runner._verify_report(_report(tmp_path, names=names))


def test_cross_case_execution_ignores_ambient_selectors(monkeypatch, tmp_path):
    monkeypatch.setenv("PYTHONPATH", "/unreviewed/python")
    monkeypatch.setenv("PYTEST_ADDOPTS", "-k no_tests")
    monkeypatch.setenv("CBSR_FSRT_REPO", "/unreviewed/provider")
    monkeypatch.setenv("VIRTUAL_ENV", "/unreviewed/environment")
    env = runner._test_environment(tmp_path / "fsrt", tmp_path / "gte")
    assert "PYTHONPATH" not in env
    assert "PYTEST_ADDOPTS" not in env
    assert "VIRTUAL_ENV" not in env
    assert env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] == "1"
    assert env["CBSR_FSRT_REPO"] == str(tmp_path / "fsrt")
    assert env["CBSR_GTE_REPO"] == str(tmp_path / "gte")


def test_cross_case_command_is_fixed_and_python_isolated(tmp_path):
    arguments = runner._pytest_arguments(tmp_path / "python", tmp_path / "cbsr", tmp_path / "report")
    assert arguments[1:5] == ["-I", "-B", "-m", "pytest"]
    assert arguments[-1] == str(tmp_path / "cbsr/tests/test_cross_instrument.py")
    assert "no:cacheprovider" in arguments
    assert "--confcutdir" in arguments
