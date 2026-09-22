"""Execute reviewed CIW's native gate, then independently inspect fresh pairs."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from icrh.canonical import bounded_json
from icrh.declared import compare_declared_replay
from icrh.declared_profiles import PINS, profile_spec

CIW_REVISION = "f0305105479f0dbf089fc9c04e831bc5b00996a0"


def run(command, **kwargs):
    return subprocess.run(command, check=True, timeout=kwargs.pop("timeout", 300), **kwargs)


def inspect_fixtures(directory):
    for kind in PINS:
        original = (directory / kind / "original.json").read_bytes()
        replayed = (directory / kind / "replay.json").read_bytes()
        result = compare_declared_replay(profile_spec(kind), bounded_json(original), original, bounded_json(replayed), replayed)
        if result["replay_receipt"]["outcome"] != "REPLAY_PASSED":
            raise AssertionError("Independent declared workload comparison failed")
        print("PASS: independent " + kind + " conformance and fresh-occurrence comparison")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures-dir", type=Path, help="Inspect retained pairs without executing providers")
    args = parser.parse_args()
    if args.fixtures_dir:
        print("Inspecting retained fixtures; this invocation does not execute providers")
        inspect_fixtures(args.fixtures_dir)
        return
    with tempfile.TemporaryDirectory(prefix="icrh-declared-") as directory:
        root = Path(directory)
        ciw = root / "ciw"
        run(["git", "clone", "--quiet", "--no-checkout", "https://github.com/giasonpooni/Computational-Instrumentation-Workbench.git", str(ciw)])
        run(["git", "-C", str(ciw), "checkout", "--quiet", "--detach", CIW_REVISION])
        if subprocess.check_output(["git", "-C", str(ciw), "rev-parse", "HEAD"]).decode().strip() != CIW_REVISION:
            raise AssertionError("CIW checkout differs from reviewed pin")
        environment = dict(os.environ)
        environment.pop("PYTHONPATH", None)
        run([sys.executable, str(ciw / "scripts/check_declared_workloads.py"), "--output-dir", str(root / "fixtures")], cwd=root, env=environment, timeout=1200)
        inspect_fixtures(root / "fixtures")


if __name__ == "__main__": main()
