"""Independent scalar diagnostics over unchanged retained window artifacts."""
from copy import deepcopy
import math
import re

from .canonical import canonical, domain_digest
from .contracts import runtime_projection
from .declared import _AUTHORITY, _VERIFY, _digest, _equal, _keys, _require, _text, _without
from .integrated import _step, _verification
from .acquired_stream import evidence, inspect as inspect_acquired
from .window import inspect_window_session
from .window_profile import profile_spec as window_profile
from .telemetry import _instant
from . import stream_math

POLICY = {"stream": "scalar_marginal_normalized_innovation", "temporal_covariance_policy": "unknown",
    "cross_covariance_policy": "unknown", "prior_feedback": "not_performed",
    "window_order": "strictly_increasing_declared_target_time", "false_alarm_probability": "not_established",
    "physical_drift": "not_established", "observability_hold": "does_not_advance_cusum"}
SIGNATURES = {"sensor.bias": [1.0], "process.bias": [1.0], "calibration.bias": [1.0]}


def number(value, minimum=0, strict=False):
    _require(type(value) in (int, float) and math.isfinite(value)
             and (value > minimum if strict else value >= minimum), "invalid diagnostic threshold")


def source(value):
    _keys(value, {"schema", "experiment_id", "window_bundle_ids", "configuration"})
    _require(value["schema"] == "ciw.residual-monitor-source.v1", "unexpected monitor source")
    _text(value["experiment_id"])
    ids = value["window_bundle_ids"]
    _require(isinstance(ids, list) and 1 <= len(ids) <= 16 and all(isinstance(i, str) and re.fullmatch("sha256:[a-f0-9]{64}", i) for i in ids)
             and len(set(ids)) == len(ids), "monitor window selection has duplicates or invalid identities")
    config = value["configuration"]
    _keys(config, set(POLICY) | {"detection_threshold", "max_unexplained_nis", "fault_signatures", "cusum", "observability"})
    _require(all(config[k] == v for k, v in POLICY.items()) and _equal(config["fault_signatures"], SIGNATURES), "monitor policy invents temporal or isolation authority")
    number(config["detection_threshold"], strict=True)
    number(config["max_unexplained_nis"])
    cusum = config["cusum"]
    _keys(cusum, {"drift", "threshold", "direction", "reset_on_alarm"})
    number(cusum["drift"])
    number(cusum["threshold"], strict=True)
    _require(cusum["direction"] in {"positive", "negative", "two_sided"} and type(cusum["reset_on_alarm"]) is bool, "CUSUM policy differs")
    oit = config["observability"]
    _keys(oit, {"horizon", "rank_rtol", "rank_atol", "weak_rtol", "condition_limit"})
    _require(type(oit["horizon"]) is int and oit["horizon"] == 1
             and all(type(oit[key]) in (int, float) and oit[key] == val for key, val in
                     (("rank_rtol", 1e-12), ("rank_atol", 0), ("weak_rtol", 1e-6))), "scalar observability policy differs")
    if oit["condition_limit"] is not None: number(oit["condition_limit"], minimum=1)
    return value


def unwrap(bundle):
    if bundle["schema"] == "ciw.acquired-calibrated-window-session.v1":
        inspect_acquired(bundle)
        child = bundle["child_window"]
    else:
        child = bundle
        inspect_window_session(window_profile(), child, subject_bytes=canonical(child))
    return child, evidence(child)[1]


def request(source, retained):
    _require(isinstance(retained, dict) and set(retained) == set(source["window_bundle_ids"]), "monitor retained windows differ from explicit selection")
    rows, overlap, scope = [], [], None
    seen_results, seen_physical, seen_observation_sets, seen_samples = set(), set(), set(), {}
    previous = None
    for bundle_id in source["window_bundle_ids"]:
        bundle = retained[bundle_id]
        _require(bundle["bundle_digest"] == bundle_id, "retained window key substitution")
        child, declaration = unwrap(bundle)
        step = child["steps"][3]
        diagnostics = step["result"]["result_artifact"]["diagnostics"]
        model, window = declaration["configuration"]["gsie"], declaration["configuration"]["window"]
        target = model["target_time"]
        _require(previous is None or previous < target, "replayed/aliased/out-of-order window cannot count as another observation")
        previous = target
        current = {key: declaration[key] for key in ("epoch", "channel_id", "frame", "frame_mapping", "device_clock", "receipt_clock", "clock_model", "calibration_profile")}
        current.update(model=_without(model, "target_time"), **{key: diagnostics[key] for key in ("measurement_variables", "measurement_units", "measurement_frame")})
        if scope is None: scope = current
        _require(_equal(scope, current), "monitor changed channel, frame, clock, calibration, model or reference prior")
        samples = declaration["samples"]
        observations = [sample["observation_id"] for sample in samples]
        observation_set = frozenset(observations)
        _require(observation_set not in seen_observation_sets, "same observation set cannot count as a new window")
        seen_observation_sets.add(observation_set)
        for sample in samples:
            old = seen_samples.setdefault(sample["observation_id"], canonical(sample))
            _require(old == canonical(sample), "one observation identity has changed content")
        physical = _digest({"scope": scope, "samples": samples, "window": window})
        _require(physical not in seen_physical and step["result_id"] not in seen_results, "monitor reuses a native result or physical window")
        seen_physical.add(physical)
        seen_results.add(step["result_id"])
        # Bind retained innovation to its declared prior and feature independently.
        prior = model["prior"]
        feature = child["steps"][2]["numerical_result"]
        r = feature["mean"] - prior["mean"][0]
        s = prior["covariance"][0][0] + feature["variance"]
        number(s, strict=True)
        _require(len(diagnostics["innovation"]) == len(diagnostics["innovation_covariance"]) == 1
                 and len(diagnostics["innovation_covariance"][0]) == 1, "monitor residual covariance shape differs")
        stream_math.close(diagnostics["innovation"][0], r, "retained GSIE prior innovation")
        stream_math.close(diagnostics["innovation_covariance"][0][0], s, "retained GSIE innovation covariance")
        stream_math.close(diagnostics["normalized_innovation_squared"], (r / math.sqrt(s)) ** 2, "retained GSIE NIS")
        binding = {"bundle_id": bundle_id, "child_bundle_id": child["bundle_digest"], "gsie_result_id": step["result_id"],
            "gsie_execution_id": step["execution_id"], "gsie_numerical_result_id": step["numerical_result_id"],
            "window_evidence_id": child["source"]["evidence"][0]["artifact_ref"], "source_observation_ids": observations,
            "source_artifact_ids": [sample["artifact_id"] for sample in samples], "epoch": declaration["epoch"],
            "target_time": target, "target_at": _instant(declaration["epoch"], target), "device_times": [sample["device_time"] for sample in samples],
            "mapped_event_times": [sample["event_time"] for sample in child["steps"][0]["result"]["data"]["samples"]],
            "window_interval": [window["start"], window["end"]]}
        for old in (row["binding"] for row in rows):
            overlap.append({"left_bundle_id": old["bundle_id"], "right_bundle_id": bundle_id,
                "interval_overlap": max(old["window_interval"][0], window["start"]) < min(old["window_interval"][1], window["end"]),
                "shared_observation_ids": sorted(set(old["source_observation_ids"]) & set(observations)),
                "shared_artifact_ids": sorted(set(old["source_artifact_ids"]) & set(binding["source_artifact_ids"])),
                "shared_calibration_profile": declaration["calibration_profile"]["profile_id"],
                "shared_reference_prior": prior["state_id"], "residual_cross_covariance": "unknown"})
        rows.append({"binding": binding, "residual": diagnostics["innovation"], "innovation_covariance": diagnostics["innovation_covariance"],
            "variable_order": diagnostics["measurement_variables"], "source_ids": [step["result_id"]],
            "observability_declaration": {**source["configuration"]["observability"], "transition": model["dynamics"]["matrix"],
                "observation": model["observation_model"]["matrix"], "state_names": model["variables"]}})
    return {"source": source, "windows": rows, "scope": scope, "overlaps": overlap}


def data(request, value):
    _keys(value, {"schema", "scope", "policy", "overlaps", "rows", "final_state"})
    config = request["source"]["configuration"]
    _require(value["schema"] == "ciw.residual-monitor-data.v1" and _equal(value["scope"], request["scope"])
             and _equal(value["policy"], config) and _equal(value["overlaps"], request["overlaps"]), "monitor scope or dependence disclosure changed")
    _require(isinstance(value["rows"], list) and len(value["rows"]) == len(request["windows"]), "monitor row count mismatch")
    state = {"positive": 0.0, "negative": 0.0, "sample_count": 0}
    for row, retained in zip(value["rows"], request["windows"]):
        _keys(row, {"binding", "observability", "detection", "isolability", "cusum", "interpretation",
                    "monitor_state_before", "monitor_state_after"})
        _require(_equal(row["binding"], retained["binding"]), "diagnostic window lineage differs")
        status = stream_math.observability(row["observability"], request["scope"]["model"], config["observability"])
        residual, covariance = retained["residual"][0], retained["innovation_covariance"][0][0]
        normalized = stream_math.detection(row["detection"], residual, covariance, config["detection_threshold"], retained["variable_order"], retained["source_ids"])
        stream_math.isolability(row["isolability"], residual, row["detection"]["status"], config["max_unexplained_nis"], config["fault_signatures"], retained["source_ids"])
        _require(_equal(row["monitor_state_before"], state), "monitor prior accumulator state differs")
        if status == "observable":
            state = stream_math.cusum(row["cusum"], normalized, state, config["cusum"], retained["source_ids"])
        else:
            _require(row["cusum"] is None, "held observability must not advance CUSUM")
        _require(_equal(row["monitor_state_after"], state), "monitor held/processed accumulator state differs")
        interpretation = {"observability_gate": "passed" if status == "observable" else "held",
            "diagnostic_drift_candidate": status == "observable" and row["cusum"]["status"] == "statistical_anomaly",
            "alarm_authority": "held_unknown_temporal_dependence", "physical_drift": "not_established", "unique_sensor_fault": None}
        _require(_equal(row["interpretation"], interpretation), "held observability or unknown dependence promoted to authority")
    _require(_equal(value["final_state"], state), "CUSUM final state differs from retained recurrence")


def inspect(profile, bundle):
    _keys(bundle, {"schema", "session_id", "created_at", "source", "configuration", "runtimes", "steps",
                  "upstream_windows", "bundle_digest", "verification"}, {"replay_receipts"})
    _require(bundle["schema"] == profile["subject_schema"]
             and bundle["bundle_digest"] == _digest(_without(bundle, "bundle_digest", "verification", "replay_receipts")), "monitor bundle identity differs")
    _require(isinstance(bundle["session_id"], str) and re.fullmatch("session-[a-f0-9]{32}", bundle["session_id"]), "invalid monitor session occurrence")
    _text(bundle["created_at"])
    _, declaration = evidence(bundle)
    source(declaration)
    _require(_equal(bundle["configuration"], declaration["configuration"]), "monitor configuration changed")
    expected = request(declaration, bundle["upstream_windows"])
    _require(set(bundle["runtimes"]) == {"fdir"}, "unexpected monitor runtime")
    runtime = bundle["runtimes"]["fdir"]
    _require(set(runtime["companions"]) == {"oit"}, "unexpected monitor companion")
    _require(runtime["source_tree"] == "c7dc21c64377368341a2029ecd4f3e2a70d31646"
             and runtime["companions"]["oit"]["source_tree"] == "3ba42834535b396a13395e5053c6fd5b4f1302c9",
             "monitor source tree differs from reviewed provider pin")
    projected = {"fdir": runtime_projection(_without(runtime, "companions"), role="fdir", profile=profile),
                 "oit": runtime_projection(runtime["companions"]["oit"], role="oit", profile=profile)}
    refs = [bundle["source"]["evidence"][0]["artifact_ref"], *[row["source_ids"][0] for row in expected["windows"]]]
    step, = bundle["steps"]
    _step(profile, expected, refs, step, data)
    _verification(profile, expected, refs, bundle, bundle["verification"], data)
    receipts = bundle.get("replay_receipts", [])
    _require(isinstance(receipts, list) and len(receipts) <= 1, "invalid monitor replay receipt count")
    for receipt in receipts:
        _keys(receipt, {"schema", "source_bundle_digest", "replayed_bundle_digest", "numerical_match", "verification", "admission", "replay_id"})
        _require(receipt["schema"] == "ciw.residual-monitor-replay.v1" and receipt["replayed_bundle_digest"] == bundle["bundle_digest"]
                 and receipt["source_bundle_digest"] != bundle["bundle_digest"] and receipt["numerical_match"] is True
                 and receipt["admission"] == "not_performed" and receipt["replay_id"] == _digest(_without(receipt, "replay_id")), "monitor replay receipt binding differs")
        proof = receipt["verification"]
        _keys(proof, {"schema", "subject_ref", "outcome", "independent", "method", "runtime_digest", "reproduction", "authority", "verification_id"})
        _require(proof["schema"] == _VERIFY and proof["subject_ref"] == receipt["source_bundle_digest"] and proof["outcome"] == "passed"
                 and proof["independent"] is False and proof["method"] == "same_runtime_fresh_occurrence_reproduction"
                 and _equal(proof["authority"], _AUTHORITY) and _equal(proof["reproduction"], step)
                 and isinstance(proof["runtime_digest"], str) and re.fullmatch("sha256:[a-f0-9]{64}", proof["runtime_digest"])
                 and proof["verification_id"] == domain_digest(_VERIFY, _without(proof, "verification_id")), "monitor replay reproduction differs")
    return expected, refs, projected


def compare(profile, original, replayed):
    request, refs, runtime = inspect(profile, original)
    _, _, new_runtime = inspect(profile, replayed)
    receipt, = replayed["replay_receipts"]
    _require(receipt["source_bundle_digest"] == original["bundle_digest"] and original["session_id"] != replayed["session_id"]
             and _equal(original["source"], replayed["source"]) and _equal(original["upstream_windows"], replayed["upstream_windows"])
             and _equal(runtime, new_runtime), "monitor replay changed source, upstream or runtime")
    _verification(profile, request, refs, original, receipt["verification"], data)
    old = {step[key] for step in (original["steps"][0], original["verification"]["reproduction"]) for key in ("execution_id", "result_id")}
    new = {step[key] for step in (replayed["steps"][0], replayed["verification"]["reproduction"]) for key in ("execution_id", "result_id")}
    _require(old.isdisjoint(new), "monitor replay reuses diagnostic execution or result")
