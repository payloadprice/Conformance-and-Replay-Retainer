"""Read-only conformance and fresh replay comparison for connected stream workflows."""
from copy import deepcopy

from .canonical import ContractRefusal, bounded_json, canonical
from .contracts import validate_profile
from .declared import _AUTHORITY, _equal, _hash, _require
from .stream_profiles import profiles
from . import acquired_stream, residual_stream


def inspect_stream_session(profile, session, *, subject_bytes=None):
    try:
        validate_profile(profile)
        _require(profile["profile_id"] in profiles(), "requires a compiled stream profile")
        _require(len(canonical(session)) <= profile["limits"]["max_session_bytes"], "stream profile byte budget exceeded")
        if subject_bytes is not None:
            _require(_equal(bounded_json(subject_bytes, max_bytes=profile["limits"]["max_session_bytes"]), session), "transport bytes differ from inspected stream")
        acquired = profile["profile_id"] == "icrh.acquired-calibrated-window.v1"
        if acquired: acquired_stream.inspect(session)
        else: residual_stream.inspect(profile, session)
        return {"schema": "icrh.stream-workload-report.v1", "status": "CONFORMANT", "profile_id": profile["profile_id"],
            "subject_ref": session["bundle_digest"], "subject_bytes_sha256": _hash(subject_bytes) if subject_bytes is not None else None,
            "behavior_check": "retained_ppda_mapping_and_unchanged_native_window" if acquired else "scalar_observability_residual_and_cusum_relations",
            "numerical_replay": "not_performed_by_inspection",
            "replay_source_binding": "requires_original_bundle" if session.get("replay_receipts") else "not_applicable",
            "authority": deepcopy(_AUTHORITY)}
    except (KeyError, TypeError, ValueError, IndexError, OverflowError, ZeroDivisionError, RecursionError, AttributeError) as exc:
        raise ContractRefusal(str(exc)) from exc


def compare_stream_replay(profile, original, original_bytes, replayed, replayed_bytes):
    try:
        inspect_stream_session(profile, original, subject_bytes=original_bytes)
        inspect_stream_session(profile, replayed, subject_bytes=replayed_bytes)
        if profile["profile_id"] == "icrh.acquired-calibrated-window.v1": acquired_stream.compare(original, replayed)
        else: residual_stream.compare(profile, original, replayed)
        return {"schema": "icrh.stream-workload-comparison.v1", "profile_id": profile["profile_id"],
            "replay_receipt": {"outcome": "REPLAY_PASSED", "source_ref": original["bundle_digest"], "replayed_ref": replayed["bundle_digest"]},
            "authority": deepcopy(_AUTHORITY)}
    except (KeyError, TypeError, ValueError, IndexError, OverflowError, ZeroDivisionError, RecursionError, AttributeError) as exc:
        raise ContractRefusal(str(exc)) from exc
