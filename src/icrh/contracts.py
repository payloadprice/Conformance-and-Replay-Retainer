"""Strict contracts for non-executable harness profiles, manifests, and reports."""

from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

from . import calibrated_profile as calibrated
from . import identified_profile as identified
from . import window_profile as window

from .canonical import (
    ContractRefusal,
    bytes_digest,
    domain_digest,
    identity_digest,
    require_digest,
    require_exact_keys,
)


PROFILE_SCHEMA = "icrh.instrument-profile.v1"
MANIFEST_SCHEMA = "icrh.harness-manifest.v1"
REPORT_SCHEMA = "icrh.harness-report.v1"
REPLAY_SCHEMA = "icrh.replay-receipt.v1"
FAULT_SCHEMA = "icrh.fault-scenario.v1"
CLAIM_SCOPE = "computational-conformance-and-replay-binding-only"
AUTHORITY_LIMITS = {
    "canonical_state_admission": "not_performed",
    "ciw_engine_source": "not_retained_by_subject",
    "physical_truth": "not_established",
    "release": "not_performed",
    "verification_independence": "not_established",
}
BASE_RUNTIME_FIELDS = {
    "schema", "adapter_version", "revision", "source_tree", "module", "source_root",
    "python_sha256", "python_version", "dependencies",
}
OPTIONAL_RUNTIME_FIELDS = {"execution_scope", "source_sha256"}
GIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
V1_PROFILE_ID = "icrh.telemetry-to-state.v1"
V1_PROFILE_REVISION = "1.0.0"
V1_SUBJECT_SCHEMA = "ciw.telemetry-session.v1"
V1_RUNTIME_ROLES = ["ppda", "stfe", "gsie", "set"]
V1_RUNTIME_REQUIREMENTS = {
    "ppda": {
        "revision": "209985a8c7482aba037021035c2f0b550c9b1ddc",
        "module": "instrumentation",
        "source_root": "bridge",
    },
    "stfe": {
        "revision": "54dd43b657b92d87c2fc263dfd99437c664be353",
        "module": "stfe",
        "source_root": ".",
    },
    "gsie": {
        "revision": "de38873db1ba98744d395dfa7df1d3b5b7bb3059",
        "module": "geometric_state_inference.contracts",
        "source_root": "src",
    },
    "set": {
        "revision": "1467ec5058b3e7ebd6ba4a45f2d9b49148a2560d",
        "module": "state_estimation_testbed.replay",
        "source_root": ".",
    },
}
V1_STEPS = [
    {
        "runtime_ref": "ppda", "operation_id": "ppda.observation-batch.v1", "output_identity_field": "batch_id",
        "input_from": "evidence[0]", "occurrence_result_identity": "evidence_derived_stable",
    },
    {
        "runtime_ref": "stfe", "operation_id": "stfe.window-mean.v1", "output_identity_field": "result_id",
        "input_from": "ppda.result_id", "occurrence_result_identity": "occurrence_bound_fresh",
    },
    {
        "runtime_ref": "gsie", "operation_id": "ciw.gsie-predict-update.v1", "output_identity_field": "result_id",
        "input_from": "stfe.result_id", "occurrence_result_identity": "occurrence_bound_fresh",
    },
]
V1_EXCHANGE_SCHEMAS = [
    "notation.instrument.observation-batch.v1",
    "notation.instrument.result-artifact.v1",
    "notation.instrument.verification-artifact.v1",
]
V1_REQUIRED_CHECKS = [
    "evidence-byte-binding", "raw-to-ppda-projection", "ordered-operation-graph", "native-result-identity",
    "runtime-pin-projection", "set-verification-binding", "fresh-occurrence-replay",
]
V1_REFUSAL_CASES = [
    "duplicate-or-lossy-json", "undeclared-crosscovariance", "nonidentity-clock-or-frame-mapping",
    "unbound-operation-input", "runtime-pin-mismatch", "native-result-identity-mismatch",
    "false-independent-verification", "replay-numerical-mismatch",
]
V1_LIMITS = {"max_session_bytes": 4_194_304, "max_steps": 3, "max_evidence": 1}

RECONCILED_PROFILE_ID = "icrh.telemetry-reconciled.v1"
RECONCILED_RUNTIME_ROLES = ["ppda", "stfe", "gsie", "cbsr", "set"]
RECONCILED_RUNTIME_REQUIREMENTS = {
    **V1_RUNTIME_REQUIREMENTS,
    "cbsr": {
        "revision": "b543969cb80a69a5df1274eee10d22549bcea773",
        "module": "cbsr",
        "source_root": "src",
    },
}
RECONCILED_STEPS = V1_STEPS + [{
    "runtime_ref": "cbsr", "operation_id": "cbsr.affine-exact.v1", "output_identity_field": "result_id",
    "input_from": "gsie.result_id", "occurrence_result_identity": "occurrence_bound_fresh",
}]
RECONCILED_EXCHANGE_SCHEMAS = V1_EXCHANGE_SCHEMAS + ["cbsr.affine-exact-result.v1"]
RECONCILED_REQUIRED_CHECKS = V1_REQUIRED_CHECKS + [
    "gsie-to-cbsr-candidate-binding", "cbsr-status-state-separation", "cbsr-native-numerical-identity",
]
RECONCILED_REFUSAL_CASES = V1_REFUSAL_CASES + [
    "unbound-reconciliation-source", "reconciliation-coordinate-relabeling",
    "held-or-refused-state-promotion", "reconciliation-policy-mismatch",
]
RECONCILED_LIMITS = {**V1_LIMITS, "max_steps": 4}


def is_reconciled_profile(profile: dict[str, Any]) -> bool:
    """Name a reviewed compiled variant, never an artifact-selected validator."""
    return profile.get("profile_id") == RECONCILED_PROFILE_ID


def _nonempty(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ContractRefusal(f"{name} must be a nonempty string")
    return value


def _string_list(value: Any, name: str, *, min_items: int = 1, max_items: int = 32) -> list[str]:
    if not isinstance(value, list) or not min_items <= len(value) <= max_items:
        raise ContractRefusal(f"{name} must contain {min_items} to {max_items} strings")
    if any(not isinstance(item, str) or not item for item in value) or len(value) != len(set(value)):
        raise ContractRefusal(f"{name} must contain distinct nonempty strings")
    return value


def profile_digest(profile: dict[str, Any]) -> str:
    return domain_digest(PROFILE_SCHEMA, profile)


def validate_profile(profile: Any) -> dict[str, Any]:
    """Validate a profile that names fixed semantics, never executable code."""
    profile = require_exact_keys(
        profile,
        {
            "schema", "profile_id", "profile_revision", "subject_schema", "engine_id",
            "required_runtime_roles", "runtime_requirements", "ordered_steps",
            "required_exchange_schemas", "required_checks", "refusal_cases", "limits",
            "claim_scope",
        },
        name="instrument profile",
    )
    if profile["schema"] != PROFILE_SCHEMA:
        raise ContractRefusal("unsupported instrument profile schema")
    from .declared_profiles import profiles
    declared = profiles()
    from .integrated_profiles import profiles as integrated_profiles
    declared.update(integrated_profiles())
    from .stream_profiles import profiles as stream_profiles
    declared.update(stream_profiles())
    from .geodesic_profiles import profiles as geodesic_profiles
    declared.update(geodesic_profiles())
    if isinstance(profile["profile_id"], str) and profile["profile_id"] in declared:
        from .canonical import canonical
        if canonical(profile) != canonical(declared[profile["profile_id"]]):
            raise ContractRefusal("declared workload profile differs from its fixed reviewed contract")
        return profile
    if (not isinstance(profile["profile_id"], str)
            or profile["profile_id"] not in {V1_PROFILE_ID, RECONCILED_PROFILE_ID, calibrated.PROFILE_ID, identified.PROFILE_ID, window.PROFILE_ID}
            or profile["profile_revision"] != V1_PROFILE_REVISION):
        raise ContractRefusal("unsupported fixed telemetry profile identity or revision")
    reconciled = is_reconciled_profile(profile)
    expected_roles = RECONCILED_RUNTIME_ROLES if reconciled else V1_RUNTIME_ROLES
    expected_requirements = RECONCILED_RUNTIME_REQUIREMENTS if reconciled else V1_RUNTIME_REQUIREMENTS
    expected_steps = RECONCILED_STEPS if reconciled else V1_STEPS
    expected_schemas = RECONCILED_EXCHANGE_SCHEMAS if reconciled else V1_EXCHANGE_SCHEMAS
    expected_checks = RECONCILED_REQUIRED_CHECKS if reconciled else V1_REQUIRED_CHECKS
    expected_refusals = RECONCILED_REFUSAL_CASES if reconciled else V1_REFUSAL_CASES
    expected_limits = RECONCILED_LIMITS if reconciled else V1_LIMITS
    is_calibrated = profile["profile_id"] == calibrated.PROFILE_ID
    is_identified = profile["profile_id"] == identified.PROFILE_ID
    is_window = profile["profile_id"] == window.PROFILE_ID
    variant = window if is_window else identified if is_identified else calibrated
    if is_calibrated or is_identified or is_window:
        expected_roles = variant.RUNTIME_ROLES
        expected_requirements = variant.RUNTIME_REQUIREMENTS
        expected_steps = variant.STEPS
        expected_schemas = variant.EXCHANGE_SCHEMAS
        expected_checks = variant.REQUIRED_CHECKS
        expected_refusals = variant.REFUSAL_CASES
        expected_limits = variant.LIMITS
    if profile["subject_schema"] != (variant.SUBJECT_SCHEMA if is_calibrated or is_identified or is_window else V1_SUBJECT_SCHEMA):
        raise ContractRefusal("v1 telemetry profile has an unsupported subject schema")
    if profile["engine_id"] != (variant.ENGINE_ID if is_calibrated or is_identified or is_window else "ciw.telemetry.v1"):
        raise ContractRefusal("v1 only permits the profile's compiled CIW engine")
    if profile["claim_scope"] != CLAIM_SCOPE:
        raise ContractRefusal("profile claim scope would exceed harness authority")

    runtime_roles = _string_list(profile["required_runtime_roles"], "required_runtime_roles", max_items=11)
    if runtime_roles != expected_roles:
        raise ContractRefusal("telemetry runtime roles differ from the fixed profile order")
    requirements = profile["runtime_requirements"]
    if not isinstance(requirements, dict) or set(requirements) != set(runtime_roles):
        raise ContractRefusal("runtime_requirements must bind every required role exactly once")
    for role, requirement in requirements.items():
        require_exact_keys(requirement, {"revision", "module", "source_root"}, name=f"runtime requirement {role}")
        if not isinstance(requirement["revision"], str) or not GIT_SHA_RE.fullmatch(requirement["revision"]):
            raise ContractRefusal(f"runtime requirement {role} must use a full lowercase Git revision")
        _nonempty(requirement["module"], f"runtime requirement {role} module")
        _nonempty(requirement["source_root"], f"runtime requirement {role} source_root")
    if requirements != expected_requirements:
        raise ContractRefusal("v1 telemetry profile runtime requirements differ from reviewed immutable pins")

    steps = profile["ordered_steps"]
    if not isinstance(steps, list) or len(steps) != len(expected_steps):
        raise ContractRefusal("ordered_steps must declare the exact compiled telemetry graph")
    for step, expected in zip(steps, expected_steps):
        step = require_exact_keys(
            step,
            {"runtime_ref", "operation_id", "output_identity_field", "input_from", "occurrence_result_identity"},
            name="profile step",
        )
        if step != expected:
            raise ContractRefusal("profile ordered_steps differ from the fixed telemetry graph")
    if len({step["runtime_ref"] for step in steps}) != len(steps):
        raise ContractRefusal("profile contains duplicate runtime steps")

    if _string_list(profile["required_exchange_schemas"], "required_exchange_schemas", max_items=8) != expected_schemas:
        raise ContractRefusal("profile exchange schemas differ from the fixed telemetry profile")
    if _string_list(profile["required_checks"], "required_checks", max_items=32) != expected_checks:
        raise ContractRefusal("profile required checks differ from the fixed telemetry profile")
    if _string_list(profile["refusal_cases"], "refusal_cases", max_items=32) != expected_refusals:
        raise ContractRefusal("profile refusal cases differ from the fixed telemetry profile")
    limits = require_exact_keys(profile["limits"], {"max_session_bytes", "max_steps", "max_evidence"}, name="profile limits")
    if (not all(type(limits[key]) is int and limits[key] > 0 for key in limits)
            or limits != expected_limits):
        raise ContractRefusal("profile limits are unsupported")
    return profile


def runtime_projection(runtime: Any, *, role: str, profile: dict[str, Any]) -> dict[str, Any]:
    """Retain reproducibility-relevant runtime facts while excluding host paths."""
    if not isinstance(runtime, dict):
        raise ContractRefusal(f"runtime {role} must be an object")
    keys = set(runtime)
    if not BASE_RUNTIME_FIELDS <= keys <= BASE_RUNTIME_FIELDS | OPTIONAL_RUNTIME_FIELDS | {
        "repository_root", "python_executable"
    }:
        raise ContractRefusal(f"runtime {role} contains unsupported fields")
    missing = BASE_RUNTIME_FIELDS - keys
    if missing:
        raise ContractRefusal(f"runtime {role} is missing {', '.join(sorted(missing))}")
    requirement = profile["runtime_requirements"].get(role)
    if requirement is None:
        raise ContractRefusal(f"runtime {role} is not permitted by profile")
    else:
        for key in ("revision", "module", "source_root"):
            if runtime[key] != requirement[key]:
                raise ContractRefusal(f"runtime {role} does not match its profile pin: {key}")
    if runtime["schema"] != "ciw.subprocess-runtime.v1":
        raise ContractRefusal(f"runtime {role} has unsupported schema")
    if not isinstance(runtime["revision"], str) or not GIT_SHA_RE.fullmatch(runtime["revision"]):
        raise ContractRefusal(f"runtime {role} revision is not a full Git pin")
    if not isinstance(runtime["source_tree"], str) or not GIT_SHA_RE.fullmatch(runtime["source_tree"]):
        raise ContractRefusal(f"runtime {role} source_tree is not a full Git tree pin")
    if not isinstance(runtime["python_sha256"], str) or not SHA256_HEX_RE.fullmatch(runtime["python_sha256"]):
        raise ContractRefusal(f"runtime {role} python_sha256 is not a lowercase SHA256 hex value")
    if "source_sha256" in runtime and (not isinstance(runtime["source_sha256"], str)
                                        or not SHA256_HEX_RE.fullmatch(runtime["source_sha256"])):
        raise ContractRefusal(f"runtime {role} source_sha256 is not a lowercase SHA256 hex value")
    if not isinstance(runtime["dependencies"], dict):
        raise ContractRefusal(f"runtime {role} dependencies must be an object")
    projected = {key: deepcopy(runtime[key]) for key in BASE_RUNTIME_FIELDS | (keys & OPTIONAL_RUNTIME_FIELDS)}
    return projected


def manifest_digest(manifest: dict[str, Any]) -> str:
    return identity_digest(MANIFEST_SCHEMA, manifest, "manifest_id")


def build_manifest(profile: dict[str, Any], *, subject: dict[str, Any], subject_bytes: bytes,
                   evidence: list[dict[str, Any]], runtimes: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a host-path-free binding manifest after the native session is inspected."""
    profile = validate_profile(profile)
    if not isinstance(subject, dict) or subject.get("schema") != profile["subject_schema"]:
        raise ContractRefusal("subject schema differs from the harness profile")
    subject_ref = subject.get("bundle_digest")
    require_digest(subject_ref, field="subject bundle_digest")
    if not isinstance(evidence, list) or len(evidence) != 1:
        raise ContractRefusal("v1 manifest requires exactly one retained evidence record")
    if set(runtimes) != set(profile["required_runtime_roles"]):
        raise ContractRefusal("manifest runtime set does not match the telemetry profile")
    projected = {role: runtime_projection(runtime, role=role, profile=profile)
                 for role, runtime in sorted(runtimes.items())}
    graph = []
    for step in steps:
        graph.append({key: deepcopy(step[key]) for key in (
            "runtime_ref", "operation_id", "input_refs", "result_id", "numerical_result_id"
        )})
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "profile_id": profile["profile_id"],
        "profile_digest": profile_digest(profile),
        "subject_schema": profile["subject_schema"],
        "subject_ref": subject_ref,
        "subject_bytes_sha256": bytes_digest(subject_bytes),
        "evidence": deepcopy(evidence),
        "runtime_pins": projected,
        "operation_graph": graph,
        "claim_scope": CLAIM_SCOPE,
    }
    manifest["manifest_id"] = manifest_digest(manifest | {"manifest_id": ""})
    return manifest


def validate_manifest(manifest: Any, profile: dict[str, Any], *, subject_bytes: bytes | None = None) -> dict[str, Any]:
    profile = validate_profile(profile)
    manifest = require_exact_keys(
        manifest,
        {
            "schema", "manifest_id", "profile_id", "profile_digest", "subject_schema", "subject_ref",
            "subject_bytes_sha256", "evidence", "runtime_pins", "operation_graph", "claim_scope",
        },
        name="harness manifest",
    )
    if manifest["schema"] != MANIFEST_SCHEMA:
        raise ContractRefusal("unsupported harness manifest schema")
    if manifest["profile_id"] != profile["profile_id"] or manifest["profile_digest"] != profile_digest(profile):
        raise ContractRefusal("manifest profile binding mismatch")
    if manifest["subject_schema"] != profile["subject_schema"] or manifest["claim_scope"] != CLAIM_SCOPE:
        raise ContractRefusal("manifest subject or claim scope mismatch")
    require_digest(manifest["subject_ref"], field="subject_ref")
    require_digest(manifest["subject_bytes_sha256"], field="subject_bytes_sha256")
    if subject_bytes is not None and manifest["subject_bytes_sha256"] != bytes_digest(subject_bytes):
        raise ContractRefusal("manifest subject bytes differ from supplied session")
    if manifest["manifest_id"] != manifest_digest(manifest):
        raise ContractRefusal("manifest_id does not bind manifest content")
    if not isinstance(manifest["evidence"], list) or len(manifest["evidence"]) != 1:
        raise ContractRefusal("manifest evidence set is invalid")
    for evidence in manifest["evidence"]:
        require_exact_keys(evidence, {"artifact_ref", "sha256"}, name="manifest evidence")
        if evidence["artifact_ref"] != evidence["sha256"]:
            raise ContractRefusal("manifest evidence reference must bind its exact byte digest")
        require_digest(evidence["sha256"], field="manifest evidence sha256")
    expected_roles = set(profile["required_runtime_roles"])
    if set(manifest["runtime_pins"]) != expected_roles:
        raise ContractRefusal("manifest runtime roles do not match profile")
    for role, runtime in manifest["runtime_pins"].items():
        if "repository_root" in runtime or "python_executable" in runtime:
            raise ContractRefusal("manifest must not retain host executable paths")
        runtime_projection(runtime, role=role, profile=profile)
    if not isinstance(manifest["operation_graph"], list):
        raise ContractRefusal("manifest operation_graph must be a list")
    if len(manifest["operation_graph"]) != len(profile["ordered_steps"]):
        raise ContractRefusal("manifest operation graph length mismatch")
    for graph_step, profile_step in zip(manifest["operation_graph"], profile["ordered_steps"]):
        require_exact_keys(graph_step, {"runtime_ref", "operation_id", "input_refs", "result_id", "numerical_result_id"}, name="manifest graph step")
        if (graph_step["runtime_ref"], graph_step["operation_id"]) != (
            profile_step["runtime_ref"], profile_step["operation_id"]
        ):
            raise ContractRefusal("manifest operation graph differs from profile")
        if not isinstance(graph_step["input_refs"], list) or not graph_step["input_refs"]:
            raise ContractRefusal("manifest graph step lacks inputs")
        _nonempty(graph_step["result_id"], "manifest graph result_id")
        require_digest(graph_step["numerical_result_id"], field="manifest graph numerical_result_id")
    return manifest


def report_digest(report: dict[str, Any], *, field: str = "report_id") -> str:
    return identity_digest(report["schema"], report, field)


def build_report(*, profile: dict[str, Any], manifest: dict[str, Any], checks: list[dict[str, str]],
                 outcome: str, replay_status: str, subject_bytes_sha256: str) -> dict[str, Any]:
    """Create a non-admitting harness report with its own identity domain."""
    if outcome not in {"CONFORMANCE_PASSED", "CONTRACT_REFUSED", "REPLAY_FAILED", "REPLAY_PASSED"}:
        raise ContractRefusal("unsupported harness report outcome")
    if replay_status not in {"REPLAY_INDETERMINATE", "REPLAY_FAILED", "REPLAY_PASSED"}:
        raise ContractRefusal("unsupported replay status")
    report = {
        "schema": REPORT_SCHEMA,
        "profile_id": profile["profile_id"],
        "profile_digest": profile_digest(profile),
        "manifest_id": manifest["manifest_id"],
        "subject_ref": manifest["subject_ref"],
        "subject_bytes_sha256": subject_bytes_sha256,
        "checks": checks,
        "outcome": outcome,
        "replay_status": replay_status,
        "claim_scope": CLAIM_SCOPE,
        "authority_limits": deepcopy(AUTHORITY_LIMITS),
    }
    report["report_id"] = report_digest(report | {"report_id": ""})
    return report
