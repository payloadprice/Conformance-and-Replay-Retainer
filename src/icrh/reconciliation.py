"""Read-only bindings for CBSR's pinned scalar affine-exact receipt.

This module checks typed records, identity formulas, and status invariants. It
does not solve a constraint, recompute a projection, or establish scientific
correctness. Native CBSR hashes deliberately use ASCII-escaped JSON, not CIW's
UTF-8 canonicalization; the two identity conventions remain distinct.
"""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math
from typing import Any

from .canonical import ContractRefusal, canonical, content_digest, require_exact_keys


CBSR_OPERATION = "cbsr.affine-exact.v1"
CBSR_RESULT_SCHEMA = "cbsr.affine-exact-result.v1"
DECLARATION_FIELDS = {
    "state_labels", "state_units", "frame_ref", "constraints", "crosscov_policy",
    "max_normalized_residual",
}
SCIENTIFIC_FIELDS = {
    "status", "reason", "candidate", "reconciled", "correction", "residual_pre", "residual_post",
    "residual_covariance_pre", "residual_covariance_post", "normalized_residual", "residual_rank",
    "condition_inf_independent_rows", "feasible", "rational_constraint_residual_zero",
    "output_constraint_residual_zero", "arithmetic", "claims",
}
RECEIPT_FIELDS = SCIENTIFIC_FIELDS | {
    "schema", "operation_id", "execution_id", "input_state_id", "output_state_id", "constraint_id",
    "request_digest", "request", "evidence_refs", "numerical_result_id", "source_binding_verification", "result_id",
}
NATIVE_NUMERICAL_EXCLUSIONS = {
    "state_id", "execution_id", "evidence_refs", "source_result_id", "source_result_digest",
}
CIW_PROJECTION_EXCLUSIONS = {
    "schema", "execution_id", "input_state_id", "output_state_id", "constraint_id",
    "request_digest", "request", "evidence_refs", "result_id", "source_binding_verification",
}
REFUSAL_REASONS = {
    "uncertain_or_undeclared_constraint_unsupported", "unknown_or_unsupported_crosscovariance",
    "declared_zero_contradicts_covariance", "covariance_not_exactly_symmetric",
    "covariance_not_positive_semidefinite", "infeasible_constraint_declaration",
    "residual_system_ill_conditioned", "constraint_conflicts_with_exact_covariance_nullspace",
    "numerical_output_overflow", "nonzero_numerical_output_underflow",
    "rounded_output_covariance_not_psd", "rounded_output_covariance_lost_positive_direction",
}


def native_digest(value: Any) -> str:
    """CBSR-local receipt hashing, not a new stack-wide identity protocol."""
    # The outer session's bounded parser has already checked depth/size/types.
    try:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=True, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, OverflowError) as exc:
        raise ContractRefusal("CBSR identity payload is not finite JSON") from exc
    return "sha256:" + sha256(raw).hexdigest()


def _normalized_numbers(value: Any) -> Any:
    if type(value) in (int, float):
        return float(value) if value else 0.0
    if isinstance(value, list):
        return [_normalized_numbers(item) for item in value]
    if isinstance(value, dict):
        return {key: _normalized_numbers(item) for key, item in value.items()}
    return value


def _number(value: Any, name: str, *, nonnegative: bool = False) -> float | int:
    if type(value) not in (int, float):
        raise ContractRefusal(f"CBSR {name} must be a real binary64 JSON number")
    try:
        encoded = float(value)
    except (OverflowError, ValueError) as exc:
        raise ContractRefusal(f"CBSR {name} is not finite binary64") from exc
    if not math.isfinite(encoded) or (type(value) is int and int(encoded) != value):
        raise ContractRefusal(f"CBSR {name} is not exactly representable finite binary64")
    if nonnegative and value < 0:
        raise ContractRefusal(f"CBSR {name} must be nonnegative")
    return value


def _text(value: Any, name: str) -> str:
    if type(value) is not str or not value.strip() or len(value) > 4096:
        raise ContractRefusal(f"CBSR {name} must be nonempty bounded text")
    return value


def _vector(value: Any, name: str, count: int) -> list:
    if type(value) is not list or len(value) != count:
        raise ContractRefusal(f"CBSR {name} has an unsupported dimension")
    for item in value:
        _number(item, name)
    return value


def _matrix(value: Any, name: str, rows: int, columns: int, *, covariance: bool = False) -> list:
    if type(value) is not list or len(value) != rows:
        raise ContractRefusal(f"CBSR {name} has an unsupported row dimension")
    for row in value:
        _vector(row, name, columns)
    if covariance:
        if rows != columns or any(value[i][j] != value[j][i] for i in range(rows) for j in range(columns)):
            raise ContractRefusal(f"CBSR {name} must be explicitly symmetric")
        if any(value[i][i] < 0 for i in range(rows)):
            raise ContractRefusal(f"CBSR {name} must have nonnegative diagonal entries")
    return value


def validate_declaration(declaration: Any) -> dict[str, Any]:
    """The reconciled profile retains one scalar state and one exact row."""
    declaration = require_exact_keys(declaration, DECLARATION_FIELDS, name="CBSR declaration")
    for key in ("state_labels", "state_units"):
        if type(declaration[key]) is not list or len(declaration[key]) != 1:
            raise ContractRefusal(f"CBSR {key} must retain the scalar coordinate")
        _text(declaration[key][0], key)
    _text(declaration["frame_ref"], "frame_ref")
    constraints = require_exact_keys(
        declaration["constraints"],
        {"constraint_id", "coefficients", "rhs", "row_units", "coefficient_policy"}, name="CBSR constraints",
    )
    _text(constraints["constraint_id"], "constraint_id")
    rows = constraints["coefficients"]
    if type(rows) is not list or len(rows) != 1:
        raise ContractRefusal("CBSR declaration requires exactly one scalar exact affine row")
    _matrix(rows, "coefficients", len(rows), 1)
    _vector(constraints["rhs"], "rhs", len(rows))
    if type(constraints["row_units"]) is not list or len(constraints["row_units"]) != len(rows):
        raise ContractRefusal("CBSR row_units must bind every declared row")
    for unit in constraints["row_units"]:
        _text(unit, "row_units")
    if constraints["coefficient_policy"] != "declared_exact":
        raise ContractRefusal("reconciled telemetry requires a declared-exact CBSR coefficient policy")
    if declaration["crosscov_policy"] not in ("declared", "declared_zero", "unknown"):
        raise ContractRefusal("CBSR crosscov_policy is unsupported")
    threshold = _number(declaration["max_normalized_residual"], "max_normalized_residual")
    if threshold <= 0:
        raise ContractRefusal("CBSR max_normalized_residual must be positive")
    return declaration


def cbsr_numerical_projection(result: Any) -> dict[str, Any]:
    """Use CIW's existing projection, preserving the native numerical identity."""
    if not isinstance(result, dict):
        raise ContractRefusal("CBSR result must retain a native receipt")
    return {key: deepcopy(value) for key, value in result.items() if key not in CIW_PROJECTION_EXCLUSIONS}


def validate_native_identity(result: Any, *, operation: str, execution_id: str) -> str:
    result = require_exact_keys(result, RECEIPT_FIELDS, name="CBSR native receipt")
    if result["schema"] != CBSR_RESULT_SCHEMA or operation != CBSR_OPERATION or result["operation_id"] != operation:
        raise ContractRefusal("CBSR native receipt has unsupported schema or operation")
    if result["execution_id"] != execution_id:
        raise ContractRefusal("CBSR receipt does not bind its execution occurrence")
    expected = native_digest({key: value for key, value in result.items() if key != "result_id"})
    if result["result_id"] != expected:
        raise ContractRefusal("CBSR native result_id does not bind its complete receipt")
    return expected


def _validate_scientific(result: dict[str, Any], request: dict[str, Any]) -> None:
    rows = len(request["constraints"]["coefficients"])
    if result["arithmetic"] != "exact-rational-over-binary64;nearest-output;no-repair":
        raise ContractRefusal("CBSR arithmetic declaration differs from its pinned operation")
    claims = require_exact_keys(result["claims"], {"physical_validity", "fault_isolation", "evidence_admission", "stability"}, name="CBSR claims")
    if any(value is not False for value in claims.values()):
        raise ContractRefusal("CBSR receipt cannot establish physical validity, fault isolation, admission, or stability")
    for key in ("rational_constraint_residual_zero", "output_constraint_residual_zero"):
        if type(result[key]) is not bool:
            raise ContractRefusal(f"CBSR {key} must be a boolean")
    if result["feasible"] is not None and type(result["feasible"]) is not bool:
        raise ContractRefusal("CBSR feasible must be a boolean or null")
    for key in ("residual_pre", "residual_post"):
        if result[key] is not None:
            _vector(result[key], key, rows)
    for key in ("residual_covariance_pre", "residual_covariance_post"):
        if result[key] is not None:
            _matrix(result[key], key, rows, rows, covariance=True)
    if result["normalized_residual"] is not None:
        _number(result["normalized_residual"], "normalized_residual", nonnegative=True)
    rank = result["residual_rank"]
    if rank is not None and (type(rank) is not int or not 0 <= rank <= 1):
        raise ContractRefusal("CBSR scalar residual_rank must be zero, one, or null")
    condition = result["condition_inf_independent_rows"]
    if condition is not None and _number(condition, "condition_inf_independent_rows") < 1:
        raise ContractRefusal("CBSR independent-row condition must be at least one")

    status = result["status"]
    if type(status) is not str or status not in {"accepted", "held", "refused"}:
        raise ContractRefusal("CBSR status must be accepted, held, or refused")
    if status == "refused":
        if type(result["reason"]) is not str or result["reason"] not in REFUSAL_REASONS:
            raise ContractRefusal("CBSR refused receipt has an unsupported reason")
    else:
        reason = ("declared_affine_constraint_reconciled" if status == "accepted"
                  else "normalized_residual_exceeds_declared_threshold")
        if result["reason"] != reason or result["feasible"] is not True:
            raise ContractRefusal("CBSR status, reason, and feasibility contradict one another")
        if any(result[key] is None for key in ("residual_pre", "residual_covariance_pre", "normalized_residual", "residual_rank")):
            raise ContractRefusal("CBSR accepted or held receipt lacks its policy diagnostics")
        if (rank == 0 and condition is not None) or (rank == 1 and condition != 1):
            raise ContractRefusal("CBSR scalar rank and independent-row condition disagree")
        # One scalar row makes these rank/zero implications directly checkable
        # from retained diagnostics without reconstructing C P C^T or solving it.
        if rank != int(result["residual_covariance_pre"][0][0] > 0):
            raise ContractRefusal("CBSR scalar residual rank contradicts its retained covariance")
        if rank == 0 and (status == "held" or result["residual_pre"] != [0]
                          or result["normalized_residual"] != 0):
            raise ContractRefusal("CBSR scalar zero-rank result cannot retain disagreement or be held")
        threshold = request["max_normalized_residual"]
        # CBSR compares exact rational T before rounding. A held rational T can
        # round to the threshold itself, so equality is not evidence of a bug.
        if ((status == "accepted" and result["normalized_residual"] > threshold)
                or (status == "held" and result["normalized_residual"] < threshold)):
            raise ContractRefusal("CBSR status contradicts its declared threshold diagnostics")

    if status == "accepted":
        reconciled = require_exact_keys(result["reconciled"], {"estimate", "covariance"}, name="CBSR reconciled state")
        _vector(reconciled["estimate"], "reconciled estimate", 1)
        _matrix(reconciled["covariance"], "reconciled covariance", 1, 1, covariance=True)
        _vector(result["correction"], "correction", 1)
        if (result["residual_post"] is None or result["residual_covariance_post"] is None
                or result["rational_constraint_residual_zero"] is not True):
            raise ContractRefusal("CBSR accepted receipt lacks its post-reconciliation record")
        if result["output_constraint_residual_zero"] != all(value == 0 for value in result["residual_post"]):
            raise ContractRefusal("CBSR encoded-output closure flag differs from its retained residual")
    elif (any(result[key] is not None for key in (
        "reconciled", "output_state_id", "correction", "residual_post", "residual_covariance_post"
    )) or result["rational_constraint_residual_zero"] is not False
            or result["output_constraint_residual_zero"] is not False):
        raise ContractRefusal("CBSR held or refused receipt must not promote a corrected state")

    # Check the cheap declaration/status implications; never run a solver or
    # turn reported feasibility or normalized residual into an oracle verdict.
    if request["crosscov_policy"] == "unknown":
        if status != "refused" or result["reason"] != "unknown_or_unsupported_crosscovariance":
            raise ContractRefusal("CBSR unknown cross-covariance must remain a scientific refusal")
        if any(result[key] is not None for key in (
            "feasible", "residual_pre", "residual_covariance_pre", "normalized_residual",
            "residual_rank", "condition_inf_independent_rows",
        )):
            raise ContractRefusal("CBSR unknown-policy refusal must not contain later-stage diagnostics")
    elif result["reason"] == "unknown_or_unsupported_crosscovariance":
        raise ContractRefusal("CBSR refusal reason contradicts its known cross-covariance policy")
    if result["reason"] == "infeasible_constraint_declaration":
        if result["feasible"] is not False:
            raise ContractRefusal("CBSR infeasible declaration refusal must retain false feasibility")
        if any(result[key] is not None for key in (
            "residual_pre", "residual_covariance_pre", "normalized_residual",
            "residual_rank", "condition_inf_independent_rows",
        )):
            raise ContractRefusal("CBSR infeasible-declaration refusal must not contain later-stage diagnostics")
    if result["reason"] == "constraint_conflicts_with_exact_covariance_nullspace":
        if (result["feasible"] is not True or result["residual_rank"] != 0
                or result["residual_covariance_pre"] != [[0]]
                or result["condition_inf_independent_rows"] is not None
                or result["residual_pre"] is None or result["residual_pre"] == [0]
                or result["normalized_residual"] is not None):
            raise ContractRefusal("CBSR nullspace refusal contradicts its scalar diagnostic stage")
    if result["reason"] in {
        "uncertain_or_undeclared_constraint_unsupported", "declared_zero_contradicts_covariance",
        "covariance_not_exactly_symmetric", "covariance_not_positive_semidefinite",
        "residual_system_ill_conditioned",
        "rounded_output_covariance_not_psd", "rounded_output_covariance_lost_positive_direction",
    }:
        raise ContractRefusal("CBSR refusal reason is incompatible with this exact scalar upstream profile")


def validate_cbsr_step(step: dict[str, Any], declaration: dict[str, Any], gsie: dict[str, Any]) -> None:
    """Bind the actual GSIE artifact to a CBSR request and native receipt."""
    declaration = validate_declaration(declaration)
    candidate = gsie["result"]["result_artifact"]
    layout = {
        "state_labels": [row["name"] for row in candidate["components"]],
        "state_units": [row["unit"] for row in candidate["components"]],
        "frame_ref": candidate["covariance"]["frame"]["id"],
    }
    if any(declaration[key] != value for key, value in layout.items()):
        raise ContractRefusal("CBSR labels, units, or frame differ from the GSIE candidate")
    expected_request = {
        **deepcopy(declaration),
        "estimate": [row["value"] for row in candidate["components"]],
        "covariance": deepcopy(candidate["covariance"]["matrix"]),
        "state_id": candidate["state_id"], "evidence_refs": [gsie["result_id"]],
        "source_result_id": gsie["result_id"], "source_result_digest": content_digest(candidate),
        "execution_id": step["execution_id"],
    }
    if canonical(step["request"]) != canonical(expected_request):
        raise ContractRefusal("CBSR request differs from its retained GSIE candidate, source, or declaration")
    request = step["request"]
    _vector(request["estimate"], "candidate estimate", 1)
    _matrix(request["covariance"], "candidate covariance", 1, 1, covariance=True)
    identities = [CBSR_OPERATION, request["state_id"], request["execution_id"],
                  request["constraints"]["constraint_id"], request["source_result_id"]]
    if len(identities) != len(set(identities)):
        raise ContractRefusal("CBSR state, execution, operation, constraint, and source identities must remain distinct")
    result = step["result"]
    validate_native_identity(result, operation=step["operation_id"], execution_id=step["execution_id"])
    if canonical(result["request"]) != canonical(request):
        raise ContractRefusal("CBSR receipt request differs from its CIW step request")
    bindings = {
        "input_state_id": request["state_id"], "constraint_id": request["constraints"]["constraint_id"],
        "request_digest": native_digest(request).removeprefix("sha256:"),
        "evidence_refs": request["evidence_refs"], "source_binding_verification": "caller_assertion_only",
        "candidate": {"estimate": request["estimate"], "covariance": request["covariance"]},
    }
    if any(canonical(result[key]) != canonical(value) for key, value in bindings.items()):
        raise ContractRefusal("CBSR receipt does not retain its original candidate or exact request bindings")
    _validate_scientific(result, request)
    mathematical_input = {key: value for key, value in request.items() if key not in NATIVE_NUMERICAL_EXCLUSIONS}
    mathematical_input["constraints"] = {
        key: value for key, value in request["constraints"].items() if key != "constraint_id"
    }
    expected_numerical = native_digest(_normalized_numbers({
        "operation_id": CBSR_OPERATION, "input": mathematical_input,
        "output": {key: result[key] for key in SCIENTIFIC_FIELDS},
    }))
    if result["numerical_result_id"] != expected_numerical:
        raise ContractRefusal("CBSR native numerical identity does not bind its mathematical input and scientific record")
    expected_state = (native_digest({"parent_state_id": request["state_id"], "numerical_result_id": expected_numerical})
                      if result["status"] == "accepted" else None)
    if result["output_state_id"] != expected_state or expected_state in identities:
        raise ContractRefusal("CBSR output state identity does not bind the accepted parent transition")


def compare_cbsr_states(original: dict[str, Any], replayed: dict[str, Any]) -> dict[str, Any]:
    """Compare already validated state-promotion semantics, not estimator math."""
    old, new = original["result"], replayed["result"]
    status_match = old["status"] == new["status"]
    state_match = (status_match and (
        old["output_state_id"] != new["output_state_id"]
        if old["status"] == "accepted"
        else old["output_state_id"] is None and new["output_state_id"] is None
    ))
    return {"source_status": old["status"], "replayed_status": new["status"],
            "status_match": status_match, "state_identity_match": state_match}
