"""Terminal-first CLI for explicit, read-only harness checks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from .canonical import ContractRefusal, MAX_JSON_BYTES, bounded_json, canonical
from .contracts import validate_profile
from .calibrated import compare_calibrated_replay, inspect_calibrated_session
from .calibrated_profile import PROFILE_ID as CALIBRATED_PROFILE_ID
from .identified import compare_identified_replay, inspect_identified_session
from .identified_profile import PROFILE_ID as IDENTIFIED_PROFILE_ID
from .window import compare_window_replay, inspect_window_session
from .window_profile import PROFILE_ID as WINDOW_PROFILE_ID
from .faults import apply_fault, validate_fault_scenario
from .scaffolds import scaffold_spec, validate_scaffold, workload_catalog
from .telemetry import compare_telemetry_replay, inspect_telemetry_session


def _read(path: str, *, max_bytes: int = MAX_JSON_BYTES) -> bytes:
    candidate = Path(path)
    if not candidate.is_file():
        raise ContractRefusal(f"expected a regular file: {candidate}")
    raw = candidate.read_bytes()
    if len(raw) > max_bytes:
        raise ContractRefusal(f"file exceeds {max_bytes} bytes: {candidate}")
    return raw


def _json(path: str) -> tuple[bytes, Any]:
    raw = _read(path)
    return raw, bounded_json(raw)


def _emit(value: Any) -> None:
    sys.stdout.buffer.write(canonical(value) + b"\n")


def _write(path: str, value: Any) -> None:
    target = Path(path)
    if target.exists():
        raise ContractRefusal(f"refusing to overwrite existing output: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(canonical(value) + b"\n")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="icrh", description="Read-only instrument conformance and replay harness")
    subparsers = parser.add_subparsers(dest="command", required=True)
    profile = subparsers.add_parser("validate-profile", help="validate a non-executable ICRH profile")
    profile.add_argument("--profile", required=True)

    subparsers.add_parser("catalog", help="list implemented profiles and explicitly unavailable scaffolds")
    scaffold = subparsers.add_parser("scaffold", help="inspect a non-executable workload specification")
    scaffold.add_argument("--id", required=True, dest="workload_id")
    scaffold_check = subparsers.add_parser("validate-scaffold", help="validate scaffold metadata, not instrument conformance")
    scaffold_check.add_argument("--spec", required=True)

    telemetry = subparsers.add_parser("telemetry", help="inspect or compare CIW telemetry sessions")
    telemetry_sub = telemetry.add_subparsers(dest="telemetry_command", required=True)
    inspect = telemetry_sub.add_parser("inspect", help="inspect retained content without executing CIW")
    inspect.add_argument("--profile", required=True)
    inspect.add_argument("--session", required=True)
    compare = telemetry_sub.add_parser("compare", help="compare an original and fresh CIW replay occurrence")
    compare.add_argument("--profile", required=True)
    compare.add_argument("--session", required=True)
    compare.add_argument("--replayed-session", required=True)

    workload = subparsers.add_parser("workbench", help="inspect declared schematic or numerical workload sessions")
    workload_sub = workload.add_subparsers(dest="workbench_command", required=True)
    for action in ("inspect", "compare"):
        operation = workload_sub.add_parser(action)
        operation.add_argument("--profile", required=True)
        operation.add_argument("--session", required=True)
        if action == "compare":
            operation.add_argument("--replayed-session", required=True)
    spatial = subparsers.add_parser("spatial-view", help="inspect a retained read-only geographic view without executing GSV")
    spatial.add_argument("--view", required=True)

    fault = subparsers.add_parser("fault", help="apply a named synthetic test fault")
    fault_sub = fault.add_subparsers(dest="fault_command", required=True)
    apply = fault_sub.add_parser("apply", help="write a faulted copy without executing a provider")
    apply.add_argument("--session", required=True)
    apply.add_argument("--scenario", required=True)
    apply.add_argument("--output", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "catalog":
            _emit(workload_catalog())
            return 0
        if args.command == "scaffold":
            _emit(scaffold_spec(args.workload_id))
            return 0
        if args.command == "validate-scaffold":
            _, specification = _json(args.spec)
            _emit({"status": "METADATA_VALID", "specification": validate_scaffold(specification), "conformance": "not_evaluated"})
            return 0
        if args.command == "validate-profile":
            _, profile = _json(args.profile)
            _emit({"status": "conformant", "profile": validate_profile(profile)})
            return 0
        if args.command == "spatial-view":
            from .spatial import inspect_spatial_view
            raw, value = _json(args.view)
            _emit(inspect_spatial_view(value, subject_bytes=raw))
            return 0
        if args.command == "workbench":
            from .declared import inspect_declared_session, compare_declared_replay
            from .integrated import inspect_integrated_session, compare_integrated_replay
            from .integrated_profiles import profiles as integrated_profiles
            from .stream import inspect_stream_session, compare_stream_replay
            from .stream_profiles import profiles as stream_profiles
            from .geodesic import inspect_geodesic_session, compare_geodesic_replay
            from .geodesic_profiles import profiles as geodesic_profiles
            _, profile = _json(args.profile)
            integrated = profile.get("profile_id") in integrated_profiles()
            stream = profile.get("profile_id") in stream_profiles()
            geodesic = profile.get("profile_id") in geodesic_profiles()
            inspect_session = inspect_geodesic_session if geodesic else inspect_stream_session if stream else inspect_integrated_session if integrated else inspect_declared_session
            compare_session = compare_geodesic_replay if geodesic else compare_stream_replay if stream else compare_integrated_replay if integrated else compare_declared_replay
            original_bytes, original = _json(args.session)
            if args.workbench_command == "inspect":
                _emit(inspect_session(profile, original, subject_bytes=original_bytes))
            else:
                replay_bytes, replay = _json(args.replayed_session)
                _emit(compare_session(profile, original, original_bytes, replay, replay_bytes))
            return 0
        if args.command == "telemetry":
            _, profile = _json(args.profile)
            profile = validate_profile(profile)
            source_bytes = _read(args.session, max_bytes=profile["limits"]["max_session_bytes"])
            session = bounded_json(source_bytes, max_bytes=profile["limits"]["max_session_bytes"])
            calibrated = profile["profile_id"] == CALIBRATED_PROFILE_ID
            identified = profile["profile_id"] == IDENTIFIED_PROFILE_ID
            window = profile["profile_id"] == WINDOW_PROFILE_ID
            if args.telemetry_command == "inspect":
                inspect = inspect_window_session if window else inspect_identified_session if identified else inspect_calibrated_session if calibrated else inspect_telemetry_session
                _emit(inspect(profile, session, subject_bytes=source_bytes))
                return 0
            replay_bytes = _read(args.replayed_session, max_bytes=profile["limits"]["max_session_bytes"])
            replayed = bounded_json(replay_bytes, max_bytes=profile["limits"]["max_session_bytes"])
            compare = compare_window_replay if window else compare_identified_replay if identified else compare_calibrated_replay if calibrated else compare_telemetry_replay
            comparison = compare(profile, session, source_bytes, replayed, replay_bytes)
            _emit(comparison)
            return 0 if comparison["replay_receipt"]["outcome"] == "REPLAY_PASSED" else 1
        if args.command == "fault" and args.fault_command == "apply":
            _, session = _json(args.session)
            _, scenario = _json(args.scenario)
            _write(args.output, apply_fault(session, validate_fault_scenario(scenario)))
            return 0
        raise ContractRefusal("unsupported command")
    except ContractRefusal as exc:
        print(json.dumps({"status": "refused", "error": str(exc)}, separators=(",", ":")), file=sys.stderr)
        return 2
    except (OSError, UnicodeError, ValueError) as exc:
        print(json.dumps({"status": "refused", "error": str(exc)}, separators=(",", ":")), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
