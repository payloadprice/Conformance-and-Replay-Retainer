"""Fixed, non-executable profiles for two declared geodesic references."""
from copy import deepcopy

PINS = {
    "flat-torus-reference": {"ftr": {
        "revision": "dc918562cd9e351a65475d29f46963c9f2fd7db8",
        "module": "flat_torus.companion", "source_root": "src"}},
    "curved-path-transfer": {"csg": {
        "revision": "bbc535af29c30997e56fd120320c570830676462",
        "module": "geodesic_testbed.jacobi", "source_root": "src"}},
}
TREES = {"ftr": "1f082c6b443f2e301ac5889122912f26968ae756",
         "csg": "181b6eb73288d001f45c39bb149b1a80a431f34b"}
POLICIES = {
    "flat-torus-reference": {"geometry_basis": "area_one_flat_quotient", "length_unit": "normalized_length",
                             "uncertainty": "not_applicable", "physical_geometry": "not_established"},
    "curved-path-transfer": {"geometry_basis": "declared_constant_curvature", "solver": "native_rk4",
                             "observation_mode": "intrinsic-surface-distance",
                             "uncertainty": "conditional_on_declared_starting_covariance",
                             "physical_geometry": "not_established"},
}


def profile_spec(kind):
    role = next(iter(PINS[kind]))
    return {
        "schema": "icrh.instrument-profile.v1", "profile_id": "icrh." + kind + ".v1",
        "profile_revision": "1.0.0", "subject_schema": "ciw." + kind + "-session.v1",
        "engine_id": "ciw." + kind + ".v1", "required_runtime_roles": [role],
        "runtime_requirements": deepcopy(PINS[kind]),
        "ordered_steps": [{"runtime_ref": role, "operation_id": "ciw." + kind + ".v1",
                           "output_identity_field": "result_id", "input_from": "evidence[0]",
                           "occurrence_result_identity": "occurrence_bound_fresh"}],
        "required_exchange_schemas": ["ciw." + kind + "-source.v1", "ciw.declared-workload-result.v1",
                                      "ciw.declared-workload-verification.v1"],
        "required_checks": ["exact-source-bytes", "native-source-tree-and-runtime-pin", "geometry-declaration-binding",
                            "fresh-occurrence-and-reproduction-binding", "limited-authority",
                            "independent-flat-lattice-oracle" if role == "ftr" else "independent-constant-curvature-oracle",
                            "quotient-and-cover-trajectory" if role == "ftr" else "declared-covariance-congruence"],
        "refusal_cases": ["source-or-runtime-substitution", "resealed-wrong-numerics", "reused-occurrence",
                          "false-independent-verification", "geometry-or-unit-substitution",
                          "invented-uncertainty" if role == "ftr" else "covariance-or-validity-promotion"],
        "limits": {"max_session_bytes": 4194304, "max_steps": 1, "max_evidence": 1},
        "claim_scope": "computational-conformance-and-replay-binding-only",
    }


def profiles():
    return {"icrh." + kind + ".v1": profile_spec(kind) for kind in PINS}
