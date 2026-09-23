"""Reviewed, non-executable contracts for composed workbench instruments."""
from copy import deepcopy

BIM_KIND = "bim-quantity"
PINS = {
    BIM_KIND: {"cse": {"revision": "4b74abda40bba3277de69bf61e9e09283ae2d5b3", "module": "gat.session", "source_root": "."}},
    "schematic-companions": {
        "sra": {"revision": "a6e79585950bb6860e5edce5ebd2cce39ea481f2", "module": "schematics.eligibility", "source_root": "src"},
        "jspt": {"revision": "7399ab03087b27683620b4c57f97b2ac14546c7f", "module": "sensitivity.jacobian", "source_root": "src"},
        "plsr": {"revision": "9d0e7b4a1162e038150a71c63d986945d78135d4", "module": "lyapunov.runtime", "source_root": "src"}},
    "acquired-dataset": {
        "ppda": {"revision": "477d6cb454423a27543b16961d3b169709c40c31", "module": "daf.scheduling.runner", "source_root": "."},
        "vendor": {"revision": "5e146d5924675cd7b6e1d1ed44fb39f5da012610", "module": "evidence.types", "source_root": "."}},
}


def profile_spec(kind):
    pins = PINS[kind]
    profile = {
        "schema": "icrh.instrument-profile.v1", "profile_id": "icrh." + kind + ".v1",
        "profile_revision": "1.0.0", "subject_schema": "ciw." + kind + "-session.v1",
        "engine_id": "ciw." + kind + ".v1", "required_runtime_roles": list(pins),
        "runtime_requirements": deepcopy(pins),
        "ordered_steps": [{"runtime_ref": next(iter(pins)), "operation_id": "ciw." + kind + ".v1",
                           "output_identity_field": "result_id", "input_from": "evidence[0]",
                           "occurrence_result_identity": "occurrence_bound_fresh"}],
        "required_exchange_schemas": ["ciw." + kind + "-source.v1", "ciw.bim-scalar-observation.v1",
                                      "ciw.declared-workload-result.v1", "ciw.declared-workload-verification.v1"],
        "required_checks": ["exact-ifc-and-observation-bytes", "declared-target-frame-and-unit-binding",
                            "fixed-native-runtime", "native-ledger-hash-chain", "scalar-conditioning-oracle",
                            "held-and-refused-state-retention", "fresh-reproduction-binding", "limited-authority"],
        "refusal_cases": ["runtime-substitution", "reused-occurrence", "false-independent-verification",
                          "altered-native-ledger", "resealed-wrong-conditional-state", "held-result-promoted",
                          "unknown-crosscovariance-promoted", "ifc-byte-or-target-substitution"],
        "limits": {"max_session_bytes": 4194304, "max_steps": 1, "max_evidence": 1},
        "claim_scope": "computational-conformance-and-replay-binding-only",
    }
    if kind != BIM_KIND:
        profile["required_exchange_schemas"] = ["ciw." + kind + "-source.v1", "ciw.declared-workload-result.v1", "ciw.declared-workload-verification.v1"]
        profile["required_checks"] = ["exact-source-bytes", "all-native-provider-pins", "fresh-native-occurrence", "limited-authority"]
        profile["refusal_cases"] = ["runtime-substitution", "reused-occurrence", "false-independent-verification", "resealed-native-binding-tamper"]
        if kind == "schematic-companions":
            profile["ordered_steps"][0]["input_from"] = "evidence[0]+retained-assessment.result_id"
            profile["required_checks"] += ["retained-upstream-assessment", "native-jacobian-declaration-binding", "scalar-derivative-covariance-and-lyapunov-oracles", "history-preserving-numerical-projection"]
            profile["refusal_cases"] += ["upstream-substitution", "stale-jacobian-reuse", "invented-covariance", "nonlinear-stability-promotion"]
        else:
            profile["required_checks"] += ["append-only-snapshot-prefix", "native-record-lineage", "native-checkpoint-continuity", "durable-pool-fingerprint"]
            profile["refusal_cases"] += ["snapshot-revision", "observation-content-tamper", "cursor-skip", "vendor-substitution"]
    return profile


def profiles():
    return {"icrh." + kind + ".v1": profile_spec(kind) for kind in PINS}
