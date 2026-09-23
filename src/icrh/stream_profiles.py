"""Fixed, non-executable profiles for acquisition and retained-window diagnostics."""
from copy import deepcopy

from .window_profile import profile_spec as window_profile
from .integrated_profiles import PINS
from .calibrated_profile import RUNTIME_REQUIREMENTS

KINDS = ("acquired-calibrated-window", "residual-monitor")


def profile_spec(kind):
    if kind not in KINDS:
        raise KeyError(kind)
    acquired = kind == KINDS[0]
    pins = ({**PINS["acquired-dataset"], **window_profile()["runtime_requirements"]} if acquired
            else {role: RUNTIME_REQUIREMENTS[role] for role in ("oit", "fdir")})
    steps = (window_profile()["ordered_steps"] if acquired else [{
        "runtime_ref": "fdir", "operation_id": "ciw.residual-monitor.v1",
        "output_identity_field": "result_id", "input_from": "evidence[0]+retained-window-results",
        "occurrence_result_identity": "occurrence_bound_fresh"}])
    return deepcopy({
        "schema": "icrh.instrument-profile.v1", "profile_id": "icrh." + kind + ".v1",
        "profile_revision": "1.0.0", "subject_schema": "ciw." + kind + "-session.v1",
        "engine_id": "ciw." + kind + ".v1", "required_runtime_roles": list(pins),
        "runtime_requirements": pins, "ordered_steps": steps,
        "required_exchange_schemas": (["ciw.acquired-calibrated-window-source.v1", "ciw.acquired-window-sample.v1",
            "ciw.acquired-dataset-session.v1", "ciw.calibrated-window-session.v1", "ciw.acquired-window-verification.v1"] if acquired
            else ["ciw.residual-monitor-source.v1", "ciw.calibrated-window-session.v1", "ciw.declared-workload-result.v1", "ciw.declared-workload-verification.v1"]),
        "required_checks": (["exact-acquisition-and-mapping-bytes", "independent-ppda-row-lineage", "first-acquired-snapshot-binding",
            "declared-sample-mapping", "unchanged-native-window-and-set-scope", "fresh-child-replay", "no-new-acquisition-on-replay"] if acquired
            else ["retained-window-identity-and-order", "source-and-observation-alias-refusal", "scalar-oit-rank-and-conditioning",
                  "retained-prior-innovation-and-covariance", "scalar-nis-and-cusum-oracles", "unknown-dependence-ambiguity",
                  "held-window-does-not-advance-cusum", "fresh-diagnostic-reproduction"]),
        "refusal_cases": (["row-substitution", "snapshot-substitution", "unbound-calibration-or-clock", "unknown-crosscovariance",
            "native-child-substitution", "outer-wrapper-promoted-to-set-verification", "reused-child-execution"] if acquired
            else ["window-alias-reuse", "event-time-reordering", "innovation-covariance-substitution", "false-observability",
                  "held-window-promoted", "false-alarm-probability-invented", "unique-fault-with-unknown-dependence", "cusum-recurrence-tamper"]),
        "limits": {"max_session_bytes": 4194304, "max_steps": 4 if acquired else 1, "max_evidence": 1},
        "claim_scope": "computational-conformance-and-replay-binding-only",
    })


def profiles():
    return {"icrh." + kind + ".v1": profile_spec(kind) for kind in KINDS}
