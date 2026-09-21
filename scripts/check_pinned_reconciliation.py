"""Exercise the reviewed CIW telemetry/CBSR path for all receipt outcomes.

Repository names, executable source roots and revisions are reviewed code. No
profile or retained artifact can select an executable. The integration executes
through CIW; ICRH only inspects retained sessions and compares fresh replays.
"""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

from check_pinned_telemetry import (
    CIW_REPOSITORY,
    CIW_REVISION,
    PINNED_RUNTIME_REQUIREMENTS as TELEMETRY_REQUIREMENTS,
    PROVIDERS as TELEMETRY_PROVIDERS,
    _checkout,
    _load_json,
    _run,
)


PROVIDERS = {
    **TELEMETRY_PROVIDERS,
    "cbsr": "Constraint-Based-State-Reconciliation",
}
PINNED_RUNTIME_REQUIREMENTS = {
    **TELEMETRY_REQUIREMENTS,
    "cbsr": {
        "revision": "b543969cb80a69a5df1274eee10d22549bcea773",
        "module": "cbsr",
        "source_root": "src",
    },
}
CASES = ("accepted", "held", "refused")


def _assert_ciw_and_profile_pins(ciw_root: Path, profile: dict) -> None:
    if profile.get("profile_id") != "icrh.telemetry-reconciled.v1":
        raise RuntimeError("This reviewed integration requires the reconciled profile")
    if profile.get("runtime_requirements") != PINNED_RUNTIME_REQUIREMENTS:
        raise RuntimeError("ICRH profile differs from this reviewed integration pin set")
    ciw_pins = _load_json(ciw_root / "src" / "ciw" / "telemetry-runtimes.json")
    for role in PROVIDERS:
        required = PINNED_RUNTIME_REQUIREMENTS[role]
        for field in ("revision", "module", "source_root"):
            if ciw_pins[role][field] != required[field]:
                raise RuntimeError(f"CIW and ICRH disagree on {role} {field}")


def _configuration(ciw_root: Path, status: str) -> dict:
    if status not in CASES:
        raise ValueError("Unsupported reviewed reconciliation case")
    configuration = _load_json(ciw_root / "examples" / "telemetry" / "configuration.json")
    configuration["cbsr"] = {
        "state_labels": ["synthetic-state"],
        "state_units": ["m"],
        "frame_ref": "stfe-feature:frame:synthetic",
        "crosscov_policy": "declared",
        "constraints": {
            "constraint_id": "synthetic:fixed-state-two" if status != "refused" else "synthetic:infeasible-zero-row",
            "coefficients": [[0.0]] if status == "refused" else [[1.0]],
            "rhs": [1.0] if status == "refused" else [2.0],
            "row_units": ["m"],
            "coefficient_policy": "declared_exact",
        },
        "max_normalized_residual": 0.001 if status == "held" else 10.0,
    }
    return configuration


def _create_cases(ciw_root: Path, repositories: dict[str, Path]):
    """Generate real, unmodified CIW occurrences, including SET verification."""
    from ciw.telemetry import create_session, replay_session

    source = (ciw_root / "examples" / "telemetry" / "source.json").read_bytes()
    for status in CASES:
        original = create_session(source, _configuration(ciw_root, status), repositories)
        replay = replay_session(original, repositories)
        if replay["replay_receipt"]["numerical_match"] is not True:
            raise RuntimeError(f"CIW did not reproduce the {status} case")
        replayed = replay["session"]
        for session in (original, replayed):
            receipt = session["steps"][3]["result"]
            if receipt["status"] != status or session["verification"]["outcome"] != "passed":
                raise RuntimeError(f"The {status} case did not retain its intended native outcome")
            if status == "accepted":
                if receipt["reconciled"] != {"estimate": [2.0], "covariance": [[0.0]]}:
                    raise RuntimeError("Accepted scalar fixture did not reconcile to its declared law")
            elif receipt["reconciled"] is not None or receipt["output_state_id"] is not None:
                raise RuntimeError(f"The {status} receipt incorrectly produced a reconciled state")
        yield status, original, replayed


def _resealed_unbound_source(session: dict) -> dict:
    """Test-only attacker mutation: reseal content, never recompute the science.

    This changes the CBSR source claim, then reseals the native receipt, CIW
    wrapper and retained SET claim. A digest-only inspector could accept those
    seals; conformance must still refuse the broken GSIE-to-CBSR source edge.
    It is never used to generate or edit the checked-in successful fixtures.
    """
    from icrh.canonical import content_digest, identity_digest

    changed = deepcopy(session)
    step = changed["steps"][3]
    step["request"]["source_result_digest"] = "sha256:" + "0" * 64
    result = step["result"]
    result["request"] = deepcopy(step["request"])
    native_digest = lambda value: sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        allow_nan=False).encode("utf-8")).hexdigest()
    result["request_digest"] = native_digest(result["request"])
    result["result_id"] = "sha256:" + native_digest({
        key: value for key, value in result.items() if key != "result_id"
    })
    step["request_sha256"] = content_digest(step["request"])
    step["result_id"] = result["result_id"]
    step["result_sha256"] = content_digest(result)
    changed["bundle_digest"] = content_digest({
        key: value for key, value in changed.items()
        if key not in {"bundle_digest", "verification", "replay_receipts"}
    })
    verification = changed["verification"]
    verification["subject_ref"] = changed["bundle_digest"]
    verification["binding"]["bundle_digest"] = changed["bundle_digest"]
    verification["binding"]["operation_pins"] = [
        {
            "operation_id": current["operation_id"],
            "runtime_ref": current["runtime_ref"],
            "runtime_digest": content_digest(changed["runtimes"][current["runtime_ref"]]),
            "request_digest": current["request_sha256"],
        }
        for current in changed["steps"]
    ]
    verification["verification_id"] = identity_digest(
        verification["schema"], verification, "verification_id"
    )
    return changed


def _inspect_cases(profile: dict, cases) -> list[dict]:
    from icrh.canonical import ContractRefusal, canonical
    from icrh.telemetry import compare_telemetry_replay, inspect_telemetry_session

    summaries = []
    for status, original, replayed in cases:
        for session in (original, replayed):
            inspection = inspect_telemetry_session(profile, session, subject_bytes=canonical(session))
            if inspection["report"]["outcome"] != "CONFORMANCE_PASSED":
                raise RuntimeError(f"ICRH static inspection did not pass for {status}")
        comparison = compare_telemetry_replay(
            profile, original, canonical(original), replayed, canonical(replayed)
        )
        if comparison["replay_receipt"]["outcome"] != "REPLAY_PASSED":
            raise RuntimeError(f"ICRH did not accept the fresh pinned {status} replay")
        faulted = _resealed_unbound_source(original)
        try:
            inspect_telemetry_session(profile, faulted, subject_bytes=canonical(faulted))
        except ContractRefusal as exc:
            if "CBSR request differs from its retained GSIE candidate" not in str(exc):
                raise RuntimeError("The source fault did not reach the intended cross-instrument binding check") from exc
        else:
            raise RuntimeError(f"ICRH accepted a fully resealed unbound CBSR source in {status}")
        detached = deepcopy(replayed)
        detached["verification"] = deepcopy(original["verification"])
        try:
            inspect_telemetry_session(profile, detached, subject_bytes=canonical(detached))
        except ContractRefusal:
            pass
        else:
            raise RuntimeError(f"ICRH accepted detached verification in {status}")
        summaries.append({
            "native_status": status,
            "source_bundle_digest": original["bundle_digest"],
            "replayed_bundle_digest": replayed["bundle_digest"],
            "replay_receipt": comparison["replay_receipt"]["replay_id"],
            "resealed_source_binding_fault": "refused",
            "detached_verification_fault": "refused",
        })
    return summaries


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "src"))
    from icrh.canonical import bounded_json
    from icrh.contracts import validate_profile

    profile = validate_profile(bounded_json(
        (root / "profiles" / "telemetry-reconciled.v1.json").read_bytes()
    ))
    with tempfile.TemporaryDirectory(prefix="icrh-pinned-reconciliation-") as temporary:
        stack = Path(temporary)
        ciw_root = _checkout(stack, CIW_REPOSITORY, CIW_REVISION)
        # Check the reviewed profile and CIW manifest before any provider checkout.
        _assert_ciw_and_profile_pins(ciw_root, profile)
        repositories = {
            role: _checkout(stack, repository, PINNED_RUNTIME_REQUIREMENTS[role]["revision"])
            for role, repository in PROVIDERS.items()
        }
        _run([sys.executable, "-m", "pip", "install", "--force-reinstall", str(ciw_root)])
        summaries = _inspect_cases(profile, _create_cases(ciw_root, repositories))
        print(json.dumps({
            "status": "passed", "profile": profile["profile_id"], "cases": summaries,
        }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
