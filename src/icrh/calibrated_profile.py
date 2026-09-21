"""Reviewed, non-executable two-channel process profile constants."""

from copy import deepcopy

PROFILE_ID = "icrh.calibrated-observable-telemetry.v1"
SUBJECT_SCHEMA = "ciw.calibrated-observable-session.v1"
ENGINE_ID = "ciw.calibrated-observable.v1"
RUNTIME_ROLES = ["fsrt", "tbrt", "mcur", "oit", "gsie", "cbsr", "fdir", "set"]
RUNTIME_REQUIREMENTS = {
    "fsrt": {"revision": "d7c181fb9967883e085b3728d38096f59e54efbd", "module": "set_lcm.bridge.calibrated_observable", "source_root": "src"},
    "tbrt": {"revision": "40507060ca7a9126a9d641999b994a757eef3bfd", "module": "tbrt.clock", "source_root": "src"},
    "mcur": {"revision": "49405ecd623474ddf601989b0a8195be401544e0", "module": "mcur.core", "source_root": "src"},
    "oit": {"revision": "db4c564bddbe1911f96585bd18f58659a0026fb7", "module": "oit.diagnostics", "source_root": "src"},
    "gsie": {"revision": "5241eee6dab434533bdf0cf0e824bc43b4a79831", "module": "geometric_state_inference.contracts", "source_root": "src"},
    "cbsr": {"revision": "daf43fc870ba926289c3bc4908db784691c7addd", "module": "cbsr", "source_root": "src"},
    "fdir": {"revision": "29e4b306492b793487d47a96b97a56548217aa12", "module": "fdir.diagnostics", "source_root": "src"},
    "set": {"revision": "5e7bda36f521a5c1b0082b512f35e29803bffafc", "module": "state_estimation_testbed.replay", "source_root": "."},
}
OPERATIONS = [
    ("fsrt", "fsrt.declare-calibrated-two-channel.v1", "evidence[0]"),
    ("tbrt", "ciw.tbrt-two-channel.v1", "fsrt.result_id"),
    ("mcur", "ciw.mcur-two-channel.v1", "fsrt.result_id,tbrt.result_id"),
    ("oit", "oit.finite-horizon-linear.v1", "fsrt.result_id,mcur.result_id"),
    ("gsie", "ciw.gsie-observable-predict-update.v1", "tbrt.result_id,mcur.result_id,oit.result_id"),
    ("cbsr", "cbsr.affine-exact.v1", "gsie.result_id"),
    ("fdir", "fdir.residual-isolability.v1", "gsie.result_id,cbsr.result_id"),
]
STEPS = [{"runtime_ref": role, "operation_id": operation,
          "output_identity_field": "result_id", "input_from": inputs,
          "occurrence_result_identity": "occurrence_bound_fresh"}
         for role, operation, inputs in OPERATIONS]
EXCHANGE_SCHEMAS = [
    "fsrt.calibrated-observable-two-channel.v1",
    "fsrt.calibrated-observable-declaration.v1",
    "ciw.calibrated-operation-result.v1",
    "cbsr.affine-exact-result.v1",
    "notation.instrument.verification-artifact.v1",
]
REQUIRED_CHECKS = [
    "evidence-byte-binding", "raw-experiment-projection", "ordered-operation-graph",
    "native-result-identity", "runtime-pin-projection", "set-verification-binding",
    "fresh-occurrence-replay", "clock-and-calibration-binding", "observability-gate",
    "retained-residual-covariance", "declared-fault-isolability",
]
REFUSAL_CASES = [
    "duplicate-or-lossy-json", "unknown-calibration-crosscovariance", "missing-clock-map",
    "invalid-calibration-period", "unobservable-or-ill-conditioned-model",
    "unbound-operation-input", "runtime-pin-mismatch", "native-result-identity-mismatch",
    "false-independent-verification", "replay-numerical-mismatch",
    "residual-covariance-replacement", "unknown-crosscovariance-unique-fault",
]
LIMITS = {"max_session_bytes": 4_194_304, "max_steps": 7, "max_evidence": 1}


def profile_spec() -> dict:
    """Return a detached profile; data cannot register an executable engine."""
    return deepcopy({
        "schema": "icrh.instrument-profile.v1", "profile_id": PROFILE_ID,
        "profile_revision": "1.0.0", "subject_schema": SUBJECT_SCHEMA,
        "engine_id": ENGINE_ID, "required_runtime_roles": RUNTIME_ROLES,
        "runtime_requirements": RUNTIME_REQUIREMENTS, "ordered_steps": STEPS,
        "required_exchange_schemas": EXCHANGE_SCHEMAS, "required_checks": REQUIRED_CHECKS,
        "refusal_cases": REFUSAL_CASES, "limits": LIMITS,
        "claim_scope": "computational-conformance-and-replay-binding-only",
    })
