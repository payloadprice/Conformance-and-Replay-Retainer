"""Inspect native CIW geometry pairs without importing or executing a provider."""
import argparse
from pathlib import Path

from icrh.canonical import bounded_json
from icrh.geodesic import compare_geodesic_replay
from icrh.geodesic_profiles import PINS, profile_spec


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures-dir", required=True, type=Path,
                        help="Contains <kind>/original.json and <kind>/replay.json from native CIW execution")
    args = parser.parse_args()
    cases = {kind: kind for kind in PINS}
    for name, kind in (("curved-zero", "curved-path-transfer"), ("curved-negative", "curved-path-transfer"),
                       ("flat-oblique", "flat-torus-reference")):
        if (args.fixtures_dir / name).is_dir(): cases[name] = kind
    for name, kind in cases.items():
        original = (args.fixtures_dir / name / "original.json").read_bytes()
        replay = (args.fixtures_dir / name / "replay.json").read_bytes()
        result = compare_geodesic_replay(profile_spec(kind), bounded_json(original), original, bounded_json(replay), replay)
        if result["replay_receipt"]["outcome"] != "REPLAY_PASSED":
            raise AssertionError("Independent geodesic comparison failed: " + kind)
        print("PASS: " + name + " independent oracle and supplied fresh-pair bindings; no provider execution")


if __name__ == "__main__":
    main()
