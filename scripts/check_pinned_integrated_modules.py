"""Execute a reviewed CIW wheel against native modules, then inspect fresh data."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from icrh.canonical import bounded_json
from icrh.integrated import compare_integrated_replay, inspect_integrated_session
from icrh.integrated_profiles import PINS, profile_spec
from icrh.spatial import inspect_spatial_view

CIW_REVISION = "e63505fbd1edaaf5a515506d27d0549f52aaf60e"


def inspect_fixtures(root):
    for kind in PINS:
        old = (root / kind / "original.json").read_bytes()
        new = (root / kind / "replay.json").read_bytes()
        result = compare_integrated_replay(profile_spec(kind), bounded_json(old), old, bounded_json(new), new)
        if result["replay_receipt"]["outcome"] != "REPLAY_PASSED":
            raise AssertionError("Native integration replay comparison failed: " + kind)
        print("PASS: independent " + kind + " bindings, narrow oracle and fresh replay")
    for name in ("held", "refused"):
        raw = (root / "bim-quantity" / (name + ".json")).read_bytes()
        value = bounded_json(raw)
        inspect_integrated_session(profile_spec("bim-quantity"), value, subject_bytes=raw)
        if value["steps"][0]["result"]["data"]["status"] != name:
            raise AssertionError("Missing native BIM held/refused evidence")
        print("PASS: native BIM " + name + " preserves prior state")
    raw = (root / "geographic-context/spatial-view.json").read_bytes()
    inspect_spatial_view(bounded_json(raw), subject_bytes=raw)
    print("PASS: geographic source/view binding; no numerical execution claimed")


def run(command, **kwargs):
    return subprocess.run(command, check=True, timeout=kwargs.pop("timeout", 300), **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures-dir", type=Path, help="Read-only inspection of supplied pairs; no provider execution")
    args = parser.parse_args()
    if args.fixtures_dir:
        print("Inspecting retained fixtures only; this invocation does not execute providers")
        inspect_fixtures(args.fixtures_dir)
        return
    if not isinstance(CIW_REVISION, str) or not re.fullmatch("[a-f0-9]{40}", CIW_REVISION):
        raise RuntimeError("Integrated gate requires its reviewed published CIW revision")
    with tempfile.TemporaryDirectory(prefix="icrh-integrated-") as directory:
        root = Path(directory)
        ciw = root / "ciw"
        run(["git", "clone", "--quiet", "--no-checkout", "https://github.com/giasonpooni/Computational-Instrumentation-Workbench.git", str(ciw)])
        run(["git", "-C", str(ciw), "checkout", "--quiet", "--detach", CIW_REVISION])
        if subprocess.check_output(["git", "-C", str(ciw), "rev-parse", "HEAD"]).decode().strip() != CIW_REVISION:
            raise AssertionError("CIW checkout differs from reviewed pin")
        environment = dict(os.environ)
        environment.pop("PYTHONPATH", None)
        run([sys.executable, str(ciw / "scripts/check_integrated_modules.py"), "--output-dir", str(root / "fixtures")], cwd=root, env=environment, timeout=1200)
        inspect_fixtures(root / "fixtures")


if __name__ == "__main__":
    main()
