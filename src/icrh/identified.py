"""Independent read-only inspection of identified budgeted observation sessions."""

from __future__ import annotations

from copy import deepcopy
from fractions import Fraction
import re

from .calibrated import STEP_FIELDS, compare_calibrated_replay, inspect_calibrated_session
from .calibrated_profile import profile_spec as upstream_profile
from .canonical import (ContractRefusal, bounded_json, bytes_digest, canonical, content_digest,
                        domain_digest, identity_digest, require_exact_keys)
from .contracts import (CLAIM_SCOPE, build_manifest, build_report, profile_digest, runtime_projection,
                        validate_manifest, validate_profile)
from .identified_profile import OPERATIONS, PROFILE_ID, SUBJECT_SCHEMA
from .identified_semantics import (_matrix, _number, validate_budget_ranking, validate_identification,
                                   validate_token_advice)
from .telemetry import _b64, _text, _utc

SOURCE_SCHEMA = "ciw.identified-design-input.v1"
RESULT_SCHEMA = "notation.instrument.result-artifact.v1"
SCOPE = "conditional_on_identified_point_model"
REPLAY_SCHEMA = "icrh.identified-design-replay-receipt.v1"


def _same(left: object, right: object) -> bool:
    return canonical(left) == canonical(right)


def _occurrences(session: dict) -> set[str]:
    return {session["session_id"], session["verification"]["verification_id"],
            *[step[key] for step in session["steps"] for key in ("execution_id", "result_id")]}


def _declared_references(source: dict) -> set[str]:
    ident = source["identification"]
    refs = set(source["prediction"]["process_covariance_evidence_refs"])
    for split in ("training", "holdout"):
        if split in ident:
            refs.update(ident[split]["evidence_refs"])
            refs.update(ident[split]["sample_refs"])
    for candidate in source["design"]["candidates"]:
        refs.update(candidate["evidence_refs"])
    if ident.get("conditioning_reference") is not None:
        refs.add(ident["conditioning_reference"])
    return refs


def numerical_projection(role: str, result: dict) -> dict:
    data = result["data"]["numerical_result"] if role == "sidt" else result["data"]
    return {"operation_id": result["operation_id"], "data": deepcopy(data)}


def _data(steps: list[dict], index: int) -> dict:
    return steps[index]["result"]["data"]


def _validate_source(source: dict, upstream: dict) -> None:
    require_exact_keys(source, {"schema", "experiment_id", "claim_scope", "identification", "prediction", "design",
                               "token_admission"}, name="identified design source")
    if source["schema"] != SOURCE_SCHEMA:
        raise ContractRefusal("unsupported identified design source")
    _text(source["experiment_id"], "experiment identity")
    _text(source["claim_scope"], "claim scope")
    prior = _data(upstream["steps"], 4)
    ident, prediction, design = (source[key] for key in ("identification", "prediction", "design"))
    if (ident["state_names"] != upstream["configuration"]["observability"]["state_names"]
            or ident["state_units"] != prior["units"] or ident["state_frame"] != prior["frame_id"]):
        raise ContractRefusal("identified model coordinates differ from retained GSIE prior")
    experiment = bounded_json(_b64(upstream["source"]["evidence"][0]["bytes_b64"], name="upstream evidence"))
    if any(row["clock_model"]["reference_frame"]["clock_id"] != ident["clock_frame"] for row in experiment["channels"]):
        raise ContractRefusal("identification clock differs from calibrated reference clock")
    dt = _number(ident["sample_interval"], "sample interval", positive=True)
    for split in ("training", "holdout"):
        if split not in ident:
            continue
        trajectory = ident[split]
        times = trajectory["sample_times"]
        if len(times) != len(trajectory["states"]) or times[-1] > prior["time"]:
            raise ContractRefusal("trajectory timing does not precede retained prior")
        if any(abs((_number(b, "sample time") - _number(a, "sample time")) - dt) > dt * 1e-9
               for a, b in zip(times, times[1:])):
            raise ContractRefusal("identification times do not follow declared interval")
    require_exact_keys(prediction, {"prior_source", "uncertainty_scope", "process_covariance", "process_covariance_evidence_refs",
        "prior_process_crosscov_policy", "next_input"}, name="prediction declaration")
    if (prediction["prior_source"] != "retained_gsie" or prediction["uncertainty_scope"] != SCOPE
            or prediction["prior_process_crosscov_policy"] != "declared_zero"
            or not prediction["process_covariance_evidence_refs"]
            or len(prediction["next_input"]) != len(ident["input_names"])
            or any(type(value) not in (int, float) or value != 0 for value in prediction["next_input"])):
        raise ContractRefusal("prediction requires conditional point model, zero input and declared independence")
    require_exact_keys(design, {"criterion", "budget", "cost_unit", "state_scales", "horizon", "condition_limit", "candidates"},
                       name="design declaration")
    if design["criterion"] not in {"a_opt", "d_opt"} or _number(design["budget"], "observation budget") < 0:
        raise ContractRefusal("invalid observation objective or budget")
    if type(design["horizon"]) is not int or not 1 <= design["horizon"] <= 64:
        raise ContractRefusal("design horizon exceeds the bounded profile")
    if design["cost_unit"] == "inference_token" or source["token_admission"]["budget_unit"] != "inference_token":
        raise ContractRefusal("observation and inference-token budgets must remain distinct")
    if len(design["state_scales"]) != len(ident["state_names"]) or any(
            _number(scale, "state scale", positive=True) <= 0 for scale in design["state_scales"]):
        raise ContractRefusal("design coordinates differ from identified model")
    candidates = design["candidates"]
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= 32:
        raise ContractRefusal("design candidate budget exceeded")
    if len({c["candidate_id"] for c in candidates}) != len(candidates):
        raise ContractRefusal("duplicate design candidate identities")
    for candidate in candidates:
        require_exact_keys(candidate, {"candidate_id", "observation_matrix", "noise_covariance", "measurement_units", "cost",
            "cost_unit", "prior_cross_covariance_policy", "evidence_refs"}, name="observation candidate")
        if (candidate["prior_cross_covariance_policy"] != "declared_zero" or not candidate["evidence_refs"]
                or candidate["cost_unit"] != design["cost_unit"] or _number(candidate["cost"], "candidate cost") < 0
                or len(candidate["measurement_units"]) != len(candidate["observation_matrix"])):
            raise ContractRefusal("candidate covariance, cost or evidence declaration is unsupported")


def expected_request(index: int, source: dict, upstream: dict, steps: list[dict], execution: str, evidence: str) -> tuple[dict, list[str]]:
    role, operation, _ = OPERATIONS[index]
    ident, prediction, design = (source[key] for key in ("identification", "prediction", "design"))
    prior_step = upstream["steps"][4]
    if role == "sidt":
        inputs = {"declaration": ident, "execution_ref": execution}
        refs = [evidence, prior_step["result_id"]]
    else:
        model = _data(steps, 0)["numerical_result"]["candidate"]
        model_ref = steps[0]["numerical_result_id"]
        if role == "oit":
            inputs = {"model_result_id": model_ref, "transition": model["A"], "candidates": design["candidates"],
                      "horizon": design["horizon"], "state_names": ident["state_names"], "state_scales": design["state_scales"],
                      "condition_limit": design["condition_limit"]}
            refs = [evidence, steps[0]["result_id"]]
        elif role == "gsie":
            state = prior_step["result"]["data"]
            time = state["time"] + ident["sample_interval"]
            if Fraction(time) != Fraction(state["time"]) + Fraction(ident["sample_interval"]):
                raise ContractRefusal("prediction time loses declared sample interval")
            inputs = {"prior": {key: state[key] for key in ("time", "mean", "covariance", "frame_id", "units", "state_id")},
                "dynamics": {"matrix": model["A"], "process_covariance": prediction["process_covariance"], "model_id": model_ref},
                "target_time": time, "model_result_id": model_ref, "uncertainty_scope": SCOPE}
            refs = [evidence, prior_step["result_id"], steps[0]["result_id"], steps[1]["result_id"]]
        elif role == "edspt":
            eligible = _data(steps, 1)["eligible_candidate_ids"]
            if not eligible:
                raise ContractRefusal("no candidate passes finite-horizon observability")
            inputs = {"model_result_id": model_ref, "prior_state_id": _data(steps, 2)["state_id"],
                "prior_covariance": _data(steps, 2)["covariance"], "coordinates": [
                    {"name": name, "unit": unit, "scale": scale} for name, unit, scale in
                    zip(ident["state_names"], ident["state_units"], design["state_scales"])],
                "candidates": [c for c in design["candidates"] if c["candidate_id"] in eligible],
                "budget": design["budget"], "cost_unit": design["cost_unit"], "criterion": design["criterion"]}
            refs = [evidence, *[step["result_id"] for step in steps[:index]]]
        else:
            selected = _data(steps, 3)["selected_candidate_id"]
            if selected is None:
                raise ContractRefusal("no affordable candidate may enter token advice")
            inputs = {"schema": "ywir.observation-design-token-request.v1", **source["token_admission"],
                      "selection_content_id": steps[3]["numerical_result_id"], "selected_candidate_id": selected}
            refs = [evidence, steps[3]["result_id"]]
    return {"schema": "ciw.adapter-request.v1", "operation_id": operation, "inputs": deepcopy(inputs)}, refs


def expected_result(role: str, operation: str, execution: str, refs: list[str], data: dict, source: dict, created: str) -> dict:
    ident = source["identification"]
    names, units = ident["state_names"], ident["state_units"]
    status, matrix = "not_applicable", None
    if role == "gsie":
        components = [{"name": n, "unit": u, "value": v} for n, u, v in zip(names, units, data["mean"])]
        status, matrix = "propagated", data["covariance"]
    elif role == "sidt":
        components = [{"name": "regressor_rank", "unit": "1", "value": data["numerical_result"]["diagnostics"]["rank"]}]
        status = "unknown"
    elif role == "oit":
        components = [{"name": c["candidate_id"] + ":observability_rank", "unit": "1", "value": c["rank"]} for c in data["candidates"]]
    elif role == "edspt":
        components = [{"name": "affordable_ranked_candidates", "unit": "1", "value": len(data["ranked_candidate_ids"])}]
    else:
        components = [{"name": "advisory_token_cap", "unit": "inference_token", "value": data["advisory_token_cap"]}]
    result = {"schema": RESULT_SCHEMA, "operation_id": operation, "execution_ref": execution, "created_at": created,
        "input_refs": refs, "model_refs": [ident["model_id"]], "calibration_refs": [], "components": components,
        "covariance": {"status": status, "matrix": matrix, "variables": [c["name"] for c in components],
            "units": [c["unit"] for c in components],
            "frame": {"id": ident["state_frame"] if role == "gsie" else "design:diagnostic-coordinates",
                      "semantics": "arbitrary_model_space"}, "source_refs": refs, "calibration_refs": [],
            "method": SCOPE if role == "gsie" else "diagnostic_or_advisory_output"},
        "applicability": SCOPE + "; advisory only; no acquisition or state admission", "data": deepcopy(data), "verification_refs": []}
    result["result_id"] = domain_digest(RESULT_SCHEMA, result)
    return result


def _upstream(original: dict, pair: dict) -> None:
    require_exact_keys(pair, {"session", "replay_receipt"}, name="upstream replay pair")
    fresh, receipt = pair["session"], pair["replay_receipt"]
    comparison = compare_calibrated_replay(upstream_profile(), original, canonical(original), fresh, canonical(fresh))
    if comparison["replay_receipt"]["outcome"] != "REPLAY_PASSED":
        raise ContractRefusal("embedded calibrated replay lacks fresh occurrences or matching numerical evidence")
    require_exact_keys(receipt, {"schema", "source_bundle_digest", "replayed_bundle_digest", "numerical_match", "verification",
                                 "admission", "replay_id"}, name="upstream CIW replay receipt")
    if (receipt["schema"] != "ciw.calibrated-observable-replay.v1" or receipt["source_bundle_digest"] != original["bundle_digest"]
            or receipt["replayed_bundle_digest"] != fresh["bundle_digest"] or receipt["numerical_match"] is not True
            or receipt["admission"] != "not_performed" or receipt["replay_id"] != content_digest(
                {key: value for key, value in receipt.items() if key != "replay_id"})):
        raise ContractRefusal("upstream replay receipt does not bind retained calibrated pair")
    bound = deepcopy(original)
    bound["verification"] = receipt["verification"]
    inspect_calibrated_session(upstream_profile(), bound, subject_bytes=canonical(bound))


def _scientific(source: dict, upstream: dict, steps: list[dict]) -> None:
    ident, oit, predicted, ranking, advice = [_data(steps, index) for index in range(5)]
    validate_identification(ident, source["identification"], steps[0]["execution_id"])
    require_exact_keys(oit, {"model_result_id", "transition", "horizon", "candidates", "eligible_candidate_ids"}, name="OIT design output")
    require_exact_keys(predicted, {"time", "mean", "covariance", "frame_id", "units", "state_id", "dynamics_model_id",
        "predecessor_state_id", "operation_ref", "replay_snapshot", "uncertainty_scope", "parameter_covariance_status",
        "model_result_id"}, name="GSIE prediction output")
    oit_request = steps[1]["request"]["inputs"]
    if (oit["model_result_id"] != oit_request["model_result_id"] or oit["transition"] != oit_request["transition"]
            or oit["horizon"] != oit_request["horizon"] or len(oit["candidates"]) != len(oit_request["candidates"])):
        raise ContractRefusal("observability does not bind identified model and candidate set")
    eligible = []
    n = len(source["identification"]["state_names"])
    for row, declared in zip(oit["candidates"], oit_request["candidates"]):
        require_exact_keys(row, {"candidate_id", "status", "rank", "condition_number", "condition_limit", "assessment",
                                "observation_matrix"}, name="OIT candidate assessment")
        assessment = row["assessment"]
        diagnostics = assessment["diagnostics"]
        _matrix(row["observation_matrix"], "retained observation matrix")
        _matrix(assessment["observability_matrix"], "retained observability matrix")
        _matrix(assessment["analyzed_matrix"], "retained scaled observability matrix")
        for scale in assessment["state_scales"]:
            _number(scale, "retained state scale", positive=True)
        if (type(row["rank"]) is not int or type(diagnostics["rank"]) is not int
                or type(diagnostics["input_dimension"]) is not int or not 0 <= row["rank"] <= n
                or row["candidate_id"] != declared["candidate_id"] or not _same(row["observation_matrix"], declared["observation_matrix"])
                or assessment["state_names"] != oit_request["state_names"] or assessment["state_scales"] != oit_request["state_scales"]
                or assessment["horizon"] != oit_request["horizon"] or row["rank"] != diagnostics["rank"]
                or row["condition_number"] != diagnostics["condition_number"]
                or row["condition_limit"] != oit_request["condition_limit"] or assessment["condition_limit"] != row["condition_limit"]
                or assessment["status"] != row["status"] or diagnostics["input_dimension"] != n
                or diagnostics["full_column_rank"] is not (row["rank"] == n)):
            raise ContractRefusal("candidate observability diagnostics differ from exact declaration")
        expected = ("unobservable" if row["rank"] < n else "unresolved" if row["condition_limit"] is None else
                    "ill_conditioned" if row["condition_number"] is None or row["condition_number"] > row["condition_limit"] else "observable")
        if row["status"] != expected:
            raise ContractRefusal("candidate observability status contradicts rank/conditioning gate")
        if expected == "observable":
            eligible.append(row["candidate_id"])
    if oit["eligible_candidate_ids"] != eligible:
        raise ContractRefusal("observability eligibility bypasses declared rank/conditioning")
    request = steps[2]["request"]["inputs"]
    _matrix(predicted["covariance"], "predicted covariance")
    for value in predicted["mean"]:
        _number(value, "predicted mean")
    prior = deepcopy(request["prior"])
    prior.update(time=float(prior["time"]), mean=[float(v) for v in prior["mean"]],
                 covariance=[[float(v) for v in row] for row in prior["covariance"]],
                 dynamics_model_id=None, predecessor_state_id=None, operation_ref=None, replay=None)
    snapshot = {"schema": "geometric-state-inference.replay.v1", "operation_ref": "geometric-state-inference.predict.v1",
                "prior": prior, "time": float(request["target_time"]),
                "dynamics": {"matrix": [[float(v) for v in row] for row in request["dynamics"]["matrix"]],
                    "process_covariance": [[float(v) for v in row] for row in request["dynamics"]["process_covariance"]],
                    "model_id": request["model_result_id"]}, "state_geometry": "euclidean.v1"}
    if (not _same(predicted["replay_snapshot"], snapshot) or predicted["time"] != snapshot["time"]
            or predicted["frame_id"] != prior["frame_id"] or predicted["units"] != prior["units"]
            or predicted["predecessor_state_id"] != prior["state_id"]
            or predicted["operation_ref"] != snapshot["operation_ref"]
            or predicted["model_result_id"] != request["model_result_id"]
            or predicted["dynamics_model_id"] != request["model_result_id"]
            or predicted["uncertainty_scope"] != SCOPE or predicted["parameter_covariance_status"] != "unknown"
            or predicted["state_id"] != domain_digest("geometric-state-inference.state-transition.v1", {
                "configuration": snapshot, "mean": predicted["mean"], "covariance": predicted["covariance"]})):
        raise ContractRefusal("GSIE prediction differs from retained prior, identified dynamics or conditional uncertainty")
    request = steps[3]["request"]["inputs"]
    scales = [item["scale"] for item in request["coordinates"]]
    covariance = [[value / scales[i] / scales[j] for j, value in enumerate(row)]
                  for i, row in enumerate(request["prior_covariance"])]
    validate_budget_ranking(ranking, candidates=request["candidates"], model_result_id=request["model_result_id"],
        coordinates=request["coordinates"], covariance=covariance, criterion=request["criterion"],
        available_budget=request["budget"], budget_unit=request["cost_unit"])
    validate_token_advice(advice, steps[4]["request"]["inputs"])


def _verification(session: dict) -> None:
    verification = require_exact_keys(session["verification"], {"schema", "subject_ref", "verifier_ref", "created_at", "outcome",
        "independent", "external_verifier_ref", "checks", "limitations", "verification_id"}, name="CIW design verification")
    _utc(verification["created_at"], "verification time")
    if (verification["schema"] != "notation.instrument.verification-artifact.v1"
            or verification["subject_ref"] != session["bundle_digest"]
            or verification["verifier_ref"] != "ciw:identified-design-pinned-replay.v1"
            or verification["outcome"] != "passed" or verification["independent"] is not False
            or verification["external_verifier_ref"] is not None
            or verification["verification_id"] != identity_digest(verification["schema"], verification, "verification_id")
            or verification["checks"] != [
                {"name": "exact_pinned_recomputation", "outcome": "passed", "basis": "all five retained operation outputs matched fresh pinned execution"},
                {"name": "upstream_calibrated_replay", "outcome": "passed", "basis": "upstream original replayed before use"}]
            or verification["limitations"] != ["conditional identified point model; parameter covariance unknown",
                "same implementation replay", "advisory; no acquisition, reservation, or state admission"]):
        raise ContractRefusal("design verification identity, scope or replay claim differs")


def _validate(profile: dict, session: dict, raw: bytes) -> list[dict]:
    validate_profile(profile)
    if profile["profile_id"] != PROFILE_ID:
        raise ContractRefusal("identified design inspector requires its compiled profile")
    if canonical(bounded_json(raw, max_bytes=profile["limits"]["max_session_bytes"])) != canonical(session):
        raise ContractRefusal("subject bytes differ from supplied identified session")
    require_exact_keys(session, {"schema", "session_id", "created_at", "source", "configuration", "upstream", "upstream_replay",
        "runtimes", "steps", "decision", "bundle_digest", "verification"}, {"replay_receipts"}, name="identified design session")
    if session["schema"] != SUBJECT_SCHEMA or session["bundle_digest"] != content_digest({key: value for key, value in session.items()
            if key not in {"bundle_digest", "verification", "replay_receipts"}}):
        raise ContractRefusal("identified session schema or bundle binding differs")
    _text(session["session_id"], "session identity")
    if not re.fullmatch(r"session-[0-9a-f]{32}", session["session_id"]):
        raise ContractRefusal("design session identity must be a distinct occurrence")
    _utc(session["created_at"], "session time")
    require_exact_keys(session["source"], {"experiment_id", "configuration_digest", "evidence"}, name="design source")
    evidence, = session["source"]["evidence"]
    require_exact_keys(evidence, {"artifact_ref", "sha256", "bytes_b64"}, name="design evidence")
    source_raw = _b64(evidence["bytes_b64"], name="design source")
    reference = bytes_digest(source_raw)
    source = bounded_json(source_raw)
    if (evidence["artifact_ref"] != reference or evidence["sha256"] != reference
            or not _same(session["configuration"], source) or session["source"]["configuration_digest"] != content_digest(source)
            or session["source"]["experiment_id"] != source["experiment_id"]):
        raise ContractRefusal("design source evidence does not bind configuration")
    _upstream(session["upstream"], session["upstream_replay"])
    _validate_source(source, session["upstream"])
    if set(session["runtimes"]) != set(profile["required_runtime_roles"]):
        raise ContractRefusal("identified runtime roles differ from profile")
    for role, runtime in session["runtimes"].items():
        runtime_projection(runtime, role=role, profile=profile)
    steps = session["steps"]
    if len(steps) != len(OPERATIONS):
        raise ContractRefusal("identified operation graph is incomplete")
    upstream_ids = _occurrences(session["upstream"]) | _occurrences(session["upstream_replay"]["session"])
    if _occurrences(session) & upstream_ids:
        raise ContractRefusal("identified occurrence reuses an upstream occurrence identity")
    declared_refs = _declared_references(source)
    operation_ids = {op for _, op, _ in OPERATIONS}
    reserved = (_occurrences(session) | upstream_ids | operation_ids
                | {source["identification"]["model_id"], reference}
                | {step["numerical_result_id"] for step in steps})
    if declared_refs & reserved:
        raise ContractRefusal("declared evidence aliases model, operation or occurrence identity")
    identities = {session["session_id"], reference, *operation_ids, *upstream_ids, *declared_refs}
    for index, (step, (role, operation, _)) in enumerate(zip(steps, OPERATIONS)):
        require_exact_keys(step, STEP_FIELDS, name="identified operation step")
        if (step["runtime_ref"], step["operation_id"]) != (role, operation):
            raise ContractRefusal("identified operation order differs from fixed profile")
        _text(step["execution_id"], "execution identity")
        if not re.fullmatch(r"execution-[0-9a-f]{32}", step["execution_id"]):
            raise ContractRefusal("design execution identity must be a distinct occurrence")
        request, refs = expected_request(index, source, session["upstream"], steps, step["execution_id"], reference)
        result = step["result"]
        expected = expected_result(role, operation, step["execution_id"], refs, result["data"], source, session["created_at"])
        numerical = numerical_projection(role, result)
        if (not _same(step["request"], request) or not _same(step["input_refs"], refs) or not _same(result, expected)
                or step["result_id"] != result["result_id"] or not _same(step["numerical_result"], numerical)
                or step["request_sha256"] != content_digest(request) or step["result_sha256"] != content_digest(result)
                or step["numerical_result_id"] != content_digest(numerical)):
            raise ContractRefusal("identified operation request/result/numerical binding differs")
        for occurrence in (step["execution_id"], step["result_id"]):
            if occurrence in identities:
                raise ContractRefusal("identified evidence, operation, execution and result identities alias")
            identities.add(occurrence)
    _scientific(source, session["upstream"], steps)
    if not _same(session["decision"], {"selected_candidate_id": _data(steps, 3)["selected_candidate_id"],
            "token_admitted": _data(steps, 4)["admitted"], "authority": "advisory_only", "uncertainty_scope": SCOPE,
            "acquisition": "not_performed", "state_admission": "not_performed"}):
        raise ContractRefusal("decision differs from retained selection or advisory authority")
    _verification(session)
    return steps


def inspect_identified_session(profile: dict, session: dict, *, subject_bytes: bytes) -> dict:
    try:
        steps = _validate(profile, session, subject_bytes)
    except ContractRefusal:
        raise
    except (KeyError, IndexError, TypeError, ValueError, OverflowError) as exc:
        raise ContractRefusal("malformed identified design session") from exc
    manifest = build_manifest(profile, subject=session, subject_bytes=subject_bytes,
        evidence=[{key: item[key] for key in ("artifact_ref", "sha256")} for item in session["source"]["evidence"]],
        runtimes=session["runtimes"], steps=steps)
    validate_manifest(manifest, profile, subject_bytes=subject_bytes)
    report = build_report(profile=profile, manifest=manifest, checks=[
        {"name": "identified-design-binding", "outcome": "passed", "basis": "Retained calibrated replay, model, observability, conditional uncertainty and separate budgets bind."},
        {"name": "verification-authority", "outcome": "passed", "basis": "Retained CIW replay claim and SET-compatible envelopes establish no independence or acquisition authority."},
        {"name": "fresh-replay", "outcome": "indeterminate", "basis": "Inspection does not execute CIW or numerical providers."}],
        outcome="CONFORMANCE_PASSED", replay_status="REPLAY_INDETERMINATE", subject_bytes_sha256=bytes_digest(subject_bytes))
    return {"manifest": manifest, "report": report}


def compare_identified_replay(profile: dict, original: dict, original_bytes: bytes, replayed: dict, replayed_bytes: bytes) -> dict:
    old = inspect_identified_session(profile, original, subject_bytes=original_bytes)
    new = inspect_identified_session(profile, replayed, subject_bytes=replayed_bytes)
    mismatches = []
    for field in ("source", "configuration", "upstream", "decision"):
        if not _same(original[field], replayed[field]):
            mismatches.append(f"retained {field} differs")
    if old["manifest"]["runtime_pins"] != new["manifest"]["runtime_pins"]:
        mismatches.append("runtime pins differ")
    previous = (_occurrences(original) | _occurrences(original["upstream"])
                | _occurrences(original["upstream_replay"]["session"]))
    fresh_session = replayed["session_id"] not in previous
    fresh_execution = all(step["execution_id"] not in previous for step in replayed["steps"])
    fresh_results = all(step["result_id"] not in previous for step in replayed["steps"])
    fresh_verification = replayed["verification"]["verification_id"] not in previous
    fresh_upstream = not (previous & _occurrences(replayed["upstream_replay"]["session"]))
    numerical = all(before["numerical_result_id"] == after["numerical_result_id"]
                    for before, after in zip(original["steps"], replayed["steps"]))
    for valid, reason in ((fresh_session, "session identity reused"), (fresh_execution, "execution identity reused"),
                         (fresh_results, "result identity reused"), (fresh_verification, "verification identity reused"),
                         (fresh_upstream, "upstream replay occurrence reused"),
                         (numerical, "numerical projections differ")):
        if not valid:
            mismatches.append(reason)
    outcome = "REPLAY_FAILED" if mismatches else "REPLAY_PASSED"
    receipt = {"schema": REPLAY_SCHEMA, "profile_id": PROFILE_ID, "profile_digest": profile_digest(profile),
        "source_subject_ref": original["bundle_digest"], "replayed_subject_ref": replayed["bundle_digest"],
        "source_manifest_id": old["manifest"]["manifest_id"], "replayed_manifest_id": new["manifest"]["manifest_id"],
        "fresh_session_identity": fresh_session, "fresh_execution_ids": fresh_execution, "fresh_result_ids": fresh_results,
        "fresh_verification_identity": fresh_verification, "numerical_match": numerical, "outcome": outcome,
        "fresh_upstream_replay": fresh_upstream,
        "mismatches": mismatches, "claim_scope": CLAIM_SCOPE, "admission": "not_performed"}
    receipt["replay_id"] = domain_digest(REPLAY_SCHEMA, receipt)
    report = build_report(profile=profile, manifest=old["manifest"], checks=[
        {"name": "fresh-identified-design-replay", "outcome": "passed" if not mismatches else "failed",
         "basis": "Exact source/upstream evidence and numerical projections; fresh result, execution and verification occurrences."}],
        outcome=outcome, replay_status=outcome, subject_bytes_sha256=bytes_digest(original_bytes))
    return {"source": old, "replayed": new, "replay_receipt": receipt, "report": report}
