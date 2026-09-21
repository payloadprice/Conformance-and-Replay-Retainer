"""Allowlisted synthetic faults for conformance regression tests.

Fault scenarios manipulate retained test artifacts only. They never name a
provider command, checkout, module, or executable.
"""

from __future__ import annotations

import base64
from copy import deepcopy
import json
from typing import Any

from .canonical import ContractRefusal, bounded_json, bytes_digest, content_digest, identity_digest, require_exact_keys
from .contracts import FAULT_SCHEMA


ALLOWED_MUTATIONS = {
    "mutate_raw_evidence_reseal_outer",
    "runtime_revision_mismatch_reseal_outer",
    "verification_independence_upgrade",
    "unknown_crosscovariance",
}


def validate_fault_scenario(scenario: Any) -> dict[str, Any]:
    scenario = require_exact_keys(
        scenario,
        {"schema", "scenario_id", "mutation", "expected_outcome"},
        name="fault scenario",
    )
    if scenario["schema"] != FAULT_SCHEMA:
        raise ContractRefusal("unsupported fault scenario schema")
    if not isinstance(scenario["scenario_id"], str) or not scenario["scenario_id"]:
        raise ContractRefusal("fault scenario_id must be a nonempty string")
    if scenario["mutation"] not in ALLOWED_MUTATIONS:
        raise ContractRefusal("fault scenario mutation is not allowlisted")
    if scenario["expected_outcome"] not in {"CONTRACT_REFUSED", "REPLAY_FAILED"}:
        raise ContractRefusal("fault scenario expected_outcome is unsupported")
    return scenario


def _reseal_bundle(session: dict[str, Any]) -> None:
    session["bundle_digest"] = content_digest({
        key: value for key, value in session.items() if key not in {"bundle_digest", "verification", "replay_receipts"}
    })


def apply_fault(session: dict[str, Any], scenario: dict[str, Any]) -> dict[str, Any]:
    """Apply one named mutation and preserve only attacker-controlled outer seals."""
    scenario = validate_fault_scenario(scenario)
    value = deepcopy(session)
    mutation = scenario["mutation"]
    if mutation in {"mutate_raw_evidence_reseal_outer", "unknown_crosscovariance"}:
        evidence = value["source"]["evidence"][0]
        raw = base64.b64decode(evidence["bytes_b64"], validate=True)
        if mutation == "mutate_raw_evidence_reseal_outer":
            raw += b"\n"
        else:
            source = bounded_json(raw)
            source["crosscov_policy"] = "unknown"
            raw = json.dumps(source, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False, allow_nan=False).encode("utf-8")
        evidence["bytes_b64"] = base64.b64encode(raw).decode("ascii")
        evidence["sha256"] = bytes_digest(raw)
        evidence["artifact_ref"] = evidence["sha256"]
        _reseal_bundle(value)
    elif mutation == "runtime_revision_mismatch_reseal_outer":
        value["runtimes"]["gsie"]["revision"] = "0" * 40
        _reseal_bundle(value)
    elif mutation == "verification_independence_upgrade":
        verification = value.get("verification")
        if not isinstance(verification, dict):
            raise ContractRefusal("scenario requires a retained verification artifact")
        verification["independent"] = True
        verification["verification_id"] = identity_digest(
            verification["schema"], verification | {"verification_id": ""}, "verification_id"
        )
    return value
