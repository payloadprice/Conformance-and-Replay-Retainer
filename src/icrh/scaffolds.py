"""Non-executable, fail-closed specifications for the next harness workloads.

These records describe missing validators. Metadata validity is not instrument
conformance, and neither a record nor a catalog entry can register an engine.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .canonical import ContractRefusal, canonical, identity_digest, require_exact_keys


SCAFFOLD_SCHEMA = "icrh.workload-scaffold.v1"
CATALOG_SCHEMA = "icrh.workload-catalog.v1"
CIW_REVISION = "eabb45d3255766d052938bd3033b1dc7027b3844"
_LIMITS = {
    "execution": "not_performed",
    "conformance": "not_evaluated",
    "canonical_admission": "not_performed",
    "release": "not_performed",
}


def _reference(repository: str, revision: str, path: str) -> dict[str, str]:
    return {"repository": "giasonpooni/" + repository, "revision": revision, "path": path}


_SPECS = {
    "icrh.calibrated-balance.v1": {
        "owners": ["CIW", "RCI", "FSRT"],
        "upstream_status": "implemented_pinned_workspace_path",
        "subject_contract": {"workspace_version": 2, "run_schema": "run.v1", "source_schema": "ciw.rci-source.v2"},
        "operation_ids": ["rci.calibrate.v2", "fsrt.tank-reconstruct.v2"],
        "source_references": [
            _reference("Computational-Instrumentation-Workbench", CIW_REVISION, "docs/ADAPTERS.md"),
            _reference("Retrofitted-Computational-Instrumentation", "f863bdd69d49224e0cdc871943bbb052e5b0a975", "src/instrument_chain/ciw_adapter.py"),
            _reference("Fluid-State-Reconstruction-Testbed", "09a756dd9cdd3a9bb6cb14b5cd498f6259937ac2", "src/set_lcm/bridge/ciw.py"),
        ],
        "required_bindings": [
            "exact source bytes to RCI assemblies and calibration declarations",
            "two calibration occurrences to calibrated evidence and FSRT request",
            "ordered variables, units, raw and indicated values, covariance and residuals",
            "explicit cross-assembly independence; never inferred from absent cross terms",
            "append-only CIW execution and result history with unchanged source evidence",
        ],
        "required_cases": ["nominal two-reservoir snapshot", "held or refused operation", "unknown cross-assembly dependence", "reused or relabelled calibration", "fresh replay preserves historical results"],
        "blocking_requirements": ["bounded workspace-v2 parser", "RCI-v2 and FSRT-v2 retained identity validators", "pinned original/replayed workspace fixtures", "adversarial binding tests and CIW replay integration"],
        "non_claims": ["not a camera-and-gauge CIW path", "no shared cross-assembly calibration model", "no passed SET verification is present in the existing workspace", "no automatic JSPT mapping"],
    },
    "icrh.circle-reconciliation.v1": {
        "owners": ["CIW", "GTE"],
        "upstream_status": "implemented_pinned_workspace_path",
        "subject_contract": {"workspace_version": 2, "run_schema": "run.v1", "source_schema": "ciw.gte-source.v1"},
        "operation_ids": ["gte.project-circle.v1"],
        "source_references": [
            _reference("Computational-Instrumentation-Workbench", CIW_REVISION, "docs/GTE.md"),
            _reference("Geometric-Telemetry-Engine", "e55b8be2b3ba05f7e6c6a31807c77b3e42700f07", "docs/CONTRACT.md"),
        ],
        "required_bindings": [
            "exact full observation batch to immutable run channels",
            "sample-major 2N by 2N covariance with cross-sample terms retained",
            "frame, acquisition time, constraint validity and full selection support",
            "only explicit constraint/policy overrides, retained with each occurrence",
            "separate tangent covariance and rank-deficient ambient covariance",
            "eligible and held results versus refused executions without new results",
        ],
        "required_cases": ["eligible circle candidate", "held candidate retains observations", "singular or stale-constraint refusal", "narrowed-selection refusal", "covariance-order or frame tamper", "fresh replay appends identities"],
        "blocking_requirements": ["bounded workspace-v2 parser", "native GTE source/result and execution-history validators", "pinned eligible/held/refused workspace pairs", "adversarial full-batch and replay tests"],
        "non_claims": ["not GNSS or Earth-coordinate conversion", "tangent law is not global circle reconciliation", "no passed SET verification is present in the existing workspace", "no native shared covariance-artifact/JSPT connection"],
    },
    "icrh.candidate-evidence-binding.v1": {
        "owners": ["ESM", "CIW", "SET"],
        "upstream_status": "implemented_candidate_evidence_seam",
        "subject_contract": {"schema": "payload.instrument-candidate-evidence.v1", "inspection_schema": "payload.instrument-candidate-inspection.v1"},
        "operation_ids": ["inspectInstrumentResult", "captureInstrumentResult"],
        "source_references": [
            _reference("Evidence-and-State-Management", "975a12711198ccb4cae01e6d00caf6753c325a85", "docs/INSTRUMENT_CANDIDATE_EVIDENCE.md"),
            _reference("Computational-Instrumentation-Workbench", CIW_REVISION, "docs/TELEMETRY.md"),
        ],
        "required_bindings": [
            "original CIW transport bytes and semantic bundle digest remain distinct",
            "fresh ESM-controlled numerical replay and SET verification provenance",
            "exact source/evidence policy mapping, purpose and RETRIEVE/DERIVE/INGEST decisions",
            "supplied knowledge-time retractions without claiming a complete live history",
            "capture request, retained envelope bytes and storage readback receipt",
            "UNADMITTED candidate with canonicalAdmission REFUSED in every outcome",
        ],
        "required_cases": ["candidate-review eligible without admission", "held/refused CBSR remains diagnostic evidence", "withdrawn evidence or numerical result", "purpose/retention-policy mismatch", "refusal performs no write", "storage readback mismatch"],
        "blocking_requirements": ["pinned ESM envelope and refusal fixtures", "ICRH envelope-to-session and policy/receipt validators", "fresh candidate-capture comparison with ESM-owned replay", "explicit domain projection before any separate canonical admission work"],
        "non_claims": ["ESM candidate inspection/capture already exists", "ICRH does not replace ESM policy, replay, storage or admission", "synthetic telemetry is not admissible physical evidence", "no release or CSE ACCEPT"],
    },
}


def scaffold_spec(workload_id: str) -> dict[str, Any]:
    """Return a detached fixed specification; this never returns a validator."""
    if not isinstance(workload_id, str) or workload_id not in _SPECS:
        raise ContractRefusal("unknown workload scaffold")
    spec = {
        "schema": SCAFFOLD_SCHEMA,
        "workload_id": workload_id,
        "revision": "1.0.0",
        "status": "NOT_IMPLEMENTED",
        "profile_available": False,
        "authority_limits": deepcopy(_LIMITS),
        **deepcopy(_SPECS[workload_id]),
    }
    spec["scaffold_id"] = identity_digest(SCAFFOLD_SCHEMA, spec | {"scaffold_id": ""}, "scaffold_id")
    return spec


def validate_scaffold(spec: Any) -> dict[str, Any]:
    """Validate metadata only; resealing cannot promote a scaffold to a profile."""
    if not isinstance(spec, dict):
        raise ContractRefusal("workload scaffold must be an object")
    expected = scaffold_spec(spec.get("workload_id"))
    require_exact_keys(spec, set(expected), name="workload scaffold")
    if canonical(spec) != canonical(expected):
        raise ContractRefusal("scaffold differs from the fixed non-executable specification")
    return deepcopy(spec)


def workload_catalog() -> dict[str, Any]:
    """Describe capabilities compiled into this package, not live test status."""
    profiles = ["icrh.telemetry-to-state.v1", "icrh.telemetry-reconciled.v1",
                "icrh.calibrated-observable-telemetry.v1", "icrh.identified-budgeted-observation.v1",
                "icrh.calibrated-window-to-state.v1", "icrh.schematic-assessment.v1", "icrh.numerical-heat.v1"]
    from .integrated_profiles import profiles as integrated_profiles
    profiles.extend(integrated_profiles())
    from .stream_profiles import profiles as stream_profiles
    profiles.extend(stream_profiles())
    from .geodesic_profiles import profiles as geodesic_profiles
    profiles.extend(geodesic_profiles())
    catalog = {
        "schema": CATALOG_SCHEMA,
        "claim_scope": "package-capability-metadata-only",
        "profiles": [{"profile_id": value, "status": "IMPLEMENTED", "provider_execution": "not_performed"} for value in profiles],
        "validation_suites": [{"suite_id": "cbsr.fsrt-gte-cross-cases.v1", "status": "VALIDATION_ONLY", "profile_available": False}],
        "read_only_projections": [{"schema": "ciw.spatial-view.v1", "status": "IMPLEMENTED", "provider_execution": "not_performed", "replay": "not_applicable"}],
        "scaffolds": [scaffold_spec(key) for key in _SPECS],
        "deferred_research": ["Covariance-Geometry-and-Geodesic-Testbed", "Intrinsic-Surface-Geodesics-Testbed", "Translation-Surface-Dynamics-Explorer"],
        "authority_limits": deepcopy(_LIMITS),
    }
    catalog["catalog_id"] = identity_digest(CATALOG_SCHEMA, catalog | {"catalog_id": ""}, "catalog_id")
    return catalog
