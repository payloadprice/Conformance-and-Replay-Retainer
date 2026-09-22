"""Fixed affine-window profile; no artifact selects executable code."""
from copy import deepcopy
import json

_SPEC = json.loads(r'''{
  "schema": "icrh.instrument-profile.v1",
  "profile_id": "icrh.calibrated-window-to-state.v1",
  "profile_revision": "1.0.0",
  "subject_schema": "ciw.calibrated-window-session.v1",
  "engine_id": "ciw.calibrated-window.v1",
  "required_runtime_roles": [
    "tbrt",
    "mcur",
    "stfe",
    "gsie",
    "set"
  ],
  "runtime_requirements": {
    "tbrt": {
      "revision": "40507060ca7a9126a9d641999b994a757eef3bfd",
      "module": "tbrt.clock",
      "source_root": "src"
    },
    "mcur": {
      "revision": "49405ecd623474ddf601989b0a8195be401544e0",
      "module": "mcur.core",
      "source_root": "src"
    },
    "stfe": {
      "revision": "54dd43b657b92d87c2fc263dfd99437c664be353",
      "module": "stfe",
      "source_root": "."
    },
    "gsie": {
      "revision": "de38873db1ba98744d395dfa7df1d3b5b7bb3059",
      "module": "geometric_state_inference.contracts",
      "source_root": "src"
    },
    "set": {
      "revision": "2f838f4e196f453efc3a59045b0b3ec4b5680296",
      "module": "state_estimation_testbed.replay",
      "source_root": "."
    }
  },
  "ordered_steps": [
    {
      "runtime_ref": "tbrt",
      "operation_id": "ciw.tbrt-window.v1",
      "output_identity_field": "result_id",
      "input_from": "evidence[0]",
      "occurrence_result_identity": "occurrence_bound_fresh"
    },
    {
      "runtime_ref": "mcur",
      "operation_id": "ciw.mcur-window.v1",
      "output_identity_field": "result_id",
      "input_from": "evidence[0],tbrt.result_id",
      "occurrence_result_identity": "occurrence_bound_fresh"
    },
    {
      "runtime_ref": "stfe",
      "operation_id": "stfe.window-mean.v1",
      "output_identity_field": "result_id",
      "input_from": "tbrt.result_id,mcur.result_id",
      "occurrence_result_identity": "occurrence_bound_fresh"
    },
    {
      "runtime_ref": "gsie",
      "operation_id": "ciw.gsie-predict-update.v1",
      "output_identity_field": "result_id",
      "input_from": "stfe.result_id",
      "occurrence_result_identity": "occurrence_bound_fresh"
    }
  ],
  "required_exchange_schemas": [
    "ciw.calibrated-window-source.v1",
    "ciw.calibrated-operation-result.v1",
    "notation.instrument.result-artifact.v1",
    "notation.instrument.verification-artifact.v1"
  ],
  "required_checks": [
    "evidence-byte-binding",
    "ordered-operation-graph",
    "native-result-identity",
    "runtime-pin-projection",
    "set-verification-binding",
    "joint-clock-calibration-propagation",
    "calibration-window-compatibility",
    "nominal-window-semantics",
    "fresh-occurrence-replay"
  ],
  "refusal_cases": [
    "duplicate-or-lossy-json",
    "unknown-crosscovariance",
    "nonlinear-mean-commutation",
    "invalid-calibration-period",
    "missing-clock-map",
    "joint-covariance-substitution",
    "unbound-derived-sample",
    "runtime-pin-mismatch",
    "false-independent-verification",
    "replay-numerical-mismatch"
  ],
  "limits": {
    "max_session_bytes": 4194304,
    "max_steps": 4,
    "max_evidence": 1
  },
  "claim_scope": "computational-conformance-and-replay-binding-only"
}''')
PROFILE_ID = _SPEC["profile_id"]
SUBJECT_SCHEMA = _SPEC["subject_schema"]
ENGINE_ID = _SPEC["engine_id"]
RUNTIME_ROLES = _SPEC["required_runtime_roles"]
RUNTIME_REQUIREMENTS = _SPEC["runtime_requirements"]
STEPS = _SPEC["ordered_steps"]
OPERATIONS = [(s["runtime_ref"], s["operation_id"], s["input_from"]) for s in STEPS]
EXCHANGE_SCHEMAS = _SPEC["required_exchange_schemas"]
REQUIRED_CHECKS = _SPEC["required_checks"]
REFUSAL_CASES = _SPEC["refusal_cases"]
LIMITS = _SPEC["limits"]

def profile_spec():
    return deepcopy(_SPEC)
