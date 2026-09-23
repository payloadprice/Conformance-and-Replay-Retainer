"""Independent inspection of bounded composed workbench artifacts.

Only the Python standard library and ICRH are imported. Native provider output
is retained evidence; a valid hash is never treated as proof of physical truth.
"""
import base64
from copy import deepcopy
import re

from .canonical import ContractRefusal, bounded_json, canonical
from .contracts import runtime_projection, validate_profile
from .declared import _AUTHORITY, _RESULT, _VERIFY, _digest, _equal, _hash, _keys, _require, _text, _without
from .integrated_profiles import profiles


def _decode(value, limit):
    _require(isinstance(value, str), "evidence encoding must be text")
    raw = base64.b64decode(value, validate=True)
    _require(len(raw) <= limit and base64.b64encode(raw).decode() == value, "noncanonical or oversized evidence encoding")
    return raw


def _validators(kind):
    if kind == "bim-quantity":
        from .bim import source, data
        return source, data
    if kind == "schematic-companions":
        from .companions import source, data
        return source, data
    if kind == "acquired-dataset":
        from .acquisition import source, data
        return source, data
    raise ContractRefusal("unsupported integrated workload")


def _step(profile, source, evidence, step, check_data):
    operation = profile["engine_id"]
    role = profile["ordered_steps"][0]["runtime_ref"]
    refs = evidence if isinstance(evidence, list) else [evidence]
    _keys(step, {"runtime_ref", "operation_id", "execution_id", "input_refs", "request", "request_sha256", "result", "result_sha256", "result_id", "numerical_result", "numerical_result_id"})
    _require(step["runtime_ref"] == role and step["operation_id"] == operation and step["input_refs"] == refs and _equal(step["request"], source), "step request or evidence lineage mismatch")
    _require(isinstance(step["execution_id"], str) and re.fullmatch("execution-[a-f0-9]{32}", step["execution_id"]), "invalid execution occurrence")
    result = step["result"]
    _keys(result, {"schema", "operation_id", "execution_ref", "input_refs", "data", "authority", "result_id"})
    _require(result["schema"] == _RESULT and result["operation_id"] == operation and result["execution_ref"] == step["execution_id"] and result["input_refs"] == refs and _equal(result["authority"], _AUTHORITY), "result binding or authority mismatch")
    check_data(source, result["data"])
    _require(result["result_id"] == _digest(_without(result, "result_id")) == step["result_id"], "result identity mismatch")
    numerical = {"operation_id": operation, "data": result["data"]}
    if profile["profile_id"] == "icrh.schematic-companions.v1":
        from .companions import numerical_projection
        numerical = numerical_projection(result["data"])
    _require(_equal(step["numerical_result"], numerical), "numerical projection mismatch")
    for key, value in (("request_sha256", source), ("result_sha256", result), ("numerical_result_id", step["numerical_result"])):
        _require(step[key] == _digest(value), "step content binding mismatch")


def _verification(profile, source, evidence, bundle, verification, check_data):
    _keys(verification, {"schema", "subject_ref", "outcome", "independent", "method", "runtime_digest", "reproduction", "authority", "verification_id"})
    _require(verification["schema"] == _VERIFY and verification["subject_ref"] == bundle["bundle_digest"] and verification["outcome"] == "passed" and verification["independent"] is False and verification["method"] == "same_runtime_fresh_occurrence_reproduction" and verification["runtime_digest"] == _digest(bundle["runtimes"]) and _equal(verification["authority"], _AUTHORITY), "verification binding or authority mismatch")
    _require(verification["verification_id"] == _hash(_VERIFY.encode() + b"\0" + canonical(_without(verification, "verification_id"))), "verification identity mismatch")
    new, old = verification["reproduction"], bundle["steps"][0]
    _step(profile, source, evidence, new, check_data)
    _require(new["execution_id"] != old["execution_id"] and new["result_id"] != old["result_id"] and _equal(new["numerical_result"], old["numerical_result"]), "reproduction must be fresh and content-equal")
    if profile["profile_id"] == "icrh.schematic-companions.v1":
        first, second = old["result"]["data"]["events"][0], new["result"]["data"]["events"][0]
        if first["result"] == "SAMPLED":
            _require(first["detail"]["execution_ref"] != second["detail"]["execution_ref"], "native Jacobian occurrence was reused")


def _inspect(profile, bundle):
    validate_profile(profile)
    _require(profile["profile_id"] in profiles(), "select an integrated workload profile")
    kind = profile["profile_id"][5:-3]
    read_source, check_data = _validators(kind)
    extra = {"upstream_assessment", "upstream_binding"} if kind == "schematic-companions" else set()
    _keys(bundle, {"schema", "session_id", "created_at", "source", "configuration", "runtimes", "steps", "bundle_digest", "verification"} | extra, {"replay_receipts"})
    _require(len(canonical(bundle)) <= profile["limits"]["max_session_bytes"] and bundle["schema"] == profile["subject_schema"] and bundle["bundle_digest"] == _digest(_without(bundle, "bundle_digest", "verification", "replay_receipts")), "bundle content mismatch")
    _require(isinstance(bundle["session_id"], str) and re.fullmatch("session-[a-f0-9]{32}", bundle["session_id"]), "invalid session occurrence")
    _text(bundle["created_at"])
    evidence, = bundle["source"]["evidence"]
    raw = _decode(evidence["bytes_b64"], 262144)
    _require(evidence == {"artifact_ref": _hash(raw), "sha256": _hash(raw), "bytes_b64": base64.b64encode(raw).decode()}, "exact evidence byte binding mismatch")
    source = read_source(raw)
    _require(_equal(bundle["source"], {"experiment_id": source["experiment_id"], "experiment_digest": _digest(source), "evidence": [evidence]}) and _equal(bundle["configuration"], source["configuration"]), "source/configuration mismatch")
    primary = profile["ordered_steps"][0]["runtime_ref"]
    _require(set(bundle["runtimes"]) == {primary}, "unexpected native provider root")
    runtime = bundle["runtimes"][primary]
    if kind == "schematic-companions":
        from .companions import upstream
        upstream(bundle, source)
        _require(set(runtime["companions"]) == {"jspt", "plsr"}, "missing companion provider pins")
        flattened = {primary: _without(runtime, "companions"), **runtime["companions"]}
    elif kind == "acquired-dataset":
        flattened = {primary: _without(runtime, "vendor"), "vendor": runtime["vendor"]}
        _require(flattened[primary]["source_tree"] == "5d7515101f00763cff7165aa4c61c0b4ae69e152" and flattened["vendor"]["source_tree"] == "145f0617b2da7e4d391985f0a03fb58f408992ee", "acquisition source tree differs from provider pin")
    else:
        flattened = {primary: runtime}
    _require(set(flattened) == set(profile["required_runtime_roles"]), "unexpected native providers")
    runtimes = {role: runtime_projection(runtime, role=role, profile=profile) for role, runtime in flattened.items()}
    step, = bundle["steps"]
    inputs = [evidence["artifact_ref"], bundle["upstream_binding"]["result_id"]] if kind == "schematic-companions" else evidence["artifact_ref"]
    _step(profile, source, inputs, step, check_data)
    _verification(profile, source, inputs, bundle, bundle["verification"], check_data)
    receipts = bundle.get("replay_receipts", [])
    _require(isinstance(receipts, list) and len(receipts) <= 1, "invalid replay receipt count")
    for receipt in receipts:
        _keys(receipt, {"schema", "source_bundle_digest", "replayed_bundle_digest", "numerical_match", "verification", "admission", "replay_id"})
        _require(receipt["schema"] == "ciw." + kind + "-replay.v1" and receipt["replayed_bundle_digest"] == bundle["bundle_digest"] and receipt["source_bundle_digest"] != bundle["bundle_digest"] and receipt["numerical_match"] is True and receipt["admission"] == "not_performed" and receipt["replay_id"] == _digest(_without(receipt, "replay_id")), "replay receipt content mismatch")
        verification = receipt["verification"]
        _keys(verification, {"schema", "subject_ref", "outcome", "independent", "method", "runtime_digest", "reproduction", "authority", "verification_id"})
        # The receipt verifies its ORIGINAL subject, whose full runtime metadata
        # may name different host paths. Bind that digest in compare(), where
        # the original bundle is available; standalone inspection cannot do so.
        _require(isinstance(verification["runtime_digest"], str) and re.fullmatch("sha256:[a-f0-9]{64}", verification["runtime_digest"]), "invalid original runtime digest")
        _require(verification["subject_ref"] == receipt["source_bundle_digest"] and _equal(verification["reproduction"], step) and verification["schema"] == _VERIFY and verification["independent"] is False and _equal(verification["authority"], _AUTHORITY) and verification["outcome"] == "passed" and verification["method"] == "same_runtime_fresh_occurrence_reproduction" and verification["verification_id"] == _hash(_VERIFY.encode() + b"\0" + canonical(_without(verification, "verification_id"))), "invalid replay verification")
    return kind, source, inputs, runtimes, check_data


def inspect_integrated_session(profile, session, *, subject_bytes=None):
    try:
        if subject_bytes is not None:
            _require(_equal(bounded_json(subject_bytes, max_bytes=4194304), session), "transport bytes differ from inspected subject")
        kind, _, _, runtime, _ = _inspect(profile, session)
        return {"schema": "icrh.integrated-workload-report.v1", "status": "CONFORMANT", "profile_id": profile["profile_id"],
                "subject_ref": session["bundle_digest"], "subject_bytes_sha256": _hash(subject_bytes) if subject_bytes is not None else None,
                "runtimes": runtime, "numerical_replay": "not_performed_by_inspection",
                "behavior_check": {"bim-quantity": "scalar_conditioning_and_ledger_bindings", "schematic-companions": "scalar_jacobian_covariance_and_lyapunov_relations", "acquired-dataset": "retained_snapshot_lineage_reconstruction"}[kind],
                "replay_source_binding": "requires_original_bundle" if session.get("replay_receipts") else "not_applicable",
                "authority": deepcopy(_AUTHORITY)}
    except (KeyError, TypeError, ValueError, IndexError, OverflowError, RecursionError, AttributeError) as exc:
        raise ContractRefusal(str(exc)) from exc


def compare_integrated_replay(profile, original, original_bytes, replayed, replayed_bytes):
    try:
        first = inspect_integrated_session(profile, original, subject_bytes=original_bytes)
        second = inspect_integrated_session(profile, replayed, subject_bytes=replayed_bytes)
        _, source, evidence, _, check_data = _inspect(profile, original)
        receipt, = replayed["replay_receipts"]
        _require(receipt["source_bundle_digest"] == original["bundle_digest"] and _equal(first["runtimes"], second["runtimes"]) and _equal(original["source"], replayed["source"]) and original["session_id"] != replayed["session_id"], "replay changed source/runtime or reused occurrence")
        _verification(profile, source, evidence, original, receipt["verification"], check_data)
        old_occurrences = {original["steps"][0]["execution_id"], original["verification"]["reproduction"]["execution_id"]}
        new_occurrences = {replayed["steps"][0]["execution_id"], replayed["verification"]["reproduction"]["execution_id"]}
        _require(old_occurrences.isdisjoint(new_occurrences), "replay reused a prior occurrence")
        if profile["profile_id"] == "icrh.schematic-companions.v1":
            _require(_equal(original["upstream_assessment"], replayed["upstream_assessment"]) and _equal(original["upstream_binding"], replayed["upstream_binding"]), "replay changed selected upstream assessment")
            def native_occurrences(bundle):
                steps = (bundle["steps"][0], bundle["verification"]["reproduction"])
                return {step["result"]["data"]["events"][0]["detail"]["execution_ref"] for step in steps if step["result"]["data"]["events"][0]["result"] == "SAMPLED"}
            _require(native_occurrences(original).isdisjoint(native_occurrences(replayed)), "replay reused native Jacobian occurrence")
        return {"schema": "icrh.integrated-workload-comparison.v1", "profile_id": profile["profile_id"],
                "replay_receipt": {"outcome": "REPLAY_PASSED", "source_ref": original["bundle_digest"], "replayed_ref": replayed["bundle_digest"]},
                "authority": deepcopy(_AUTHORITY)}
    except (KeyError, TypeError, ValueError, IndexError, OverflowError, RecursionError, AttributeError) as exc:
        raise ContractRefusal(str(exc)) from exc
