"""Execute the reviewed installed CIW window and inspect fresh outputs with ICRH."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from icrh.canonical import bounded_json
from icrh.window import compare_window_replay
from icrh.window_profile import profile_spec

CIW_REVISION = "351248c2e8aeec47a46e92b47cdd2ca0d3422d8f"


def run(command, **kwargs):
    return subprocess.run(command, check=True, timeout=kwargs.pop("timeout", 300), **kwargs)


def inspect_fixtures(directory):
    old = (directory / "original.json").read_bytes()
    new = (directory / "replay.json").read_bytes()
    result = compare_window_replay(profile_spec(), bounded_json(old), old, bounded_json(new), new)
    if result["replay_receipt"]["outcome"] != "REPLAY_PASSED":
        raise AssertionError("Independent calibrated window comparison failed")
    print("PASS: independent calibrated-window conformance and fresh-occurrence comparison")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures-dir", type=Path, help="Inspect previously produced original/replay files without executing CIW")
    args = parser.parse_args()
    if args.fixtures_dir:
        print("Inspecting retained fixtures; this invocation does not execute providers")
        inspect_fixtures(args.fixtures_dir)
        return
    with tempfile.TemporaryDirectory(prefix="icrh-window-") as directory:
        root = Path(directory)
        ciw = root / "ciw"
        run(["git", "clone", "--quiet", "--no-checkout", "https://github.com/giasonpooni/Computational-Instrumentation-Workbench.git", str(ciw)])
        run(["git", "-C", str(ciw), "checkout", "--quiet", "--detach", CIW_REVISION])
        if subprocess.check_output(["git", "-C", str(ciw), "rev-parse", "HEAD"]).decode().strip() != CIW_REVISION:
            raise AssertionError("CIW checkout differs from the reviewed pin")
        environment = dict(os.environ)
        environment.pop("PYTHONPATH", None)
        run([sys.executable, str(ciw / "scripts/check_calibrated_window.py"), "--output-dir", str(root / "fixtures")],
            cwd=root, env=environment, timeout=1500)
        inspect_fixtures(root / "fixtures")


if __name__ == "__main__": main()
