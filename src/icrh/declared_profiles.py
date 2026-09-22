"""Fixed profiles for non-observation workbench objects."""
from copy import deepcopy

PINS = {
    "schematic-assessment": ("sra", "a6e79585950bb6860e5edce5ebd2cce39ea481f2", "schematics.eligibility", "src"),
    "numerical-heat": ("scr", "a59aba283b0304faeeb3e5d305087e7709e171ca", "execution.engine", "."),
}


def profile_spec(kind):
    role, revision, module, root = PINS[kind]
    return {"schema": "icrh.instrument-profile.v1", "profile_id": "icrh." + kind + ".v1", "profile_revision": "1.0.0",
        "subject_schema": "ciw." + kind + "-session.v1", "engine_id": "ciw." + kind + ".v1",
        "required_runtime_roles": [role], "runtime_requirements": {role: {"revision": revision, "module": module, "source_root": root}},
        "ordered_steps": [{"runtime_ref": role, "operation_id": "ciw." + kind + ".v1", "output_identity_field": "result_id",
                           "input_from": "evidence[0]", "occurrence_result_identity": "occurrence_bound_fresh"}],
        "required_exchange_schemas": ["ciw." + kind + "-source.v1", "ciw.declared-workload-result.v1", "ciw.declared-workload-verification.v1"],
        "required_checks": ["exact-evidence-binding", "fixed-native-runtime", "fresh-reproduction-binding", "limited-authority",
                            "declared-topology-retention" if role == "sra" else "independent-integer-jacobi-oracle"],
        "refusal_cases": ["malformed-source", "runtime-substitution", "reused-occurrence", "false-independent-verification",
                          "changed-declared-topology" if role == "sra" else "resealed-wrong-numerical-output"],
        "limits": {"max_session_bytes": 4194304, "max_steps": 1, "max_evidence": 1},
        "claim_scope": "computational-conformance-and-replay-binding-only"}


def profiles():
    return deepcopy({"icrh." + kind + ".v1": profile_spec(kind) for kind in PINS})
