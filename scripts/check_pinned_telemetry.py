"""Exercise the fixed CIW telemetry path against ICRH's telemetry profile.

This integration check deliberately binds source repositories and revisions in
reviewed code.  It does not accept a checkout, module name, command, or other
executable instruction from a profile or a retained session.
"""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile


CIW_REPOSITORY = "Computational-Instrumentation-Workbench"
CIW_REVISION = "eabb45d3255766d052938bd3033b1dc7027b3844"
PROVIDERS = {
    "ppda": "Provenance-Preserving-Data-Acquisition",
    "stfe": "Streaming-Telemetry-Feature-Extraction",
    "gsie": "Geometric-State-Inference-Engine",
    "set": "State-Estimation-Evaluation-Testbed",
}
PINNED_RUNTIME_REQUIREMENTS = {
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
GITHUB = "https://github.com/giasonpooni/"


def _run(arguments: list[str], *, timeout: int = 180) -> None:
    subprocess.run(arguments, check=True, timeout=timeout)


def _checkout(parent: Path, repository: str, revision: str) -> Path:
    path = parent / repository
    _run(["git", "clone", "--no-checkout", "--filter=blob:none", GITHUB + repository + ".git", str(path)])
    _run(["git", "-C", str(path), "-c", "core.autocrlf=false", "checkout", "--detach", revision])
    actual = subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
    if actual != revision:
        raise RuntimeError(f"{repository} did not resolve to its declared immutable revision")
    if subprocess.check_output(["git", "-C", str(path), "status", "--porcelain"], text=True):
        raise RuntimeError(f"{repository} checkout is not clean")
    return path


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _assert_ciw_and_profile_pins(ciw_root: Path, profile: dict) -> None:
    if profile.get("runtime_requirements") != PINNED_RUNTIME_REQUIREMENTS:
        raise RuntimeError("ICRH profile differs from this reviewed integration pin set")
    ciw_pins = _load_json(ciw_root / "src" / "ciw" / "telemetry-runtimes.json")
    for role in PROVIDERS:
        required = PINNED_RUNTIME_REQUIREMENTS[role]
        ciw = ciw_pins[role]
        for field in ("revision", "module", "source_root"):
            if ciw[field] != required[field]:
                raise RuntimeError(f"CIW and ICRH disagree on {role} {field}")


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "src"))
    from icrh.canonical import ContractRefusal, bounded_json, canonical
    from icrh.faults import apply_fault, validate_fault_scenario
    from icrh.telemetry import compare_telemetry_replay, inspect_telemetry_session

    profile = bounded_json((root / "profiles" / "telemetry-to-state.v1.json").read_bytes())
    with tempfile.TemporaryDirectory(prefix="icrh-pinned-telemetry-") as temporary:
        stack = Path(temporary)
        ciw_root = _checkout(stack, CIW_REPOSITORY, CIW_REVISION)
        _assert_ciw_and_profile_pins(ciw_root, profile)
        repositories = {
            role: _checkout(stack, repository, PINNED_RUNTIME_REQUIREMENTS[role]["revision"])
            for role, repository in PROVIDERS.items()
        }
        _run([sys.executable, "-m", "pip", "install", "--force-reinstall", str(ciw_root)])
        from ciw.telemetry import create_session, replay_session

        source = (ciw_root / "examples" / "telemetry" / "source.json").read_bytes()
        configuration = _load_json(ciw_root / "examples" / "telemetry" / "configuration.json")
        original = create_session(source, configuration, repositories)
        replayed = replay_session(original, repositories)["session"]
        original_bytes = canonical(original)
        replayed_bytes = canonical(replayed)

        inspection = inspect_telemetry_session(profile, original, subject_bytes=original_bytes)
        if inspection["report"]["outcome"] != "CONFORMANCE_PASSED":
            raise RuntimeError("ICRH static telemetry inspection did not pass")
        comparison = compare_telemetry_replay(
            profile, original, original_bytes, replayed, replayed_bytes
        )
        if comparison["replay_receipt"]["outcome"] != "REPLAY_PASSED":
            raise RuntimeError("ICRH did not accept the fresh pinned CIW replay")

        scenario = validate_fault_scenario(
            bounded_json((root / "fixtures" / "faults" / "runtime-pin-drift.v1.json").read_bytes())
        )
        faulted = apply_fault(deepcopy(original), scenario)
        try:
            inspect_telemetry_session(profile, faulted, subject_bytes=canonical(faulted))
        except ContractRefusal:
            pass
        else:
            raise RuntimeError("ICRH accepted a resealed runtime-pin drift fault")

        print(json.dumps({
            "status": "passed",
            "profile": profile["profile_id"],
            "source_bundle_digest": original["bundle_digest"],
            "replayed_bundle_digest": replayed["bundle_digest"],
            "replay_receipt": comparison["replay_receipt"]["replay_id"],
        }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
