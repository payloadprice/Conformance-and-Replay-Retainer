"""Read-only binding checks for the calibrated observable process experiment.

This module checks retained content and declared semantics. Numerical claims
require a fresh CIW execution and comparison; no provider is imported here.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta
from fractions import Fraction
from typing import Any

from .calibrated_profile import PROFILE_ID, SUBJECT_SCHEMA, OPERATIONS
from .canonical import (
    ContractRefusal, bounded_json, bytes_digest, canonical, content_digest,
    domain_digest, identity_digest, require_exact_keys,
)
from .contracts import (
    CLAIM_SCOPE, build_manifest, build_report, profile_digest, runtime_projection,
    validate_manifest, validate_profile,
)
from .reconciliation import (
    NATIVE_NUMERICAL_EXCLUSIONS, SCIENTIFIC_FIELDS, _normalized_numbers,
    native_digest, validate_native_identity,
)
from .telemetry import SET_REPLAY_BINDING_CHECKS, _b64, _finite, _text, _utc, _validate_set_verification


EXPERIMENT_SCHEMA = "fsrt.calibrated-observable-two-channel.v1"
DECLARATION_SCHEMA = "fsrt.calibrated-observable-declaration.v1"
RESULT_SCHEMA = "ciw.calibrated-operation-result.v1"
REPLAY_SCHEMA = "icrh.calibrated-replay-receipt.v1"
SET_CHECKS = deepcopy(SET_REPLAY_BINDING_CHECKS)
SET_CHECKS[0]["basis"] = "Exact evidence bytes, declared source, request/result digests, operation/runtime pins and ordered input graph."
STEP_FIELDS = {"runtime_ref", "operation_id", "execution_id", "input_refs", "request",
               "request_sha256", "result", "result_sha256", "result_id",
               "numerical_result", "numerical_result_id"}


def numerical_projection(role: str, result: dict) -> dict:
    """Reviewed CIW projection; excludes occurrence provenance only."""
    data = deepcopy(result if role == "fsrt" else result["data"])
    if role == "fsrt":
        for key in ("schema", "result_id", "execution_id", "operation_id"):
            data.pop(key, None)
    elif role == "cbsr":
        for key in ("schema", "execution_id", "input_state_id", "output_state_id", "constraint_id",
                    "request_digest", "request", "evidence_refs", "result_id", "source_binding_verification"):
            data.pop(key, None)
    elif role == "fdir":
        for key in ("detection", "isolability"):
            data[key].pop("source_ids", None)
    return {"operation_id": result["operation_id"], "data": data}


def _data(steps: list[dict], index: int) -> dict:
    return steps[index]["result"]["data"]


def _expected_request(index: int, experiment: dict, steps: list[dict], execution_id: str,
                      evidence_ref: str) -> tuple[dict, list[str]]:
    role, operation, _ = OPERATIONS[index]
    configuration = experiment["configuration"]
    if role == "fsrt":
        inputs = {"experiment": experiment, "execution_id": execution_id}
        references = [evidence_ref]
    elif role == "tbrt":
        inputs = {"channels": experiment["channels"], "alignment": configuration["alignment"]}
        references = [steps[0]["result_id"]]
    elif role == "mcur":
        inputs = {"channels": experiment["channels"], "epoch_utc": experiment["epoch_utc"],
                  "alignment": _data(steps, 1), "calibrated_covariance": experiment["calibrated_covariance"]}
        references = [steps[item]["result_id"] for item in (0, 1)]
    elif role == "oit":
        inputs = {"declaration": configuration["observability"]}
        references = [steps[item]["result_id"] for item in (0, 2)]
    elif role == "gsie":
        calibrated, assessed = _data(steps, 2), _data(steps, 3)
        assessment = {key: assessed[key] for key in (
            "model_id", "status", "rank", "state_dimension", "condition_number", "condition_limit")}
        # The matrix is part of the gate identity, not a model-id-only alias.
        assessment["observation_matrix"] = assessed["observation_matrix"]
        assessment["transition_matrix"] = assessed["declaration"]["transition"]
        assessment["dynamics_model_id"] = configuration["gsie"]["dynamics"]["model_id"]
        assessment.update(assessment_id=steps[3]["numerical_result_id"],
                          evidence_refs=[steps[3]["numerical_result_id"]])
        inputs = {"declaration": configuration["gsie"], "time": _data(steps, 1)["target_time"],
                  "values": calibrated["values"], "covariance": calibrated["covariance"]["matrix"],
                  "units": calibrated["units"], "observation_id": steps[2]["numerical_result_id"],
                  "evidence_refs": [steps[item]["numerical_result_id"] for item in (1, 2)],
                  "observability": assessment}
        references = [steps[item]["result_id"] for item in (1, 2, 3)]
    elif role == "cbsr":
        candidate = _data(steps, 4)
        inputs = deepcopy(configuration["cbsr"])
        inputs.update(estimate=candidate["mean"], covariance=candidate["covariance"],
                      state_id=candidate["state_id"], execution_id=execution_id,
                      evidence_refs=[steps[4]["result_id"]], source_result_id=steps[4]["result_id"],
                      source_result_digest=content_digest(steps[4]["result"]))
        references = [steps[4]["result_id"]]
    else:
        candidate = _data(steps, 4)
        inputs = deepcopy(configuration["fdir"])
        inputs.update(residual=candidate["innovation"], residual_covariance=candidate["innovation_covariance"],
                      source_ids=[steps[item]["result_id"] for item in (4, 5)],
                      cbsr_status=_data(steps, 5)["status"])
        references = list(inputs["source_ids"])
    return {"schema": "ciw.adapter-request.v1", "operation_id": operation, "inputs": deepcopy(inputs)}, references


def _validate_experiment(experiment: Any) -> dict:
    experiment = require_exact_keys(experiment, {"schema", "experiment_id", "claim_scope", "epoch_utc",
                                                "channels", "calibrated_covariance", "configuration"},
                                    name="retained experiment")
    if experiment["schema"] != EXPERIMENT_SCHEMA:
        raise ContractRefusal("unsupported retained process experiment")
    _text(experiment["experiment_id"], "experiment identity")
    _utc(experiment["epoch_utc"], "experiment epoch")
    channels = experiment["channels"]
    if not isinstance(channels, list) or len(channels) != 2:
        raise ContractRefusal("calibrated profile requires exactly two channels")
    names = [channel["channel_id"] for channel in channels]
    if len(set(names)) != 2 or any(not isinstance(value, str) or not value for value in names):
        raise ContractRefusal("channel identities must be distinct")
    configuration = require_exact_keys(experiment["configuration"],
        {"alignment", "observability", "gsie", "cbsr", "fdir"}, name="process configuration")
    for owner, field in (("observability", "state_names"), ("cbsr", "state_labels"), ("fdir", "variable_order")):
        if configuration[owner][field] != names:
            raise ContractRefusal("process channel order differs across instruments")
    prior = configuration["gsie"]
    oit = configuration["observability"]
    if (prior.get("prior_measurement_crosscov_policy") != "declared_zero"
            or oit["transition"] != prior["dynamics"]["matrix"]
            or oit["observation"] != prior["observation_model"]["matrix"]
            or oit["model_id"] != prior["observation_model"]["model_id"]):
        raise ContractRefusal("observability must bind the exact estimator model and dependence policy")
    if (prior["dynamics"]["matrix"] != [[1, 0], [0, 1]]
            or prior["dynamics"]["process_covariance"] != [[0, 0], [0, 0]]
            or configuration["alignment"].get("measurement_time_policy") != "nominal_alignment_with_retained_time_uncertainty"):
        raise ContractRefusal("unsupported stationary timing-uncertainty declaration")
    for channel in channels:
        require_exact_keys(channel, {"channel_id", "observation", "clock_model", "clock_joint_covariance",
                                     "calibration_profile", "calibration_joint_covariance"}, name="source channel")
        clock = channel["clock_model"]
        if not clock.get("synchronization_evidence_ids"):
            raise ContractRefusal("missing clock synchronization evidence")
        if channel["observation"]["clock_frame"] != clock["source_frame"]:
            raise ContractRefusal("raw clock frame differs from mapping source frame")
        time = channel["observation"]["device_time"]
        if not clock["valid_device_interval"][0] <= time <= clock["valid_device_interval"][1]:
            raise ContractRefusal("device time lies outside clock validity")
        if clock["reference_frame"] != channels[0]["clock_model"]["reference_frame"]:
            raise ContractRefusal("clock maps target different reference frames")
        policy = channel["calibration_joint_covariance"]["cross_covariance_policy"]
        if policy not in {"declared", "declared_zero"}:
            raise ContractRefusal("unknown calibration cross-covariance cannot enter estimation")
        if not channel["calibration_profile"]["reference_ids"] or not channel["calibration_joint_covariance"]["evidence_ids"]:
            raise ContractRefusal("calibration and covariance evidence are required")
    if experiment["calibrated_covariance"]["cross_covariance_policy"] not in {"declared", "declared_zero"}:
        raise ContractRefusal("unknown combined calibration cross-covariance cannot enter estimation")
    return experiment


def _scientific_bindings(experiment: dict, steps: list[dict]) -> None:
    """Check semantic links and status consistency without rerunning solvers."""
    clock, calibration, observability, estimate, balance, fault = [_data(steps, item) for item in range(1, 7)]
    require_exact_keys(clock, {"channels", "target_time", "nominal_separation_s", "time_uncertainty_policy"}, name="clock output")
    require_exact_keys(calibration, {"channels", "values", "units", "covariance"}, name="calibration output")
    require_exact_keys(observability, {"state_names", "state_scales", "coordinate_mode", "horizon", "observability_matrix",
        "analyzed_matrix", "diagnostics", "status", "condition_limit", "classification_reason", "model_id", "rank",
        "condition_number", "state_dimension", "observation_matrix", "declaration"}, name="OIT output")
    require_exact_keys(estimate, {"time", "mean", "covariance", "frame_id", "units", "innovation", "innovation_covariance",
                                 "residual", "nis", "state_id", "observability_assessment_id", "replay_snapshot", "component_operations"},
                       name="GSIE output")
    require_exact_keys(fault, {"detection", "isolability", "cbsr_status", "residual_basis"}, name="FDIR output")
    configuration = experiment["configuration"]
    channel_ids = [channel["channel_id"] for channel in experiment["channels"]]
    if [row["channel_id"] for row in clock["channels"]] != channel_ids or [row["channel_id"] for row in calibration["channels"]] != channel_ids:
        raise ContractRefusal("clock/calibration channel order differs from source")
    times = []
    for channel, mapped, calibrated in zip(experiment["channels"], clock["channels"], calibration["channels"]):
        raw, model, profile = channel["observation"], channel["clock_model"], channel["calibration_profile"]
        mapping = mapped["reconciliation"]
        require_exact_keys(mapping, {"observation", "model", "event_time_delta", "variance", "jacobian",
                                     "joint_covariance", "propagation", "operation_id"}, name="clock reconciliation")
        if (mapping["model"] != model or mapping["joint_covariance"] != channel["clock_joint_covariance"]
                or mapping["observation"] != {"device_time": raw["device_time"], "frame": raw["clock_frame"],
                    "evidence_id": raw["artifact_id"], "received_at": None, "known_at": None}):
            raise ContractRefusal("clock result differs from retained raw time, model or covariance")
        if Fraction(mapped["event_time"]) != Fraction(model["reference_origin"]) + Fraction(mapping["event_time_delta"]):
            raise ContractRefusal("mapped event time differs from retained clock origin/delta")
        times.append(mapped["event_time"])
        result = calibrated["calibration"]
        require_exact_keys(result, {"observation_id", "source_artifact_id", "profile_id", "calibration_artifact_id", "reference_ids",
            "acquired_at", "raw_value", "indicated_value", "corrected_value", "input_unit", "output_unit", "correction_from_indication",
            "additive_correction", "jacobian", "joint_covariance", "variance", "standard_uncertainty", "uncertainty_budget",
            "serving_status", "diagnostics", "operation_id"}, name="MCUR calibrated value")
        epoch = datetime.fromisoformat(experiment["epoch_utc"].replace("Z", "+00:00"))
        acquired = epoch + timedelta(seconds=mapped["event_time"])
        if (acquired - epoch).total_seconds() != mapped["event_time"]:
            raise ContractRefusal("calibration event time loses timestamp precision")
        expected_time = acquired.isoformat().replace("+00:00", "Z")
        pairs = {"observation_id": raw["observation_id"], "source_artifact_id": raw["artifact_id"],
                 "profile_id": profile["profile_id"], "calibration_artifact_id": profile["artifact_id"],
                 "reference_ids": profile["reference_ids"], "raw_value": raw["raw_value"],
                 "indicated_value": raw["indicated_value"], "input_unit": profile["input_unit"],
                 "output_unit": profile["output_unit"], "acquired_at": expected_time}
        if any(result[key] != value for key, value in pairs.items()):
            raise ContractRefusal("calibration result differs from retained raw observation or evidence")
        if not datetime.fromisoformat(profile["valid_from"].replace("Z", "+00:00")) <= acquired < datetime.fromisoformat(profile["valid_until"].replace("Z", "+00:00")):
            raise ContractRefusal("calibration acquired time is outside validity period")
        joint = dict(channel["calibration_joint_covariance"])
        joint.setdefault("order", ["x", "g", "b"])
        if result["joint_covariance"] != joint:
            raise ContractRefusal("calibration covariance differs from declared joint uncertainty")
    separation = max(times) - min(times)
    if (clock["target_time"] != max(times) or clock["nominal_separation_s"] != separation
            or separation > configuration["alignment"]["maximum_nominal_separation_s"]
            or clock["time_uncertainty_policy"] != configuration["alignment"]["measurement_time_policy"]):
        raise ContractRefusal("clock alignment differs from declared tolerance or timing policy")
    if (calibration["covariance"] != experiment["calibrated_covariance"]
            or calibration["values"] != [row["calibration"]["corrected_value"] for row in calibration["channels"]]
            or calibration["units"] != [row["calibration"]["output_unit"] for row in calibration["channels"]]):
        raise ContractRefusal("calibrated vector or covariance differs from retained channel results")
    declaration = configuration["observability"]
    if (observability["declaration"] != declaration or observability["observation_matrix"] != declaration["observation"]
            or observability["model_id"] != declaration["model_id"]
            or observability["condition_limit"] != declaration["condition_limit"]
            or observability["horizon"] != declaration["horizon"]):
        raise ContractRefusal("observability result differs from its exact declared model")
    if (observability["state_names"] != declaration["state_names"]
            or observability["state_scales"] != declaration["state_scales"]
            or observability["observability_matrix"] != declaration["observation"] * declaration["horizon"]):
        raise ContractRefusal("stationary observability matrix or state coordinates differ from declaration")
    rank, dimension, condition, limit = (observability[key] for key in ("rank", "state_dimension", "condition_number", "condition_limit"))
    if condition is not None:
        _finite(condition, "OIT condition number")
    if limit is not None:
        _finite(limit, "OIT conditioning limit")
    if (observability["status"] != "observable" or type(rank) is not int or rank != dimension
            or type(dimension) is not int or rank != 2 or condition is None or limit is None or not 1 <= condition <= limit
            or observability["diagnostics"]["rank"] != rank
            or observability["diagnostics"]["full_column_rank"] is not True
            or observability["diagnostics"]["condition_number"] != condition):
        raise ContractRefusal("observability gate requires full rank and acceptable declared conditioning")
    assessment = steps[4]["request"]["inputs"]["observability"]
    request = steps[4]["request"]["inputs"]
    snapshot = estimate["replay_snapshot"]
    if estimate["observability_assessment_id"] != assessment["assessment_id"] or snapshot["observability_gate"] != assessment | {"operation_ref": "oit.finite-horizon-linear.v1"}:
        raise ContractRefusal("GSIE result does not bind the OIT assessment")
    model = configuration["gsie"]["observation_model"]
    expected_observation = {"time": request["time"], "values": request["values"],
        "covariance": request["covariance"], "frame_id": model["measurement_frame_id"],
        "units": request["units"], "observation_id": request["observation_id"],
        "evidence_refs": request["evidence_refs"]}
    if (snapshot["observation"] != expected_observation or snapshot["model"] != model | {"measurement_geometry": "euclidean.v1"}
            or snapshot["noise_policy"] != "measurement_independent_of_prior"
            or snapshot["state_geometry"] != "euclidean.v1"
            or snapshot["operation_ref"] != "geometric-state-inference.update.v1"):
        raise ContractRefusal("GSIE replay snapshot differs from the retained calibrated observation/model")
    initial = configuration["gsie"]["prior"]
    prior = snapshot["prior"]
    prediction = prior["replay"]
    expected_initial = initial | {"dynamics_model_id": None, "predecessor_state_id": None,
                                  "operation_ref": None, "replay": None}
    if (prediction["prior"] != expected_initial or prediction["dynamics"] != configuration["gsie"]["dynamics"]
            or prediction["time"] != request["time"]
            or prediction["operation_ref"] != "geometric-state-inference.predict.v1"
            or prior["predecessor_state_id"] != initial["state_id"]
            or prior["mean"] != initial["mean"] or prior["covariance"] != initial["covariance"]):
        raise ContractRefusal("GSIE prediction differs from declared stationary prior/dynamics")
    predicted_id = domain_digest("geometric-state-inference.state-transition.v1", {
        "configuration": prediction, "mean": prior["mean"], "covariance": prior["covariance"]})
    if prior["state_id"] != predicted_id:
        raise ContractRefusal("GSIE predecessor identity differs from retained prediction")
    if estimate["time"] != clock["target_time"] or estimate["units"] != configuration["gsie"]["prior"]["units"] or estimate["frame_id"] != configuration["gsie"]["prior"]["frame_id"]:
        raise ContractRefusal("GSIE time or state coordinates differ from declaration")
    state_payload = {"configuration": snapshot, "mean": estimate["mean"], "covariance": estimate["covariance"]}
    if estimate["state_id"] != domain_digest("geometric-state-inference.state-transition.v1", state_payload):
        raise ContractRefusal("GSIE state identity differs from retained numerical configuration")
    _validate_balance(balance, steps[5], estimate, configuration["cbsr"])
    detection, isolation = fault["detection"], fault["isolability"]
    require_exact_keys(detection, {"raw_residual", "innovation_covariance", "variable_order", "source_ids", "marginal_normalized_residual",
                                   "whitened_residual", "nis", "threshold", "status"}, name="FDIR residual output")
    require_exact_keys(isolation, {"detection_status", "status", "cross_covariance_policy", "max_unexplained_nis", "candidates",
                                   "isolated_fault", "fits", "source_ids", "reason"}, name="FDIR isolability output")
    request = steps[6]["request"]["inputs"]
    if request["cross_covariance_policy"] not in {"declared", "declared_zero", "unknown"}:
        raise ContractRefusal("unsupported FDIR cross-covariance knowledge state")
    if request["cross_covariance_policy"] == "declared_zero" and any(
            value != 0 for i, row in enumerate(request["residual_covariance"])
            for j, value in enumerate(row) if i != j):
        raise ContractRefusal("declared-zero FDIR covariance contradicts retained cross terms")
    if (detection["raw_residual"] != estimate["innovation"]
            or detection["innovation_covariance"] != estimate["innovation_covariance"]
            or detection["variable_order"] != request["variable_order"]
            or detection["source_ids"] != request["source_ids"]
            or isolation["source_ids"] != request["source_ids"]
            or detection["threshold"] != request["detection_threshold"]):
        raise ContractRefusal("FDIR must consume retained GSIE residual covariance and source identities")
    detected = _finite(detection["nis"], "FDIR NIS") >= _finite(detection["threshold"], "FDIR threshold")
    if (detection["status"] != ("statistical_anomaly" if detected else "nominal")
            or isolation["detection_status"] != detection["status"]
            or isolation["cross_covariance_policy"] != request["cross_covariance_policy"]
            or isolation["max_unexplained_nis"] != request["max_unexplained_nis"]
            or fault["cbsr_status"] != balance["status"]
            or fault["residual_basis"] != "retained_gsie_prior_innovation"):
        raise ContractRefusal("FDIR detection or declared assessment policy differs")
    fits = isolation["fits"]
    if [item["fault_id"] for item in fits] != sorted(request["fault_signatures"]):
        raise ContractRefusal("FDIR fit identities differ from declared signatures")
    for fit in fits:
        if type(fit["compatible"]) is not bool or fit["compatible"] != (fit["unexplained_nis"] <= request["max_unexplained_nis"]):
            raise ContractRefusal("FDIR signature compatibility contradicts retained misfit")
    candidates = [item["fault_id"] for item in fits if item["compatible"]]
    if isolation["candidates"] != candidates:
        raise ContractRefusal("FDIR candidate list differs from declared signature fits")
    expected = ("not_detected" if not detected else "ambiguous" if request["cross_covariance_policy"] == "unknown"
                else "isolated" if len(candidates) == 1 else "ambiguous" if candidates else "unresolved")
    if isolation["status"] != expected or isolation["isolated_fault"] != (candidates[0] if expected == "isolated" else None):
        raise ContractRefusal("FDIR unknown dependence or ambiguous fits cannot nominate a unique fault")


def _validate_balance(result: dict, step: dict, estimate: dict, configuration: dict) -> None:
    validate_native_identity(result, operation=step["operation_id"], execution_id=step["execution_id"])
    request = step["request"]["inputs"]
    require_exact_keys(result["claims"], {"physical_validity", "fault_isolation", "evidence_admission", "stability"}, name="CBSR claims")
    if (result["request"] != request or result["request_digest"] != native_digest(request).removeprefix("sha256:")
            or result["candidate"] != {"estimate": estimate["mean"], "covariance": estimate["covariance"]}
            or configuration["state_units"] != estimate["units"] or configuration["frame_ref"] != estimate["frame_id"]
            or result["input_state_id"] != estimate["state_id"] or result["evidence_refs"] != request["evidence_refs"]
            or result["constraint_id"] != configuration["constraints"]["constraint_id"]
            or result["source_binding_verification"] != "caller_assertion_only"
            or any(value is not False for value in result["claims"].values())):
        raise ContractRefusal("CBSR candidate, coordinates or authority differs from retained GSIE state")
    mathematical = {key: value for key, value in request.items() if key not in NATIVE_NUMERICAL_EXCLUSIONS}
    mathematical["constraints"] = {key: value for key, value in request["constraints"].items() if key != "constraint_id"}
    expected = native_digest(_normalized_numbers({"operation_id": step["operation_id"], "input": mathematical,
                                                  "output": {key: result[key] for key in SCIENTIFIC_FIELDS}}))
    if result["numerical_result_id"] != expected:
        raise ContractRefusal("CBSR native numerical identity mismatch")
    if result["status"] == "accepted":
        state = native_digest({"parent_state_id": estimate["state_id"], "numerical_result_id": expected})
        if result["reconciled"] is None or result["output_state_id"] != state:
            raise ContractRefusal("CBSR accepted result lacks its bound reconciled state")
        if (result["feasible"] is not True or result["rational_constraint_residual_zero"] is not True
                or result["reason"] != "declared_affine_constraint_reconciled"
                or result["normalized_residual"] > configuration["max_normalized_residual"]):
            raise ContractRefusal("CBSR accepted status contradicts retained feasibility or threshold")
    elif result["status"] in {"held", "refused"}:
        if (any(result[field] is not None for field in ("reconciled", "output_state_id", "correction", "residual_post", "residual_covariance_post"))
                or result["rational_constraint_residual_zero"] is not False or result["output_constraint_residual_zero"] is not False):
            raise ContractRefusal("CBSR held/refused result must not promote a state")
        if result["status"] == "held" and (result["feasible"] is not True
                or result["reason"] != "normalized_residual_exceeds_declared_threshold"
                or result["normalized_residual"] < configuration["max_normalized_residual"]):
            raise ContractRefusal("CBSR held status contradicts retained threshold diagnostics")
    else:
        raise ContractRefusal("unsupported CBSR scientific status")


def _validate(session: dict, profile: dict, subject_bytes: bytes) -> tuple[list[dict], str]:
    profile = validate_profile(profile)
    if profile["profile_id"] != PROFILE_ID:
        raise ContractRefusal("calibrated inspector requires its compiled profile")
    retained = bounded_json(subject_bytes, max_bytes=profile["limits"]["max_session_bytes"])
    if canonical(retained) != canonical(session):
        raise ContractRefusal("supplied session bytes differ from the inspected object")
    require_exact_keys(session, {"schema", "session_id", "created_at", "source", "configuration", "runtimes",
                                 "steps", "bundle_digest", "verification"}, {"replay_receipts"}, name="calibrated session")
    if session["schema"] != SUBJECT_SCHEMA:
        raise ContractRefusal("session schema differs from calibrated profile")
    _text(session["session_id"], "session identity")
    _utc(session["created_at"], "session created_at")
    expected_digest = content_digest({key: value for key, value in session.items()
                                      if key not in {"bundle_digest", "verification", "replay_receipts"}})
    if session["bundle_digest"] != expected_digest:
        raise ContractRefusal("bundle digest does not bind retained calibrated session")
    source = require_exact_keys(session["source"], {"experiment_id", "experiment_digest", "evidence"}, name="experiment source")
    if not isinstance(source["evidence"], list) or len(source["evidence"]) != 1:
        raise ContractRefusal("exactly one retained experiment evidence record is required")
    evidence = require_exact_keys(source["evidence"][0], {"artifact_ref", "sha256", "bytes_b64"}, name="experiment evidence")
    raw = _b64(evidence["bytes_b64"], name="experiment evidence")
    evidence_ref = bytes_digest(raw)
    if evidence["artifact_ref"] != evidence_ref or evidence["sha256"] != evidence_ref:
        raise ContractRefusal("experiment evidence bytes do not bind their reference")
    experiment = _validate_experiment(bounded_json(raw))
    if source["experiment_id"] != experiment["experiment_id"] or source["experiment_digest"] != content_digest(experiment):
        raise ContractRefusal("source experiment identity differs from retained bytes")
    if session["configuration"] != experiment["configuration"]:
        raise ContractRefusal("session configuration differs from retained experiment")
    if set(session["runtimes"]) != set(profile["required_runtime_roles"]):
        raise ContractRefusal("calibrated runtime roles differ from profile")
    for role, runtime in session["runtimes"].items():
        runtime_projection(runtime, role=role, profile=profile)
    steps = session["steps"]
    if not isinstance(steps, list) or len(steps) != len(OPERATIONS):
        raise ContractRefusal("calibrated operation graph is incomplete")
    identities = {session["session_id"], evidence_ref}
    for index, (step, (role, operation, _)) in enumerate(zip(steps, OPERATIONS)):
        require_exact_keys(step, STEP_FIELDS, name="calibrated operation step")
        if (step["runtime_ref"], step["operation_id"]) != (role, operation):
            raise ContractRefusal("calibrated operation graph order differs from profile")
        _text(step["execution_id"], "execution identity")
        request, references = _expected_request(index, experiment, steps, step["execution_id"], evidence_ref)
        if step["request"] != request or step["input_refs"] != references:
            raise ContractRefusal(f"{role} request differs from exact retained source/upstream graph")
        result = step["result"]
        if index == 0:
            expected = {"schema": DECLARATION_SCHEMA, "operation_id": operation,
                        "execution_id": step["execution_id"], "experiment_id": experiment["experiment_id"],
                        "experiment_digest": domain_digest(EXPERIMENT_SCHEMA, experiment),
                        "channel_order": [item["channel_id"] for item in experiment["channels"]],
                        "claim_scope": experiment["claim_scope"],
                        "authority": {"evidence_admission": False, "physical_truth": False, "calibration_certification": False}}
            expected["result_id"] = domain_digest(DECLARATION_SCHEMA, expected)
            if result != expected:
                raise ContractRefusal("FSRT declaration differs from retained experiment or native identity")
        else:
            require_exact_keys(result, {"schema", "operation_id", "execution_ref", "input_refs", "data", "result_id"}, name="calibrated result")
            if (result["schema"] != RESULT_SCHEMA or result["operation_id"] != operation
                    or result["execution_ref"] != step["execution_id"] or result["input_refs"] != references
                    or result["result_id"] != content_digest({key: value for key, value in result.items() if key != "result_id"})):
                raise ContractRefusal("calibrated result identity or occurrence binding mismatch")
        if step["result_id"] != result["result_id"]:
            raise ContractRefusal("outer result identity differs from native result")
        if (step["execution_id"] in identities or step["result_id"] in identities
                or step["execution_id"] == step["result_id"]):
            raise ContractRefusal("calibrated identity domains alias or duplicate")
        identities.update((step["execution_id"], step["result_id"]))
        if (step["request_sha256"] != content_digest(request) or step["result_sha256"] != content_digest(result)
                or step["numerical_result"] != numerical_projection(role, result)
                or step["numerical_result_id"] != content_digest(step["numerical_result"])):
            raise ContractRefusal("calibrated step digest or numerical projection mismatch")
    _scientific_bindings(experiment, steps)
    _validate_set_verification(session, steps, evidence_ref, expected_checks=SET_CHECKS)
    return steps, evidence_ref


def inspect_calibrated_session(profile: dict, session: dict, *, subject_bytes: bytes) -> dict:
    """Inspect exact retained content; no numerical provider is executed."""
    try:
        steps, _ = _validate(session, profile, subject_bytes)
    except ContractRefusal:
        raise
    except (KeyError, IndexError, TypeError, ValueError, OverflowError) as exc:
        raise ContractRefusal("malformed calibrated-observable session") from exc
    manifest = build_manifest(profile, subject=session, subject_bytes=subject_bytes,
        evidence=[{key: item[key] for key in ("artifact_ref", "sha256")} for item in session["source"]["evidence"]],
        runtimes=session["runtimes"], steps=steps)
    validate_manifest(manifest, profile, subject_bytes=subject_bytes)
    report = build_report(profile=profile, manifest=manifest, checks=[
        {"name": "calibrated-operation-binding", "outcome": "passed", "basis": "Raw experiment, declared model, operation graph and retained covariance are bound."},
        {"name": "observability-and-isolability", "outcome": "passed", "basis": "Declared rank/conditioning gate and covariance knowledge prevent stronger unsupported claims."},
        {"name": "retained-set-verification", "outcome": "passed", "basis": "SET identity and complete retained binding are checked; independence is not established."},
        {"name": "fresh-replay", "outcome": "indeterminate", "basis": "Inspection does not execute CIW or numerical providers."},
    ], outcome="CONFORMANCE_PASSED", replay_status="REPLAY_INDETERMINATE", subject_bytes_sha256=bytes_digest(subject_bytes))
    return {"manifest": manifest, "report": report}


def compare_calibrated_replay(profile: dict, original: dict, original_bytes: bytes,
                              replayed: dict, replayed_bytes: bytes) -> dict:
    """Compare two conformant occurrences with stable content-bound state IDs."""
    old = inspect_calibrated_session(profile, original, subject_bytes=original_bytes)
    new = inspect_calibrated_session(profile, replayed, subject_bytes=replayed_bytes)
    mismatches = []
    for key in ("source", "configuration"):
        if original[key] != replayed[key]:
            mismatches.append(f"retained {key} differs")
    if old["manifest"]["runtime_pins"] != new["manifest"]["runtime_pins"]:
        mismatches.append("runtime pins differ")
    previous_ids = {item[key] for item in original["steps"] for key in ("execution_id", "result_id")}
    previous_ids.update((original["session_id"], original["source"]["evidence"][0]["artifact_ref"]))
    fresh_session = replayed["session_id"] not in previous_ids
    fresh_execution = all(item["execution_id"] not in previous_ids for item in replayed["steps"])
    fresh_results = all(item["result_id"] not in previous_ids for item in replayed["steps"])
    numerical_match = all(before["numerical_result_id"] == after["numerical_result_id"]
                          for before, after in zip(original["steps"], replayed["steps"]))
    state_match = _data(original["steps"], 4)["state_id"] == _data(replayed["steps"], 4)["state_id"]
    for matched, reason in ((fresh_session, "session identity was reused"), (fresh_execution, "execution identity was reused"),
                            (fresh_results, "result identity was reused"), (numerical_match, "numerical projections differ"),
                            (state_match, "content-bound GSIE state identity differs")):
        if not matched:
            mismatches.append(reason)
    outcome = "REPLAY_FAILED" if mismatches else "REPLAY_PASSED"
    receipt = {"schema": REPLAY_SCHEMA, "profile_id": profile["profile_id"], "profile_digest": profile_digest(profile),
               "source_subject_ref": original["bundle_digest"], "replayed_subject_ref": replayed["bundle_digest"],
               "source_manifest_id": old["manifest"]["manifest_id"], "replayed_manifest_id": new["manifest"]["manifest_id"],
               "fresh_session_identity": fresh_session, "fresh_execution_ids": fresh_execution,
               "fresh_result_ids": fresh_results, "numerical_match": numerical_match,
               "content_bound_state_identity_match": state_match, "outcome": outcome,
               "mismatches": mismatches, "claim_scope": CLAIM_SCOPE, "admission": "not_performed"}
    receipt["replay_id"] = domain_digest(REPLAY_SCHEMA, receipt)
    report = build_report(profile=profile, manifest=old["manifest"], checks=[
        {"name": "fresh-occurrence-replay", "outcome": "passed" if outcome == "REPLAY_PASSED" else "failed",
         "basis": "Exact retained evidence and numerical projections; fresh execution/results; stable content-bound state."}],
        outcome=outcome, replay_status=outcome, subject_bytes_sha256=bytes_digest(original_bytes))
    return {"source": old, "replayed": new, "replay_receipt": receipt, "report": report}
