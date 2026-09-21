"""Reviewed, non-executable identification and observation-design profile."""

from copy import deepcopy

from .calibrated_profile import RUNTIME_REQUIREMENTS as UPSTREAM_REQUIREMENTS

PROFILE_ID = "icrh.identified-budgeted-observation.v1"
SUBJECT_SCHEMA = "ciw.identified-design-session.v1"
ENGINE_ID = "ciw.identified-design.v1"
RUNTIME_REQUIREMENTS = {
    **UPSTREAM_REQUIREMENTS,
    "sidt": {"revision": "b7e81402d5f4e854b3c8bb0d0354afe4de9269c6", "module": "sidt.declared", "source_root": "src"},
    "edspt": {"revision": "89d5ea52f46676eabf13e906166e3ab701451680", "module": "edspt.budgeted", "source_root": "src"},
    "ywir": {"revision": "e1f4a8c128a9c14e5b82acad76696219a5b5b6a9", "module": "ywir.integration", "source_root": "src"},
}
RUNTIME_ROLES = list(RUNTIME_REQUIREMENTS)
OPERATIONS = [
    ("sidt", "sidt.declared-lti-identification.v1", "evidence[0],upstream.gsie.result_id"),
    ("oit", "ciw.identified-candidate-observability.v1", "evidence[0],sidt.result_id"),
    ("gsie", "ciw.identified-state-prediction.v1", "evidence[0],upstream.gsie.result_id,sidt.result_id,oit.result_id"),
    ("edspt", "edspt.budgeted-next-observation.v1", "evidence[0],sidt.result_id,oit.result_id,gsie.result_id"),
    ("ywir", "ywir.observation-design-token-admission.v1", "evidence[0],edspt.result_id"),
]
STEPS = [{"runtime_ref": role, "operation_id": operation, "output_identity_field": "result_id",
          "input_from": inputs, "occurrence_result_identity": "occurrence_bound_fresh"}
         for role, operation, inputs in OPERATIONS]
EXCHANGE_SCHEMAS = ["ciw.identified-design-input.v1", "sidt.declared-identification-result.v1",
    "edspt.budgeted-ranking.v1", "ywir.observation-design-token-result.v1",
    "notation.instrument.result-artifact.v1", "notation.instrument.verification-artifact.v1"]
REQUIRED_CHECKS = ["evidence-byte-binding", "upstream-calibrated-replay-binding", "ordered-operation-graph",
    "native-result-identity", "runtime-pin-projection", "conditional-model-uncertainty",
    "candidate-observability-gate", "budgeted-uncertainty-reduction", "token-advisory-authority",
    "retained-verification-binding", "fresh-occurrence-replay"]
REFUSAL_CASES = ["duplicate-or-lossy-json", "unbound-upstream", "unidentified-or-ill-conditioned-model",
    "unknown-crosscovariance", "parameter-covariance-upgrade", "unobservable-candidate-selection",
    "over-budget-selection", "token-measurement-budget-conflation", "runtime-pin-mismatch",
    "unbound-operation-input", "native-result-identity-mismatch", "false-independent-verification",
    "reused-execution-identity", "replay-numerical-mismatch"]
LIMITS = {"max_session_bytes": 8_388_608, "max_steps": 5, "max_evidence": 1}


def profile_spec() -> dict:
    return deepcopy({"schema": "icrh.instrument-profile.v1", "profile_id": PROFILE_ID,
        "profile_revision": "1.0.0", "subject_schema": SUBJECT_SCHEMA, "engine_id": ENGINE_ID,
        "required_runtime_roles": RUNTIME_ROLES, "runtime_requirements": RUNTIME_REQUIREMENTS,
        "ordered_steps": STEPS, "required_exchange_schemas": EXCHANGE_SCHEMAS,
        "required_checks": REQUIRED_CHECKS, "refusal_cases": REFUSAL_CASES, "limits": LIMITS,
        "claim_scope": "computational-conformance-and-replay-binding-only"})
