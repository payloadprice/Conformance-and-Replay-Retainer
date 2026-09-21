"""Execute a reviewed installed CIW wheel, then independently inspect its data.

The fixed source allowlist is owned by this program. Artifacts cannot name
executable code, runtime checkout paths or alternate provider revisions.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_pinned_telemetry import _checkout, _load_json, _run


CIW_REPOSITORY = "Computational-Instrumentation-Workbench"
CIW_REVISION = "e7e1cf8c78713ccc0305a1284390a8b350c0ac52"
PROVIDERS = {
    "fsrt": "Fluid-State-Reconstruction-Testbed",
    "tbrt": "Time-Base-Reconciliation-Runtime",
    "mcur": "Metrological-Calibration-Uncertainty-Runtime",
    "oit": "Observability-Identifiability-Testbed",
    "gsie": "Geometric-State-Inference-Engine",
    "cbsr": "Constraint-Based-State-Reconciliation",
    "fdir": "Fault-Detection-Isolation-Runtime",
    "set": "State-Estimation-Evaluation-Testbed",
    "sidt": "System-Identification-Dynamics-Testbed",
    "edspt": "Experiment-Design-Sensor-Placement-Testbed",
    "ywir": "Yield-Weighted-Inference-Runtime",
}


def main() -> int:
    if sys.version_info < (3, 12):
        raise RuntimeError("The YWIR provider requires Python 3.12 or newer")
    if not re.fullmatch("[0-9a-f]{40}", CIW_REVISION):
        raise RuntimeError("The trusted gate requires a reviewed immutable CIW revision")
    root = Path(__file__).resolve().parents[1]
    if sys.argv[1:] != ["--isolated-worker"]:
        if sys.argv[1:]:
            raise RuntimeError("No artifact-selected execution options are supported")
        with tempfile.TemporaryDirectory(prefix="icrh-design-installed-environment-") as directory:
            work = Path(directory)
            environment = work / "environment"
            _run([sys.executable, "-m", "venv", str(environment)])
            interpreter = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            inherited = dict(os.environ)
            inherited.pop("PYTHONPATH", None)
            subprocess.run([str(interpreter), "-I", str(Path(__file__).resolve()), "--isolated-worker"],
                           cwd=work, env=inherited, check=True, timeout=1700)
        return 0
    sys.path.insert(0, str(root / "src"))
    from icrh.canonical import canonical
    from icrh.identified import compare_identified_replay, inspect_identified_session
    from icrh.identified_profile import RUNTIME_REQUIREMENTS, profile_spec

    profile = profile_spec()
    if _load_json(root / "profiles/identified-budgeted-observation.v1.json") != profile:
        raise RuntimeError("Committed design profile differs from reviewed compiled requirements")
    with tempfile.TemporaryDirectory(prefix="icrh-identified-design-") as directory:
        stack = Path(directory)
        ciw_root = _checkout(stack, CIW_REPOSITORY, CIW_REVISION)
        pins = {**_load_json(ciw_root / "src/ciw/calibrated-observable-runtimes.json"),
                **_load_json(ciw_root / "src/ciw/identified-design-runtimes.json")}
        if set(pins) != set(RUNTIME_REQUIREMENTS) or any(
                any(pins[role][key] != value for key, value in required.items())
                for role, required in RUNTIME_REQUIREMENTS.items()):
            raise RuntimeError("CIW and ICRH disagree on the eleven reviewed provider pins")
        repositories = {role: _checkout(stack, repository, RUNTIME_REQUIREMENTS[role]["revision"])
                        for role, repository in PROVIDERS.items()}
        wheels = stack / "wheels"
        _run([sys.executable, "-m", "pip", "wheel", "--no-deps", str(ciw_root), "--wheel-dir", str(wheels)])
        wheel, = wheels.glob("*.whl")
        _run([sys.executable, "-m", "pip", "install", "--force-reinstall", str(wheel)])
        import ciw
        if Path(ciw.__file__).resolve().is_relative_to(ciw_root):
            raise RuntimeError("Trusted design gate must import the installed CIW wheel")
        from ciw import calibrated_observable
        from ciw.identified_design import create_session, replay_session

        upstream = calibrated_observable.create_session(
            (repositories["fsrt"] / "examples/calibrated_observable_two_reservoir.v1.json").read_bytes(),
            {role: repositories[role] for role in calibrated_observable.ROLES})
        source = (ciw_root / "examples/identified-design/source.json").read_bytes()
        original = create_session(source, upstream, repositories)
        replayed = replay_session(original, repositories)["session"]
        view = inspect_identified_session(profile, original, subject_bytes=canonical(original))
        compared = compare_identified_replay(profile, original, canonical(original), replayed, canonical(replayed))
        if view["report"]["outcome"] != "CONFORMANCE_PASSED" or compared["replay_receipt"]["outcome"] != "REPLAY_PASSED":
            raise RuntimeError("Pinned identified design conformance/replay failed")
        declared = json.loads(source)
        declared["token_admission"]["token_budget"] = 0
        closed = create_session(canonical(declared), upstream, repositories)
        closed_replay = replay_session(closed, repositories)["session"]
        closed_comparison = compare_identified_replay(profile, closed, canonical(closed), closed_replay, canonical(closed_replay))
        if closed["decision"]["token_admitted"] is not False or closed_comparison["replay_receipt"]["outcome"] != "REPLAY_PASSED":
            raise RuntimeError("Token budget closure did not remain replayable advice")
        refusal_cases = []
        for name in ("unknown-process-crosscovariance", "unknown-measurement-crosscovariance", "conflated-budget"):
            refused = json.loads(source)
            if name == "unknown-process-crosscovariance":
                refused["prediction"]["prior_process_crosscov_policy"] = "unknown"
            elif name == "unknown-measurement-crosscovariance":
                refused["design"]["candidates"][0]["prior_cross_covariance_policy"] = "unknown"
            else:
                refused["design"]["cost_unit"] = "inference_token"
            try:
                create_session(canonical(refused), upstream, repositories)
            except ValueError:
                refusal_cases.append(name)
            else:
                raise RuntimeError("Unsupported design source accepted: " + name)
        print(json.dumps({"status": "passed", "profile": profile["profile_id"], "ciw_revision": CIW_REVISION,
            "source_bundle_digest": original["bundle_digest"], "replay_id": compared["replay_receipt"]["replay_id"],
            "closed_token_replay_id": closed_comparison["replay_receipt"]["replay_id"], "refusals": refusal_cases}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
