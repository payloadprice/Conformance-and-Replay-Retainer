"""Execute a reviewed installed CIW acquisition/stream gate and inspect fresh data."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from icrh.canonical import bounded_json
from icrh.stream import compare_stream_replay, inspect_stream_session
from icrh.stream_profiles import KINDS, profile_spec

# Updated only after the corresponding CIW code is reviewed and published.
CIW_REVISION = "6c5ed7c827c9fde5ab41b1dc3faae63de8e6d54b"


def inspect_fixtures(root):
    for kind in KINDS:
        old = (root / kind / "original.json").read_bytes()
        new = (root / kind / "replay.json").read_bytes()
        report = compare_stream_replay(profile_spec(kind), bounded_json(old), old, bounded_json(new), new)
        if report["replay_receipt"]["outcome"] != "REPLAY_PASSED":
            raise AssertionError("Acquired stream replay failed: " + kind)
        print("PASS: independent " + kind + " lineage, bounded numerical checks and fresh replay")
    for path in sorted((root / KINDS[0]).glob("original-*.json")):
        raw = path.read_bytes()
        inspect_stream_session(profile_spec(KINDS[0]), bounded_json(raw), subject_bytes=raw)
    raw = (root / "residual-monitor/held.json").read_bytes()
    held = bounded_json(raw)
    inspect_stream_session(profile_spec("residual-monitor"), held, subject_bytes=raw)
    rows = held["steps"][0]["result"]["data"]["rows"]
    if not rows or any(row["interpretation"]["observability_gate"] != "held" or row["cusum"] is not None
                       or row["monitor_state_before"] != row["monitor_state_after"] for row in rows):
        raise AssertionError("Missing native OIT-held state-preserving recurrence evidence")
    print("PASS: OIT-held rows preserve CUSUM state and block informative drift claims")


def run(command, **kwargs):
    return subprocess.run(command, check=True, timeout=kwargs.pop("timeout", 300), **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures-dir", type=Path, help="Read-only supplied artifact inspection; no provider execution")
    args = parser.parse_args()
    if args.fixtures_dir:
        print("Inspecting retained fixtures only; providers are not executed by this invocation")
        inspect_fixtures(args.fixtures_dir)
        return
    if not re.fullmatch("[a-f0-9]{40}", CIW_REVISION):
        raise RuntimeError("Acquired stream gate requires a reviewed published CIW revision")
    with tempfile.TemporaryDirectory(prefix="icrh-acquired-stream-") as directory:
        root = Path(directory)
        ciw = root / "ciw"
        run(["git", "clone", "--quiet", "--no-checkout", "https://github.com/giasonpooni/Computational-Instrumentation-Workbench.git", str(ciw)])
        run(["git", "-C", str(ciw), "checkout", "--quiet", "--detach", CIW_REVISION])
        if subprocess.check_output(["git", "-C", str(ciw), "rev-parse", "HEAD"]).decode().strip() != CIW_REVISION:
            raise AssertionError("CIW checkout differs from reviewed pin")
        environment = dict(os.environ)
        environment.pop("PYTHONPATH", None)
        run([sys.executable, str(ciw / "scripts/check_acquired_stream.py"), "--output-dir", str(root / "fixtures")], cwd=root, env=environment, timeout=1200)
        inspect_fixtures(root / "fixtures")


if __name__ == "__main__":
    main()
