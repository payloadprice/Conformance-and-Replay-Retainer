"""Scalar reference relations; no imports from the providers being inspected."""
from copy import deepcopy
import math

from .canonical import ContractRefusal
from .declared import _equal, _keys, _require


def close(actual, expected, name, *, abs_tol=0.0):
    _require(type(actual) in (int, float) and math.isfinite(actual)
             and math.isfinite(expected) and math.isclose(actual, expected, rel_tol=2e-12, abs_tol=abs_tol),
             name + " differs from independent scalar oracle")


def observability(value, declaration, policy):
    """The retained calibrated-window model is one-dimensional, F=H=1."""
    _keys(value, {"state_names", "state_scales", "coordinate_mode", "horizon", "observability_matrix",
                  "analyzed_matrix", "diagnostics", "status", "condition_limit", "classification_reason"})
    h = declaration["observation_model"]["matrix"][0][0]
    _require(declaration["dynamics"]["matrix"] == [[1]] and h == 1 and policy["horizon"] == 1,
             "scalar stationary observability contract differs")
    rank = int(abs(h) > max(policy["rank_atol"], policy["rank_rtol"] * abs(h)))
    status = "unobservable" if rank == 0 else "unresolved" if policy["condition_limit"] is None else "observable"
    reasons = {
        "unobservable": "finite-horizon observability matrix is rank deficient under the declared tolerance",
        "unresolved": "full rank was found, but no conditioning acceptance limit was declared",
        "observable": "full rank and conditioning satisfy the declared finite-horizon policy"}
    diagnostics = {"rank": rank, "input_dimension": 1, "full_column_rank": bool(rank),
        "singular_values": [abs(float(h))], "rank_rtol": float(policy["rank_rtol"]), "rank_atol": float(policy["rank_atol"]),
        "rank_threshold": float(max(policy["rank_atol"], policy["rank_rtol"] * abs(h))), "weak_rtol": float(policy["weak_rtol"]),
        "condition_number": 1.0 if rank else None, "retained_condition_number": 1.0 if rank else None,
        "numerical_nullspace": [[]] if rank else [[1.0]],
        "weak_directions": [[1.0]] if rank and policy["weak_rtol"] >= 1 else [[]]}
    expected = {"state_names": declaration["variables"], "state_scales": None,
        "coordinate_mode": "raw model coordinates and units", "horizon": 1,
        "observability_matrix": [[float(h)]], "analyzed_matrix": [[float(h)]],
        "diagnostics": diagnostics, "status": status, "condition_limit": None if policy["condition_limit"] is None else float(policy["condition_limit"]),
        "classification_reason": reasons[status]}
    _require(_equal(value, expected), "OIT rank, conditioning or finite-horizon status differs from scalar oracle")
    return status


def detection(value, residual, covariance, threshold, variables, sources):
    _keys(value, {"raw_residual", "innovation_covariance", "variable_order", "source_ids",
                  "marginal_normalized_residual", "whitened_residual", "nis", "threshold", "status"})
    normalized = residual / math.sqrt(covariance)
    nis = normalized * normalized
    _require(_equal(value["raw_residual"], [residual]) and _equal(value["innovation_covariance"], [[covariance]])
             and value["variable_order"] == variables and value["source_ids"] == sources
             and type(value["threshold"]) in (int, float) and value["threshold"] == threshold,
             "FDIR retained prior innovation, covariance or input identities changed")
    _require(len(value["marginal_normalized_residual"]) == len(value["whitened_residual"]) == 1,
             "FDIR residual dimension differs")
    close(value["marginal_normalized_residual"][0], normalized, "marginal normalization")
    close(value["whitened_residual"][0], normalized, "scalar whitening")
    close(value["nis"], nis, "NIS")
    _require(value["status"] == ("statistical_anomaly" if nis >= threshold else "nominal"), "FDIR threshold decision mismatch")
    return normalized


def isolability(value, residual, detected, limit, signatures, sources):
    _keys(value, {"detection_status", "status", "cross_covariance_policy", "max_unexplained_nis",
                  "candidates", "isolated_fault", "fits", "source_ids", "reason"})
    nominal = detected == "nominal"
    _require(value["detection_status"] == detected and value["status"] == ("not_detected" if nominal else "ambiguous")
             and value["cross_covariance_policy"] == "unknown" and value["isolated_fault"] is None
             and type(value["max_unexplained_nis"]) in (int, float) and value["max_unexplained_nis"] == limit and value["source_ids"] == sources,
             "unknown dependence cannot establish unique fault isolation")
    reason = ("the declared residual detector did not cross its threshold" if nominal
              else "cross-covariance is unknown; unique fault nomination is refused")
    _require(value["reason"] == reason and value["candidates"] == list(signatures)
             and len(value["fits"]) == len(signatures), "declared fault candidates differ")
    for fit, fault in zip(value["fits"], signatures):
        _keys(fit, {"fault_id", "fitted_amplitude", "unexplained_nis", "compatible"})
        _require(fit["fault_id"] == fault and fit["compatible"] is True, "fault signature binding mismatch")
        close(fit["fitted_amplitude"], residual, "scalar bias amplitude")
        close(fit["unexplained_nis"], 0.0, "unexplained scalar misfit", abs_tol=1e-28)


def cusum(value, normalized, prior, policy, sources):
    _keys(value, {"raw_value", "source_ids", "drift", "threshold", "direction", "reset_on_alarm",
                  "prior_state", "observed_state", "next_state", "alarm_sides", "status"})
    positive = max(0.0, prior["positive"] + normalized - policy["drift"]) if policy["direction"] != "negative" else 0.0
    negative = max(0.0, prior["negative"] - normalized - policy["drift"]) if policy["direction"] != "positive" else 0.0
    observed = {"positive": positive, "negative": negative, "sample_count": prior["sample_count"] + 1}
    alarms = [side for side in ("positive", "negative") if observed[side] >= policy["threshold"]]
    after = ({"positive": 0.0, "negative": 0.0, "sample_count": observed["sample_count"]}
             if alarms and policy["reset_on_alarm"] else observed)
    _require(_equal(value["prior_state"], prior), "CUSUM prior state changed")
    for name, state in (("observed_state", observed), ("next_state", after)):
        _keys(value[name], {"positive", "negative", "sample_count"})
        _require(type(value[name]["sample_count"]) is int and value[name]["sample_count"] == state["sample_count"], "CUSUM count changed")
        for side in ("positive", "negative"): close(value[name][side], state[side], "CUSUM " + side)
    close(value["raw_value"], normalized, "CUSUM normalized input")
    _require(value["source_ids"] == sources and value["direction"] == policy["direction"]
             and value["reset_on_alarm"] is policy["reset_on_alarm"]
             and all(type(value[k]) in (int, float) and value[k] == policy[k] for k in ("drift", "threshold"))
             and value["alarm_sides"] == alarms and value["status"] == ("statistical_anomaly" if alarms else "nominal"),
             "CUSUM threshold, direction, reset or source binding differs")
    return deepcopy(value["next_state"])
