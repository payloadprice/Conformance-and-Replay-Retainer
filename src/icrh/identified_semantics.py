"""Read-only semantic checks for retained identification and design records.

These checks bind declarations and diagnostic claims. They neither import the
providers nor repeat their numerical estimators or matrix factorizations.
"""

from __future__ import annotations

from hashlib import sha256
import json
import math

from .canonical import ContractRefusal, canonical, require_exact_keys


def _native_digest(value: object) -> str:
    """SIDT's native JSON identity uses ASCII escapes, independently of ICRH."""
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def _number(value: object, name: str, *, positive: bool = False) -> float:
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ContractRefusal(f"{name} must be a finite real number")
    if positive and value <= 0:
        raise ContractRefusal(f"{name} must be positive")
    return float(value)


def _matrix(value: object, name: str, *, allow_empty_columns: bool = False) -> None:
    if not isinstance(value, list) or not value or not all(
            isinstance(row, list) and (row or allow_empty_columns) for row in value):
        raise ContractRefusal(f"{name} must be a nonempty numeric matrix")
    if any(len(row) != len(value[0]) for row in value):
        raise ContractRefusal(f"{name} must have equal row widths")
    for row in value:
        for number in row:
            _number(number, name)


def validate_identification(native: dict, declared: dict, execution_id: str) -> dict:
    """Check a retained SIDT candidate and its conditional uncertainty limits."""
    require_exact_keys(native, {"schema", "operation_id", "execution_ref", "input_digest", "inputs",
        "numerical_result", "numerical_id", "verification_refs", "result_id"}, name="SIDT result")
    if (native["schema"] != "sidt.declared-identification-result.v1"
            or native["operation_id"] != "sidt.declared-lti-identification.v1"
            or native["execution_ref"] != execution_id or canonical(native["inputs"]) != canonical(declared)
            or native["input_digest"] != "sha256:" + _native_digest(declared)
            or native["numerical_id"] != "sidt:numerical:sha256:" + _native_digest(native["numerical_result"])
            or native["result_id"] != "sidt:result:sha256:" + _native_digest(
                {key: value for key, value in native.items() if key != "result_id"})
            or native["verification_refs"] != []):
        raise ContractRefusal("SIDT native identity, declared inputs or verification authority differs")
    numerical = native["numerical_result"]
    require_exact_keys(numerical, {"model_id", "state_frame", "clock_frame", "status", "candidate",
        "diagnostics", "holdout_evaluation", "parameter_covariance", "applicability", "evidence_status"},
        name="SIDT identified numerical result")
    if any(numerical[key] != declared[key] for key in ("model_id", "state_frame", "clock_frame")):
        raise ContractRefusal("identified model frame or clock differs from its declaration")
    if (numerical["status"] != "identified"
            or numerical["applicability"] != "conditional_fully_observed_discrete_lti_candidate"
            or numerical["evidence_status"] != "caller_declared_unattested"
            or numerical["parameter_covariance"] != {
                "status": "unknown", "matrix": None,
                "reason": "observed_regressor_errors_and_parameter_uncertainty_are_not_modelled"}):
        raise ContractRefusal("SIDT must retain identified status and unknown parameter covariance")
    candidate = require_exact_keys(numerical["candidate"], {"A", "B", "candidate_digest", "metadata"}, name="SIDT candidate")
    _matrix(candidate["A"], "identified transition matrix")
    _matrix(candidate["B"], "identified input matrix", allow_empty_columns=True)
    diagnostics = numerical["diagnostics"]
    n, m = len(declared["state_names"]), len(declared["input_names"])
    count = len(declared["training"]["states"]) - 1
    if (type(diagnostics["rank"]) is not int or diagnostics["rank"] != n + m
            or diagnostics["regressor_count"] != n + m
            or diagnostics["sample_count"] != count
            or diagnostics["degrees_of_freedom"] != count - diagnostics["rank"]
            or diagnostics["condition_limit"] != declared["condition_limit"]
            or diagnostics["condition_measure"] != "spectral_2_norm_in_declared_coordinates"
            or not 1 <= _number(diagnostics["condition_number"], "identification condition") <= declared["condition_limit"]):
        raise ContractRefusal("identification rank/conditioning gate is inconsistent")
    metadata = {key: declared[key] for key in (
        "sample_interval", "state_names", "state_units", "input_names", "input_units")}
    metadata["sample_interval"] = float(metadata["sample_interval"])
    metadata.update(output_names=[], output_units=[], conditioning_reference=declared.get("conditioning_reference"),
                    operation="sidt.discrete-lti-lstsq.v1")
    if candidate["metadata"] != metadata:
        raise ContractRefusal("identified model metadata differs from declared coordinates")
    payload = {"schema": "sidt.dynamics-candidate.v1", "A": candidate["A"], "B": candidate["B"],
               "C": None, "D": None, "metadata": metadata,
               "relative_rank_cutoff": diagnostics["relative_rank_cutoff"]}
    if candidate["candidate_digest"] != "sha256:" + _native_digest(payload):
        raise ContractRefusal("SIDT candidate digest differs from retained matrices")
    holdout = declared.get("holdout")
    evaluation = numerical["holdout_evaluation"]
    if holdout is None:
        if evaluation is not None:
            raise ContractRefusal("undeclared holdout evaluation")
    else:
        if (evaluation is None or evaluation["sample_count"] != len(holdout["states"]) - 1
                or evaluation["independence"] != "declared_disjoint"
                or evaluation["evidence_status"] != "caller_declared_unattested"):
            raise ContractRefusal("holdout evaluation upgrades caller-declared evidence")
        training = declared["training"]
        if (set(training["sample_refs"] + training["evidence_refs"])
                & set(holdout["sample_refs"] + holdout["evidence_refs"])):
            raise ContractRefusal("holdout and training evidence overlap")
        if not (holdout["sample_times"][-1] < training["sample_times"][0]
                or training["sample_times"][-1] < holdout["sample_times"][0]):
            raise ContractRefusal("holdout and training time intervals overlap")
    return numerical


def validate_budget_ranking(ranking: dict, *, candidates: list[dict], model_result_id: str,
                            coordinates: list[dict], covariance: list[list[float]],
                            criterion: str, available_budget: float, budget_unit: str) -> None:
    """Check one-candidate affordability, ordering and uncertainty declarations."""
    require_exact_keys(ranking, {"schema", "operation", "advisory_only", "selection_scope", "model_result_id",
        "criterion", "coordinates", "prior_representation", "prior_covariance", "prior_precision",
        "prior_d_opt_logdet", "prior_a_opt_trace_covariance", "available_budget", "budget_unit",
        "selected_candidate_id", "ranked_candidate_ids", "scores", "assumptions"}, name="EDSPT ranking")
    _number(ranking["available_budget"], "retained observation budget")
    _matrix(ranking["prior_covariance"], "retained prior covariance")
    _matrix(ranking["prior_precision"], "retained prior precision")
    for coordinate in ranking["coordinates"]:
        _number(coordinate["scale"], "retained coordinate scale", positive=True)
    if (ranking["schema"] != "edspt.budgeted-ranking.v1"
            or ranking["operation"] != "budgeted-next-observation.v1"
            or ranking["advisory_only"] is not True
            or ranking["selection_scope"] != "one_candidate_block"
            or ranking["model_result_id"] != model_result_id
            or ranking["coordinates"] != coordinates or ranking["criterion"] != criterion
            or ranking["available_budget"] != available_budget or ranking["budget_unit"] != budget_unit
            or ranking["prior_representation"] != "covariance"
            or ranking["prior_covariance"] != covariance):
        raise ContractRefusal("budget ranking differs from declared conditional model/prior/budget")
    expected = {item["candidate_id"]: item for item in candidates}
    scores = ranking["scores"]
    if len(expected) != len(candidates) or [item["candidate_id"] for item in scores] != sorted(expected):
        raise ContractRefusal("budget ranking must retain every declared candidate exactly once")
    eligible = []
    for score in scores:
        require_exact_keys(score, {"candidate_id", "model_result_id", "cost", "cost_unit", "prior_cross_covariance_policy",
            "affordable", "eligibility", "d_opt_logdet_gain", "a_opt_trace_reduction", "expected_uncertainty_reduction",
            "numerical_score"}, name="EDSPT candidate score")
        declaration = expected[score["candidate_id"]]
        numerical = score["numerical_score"]
        _number(score["cost"], "retained candidate cost")
        _matrix(numerical["information"], "retained candidate information")
        _matrix(numerical["posterior_precision"], "retained candidate posterior precision")
        if type(numerical["numerical_rank"]) is not int or type(numerical["dimension"]) is not int:
            raise ContractRefusal("candidate rank and dimension must be integers")
        affordable = declaration["cost"] <= available_budget
        full_rank = numerical["status"] == "full_rank"
        eligibility = "over_budget" if not affordable else ("eligible" if full_rank else "unresolved")
        if (score["model_result_id"] != model_result_id
                or score["cost"] != declaration["cost"] or score["cost_unit"] != budget_unit
                or score["prior_cross_covariance_policy"] != "declared_zero"
                or declaration["prior_cross_covariance_policy"] != "declared_zero"
                or score["affordable"] is not affordable or score["eligibility"] != eligibility
                or numerical["candidate_id"] != declaration["candidate_id"]
                or numerical["dimension"] != len(coordinates)):
            raise ContractRefusal("candidate affordability, dependence or model binding differs")
        gains = (score["a_opt_trace_reduction"], score["d_opt_logdet_gain"])
        if full_rank:
            if numerical["numerical_rank"] != len(coordinates) or any(_number(gain, "uncertainty reduction") < 0 for gain in gains):
                raise ContractRefusal("full-rank uncertainty reduction is inconsistent")
            selected_gain = gains[0] if criterion == "a_opt" else gains[1]
            expected_gains = (max(0.0, ranking["prior_a_opt_trace_covariance"] - numerical["a_opt_trace_covariance"]),
                              max(0.0, numerical["d_opt_logdet"] - ranking["prior_d_opt_logdet"]))
            if gains != expected_gains:
                raise ContractRefusal("uncertainty reduction differs from retained before/after scores")
            if score["expected_uncertainty_reduction"] != selected_gain:
                raise ContractRefusal("candidate reduction differs from declared criterion")
        elif any(gain is not None for gain in (*gains, score["expected_uncertainty_reduction"])):
            raise ContractRefusal("unresolved uncertainty reduction cannot become informative")
        if eligibility == "eligible":
            eligible.append(score)
    ranked = [item["candidate_id"] for item in sorted(eligible,
        key=lambda item: (-item["expected_uncertainty_reduction"], item["candidate_id"]))]
    if ranking["ranked_candidate_ids"] != ranked or ranking["selected_candidate_id"] != (ranked[0] if ranked else None):
        raise ContractRefusal("budgeted selection differs from retained feasible uncertainty ranking")


def validate_token_advice(advice: dict, request: dict) -> None:
    """Guard deterministic YWIR advice against authority and budget upgrades."""
    fields = {"schema", "operation_id", "package_version", "request_content_id", "proposal_content_id",
              "selection_content_id", "selected_candidate_id", "budget_unit", "authority_scope",
              "department", "token_budget", "requested_tokens", "status", "admitted", "letter",
              "support_code", "details", "advisory_token_cap", "does_not_claim", "result_content_id"}
    require_exact_keys(advice, fields, name="YWIR token advice")
    def digest(namespace: str, payload: dict) -> str:
        return namespace + ":" + sha256(namespace.encode() + b"\0" + canonical(payload)).hexdigest()
    if (advice["schema"] != "ywir.observation-design-token-result.v1"
            or advice["operation_id"] != "ywir.observation-design-token-admission.v1"
            or advice["package_version"] != "0.2.0"
            or advice["request_content_id"] != digest("ywir:token-request", request)
            or advice["result_content_id"] != digest("ywir:token-admission", {
                key: value for key, value in advice.items() if key != "result_content_id"})
            or advice["authority_scope"] != "advisory_only"
            or advice["budget_unit"] != "inference_token"
            or request["budget_unit"] != "inference_token"):
        raise ContractRefusal("YWIR advice identity, token unit or advisory authority differs")
    for key in ("selection_content_id", "selected_candidate_id", "department", "token_budget", "requested_tokens"):
        if canonical(advice[key]) != canonical(request[key]):
            raise ContractRefusal("YWIR advice differs from declared selection or token budget")
    if type(advice["advisory_token_cap"]) is not int or advice["advisory_token_cap"] < 0:
        raise ContractRefusal("YWIR advisory token capacity must be a nonnegative integer")
    proposal = {"loop": advice["request_content_id"], "department": request["department"],
                "tokens": request["requested_tokens"], "expected_rank_delta": request["yield_claim"]["expected_rank_delta"],
                "expected_new_morphism": request["yield_claim"]["expected_new_morphism"],
                "similarity_to_store": request["similarity_to_store"], "compose_candidates": [],
                "plant_refuse": None, "confidence_rising": False, "eta_falling": False,
                "request_evidence": False, "close": False, "reindex_base": None}
    proposal_bytes = json.dumps(proposal, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    if advice["proposal_content_id"] != "ywir:proposal:" + sha256(b"ywir.proposal.v1\0" + proposal_bytes).hexdigest():
        raise ContractRefusal("YWIR proposal content differs from retained token-yield declaration")
    if advice["does_not_claim"] != ["building_safe", "lyapunov_certified", "jacobian_accuracy", "answer_true",
                                    "publisher_identity", "observations_truthful", "model_quality"]:
        raise ContractRefusal("YWIR advice may not erase its authority limits")
    if type(advice["admitted"]) is not bool or advice["admitted"] != (advice["status"] == "admitted"):
        raise ContractRefusal("YWIR status/admission mismatch")
    if advice["admitted"]:
        if (advice["advisory_token_cap"] != request["requested_tokens"]
                or advice["advisory_token_cap"] > request["token_budget"]
                or advice["advisory_token_cap"] > 4096 or advice["advisory_token_cap"] < 1
                or advice["letter"] != "ADMIT" or advice["support_code"] != "YIELD_ADMIT"):
            raise ContractRefusal("YWIR admitted advice exceeds its declared token budget")
    elif advice["advisory_token_cap"] != 0:
        raise ContractRefusal("YWIR non-admitted advice cannot grant token capacity")
    else:
        allowed = {
            "refused": ("REFUSE_SPILL", {"GAUGE_SPILL", "RANK_FLAT", "H1_NO_GLUE", "DEPARTMENT_STARVED",
                "BUDGET_CLOSED", "META_PRECISION_UNSTABLE", "YIELD_BELOW_THRESHOLD"}),
            "evidence": ("REQUEST_EVIDENCE", {"REQUEST_EVIDENCE"}),
            "composed": ("COMPOSE", {"COMPOSE_INSTEAD"}),
            "closed": ("CLOSE_BUDGET", {"BUDGET_CLOSED"}),
        }
        status = allowed.get(advice["status"])
        if status is None or advice["letter"] != status[0] or advice["support_code"] not in status[1]:
            raise ContractRefusal("YWIR refusal status, letter and support code contradict")
