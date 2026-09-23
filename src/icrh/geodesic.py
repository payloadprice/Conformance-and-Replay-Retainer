"""Read-only geometry conformance with independent formulas and fresh-pair checks.

This module never executes CIW or either provider. Native reproduction records
are checked as retained claims; a separate supplied pair is required for replay
comparison. Neither result establishes physical geometry or calibration.
"""
import base64
from copy import deepcopy
from datetime import datetime
import re

from .canonical import ContractRefusal, bounded_json, canonical
from .contracts import runtime_projection, validate_profile
from .declared import _AUTHORITY, _digest, _equal, _hash, _keys, _require, _text, _without
from .geodesic_math import source_contract, flat_oracle, curved_oracle
from .geodesic_profiles import PINS, TREES, profiles

MAX_BYTES = 4194304
RESULT_SCHEMA = "ciw.declared-workload-result.v1"
VERIFICATION_SCHEMA = "ciw.declared-workload-verification.v1"
_ERRORS = (KeyError, TypeError, ValueError, IndexError, OverflowError, ZeroDivisionError, RecursionError, AttributeError)


def _identity(value, field):
    return _hash(value["schema"].encode() + b"\0" + canonical(_without(value, field)))


def _step(kind, source, evidence, step):
    role = next(iter(PINS[kind]))
    operation = "ciw." + kind + ".v1"
    _keys(step, {"runtime_ref", "operation_id", "execution_id", "input_refs", "request", "request_sha256",
                 "result", "result_sha256", "result_id", "numerical_result", "numerical_result_id"})
    _require(step["runtime_ref"] == role and step["operation_id"] == operation
             and _equal(step["input_refs"], [evidence]) and _equal(step["request"], source), "native request or input lineage differs")
    _require(isinstance(step["execution_id"], str) and re.fullmatch("execution-[a-f0-9]{32}", step["execution_id"]), "invalid execution occurrence")
    result = step["result"]
    _keys(result, {"schema", "operation_id", "execution_ref", "input_refs", "data", "authority", "result_id"})
    _require(result["schema"] == RESULT_SCHEMA and result["operation_id"] == operation and result["execution_ref"] == step["execution_id"]
             and _equal(result["input_refs"], [evidence]) and _equal(result["authority"], _AUTHORITY), "native result identity or authority differs")
    (flat_oracle if role == "ftr" else curved_oracle)(source, result["data"])
    _require(result["result_id"] == _digest(_without(result, "result_id")) == step["result_id"], "native result content identity differs")
    _require(_equal(step["numerical_result"], {"operation_id": operation, "data": result["data"]}), "native numerical projection differs")
    for key, value in (("request_sha256", source), ("result_sha256", result), ("numerical_result_id", step["numerical_result"])):
        _require(step[key] == _digest(value), "native step digest differs")


def _verification(kind, source, evidence, bundle, verification):
    _keys(verification, {"schema", "subject_ref", "outcome", "independent", "method", "runtime_digest", "reproduction", "authority", "verification_id"})
    _require(verification["schema"] == VERIFICATION_SCHEMA and verification["subject_ref"] == bundle["bundle_digest"]
             and verification["outcome"] == "passed" and verification["independent"] is False
             and verification["method"] == "same_runtime_fresh_occurrence_reproduction"
             and verification["runtime_digest"] == _digest(bundle["runtimes"])
             and _equal(verification["authority"], _AUTHORITY), "native verification subject, runtime or authority differs")
    _require(verification["verification_id"] == _identity(verification, "verification_id"), "native verification identity differs")
    new, old = verification["reproduction"], bundle["steps"][0]
    _step(kind, source, evidence, new)
    _require(new["execution_id"] != old["execution_id"] and new["result_id"] != old["result_id"]
             and _equal(new["numerical_result"], old["numerical_result"]), "native reproduction must be fresh and numerically equal")


def _inspect(profile, bundle):
    validate_profile(profile)
    _require(profile["profile_id"] in profiles(), "select a compiled geodesic profile")
    kind = profile["profile_id"][5:-3]
    role = next(iter(PINS[kind]))
    _keys(bundle, {"schema", "session_id", "created_at", "source", "configuration", "runtimes", "steps", "bundle_digest", "verification"}, {"replay_receipts"})
    _require(len(canonical(bundle)) <= MAX_BYTES and bundle["schema"] == profile["subject_schema"]
             and bundle["bundle_digest"] == _digest(_without(bundle, "bundle_digest", "verification", "replay_receipts")), "geodesic bundle content mismatch")
    _require(isinstance(bundle["session_id"], str) and re.fullmatch("session-[a-f0-9]{32}", bundle["session_id"]), "invalid session occurrence")
    _require(isinstance(bundle["created_at"], str) and datetime.fromisoformat(bundle["created_at"].replace("Z", "+00:00")).utcoffset() is not None, "invalid session timestamp")
    _keys(bundle["source"], {"experiment_id", "experiment_digest", "evidence"})
    evidence, = bundle["source"]["evidence"]
    _keys(evidence, {"artifact_ref", "sha256", "bytes_b64"})
    raw = base64.b64decode(evidence["bytes_b64"], validate=True)
    _require(_equal(evidence, {"artifact_ref": _hash(raw), "sha256": _hash(raw), "bytes_b64": base64.b64encode(raw).decode()}), "exact source bytes or digest changed")
    source = bounded_json(raw, max_bytes=32768)
    source_contract(kind, source)
    _require(bundle["source"]["experiment_id"] == source["experiment_id"] and bundle["source"]["experiment_digest"] == _digest(source)
             and _equal(bundle["configuration"], source["configuration"]), "source/configuration binding differs")
    _keys(bundle["runtimes"], {role})
    runtime = bundle["runtimes"][role]
    projection = runtime_projection(runtime, role=role, profile=profile)
    _require(runtime["source_tree"] == TREES[role], "native source tree differs from the pinned revision")
    version = runtime["python_version"]
    _require(runtime["adapter_version"] == "ciw-pinned-subprocess-v1" and isinstance(version, str)
             and re.fullmatch(r"\d+\.\d+\.\d+", version), "unsupported native adapter or Python version")
    _require(tuple(map(int, version.split(".")[:2])) >= ((3, 12) if role == "ftr" else (3, 11)), "native Python version is below the provider minimum")
    _keys(runtime["dependencies"], {"numpy", "scipy"})
    for value in runtime["dependencies"].values():
        if value is not None: _text(value)
    _require(runtime["dependencies"]["numpy"] is not None, "native geometry requires NumPy")
    step, = bundle["steps"]
    _step(kind, source, evidence["artifact_ref"], step)
    _verification(kind, source, evidence["artifact_ref"], bundle, bundle["verification"])
    receipts = bundle.get("replay_receipts", [])
    _require(isinstance(receipts, list) and len(receipts) <= 1, "invalid geodesic replay receipt count")
    for receipt in receipts:
        _keys(receipt, {"schema", "source_bundle_digest", "replayed_bundle_digest", "numerical_match", "verification", "admission", "replay_id"})
        _require(receipt["schema"] == "ciw." + kind + "-replay.v1" and receipt["replayed_bundle_digest"] == bundle["bundle_digest"]
                 and isinstance(receipt["source_bundle_digest"], str) and re.fullmatch("sha256:[a-f0-9]{64}", receipt["source_bundle_digest"])
                 and receipt["source_bundle_digest"] != bundle["bundle_digest"] and receipt["numerical_match"] is True
                 and receipt["admission"] == "not_performed" and receipt["replay_id"] == _digest(_without(receipt, "replay_id")), "native replay receipt binding differs")
        v = receipt["verification"]
        _keys(v, {"schema", "subject_ref", "outcome", "independent", "method", "runtime_digest", "reproduction", "authority", "verification_id"})
        _require(isinstance(v["runtime_digest"], str) and re.fullmatch("sha256:[a-f0-9]{64}", v["runtime_digest"]),
                 "invalid original runtime digest in replay verification")
        _require(v["schema"] == VERIFICATION_SCHEMA and v["subject_ref"] == receipt["source_bundle_digest"]
                 and _equal(v["reproduction"], step) and v["outcome"] == "passed" and v["independent"] is False
                 and v["method"] == "same_runtime_fresh_occurrence_reproduction" and _equal(v["authority"], _AUTHORITY)
                 and v["verification_id"] == _identity(v, "verification_id"), "native replay verification scope differs")
    return kind, source, evidence["artifact_ref"], projection


def inspect_geodesic_session(profile, session, *, subject_bytes=None):
    """Check geometry and retained claims without running or claiming a replay."""
    try:
        if subject_bytes is not None:
            _require(_equal(bounded_json(subject_bytes, max_bytes=MAX_BYTES), session), "transport bytes differ from inspected geodesic session")
        kind, _, _, runtime = _inspect(profile, session)
        report = {"schema": "icrh.geodesic-reference-report.v1", "status": "CONFORMANT", "profile_id": profile["profile_id"],
                  "profile_digest": _digest(profile), "subject_ref": session["bundle_digest"],
                  "subject_bytes_sha256": _hash(subject_bytes) if subject_bytes is not None else None,
                  "runtime": runtime, "behavior_check": "independent_flat_lattice_oracle" if kind == "flat-torus-reference" else "independent_constant_curvature_and_covariance_oracles",
                  "numerical_replay": "not_performed_by_inspection", "replay_status": "REPLAY_INDETERMINATE",
                  "replay_source_binding": "requires_original_bundle" if session.get("replay_receipts") else "not_applicable",
                  "execution_performed": False, "authority": deepcopy(_AUTHORITY)}
        report["report_id"] = _identity(report, "report_id")
        return report
    except _ERRORS as exc:
        raise ContractRefusal(str(exc)) from exc


def compare_geodesic_replay(profile, original, original_bytes, replayed, replayed_bytes):
    """Compare two separately produced occurrences; this function executes neither."""
    try:
        first = inspect_geodesic_session(profile, original, subject_bytes=original_bytes)
        second = inspect_geodesic_session(profile, replayed, subject_bytes=replayed_bytes)
        kind, source, evidence, _ = _inspect(profile, original)
        receipt, = replayed["replay_receipts"]
        _require(receipt["source_bundle_digest"] == original["bundle_digest"] and _equal(first["runtime"], second["runtime"])
                 and _equal(original["source"], replayed["source"]) and original["session_id"] != replayed["session_id"], "replay changed source/runtime or reused occurrence")
        _verification(kind, source, evidence, original, receipt["verification"])
        old = (original["steps"][0], original["verification"]["reproduction"])
        new = (replayed["steps"][0], replayed["verification"]["reproduction"])
        for key in ("execution_id", "result_id"):
            _require({step[key] for step in old}.isdisjoint({step[key] for step in new}), "replay reused a prior reproduction occurrence")
        receipt = {"schema": "icrh.geodesic-reference-replay.v1", "outcome": "REPLAY_PASSED",
                   "profile_id": profile["profile_id"], "source_ref": original["bundle_digest"], "replayed_ref": replayed["bundle_digest"],
                   "source_bytes_sha256": _hash(original_bytes), "replayed_bytes_sha256": _hash(replayed_bytes),
                   "source_report_id": first["report_id"], "replayed_report_id": second["report_id"],
                   "execution_performed": False, "authority": deepcopy(_AUTHORITY)}
        receipt["replay_id"] = _identity(receipt, "replay_id")
        return {"schema": "icrh.geodesic-reference-comparison.v1", "profile_id": profile["profile_id"],
                "source": first, "replayed": second, "replay_receipt": receipt, "authority": deepcopy(_AUTHORITY)}
    except _ERRORS as exc:
        raise ContractRefusal(str(exc)) from exc
