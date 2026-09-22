"""Read-only conformance for the affine-window composition, without CIW imports.

Checks the declared first-order propagation and lineage. Provider execution and
physical truth remain separate; comparison requires a second fresh occurrence.
"""
from copy import deepcopy
from datetime import datetime
from fractions import Fraction
import math

from .window_profile import PROFILE_ID, SUBJECT_SCHEMA, OPERATIONS
from .canonical import (ContractRefusal, bounded_json, bytes_digest, canonical, content_digest,
                        domain_digest, identity_digest, require_exact_keys)
from .contracts import (CLAIM_SCOPE, build_manifest, build_report, profile_digest, runtime_projection,
                        validate_manifest, validate_profile)
from .calibrated import SET_CHECKS, STEP_FIELDS
from .telemetry import (_b64, _finite, _instant, _text, _utc, _matrix, _validate_configuration,
                        _expected_feature_batch, _native_result_identity, _numerical_projection,
                        _validate_stfe_receipt, _validate_gsie_artifact, _validate_set_verification)

COMPOSITION = {"transformation": "affine", "order": "calibrate_then_mean",
               "calibration_operation_id": "mcur.affine-first-order.v1", "feature_operation_id": "stfe.window-mean.v1",
               "time_policy": "nominal_grid_with_retained_joint_time_uncertainty"}


def _require(condition, message):
    if not condition:
        raise ContractRefusal(message)


def _binary_number(value):
    _finite(value, "native binary64 input")
    _require(Fraction(value) == Fraction(float(value)), "lossy native binary64 input")


def _psd(matrix):
    # Independent exact LDL factorization for the supplied binary64 matrix.
    size = len(matrix)
    lower = [[Fraction(int(i == j)) for j in range(size)] for i in range(size)]
    diagonal = []
    for j in range(size):
        pivot = Fraction(matrix[j][j]) - sum((lower[j][k] ** 2 * diagonal[k] for k in range(j)), Fraction())
        _require(pivot >= 0, "joint covariance is not positive semidefinite")
        diagonal.append(pivot)
        for i in range(j + 1, size):
            residual = Fraction(matrix[i][j]) - sum((lower[i][k] * lower[j][k] * diagonal[k] for k in range(j)), Fraction())
            if pivot == 0:
                _require(residual == 0, "singular covariance has unsupported coupling")
            else:
                lower[i][j] = residual / pivot


def _projection(rows, matrix):
    # Sparse bilinear oracle: independently bind every cross-time/cross-value term.
    sparse = [[(i, Fraction(v)) for i, v in enumerate(row) if v] for row in rows]
    return [[float(sum((a * Fraction(matrix[i][j]) * b for i, a in left for j, b in right), Fraction()))
             for right in sparse] for left in sparse]


def _source(value):
    require_exact_keys(value, {"schema", "experiment_id", "epoch", "channel_id", "frame", "frame_mapping", "device_clock",
        "receipt_clock", "clock_model", "calibration_profile", "samples", "joint_covariance", "configuration"}, name="window source")
    _require(value["schema"] == "ciw.calibrated-window-source.v1", "unsupported window source")
    _utc(value["epoch"], "reference epoch")
    samples = value["samples"]
    _require(isinstance(samples, list) and 1 <= len(samples) <= 16, "window sample bound")
    ids = []
    for row in samples:
        require_exact_keys(row, {"observation_id", "artifact_id", "sensor_id", "quantity_id", "unit", "indicated_value",
                                 "raw_value", "device_time", "received_at"}, name="raw sample")
        for k in ("observation_id", "artifact_id", "sensor_id", "quantity_id", "unit"):
            _text(row[k], k)
        for k in ("indicated_value", "raw_value", "device_time", "received_at"):
            _binary_number(row[k])
        ids.append(row["observation_id"])
    _require(len(set(ids)) == len(ids), "duplicate observation identity")
    covariance = value["joint_covariance"]
    require_exact_keys(covariance, {"matrix", "order", "cross_covariance_policy", "evidence_ids"}, name="joint covariance")
    order = (["device_time:" + i for i in ids] + ["clock_skew", "clock_offset"] +
             ["indicated_value:" + i for i in ids] + ["calibration_gain", "calibration_offset"])
    _require(covariance["order"] == order, "joint covariance variable order differs from samples")
    _require(covariance["cross_covariance_policy"] in {"declared", "declared_zero"}, "unknown cross-covariance is refused")
    size = len(order)
    _matrix(covariance["matrix"], "joint covariance", rows=size, columns=size, symmetric=True)
    for row in covariance["matrix"]:
        for entry in row: _binary_number(entry)
    _psd(covariance["matrix"])
    if covariance["cross_covariance_policy"] == "declared_zero":
        _require(all(covariance["matrix"][i][j] == 0 for i in range(size) for j in range(size) if i != j), "declared-zero contradiction")
    profile, model = value["calibration_profile"], value["clock_model"]
    require_exact_keys(profile, {"profile_id", "artifact_id", "sensor_id", "quantity_id", "input_unit", "output_unit", "gain", "offset",
        "coefficient_covariance", "valid_from", "valid_until", "reference_ids", "input_range"}, name="affine calibration profile")
    require_exact_keys(model, {"model_id", "source_frame", "reference_frame", "device_origin", "reference_origin", "skew", "offset",
        "valid_device_interval", "synchronization_evidence_ids"}, name="clock model")
    for key in ("device_origin", "reference_origin", "skew", "offset"): _binary_number(model[key])
    for key in ("gain", "offset"): _binary_number(profile[key])
    for interval in (model["valid_device_interval"], profile["input_range"]):
        _require(isinstance(interval, list) and len(interval) == 2, "invalid applicability interval")
        for entry in interval: _binary_number(entry)
    for refs in (profile["reference_ids"], model["synchronization_evidence_ids"], covariance["evidence_ids"]):
        _require(isinstance(refs, list) and bool(refs) and len(refs) == len(set(refs)), "missing or duplicate calibration/synchronization/covariance evidence")
        for ref in refs:
            _text(ref, "evidence reference")
    for frame in (value["device_clock"], value["receipt_clock"]):
        require_exact_keys(frame, {"clock_id", "time_scale", "unit"}, name="clock frame")
        _require(frame["unit"] == "s", "unsupported clock unit")
    _require(model["source_frame"] == value["device_clock"] and model["reference_frame"] == value["receipt_clock"] and
             value["receipt_clock"]["time_scale"] == "UTC", "clock authority mismatch")
    _require(model["skew"] > 0, "clock order cannot be inferred from nonpositive skew")
    mapping = value["frame_mapping"]
    _require(mapping == {"ref": mapping["ref"], "kind": "identity", "source": value["frame"]["id"], "target": value["frame"]["id"]}, "undeclared frame mapping")
    _require([row[-2:] for row in covariance["matrix"][-2:]] == profile["coefficient_covariance"], "calibration coefficient covariance mismatch")
    configuration = value["configuration"]
    require_exact_keys(configuration, {"window", "gsie", "composition"}, name="window configuration")
    _require(configuration["composition"] == COMPOSITION, "undeclared or incompatible calibration/window composition")
    _validate_configuration({k: configuration[k] for k in ("window", "gsie")})
    gsie = configuration["gsie"]
    _require(gsie["dynamics"]["matrix"] == [[1]] and gsie["dynamics"]["process_covariance"] == [[0]] and
             gsie["observation_model"]["matrix"] == [[1]], "time uncertainty requires scalar stationary hold model")
    return value


def _science(source, steps):
    model, profile, joint = (source[k] for k in ("clock_model", "calibration_profile", "joint_covariance"))
    times, calibration = (steps[i]["result"]["data"] for i in (0, 1))
    require_exact_keys(times, {"samples", "time_policy", "temporal_covariance"}, name="time mapping result")
    require_exact_keys(calibration, {"samples", "compatibility", "temporal_covariance", "joint_time_value_covariance"}, name="calibration result")
    n = len(source["samples"])
    _require(len(times["samples"]) == len(calibration["samples"]) == n, "native sample cardinality mismatch")
    _require(times["time_policy"] == COMPOSITION["time_policy"], "time uncertainty policy mismatch")
    expected_compatibility = {"calibration_operation_id": "mcur.affine-first-order.v1", "feature_operation_id": "stfe.window-mean.v1",
        "status": "compatible", "value_commutes": True, "uncertainty_commutes": True,
        "reason": "one affine profile commutes with an arithmetic mean and full joint uncertainty is declared"}
    _require(canonical(calibration["compatibility"]) == canonical(expected_compatibility), "native compatibility declaration mismatch")
    time_j, value_j = [], []
    for i, (sample, mapped, corrected) in enumerate(zip(source["samples"], times["samples"], calibration["samples"])):
        require_exact_keys(mapped, {"observation_id", "event_time", "reconciliation"}, name="mapped sample")
        retained = mapped["reconciliation"]
        require_exact_keys(retained, {"observation", "model", "event_time_delta", "variance", "jacobian", "joint_covariance", "propagation", "operation_id"}, name="native clock result")
        elapsed = sample["device_time"] - model["device_origin"]
        delta = model["skew"] * elapsed + model["offset"]
        event = model["reference_origin"] + delta
        _require(Fraction(event) == Fraction(model["reference_origin"]) + Fraction(delta), "mapped event loses origin/delta precision")
        _require(model["valid_device_interval"][0] <= sample["device_time"] <= model["valid_device_interval"][1], "clock validity interval violated")
        _require(mapped["observation_id"] == sample["observation_id"] and mapped["event_time"] == event, "mapped sample is substituted")
        obs = {"device_time": sample["device_time"], "frame": source["device_clock"], "evidence_id": sample["artifact_id"],
               "received_at": {"value": sample["received_at"], "frame": source["receipt_clock"]}, "known_at": None}
        _require(retained["observation"] == obs and retained["model"] == model and retained["event_time_delta"] == delta and
                 retained["jacobian"] == [model["skew"], elapsed, 1] and retained["operation_id"] == "tbrt.affine-clock-reconcile.v1" and
                 retained["propagation"] == "first-order.v1", "native clock lineage mismatch")
        ti = [i, n, n+1]
        _require(retained["joint_covariance"] == [[joint["matrix"][a][b] for b in ti] for a in ti], "clock marginal covariance substitution")
        tj = [0] * (2*n+4)
        for k, v in zip(ti, retained["jacobian"]): tj[k] = v
        time_j.append(tj)
        _require(math.isclose(retained["variance"], _projection([tj], joint["matrix"])[0][0], rel_tol=1e-12, abs_tol=0), "native clock variance differs from propagation")
        acquired = _instant(source["epoch"], event)
        parse = lambda v: datetime.fromisoformat(v.replace("Z", "+00:00"))
        _require(parse(profile["valid_from"]) <= parse(acquired) < parse(profile["valid_until"]), "calibration outside acquisition validity period")
        _require(profile["input_range"][0] <= sample["indicated_value"] <= profile["input_range"][1], "calibration input outside applicability")
        _require(all(sample[a] == profile[b] for a, b in (("sensor_id", "sensor_id"), ("quantity_id", "quantity_id"), ("unit", "input_unit"))), "calibration applicability mismatch")
        expected = {"observation_id": sample["observation_id"], "source_artifact_id": sample["artifact_id"],
            "profile_id": profile["profile_id"], "calibration_artifact_id": profile["artifact_id"], "reference_ids": profile["reference_ids"],
            "acquired_at": acquired, "raw_value": sample["raw_value"], "indicated_value": sample["indicated_value"],
            "corrected_value": float(Fraction(profile["gain"]) * Fraction(sample["indicated_value"]) + Fraction(profile["offset"])),
            "input_unit": profile["input_unit"], "output_unit": profile["output_unit"],
            "operation_id": "mcur.affine-first-order.v1", "jacobian": [profile["gain"], sample["indicated_value"], 1]}
        _require(corrected["serving_status"] is None and corrected["additive_correction"] == profile["offset"], "calibration serving status or offset substitution")
        _require(all(corrected[k] == v for k, v in expected.items()), "native calibration changes raw value, profile or mapped acquisition time")
        vi = [n+2+i, 2*n+2, 2*n+3]
        _require(corrected["joint_covariance"] == {"order": ["x", "g", "b"], "values": [[joint["matrix"][a][b] for b in vi] for a in vi],
            "cross_covariance_policy": joint["cross_covariance_policy"], "evidence_ids": joint["evidence_ids"]}, "calibration marginal covariance substitution")
        vj = [0] * (2*n+4)
        for k, v in zip(vi, corrected["jacobian"]): vj[k] = v
        value_j.append(vj)
        _require(corrected["variance"] == _projection([vj], joint["matrix"])[0][0], "native calibration variance mismatch")
    expected_covariance = _projection(time_j + value_j, joint["matrix"])
    _require(times["temporal_covariance"] == [r[:n] for r in expected_covariance[:n]] and
             calibration["joint_time_value_covariance"] == expected_covariance and
             calibration["temporal_covariance"] == [r[n:] for r in expected_covariance[n:]], "shared clock/calibration temporal covariance lost or substituted")


def _requests(source, steps, runtimes, created, evidence):
    times, calibration = (steps[i]["result"]["data"] for i in (0, 1))
    references = ["calibrated:" + content_digest({"source": evidence, "observation": row["observation_id"]}) for row in source["samples"]]
    profile, window = source["calibration_profile"], source["configuration"]["window"]
    samples = [{"observation_ref": references[i], "event_time": t["event_time"], "received_at": raw["received_at"],
                "value": c["corrected_value"], "missing": False} for i, (raw, t, c) in enumerate(zip(source["samples"], times["samples"], calibration["samples"]))]
    _require(Fraction(window["end"]) - Fraction(window["start"]) == len(samples) * Fraction(window["sample_period"]), "sample count differs from window support")
    for i, sample in enumerate(samples):
        _require(Fraction(sample["event_time"]) == Fraction(window["start"]) + i * Fraction(window["sample_period"]), "mapped samples do not form declared nominal grid")
        _require(sample["event_time"] <= sample["received_at"] <= window["received_by"] and
                 Fraction(sample["received_at"]) - Fraction(sample["event_time"]) <= Fraction(window["max_lateness"]), "sample lateness/order violation")
        if i: _require(sample["received_at"] >= samples[i-1]["received_at"], "out-of-order receipts")
    stfe = {"operation_id": "stfe.window-mean.v1", "source_batch_ref": steps[1]["result_id"], "source_batch_digest": content_digest(steps[1]["result"]),
        "samples": samples, "window": window, "channel_id": source["channel_id"], "value_unit": profile["output_unit"],
        "frame": source["frame"]["id"], "clock_basis": source["receipt_clock"]["clock_id"], "clock_mapping_ref": source["clock_model"]["model_id"],
        "frame_mapping_ref": source["frame_mapping"]["ref"], "calibration_refs": [profile["artifact_id"], *profile["reference_ids"]],
        "uncertainty": {"status": "known", "crosscov_policy": "declared", "matrix": calibration["temporal_covariance"], "observation_refs": references},
        "execution_id": steps[2]["execution_id"], "created_at": created, "implementation_revision": runtimes["stfe"]["revision"]}
    feature_source = {"epoch": source["epoch"], "clock_basis": source["receipt_clock"]["clock_id"]}
    gsie = {"declaration": source["configuration"]["gsie"], "epoch": source["epoch"],
        "observation_batch": _expected_feature_batch(steps[2]["result"], feature_source, source["configuration"]),
        "execution_id": steps[3]["execution_id"], "created_at": created}
    return [({"source": source}, [evidence]), ({"source": source, "alignment": times}, [evidence, steps[0]["result_id"]]),
            (stfe, [steps[0]["result_id"], steps[1]["result_id"]]), (gsie, [steps[2]["result_id"]])]


def _validate(profile, session, raw):
    validate_profile(profile)
    _require(profile["profile_id"] == PROFILE_ID, "requires compiled calibrated-window profile")
    _require(canonical(bounded_json(raw)) == canonical(session), "subject bytes differ from inspected object")
    require_exact_keys(session, {"schema", "session_id", "created_at", "source", "configuration", "runtimes", "steps", "bundle_digest", "verification"}, {"replay_receipts"}, name="window session")
    _require(session["schema"] == SUBJECT_SCHEMA, "window session schema mismatch")
    _text(session["session_id"], "session identity")
    _utc(session["created_at"], "creation time")
    _require(session["bundle_digest"] == content_digest({k: v for k, v in session.items() if k not in {"bundle_digest", "verification", "replay_receipts"}}), "bundle digest mismatch")
    evidence, = session["source"]["evidence"]
    blob = _b64(evidence["bytes_b64"], name="window evidence")
    ref = bytes_digest(blob)
    _require(evidence == {"artifact_ref": ref, "sha256": ref, "bytes_b64": evidence["bytes_b64"]}, "evidence byte binding mismatch")
    source = _source(bounded_json(blob))
    _require(session["source"] == {"experiment_id": source["experiment_id"], "experiment_digest": content_digest(source), "evidence": [evidence]} and
             session["configuration"] == source["configuration"], "retained source/configuration substitution")
    _require(set(session["runtimes"]) == set(profile["required_runtime_roles"]), "runtime role mismatch")
    for role, runtime in session["runtimes"].items(): runtime_projection(runtime, role=role, profile=profile)
    steps = session["steps"]
    _require(isinstance(steps, list) and len(steps) == 4, "window operation graph is incomplete")
    _science(source, steps)
    requests = _requests(source, steps, session["runtimes"], session["created_at"], ref)
    identities = {session["session_id"], ref, *(op for _, op, _ in OPERATIONS)}
    for i, (step, (role, operation, _), (request, refs)) in enumerate(zip(steps, OPERATIONS, requests)):
        require_exact_keys(step, STEP_FIELDS, name="window step")
        _require((step["runtime_ref"], step["operation_id"]) == (role, operation), "operation order mismatch")
        _require(step["request"] == request and step["input_refs"] == refs, "derived sample request or input graph substitution")
        result = step["result"]
        if i < 2:
            require_exact_keys(result, {"schema", "operation_id", "execution_ref", "input_refs", "data", "result_id"}, name="calibration/clock wrapper")
            expected = content_digest({k: v for k, v in result.items() if k != "result_id"})
            _require(result["schema"] == "ciw.calibrated-operation-result.v1" and result["operation_id"] == operation and
                     result["execution_ref"] == step["execution_id"] and result["input_refs"] == refs and result["result_id"] == expected, "native wrapper identity mismatch")
            numerical = {"operation_id": operation, "data": result["data"]}
        else:
            expected = _native_result_identity(result, role=role, operation=operation, execution_id=step["execution_id"], runtime=session["runtimes"][role])
            numerical = _numerical_projection(step)
        _require(step["result_id"] == expected and step["execution_id"] not in identities and expected not in identities and step["execution_id"] != expected, "identity domains alias")
        identities.update((step["execution_id"], expected))
        _require(step["request_sha256"] == content_digest(request) and step["result_sha256"] == content_digest(result) and
                 step["numerical_result"] == numerical and step["numerical_result_id"] == content_digest(numerical), "step digest/numerical mismatch")
    _validate_stfe_receipt(steps[2], steps[1]["result"], session["runtimes"]["stfe"], source_identity_field="result_id")
    _validate_gsie_artifact(steps[3], requests[3][0]["observation_batch"], steps[2]["result"]["result_artifact"], source["configuration"])
    n = len(source["samples"])
    numerical = steps[2]["numerical_result"]
    _require(numerical["mean"] == float(sum((Fraction(r["corrected_value"]) for r in steps[1]["result"]["data"]["samples"]), Fraction()) / n) and
             numerical["variance"] == float(sum((Fraction(v) for row in steps[1]["result"]["data"]["temporal_covariance"] for v in row), Fraction()) / n**2), "window mean or full covariance propagation mismatch")
    _validate_set_verification(session, steps, ref, expected_checks=SET_CHECKS)
    receipts = session.get("replay_receipts", [])
    _require(isinstance(receipts, list) and len(receipts) <= 1, "one replay receipt per occurrence")
    for receipt in receipts:
        require_exact_keys(receipt, {"schema", "source_bundle_digest", "replayed_bundle_digest", "numerical_match", "verification", "admission", "replay_id"}, name="window replay")
        _require(receipt["schema"] == "ciw.calibrated-window-replay.v1" and receipt["replayed_bundle_digest"] == session["bundle_digest"] and
                 receipt["source_bundle_digest"] != session["bundle_digest"] and receipt["numerical_match"] is True and receipt["admission"] == "not_performed" and
                 receipt["replay_id"] == content_digest({k: v for k, v in receipt.items() if k != "replay_id"}), "replay receipt mismatch")
    return steps, ref


def inspect_window_session(profile, session, *, subject_bytes):
    try:
        steps, _ = _validate(profile, session, subject_bytes)
    except ContractRefusal:
        raise
    except (KeyError, TypeError, ValueError, IndexError, OverflowError, ZeroDivisionError) as exc:
        raise ContractRefusal("malformed calibrated window session") from exc
    manifest = build_manifest(profile, subject=session, subject_bytes=subject_bytes,
        evidence=[{k: e[k] for k in ("artifact_ref", "sha256")} for e in session["source"]["evidence"]], runtimes=session["runtimes"], steps=steps)
    validate_manifest(manifest, profile, subject_bytes=subject_bytes)
    report = build_report(profile=profile, manifest=manifest, checks=[
        {"name": "calibrated-window-binding", "outcome": "passed", "basis": "Raw times/values, validity, joint first-order covariance and native window/state lineage are bound."},
        {"name": "fresh-replay", "outcome": "indeterminate", "basis": "Inspection does not execute the native providers."}],
        outcome="CONFORMANCE_PASSED", replay_status="REPLAY_INDETERMINATE", subject_bytes_sha256=bytes_digest(subject_bytes))
    return {"manifest": manifest, "report": report}


def compare_window_replay(profile, original, original_bytes, replayed, replayed_bytes):
    old = inspect_window_session(profile, original, subject_bytes=original_bytes)
    new = inspect_window_session(profile, replayed, subject_bytes=replayed_bytes)
    ids = {original["session_id"], *(s[k] for s in original["steps"] for k in ("execution_id", "result_id"))}
    checks = {"same_source": original["source"] == replayed["source"], "same_configuration": original["configuration"] == replayed["configuration"],
        "same_runtime_pins": old["manifest"]["runtime_pins"] == new["manifest"]["runtime_pins"],
        "fresh_session": replayed["session_id"] not in ids,
        "fresh_occurrences": all(s[k] not in ids for s in replayed["steps"] for k in ("execution_id", "result_id")),
        "numerical_match": all(a["numerical_result_id"] == b["numerical_result_id"] for a, b in zip(original["steps"], replayed["steps"]))}
    receipts = replayed.get("replay_receipts", [])
    _require(len(receipts) == 1 and receipts[0]["source_bundle_digest"] == original["bundle_digest"], "fresh replay must name the supplied original")
    _validate_set_verification({**original, "verification": receipts[0]["verification"]}, original["steps"], original["source"]["evidence"][0]["artifact_ref"], expected_checks=SET_CHECKS)
    outcome = "REPLAY_PASSED" if all(checks.values()) else "REPLAY_FAILED"
    receipt = {"schema": "icrh.calibrated-window-replay.v1", "profile_id": PROFILE_ID, "profile_digest": profile_digest(profile),
        "source_subject_ref": original["bundle_digest"], "replayed_subject_ref": replayed["bundle_digest"],
        "checks": checks, "outcome": outcome, "claim_scope": CLAIM_SCOPE, "admission": "not_performed"}
    receipt["replay_id"] = domain_digest(receipt["schema"], receipt)
    report = build_report(profile=profile, manifest=old["manifest"], checks=[{"name": "fresh-window-replay", "outcome": "passed" if all(checks.values()) else "failed",
        "basis": "Fresh occurrences, original-bound SET receipt, exact retained source and stable numerical results."}],
        outcome=outcome, replay_status=outcome, subject_bytes_sha256=bytes_digest(original_bytes))
    return {"source": old, "replayed": new, "replay_receipt": receipt, "report": report}
