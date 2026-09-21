"""Execute reviewed CIW process sources, then inspect their retained artifacts.

The program owns the checkout allowlist. Neither a saved session nor a profile
can choose executable code. ICRH itself remains a read-only comparator.
"""

from __future__ import annotations

import json
import base64
from pathlib import Path
import sys
import tempfile

from check_pinned_telemetry import _checkout, _load_json, _run


CIW_REPOSITORY = "Computational-Instrumentation-Workbench"
CIW_REVISION = "cb8ece17dc83aeb5d37423f578edef77847a31a8"
PROVIDERS = {
    "fsrt": "Fluid-State-Reconstruction-Testbed",
    "tbrt": "Time-Base-Reconciliation-Runtime",
    "mcur": "Metrological-Calibration-Uncertainty-Runtime",
    "oit": "Observability-Identifiability-Testbed",
    "gsie": "Geometric-State-Inference-Engine",
    "cbsr": "Constraint-Based-State-Reconciliation",
    "fdir": "Fault-Detection-Isolation-Runtime",
    "set": "State-Estimation-Evaluation-Testbed",
}
REFUSAL_CODES = {
    "unknown-calibration-crosscovariance": "CALIBRATED_MCUR_REFUSED",
    "unknown-combined-crosscovariance": "CALIBRATED_MCUR_REFUSED",
    "missing-synchronization-evidence": "CALIBRATED_FSRT_REFUSED",
    "wrong-source-clock-frame": "CALIBRATED_FSRT_REFUSED",
    "lossy-clock-scalar": "CALIBRATED_TBRT_REFUSED",
    "expired-calibration": "CALIBRATED_MCUR_REFUSED",
    "ill-conditioned-model": "CALIBRATED_GSIE_REFUSED",
    "unobservable-model": "CALIBRATED_GSIE_REFUSED",
    "unresolved-conditioning": "CALIBRATED_GSIE_REFUSED",
    "contradictory-zero-residual-crosscovariance": "CALIBRATED_FDIR_REFUSED",
}


def _refusal_cases(root: Path, repositories: dict) -> list[dict]:
    from ciw.adapters.protocol import AdapterRefusal
    from ciw.calibrated_observable import create_session
    from icrh.canonical import bounded_json, bytes_digest

    summary = []
    for case_id, code in REFUSAL_CODES.items():
        record = bounded_json((root / f"fixtures/calibrated-observable/{case_id}.refusal.v1.json").read_bytes())
        raw = base64.b64decode(record["source_bytes_b64"], validate=True)
        if (record["case_id"] != case_id or record["source_sha256"] != bytes_digest(raw)
                or record["expected_refusal_code"] != code or record["observed_refusal_code"] != code
                or record["claim_scope"] != "recorded-executor-refusal-only"):
            raise RuntimeError(f"Refusal fixture differs from reviewed case {case_id}")
        try:
            create_session(raw, repositories)
        except AdapterRefusal as exc:
            if exc.code != code:
                raise RuntimeError(f"Refusal occurred in the wrong operation for {case_id}: {exc.code}") from exc
        else:
            raise RuntimeError(f"Unsupported input was accepted for {case_id}")
        summary.append({"case_id": case_id, "observed_refusal_code": code})
    return summary


def _assert_pins(ciw_root: Path, profile: dict) -> None:
    from icrh.calibrated_profile import PROFILE_ID, RUNTIME_REQUIREMENTS

    if profile["profile_id"] != PROFILE_ID or profile["runtime_requirements"] != RUNTIME_REQUIREMENTS:
        raise RuntimeError("This gate only executes the reviewed calibrated observable profile")
    ciw = _load_json(ciw_root / "src/ciw/calibrated-observable-runtimes.json")
    for role, requirements in RUNTIME_REQUIREMENTS.items():
        if any(ciw[role][field] != value for field, value in requirements.items()):
            raise RuntimeError(f"CIW and ICRH disagree on the reviewed {role} pin")


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "src"))
    from icrh.calibrated_profile import RUNTIME_REQUIREMENTS
    from icrh.calibrated import compare_calibrated_replay, inspect_calibrated_session
    from icrh.canonical import canonical
    from icrh.contracts import validate_profile

    profile = validate_profile(_load_json(root / "profiles/calibrated-observable-telemetry.v1.json"))
    with tempfile.TemporaryDirectory(prefix="icrh-calibrated-observable-") as directory:
        stack = Path(directory)
        ciw_root = _checkout(stack, CIW_REPOSITORY, CIW_REVISION)
        _assert_pins(ciw_root, profile)
        repositories = {role: _checkout(stack, name, RUNTIME_REQUIREMENTS[role]["revision"])
                        for role, name in PROVIDERS.items()}
        _run([sys.executable, "-m", "pip", "install", "--force-reinstall", str(ciw_root)])
        from ciw.calibrated_observable import create_session, replay_session

        source = (repositories["fsrt"] / "examples/calibrated_observable_two_reservoir.v1.json").read_bytes()
        original = create_session(source, repositories)
        replayed = replay_session(original, repositories)["session"]
        view = inspect_calibrated_session(profile, original, subject_bytes=canonical(original))
        compared = compare_calibrated_replay(profile, original, canonical(original), replayed, canonical(replayed))
        if view["report"]["outcome"] != "CONFORMANCE_PASSED" or compared["replay_receipt"]["outcome"] != "REPLAY_PASSED":
            raise RuntimeError("Calibrated observable conformance/replay failed")
        ambiguous = json.loads(source)
        ambiguous["configuration"]["fdir"]["cross_covariance_policy"] = "unknown"
        ambiguity = create_session(canonical(ambiguous), repositories)
        ambiguity_replay = replay_session(ambiguity, repositories)["session"]
        ambiguity_comparison = compare_calibrated_replay(
            profile, ambiguity, canonical(ambiguity), ambiguity_replay, canonical(ambiguity_replay))
        if (ambiguity_comparison["replay_receipt"]["outcome"] != "REPLAY_PASSED"
                or ambiguity["steps"][-1]["result"]["data"]["isolability"]["isolated_fault"] is not None):
            raise RuntimeError("Unknown dependence failed to retain replayable ambiguity")
        refusals = _refusal_cases(root, repositories)
        print(json.dumps({"status": "passed", "profile": profile["profile_id"],
                          "source_bundle_digest": original["bundle_digest"],
                          "replayed_bundle_digest": replayed["bundle_digest"],
                          "replay_receipt": compared["replay_receipt"]["replay_id"],
                          "ambiguity_replay": ambiguity_comparison["replay_receipt"]["replay_id"],
                          "refusals": refusals}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
