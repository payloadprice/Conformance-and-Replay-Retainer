"""Run CBSR's four reviewed FSRT/GTE comparisons from immutable source trees.

The scientific assertions remain in the pinned CBSR test file. This runner owns
checkout verification, a disposable test environment, and no-skip result checks.
No retained artifact selects a repository, module, test, command, or path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import venv
import xml.etree.ElementTree as ET


CBSR_REPOSITORY = "giasonpooni/Constraint-Based-State-Reconciliation"
CBSR_REVISION = "b543969cb80a69a5df1274eee10d22549bcea773"
CBSR_FILES = {
    "validation/cross-instrument-pins.json": "e50ff3299091bc667cb350636832073bbb3504b2d4d818cc71ab4ca74f813336",
    "tests/test_cross_instrument.py": "0caa240b187e7487f68e0a2660594bf39ad4acf8c12c4d0740c9864cb3ef1a14",
    "examples/affine_exact.json": "0e6aded4e77631b9216ed7c0913b1aeb3d4b3244cd954955b7699a1916131492",
    "src/cbsr/__init__.py": "5c2ef2a43aa28abf88a9ba6a28e9e440fec25500168e4b19cfb3baa5f510f66d",
    "src/cbsr/affine.py": "f7e0340f8df2340e576813c817e12136c102fa2d81eff85b98b8810e0e8c89dd",
}
PROVIDERS = {
    "fsrt": {
        "repository": "giasonpooni/Fluid-State-Reconstruction-Testbed",
        "commit": "56a2bea58ad2657e5aacf0181fe2d0b982b09f3b",
        "files": {
            "tests/test_lcm.py": "3a91ebec17a9462bc9ecc462820c43ddd4bacec42150611fb1d957562bf5a82e",
            "tests/test_camera_fusion.py": "f607bb53c16dac96223de2815c957124b1bc64338246cef8e87fb886f3e9f1ea",
            "src/set_lcm/lcm/__init__.py": "c0ee20a761d50caf1d1cfc92f9b04d6a2f05e8ae034572b365d50b1644eecaf9",
            "src/set_lcm/camera_fusion.py": "d7b1bd4fc64abbc00bf141a05564a3b2cd40b42e559578287e0d55352bf6d9f5",
        },
        "scope": "Declared-exact mass balance and camera/gauge common-level constraint. No claim about uncertain coefficients or FSRT full-suite status.",
    },
    "gte": {
        "repository": "giasonpooni/Geometric-Telemetry-Engine",
        "commit": "2caabae87e467c61904df376271e6b50e36008eb",
        "files": {
            "tests/test_geometry.py": "6ca5be80a733e3e4d96362eb4180e75f6e86a9634ff6b4d7b14ece3e03e951ef",
            "examples/circle.json": "28158c48d5fabb369dd4dbd9b311f07fb25309f83c41e1d330786b9e4e3dc13f",
            "src/geodesic_telemetry/geometry.py": "c741388725e34945d1ac798d310a0e7bb7a0bf5f5aefbc8b76e34f707bb13173",
        },
        "scope": "Declared affine tangent law and Jacobian at an on-circle basepoint. A tangent line is explicitly not the global nonlinear circle law.",
    },
}
EXPECTED_CASES = frozenset({
    "test_fsrt_pinned_mass_balance_projects_same_declared_exact_system",
    "test_fsrt_pinned_camera_gauge_fusion_matches_declared_common_level_constraint",
    "test_gte_pinned_fixture_tangent_at_basepoint_has_same_covariance_projection",
    "test_affine_tangent_is_not_silently_promoted_to_global_circle_projection",
})
# Test dependencies only; scientific provider packages are not pip-installed.
TEST_REQUIREMENTS = ("numpy==2.4.3", "pytest==9.1.1")


def _run(arguments: list[str], *, cwd: Path | None = None,
         env: dict[str, str] | None = None, timeout: int = 240) -> None:
    subprocess.run(arguments, cwd=cwd, env=env, check=True, timeout=timeout)


def _verify_checkout(path: Path, revision: str) -> None:
    actual = subprocess.check_output(
        ["git", "-C", str(path), "rev-parse", "HEAD"], text=True, timeout=30
    ).strip()
    if actual != revision:
        raise RuntimeError(f"{path.name}: source revision differs from the reviewed pin")
    dirty = subprocess.check_output(
        ["git", "-C", str(path), "status", "--porcelain", "--untracked-files=all"],
        text=True, timeout=30,
    )
    if dirty:
        raise RuntimeError(f"{path.name}: checkout is not clean")


def _checkout(parent: Path, repository: str, revision: str,
              source_root: Path | None) -> Path:
    name = repository.split("/")[1]
    location = "https://github.com/" + repository + ".git"
    if source_root is not None:
        source = source_root / name
        _verify_checkout(source, revision)
        location = str(source)
    path = parent / name
    _run(["git", "clone", "--no-checkout", "--no-hardlinks", location, str(path)])
    _run(["git", "-C", str(path), "-c", "core.autocrlf=false", "checkout", "--detach", revision])
    _verify_checkout(path, revision)
    return path


def _verify_files(path: Path, expected: dict[str, str]) -> None:
    for relative, digest in expected.items():
        actual = hashlib.sha256((path / relative).read_bytes()).hexdigest()
        if actual != digest:
            raise RuntimeError(f"{path.name}: cited file hash differs: {relative}")


def _assert_manifest(manifest: object) -> None:
    expected = {"schema": "cbsr.cross-instrument-pins.v1", **PROVIDERS}
    if manifest != expected:
        raise RuntimeError("CBSR manifest differs from the reviewed cross-instrument pin set")


def _test_environment(fsrt: Path, gte: Path) -> dict[str, str]:
    # Keep ordinary configured process/network credentials, but do not inherit
    # Python import hooks, pytest selection, or artifact/provider overrides.
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("PYTHON", "PYTEST", "CBSR_"))
           and key != "VIRTUAL_ENV"}
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", CBSR_FSRT_REPO=str(fsrt),
               CBSR_GTE_REPO=str(gte))
    return env


def _pytest_arguments(python: Path, cbsr: Path, report: Path) -> list[str]:
    return [str(python), "-I", "-B", "-m", "pytest", "-q", "-o", "addopts=",
            "-p", "no:cacheprovider", "--import-mode=importlib",
            "--confcutdir", str(cbsr), "--junitxml", str(report),
            str(cbsr / "tests/test_cross_instrument.py")]


def _verify_report(report: Path) -> list[str]:
    root = ET.parse(report).getroot()
    cases = root.findall(".//testcase")
    names = [case.get("name") for case in cases]
    if len(names) != len(EXPECTED_CASES) or set(names) != EXPECTED_CASES:
        raise RuntimeError("Cross-instrument report does not contain exactly the four reviewed cases")
    for tag in ("skipped", "failure", "error"):
        if root.find(".//" + tag) is not None:
            raise RuntimeError(f"Cross-instrument report contains a {tag}")
    return sorted(names)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-root", type=Path,
        help="Optional local mirror directory containing the three fixed repository names; exact clean pins required.",
    )
    arguments = parser.parse_args(argv)
    if sys.version_info < (3, 12):
        parser.error("The reviewed FSRT source declares Python >=3.12")
    source_root = arguments.source_root.resolve() if arguments.source_root else None
    try:
        with tempfile.TemporaryDirectory(prefix="icrh-cross-instrument-") as temporary:
            stack = Path(temporary)
            cbsr = _checkout(stack, CBSR_REPOSITORY, CBSR_REVISION, source_root)
            _verify_files(cbsr, CBSR_FILES)
            _assert_manifest(json.loads((cbsr / "validation/cross-instrument-pins.json").read_text()))
            providers = {}
            for role, pin in PROVIDERS.items():
                path = _checkout(stack, pin["repository"], pin["commit"], source_root)
                _verify_files(path, pin["files"])
                providers[role] = path

            environment = stack / "test-environment"
            venv.EnvBuilder(with_pip=True).create(environment)
            python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            env = _test_environment(providers["fsrt"], providers["gte"])
            _run([str(python), "-I", "-m", "pip", "--isolated", "install",
                  "--disable-pip-version-check", "--only-binary=:all:", *TEST_REQUIREMENTS], env=env)
            report = stack / "cross-instrument-results.xml"
            _run(_pytest_arguments(python, cbsr, report), cwd=cbsr, env=env)
            cases = _verify_report(report)
            _verify_checkout(cbsr, CBSR_REVISION)
            _verify_files(cbsr, CBSR_FILES)
            for role, pin in PROVIDERS.items():
                _verify_checkout(providers[role], pin["commit"])
                _verify_files(providers[role], pin["files"])
            print(json.dumps({
                "status": "passed", "check": "pinned-cbsr-fsrt-gte-cross-cases.v1",
                "cbsr_revision": CBSR_REVISION,
                "provider_revisions": {role: pin["commit"] for role, pin in PROVIDERS.items()},
                "test_requirements": TEST_REQUIREMENTS, "tests_passed": len(cases),
                "cases": cases, "ciw_replay_claim": False, "esm_admission_claim": False,
            }, sort_keys=True))
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, ET.ParseError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
