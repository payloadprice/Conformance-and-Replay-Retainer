from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest

from icrh.canonical import bounded_json, content_digest, identity_digest


ROOT = Path(__file__).resolve().parents[1]


def load_json(relative: str):
    return bounded_json((ROOT / relative).read_bytes())


def reseal_bundle(session: dict) -> None:
    session["bundle_digest"] = content_digest({
        key: value for key, value in session.items() if key not in {"bundle_digest", "verification", "replay_receipts"}
    })


def reseal_verification(session: dict) -> None:
    verification = session["verification"]
    verification["subject_ref"] = session["bundle_digest"]
    verification["binding"]["bundle_digest"] = session["bundle_digest"]
    verification["binding"]["operation_pins"] = [
        {
            "operation_id": step["operation_id"],
            "runtime_ref": step["runtime_ref"],
            "runtime_digest": content_digest(session["runtimes"][step["runtime_ref"]]),
            "request_digest": step["request_sha256"],
        }
        for step in session["steps"]
    ]
    verification["binding"]["numerical_result_ids"] = {
        step["execution_id"]: step["numerical_result_id"] for step in session["steps"]
    }
    verification["binding"]["configuration_digest"] = content_digest(session["configuration"])
    verification["binding"]["execution_ids"] = sorted(step["execution_id"] for step in session["steps"])
    verification["verification_id"] = identity_digest(
        verification["schema"], verification | {"verification_id": ""}, "verification_id"
    )


@pytest.fixture
def profile():
    return load_json("profiles/telemetry-to-state.v1.json")


@pytest.fixture
def session_bytes() -> bytes:
    return (ROOT / "fixtures/telemetry/telemetry-session.v1.json").read_bytes()


@pytest.fixture
def session(session_bytes):
    return bounded_json(session_bytes)


@pytest.fixture
def replayed_bytes() -> bytes:
    return (ROOT / "fixtures/telemetry/telemetry-replayed-session.v1.json").read_bytes()


@pytest.fixture
def replayed(replayed_bytes):
    return bounded_json(replayed_bytes)


@pytest.fixture
def copy_session(session):
    return deepcopy(session)
