"""Independent retained PPDA-to-calibrated-window mapping checks."""
from copy import deepcopy
import re

from .canonical import bounded_json, canonical, domain_digest
from .declared import _digest, _equal, _hash, _keys, _require, _text, _without
from .integrated import _decode, inspect_integrated_session
from .integrated_profiles import profile_spec as integrated_profile
from .window import inspect_window_session, compare_window_replay
from .window_profile import profile_spec as window_profile

POLICY = {"selection": "explicit_retained_ppda_observation_record_and_snapshot",
    "mapping": "typed_scalar_row_without_value_or_timestamp_overrides", "acquisition_reexecution": "not_performed",
    "event_time_order": "declared_clock_map_only", "window_prior": "explicit_independent_reference_not_previous_posterior",
    "inter_window_cross_covariance": "not_inferred", "state_admission": "not_performed"}
CHECKS = ["exact_selected_acquisition_binding", "exact_snapshot_row_lineage", "deterministic_typed_mapping",
          "unchanged_calibrated_window_child", "child_SET_receipt_content_binding"]
DECLARATION_FIELDS = {"experiment_id", "epoch", "channel_id", "frame", "frame_mapping", "device_clock",
    "receipt_clock", "clock_model", "calibration_profile", "joint_covariance", "configuration"}
SAMPLE_FIELDS = {"sensor_id", "quantity_id", "unit", "indicated_value", "raw_value", "device_time", "received_at"}
ROW_FIELDS = {"schema", "sequence", "window_id", "channel_id", "epoch", "frame", "device_clock", "receipt_clock",
    "clock_mapping_ref", "calibration_ref", "cross_covariance_policy", "uncertainty_evidence_ids", "sample"}


def evidence(bundle):
    _keys(bundle["source"], {"experiment_id", "experiment_digest", "evidence"})
    item, = bundle["source"]["evidence"]
    _keys(item, {"artifact_ref", "sha256", "bytes_b64"})
    raw = _decode(item["bytes_b64"], 262144)
    _require(item["artifact_ref"] == item["sha256"] == _hash(raw), "exact retained source evidence differs")
    value = bounded_json(raw, max_bytes=262144)
    _require(bundle["source"]["experiment_id"] == value["experiment_id"]
             and bundle["source"]["experiment_digest"] == _digest(value), "source semantic identity mismatch")
    return raw, value


def source(value):
    _keys(value, {"schema", "experiment_id", "selections", "declaration", "configuration"})
    _require(value["schema"] == "ciw.acquired-calibrated-window-source.v1"
             and _equal(value["configuration"], POLICY), "unsupported acquired-window policy")
    _text(value["experiment_id"])
    _keys(value["declaration"], DECLARATION_FIELDS)
    _require(value["declaration"]["experiment_id"] == value["experiment_id"], "window declaration identity differs")
    selections = value["selections"]
    _require(isinstance(selections, list) and 1 <= len(selections) <= 16, "selection budget exceeded")
    for selection in selections:
        _keys(selection, {"observation_id", "record_id", "document_id", "snapshot_index", "row_index"})
        for key in ("observation_id", "record_id", "document_id"):
            _require(isinstance(selection[key], str) and re.fullmatch("[a-f0-9]{64}", selection[key]), "selection lacks native PPDA identity")
        for key, bound in (("snapshot_index", 8), ("row_index", 64)):
            _require(type(selection[key]) is int and 0 <= selection[key] < bound, "invalid snapshot/row index")
    for key in ("observation_id", "record_id", "document_id"):
        _require(len({row[key] for row in selections}) == len(selections), "reused acquisition selection")
    return value


def derive(mapping, upstream):
    inspect_integrated_session(integrated_profile("acquired-dataset"), upstream)
    acquisition_raw, acquisition = evidence(upstream)
    retained = upstream["steps"][0]["result"]["data"]["evidence"]
    observations = {row["id"]: row for row in retained["observations"]}
    records = {row["id"]: row for row in retained["records"]}
    documents = {row["id"]: row for row in retained["documents"]}
    declaration = mapping["declaration"]
    mapped, links = [], []
    for selection in mapping["selections"]:
        observation, record, document = (table[selection[key]] for table, key in
            ((observations, "observation_id"), (records, "record_id"), (documents, "document_id")))
        snapshot = acquisition["snapshots"][selection["snapshot_index"]]
        raw = _decode(snapshot["bytes_b64"], 65536)
        row = bounded_json(raw, max_bytes=65536)[selection["row_index"]]
        _require(observation["record_ids"] == [record["id"]] and record["document_id"] == document["id"]
                 and _equal(observation["content"], row) and document["retrieved_at"] == snapshot["requested_at"],
                 "selected first snapshot/row/observation/record/document lineage differs")
        _keys(row, ROW_FIELDS)
        _keys(row["sample"], SAMPLE_FIELDS)
        _require(row["schema"] == "ciw.acquired-window-sample.v1" and row["window_id"] == mapping["experiment_id"],
                 "selected row is not a sample of the declared window")
        expected = {key: declaration[key] for key in ("channel_id", "epoch", "frame", "device_clock", "receipt_clock")}
        expected.update(clock_mapping_ref=declaration["clock_model"]["model_id"],
                        calibration_ref=declaration["calibration_profile"]["artifact_id"],
                        cross_covariance_policy=declaration["joint_covariance"]["cross_covariance_policy"],
                        uncertainty_evidence_ids=declaration["joint_covariance"]["evidence_ids"])
        _require(all(_equal(row[key], value) for key, value in expected.items()), "typed row clock/calibration/frame/covariance binding differs")
        sample = {**deepcopy(row["sample"]), "observation_id": "ppda-observation:" + observation["id"],
                  "artifact_id": "ppda-record:" + record["id"]}
        mapped.append(sample)
        links.append({**selection, "sequence": row["sequence"], "snapshot_sha256": _hash(raw),
            "source_id": document["source_id"], "mapped_observation_id": sample["observation_id"], "mapped_artifact_id": sample["artifact_id"]})
    binding = {"bundle_id": upstream["bundle_digest"], "result_id": upstream["steps"][0]["result_id"],
        "numerical_result_id": upstream["steps"][0]["numerical_result_id"], "evidence_id": _hash(acquisition_raw), "selected_records": links}
    return canonical({**declaration, "schema": "ciw.calibrated-window-source.v1", "samples": mapped}), binding


def verification(bundle, child_proof=None, subject=None):
    child = bundle["child_window"]
    child_proof = child["verification"] if child_proof is None else child_proof
    value = {"schema": "ciw.acquired-window-verification.v1", "subject_ref": subject or bundle["bundle_digest"],
        "outcome": "passed", "independent": False, "checks": CHECKS,
        "scope": "mapping_integrity_and_referenced_child_numerical_verification",
        "acquisition_binding_digest": _digest(bundle["acquisition_binding"]),
        "mapping_source_id": bundle["source"]["evidence"][0]["artifact_ref"],
        "derived_source_id": child["source"]["evidence"][0]["artifact_ref"],
        "child_bundle_id": child["bundle_digest"], "child_verification_id": child_proof["verification_id"], "admission": "not_performed"}
    return {**value, "verification_id": domain_digest(value["schema"], value)}


def inspect(bundle):
    _keys(bundle, {"schema", "session_id", "created_at", "source", "configuration", "runtimes", "steps",
        "upstream_acquisition", "acquisition_binding", "child_window", "bundle_digest", "verification"}, {"replay_receipts"})
    _require(bundle["schema"] == "ciw.acquired-calibrated-window-session.v1"
             and bundle["bundle_digest"] == _digest(_without(bundle, "bundle_digest", "verification", "replay_receipts")), "acquired window identity mismatch")
    _require(isinstance(bundle["session_id"], str) and re.fullmatch("session-[a-f0-9]{32}", bundle["session_id"]), "invalid outer session occurrence")
    _, mapping = evidence(bundle)
    source(mapping)
    derived, binding = derive(mapping, bundle["upstream_acquisition"])
    _require(_equal(bundle["configuration"], POLICY) and _equal(bundle["acquisition_binding"], binding), "selected acquisition binding differs")
    child = bundle["child_window"]
    inspect_window_session(window_profile(), child, subject_bytes=canonical(child))
    _require(evidence(child)[0] == derived, "native child source bytes differ from independently mapped PPDA rows")
    _require(_equal(bundle["steps"], child["steps"]) and _equal(bundle["runtimes"], child["runtimes"])
             and bundle["created_at"] == child["created_at"] and bundle["session_id"] != child["session_id"], "outer bundle changes native child")
    _require(_equal(bundle["verification"], verification(bundle)), "mapping proof overstates or changes child SET verification")
    receipts = bundle.get("replay_receipts", [])
    _require(isinstance(receipts, list) and len(receipts) <= 1, "invalid acquired replay receipt count")
    for receipt in receipts:
        _keys(receipt, {"schema", "source_bundle_digest", "replayed_bundle_digest", "numerical_match", "verification", "admission", "replay_id"})
        child_receipt, = child["replay_receipts"]
        _require(receipt["schema"] == "ciw.acquired-calibrated-window-replay.v1" and receipt["replayed_bundle_digest"] == bundle["bundle_digest"]
                 and receipt["source_bundle_digest"] != bundle["bundle_digest"] and receipt["numerical_match"] is True
                 and receipt["admission"] == "not_performed" and receipt["replay_id"] == _digest(_without(receipt, "replay_id"))
                 and _equal(receipt["verification"], verification(bundle, child_receipt["verification"], receipt["source_bundle_digest"])),
                 "acquired replay proof differs from exact child replay")
    return mapping


def compare(original, replayed):
    receipt, = replayed["replay_receipts"]
    _require(receipt["source_bundle_digest"] == original["bundle_digest"] and original["session_id"] != replayed["session_id"]
             and _equal(original["source"], replayed["source"]) and _equal(original["upstream_acquisition"], replayed["upstream_acquisition"])
             and _equal(original["acquisition_binding"], replayed["acquisition_binding"]), "acquired replay replaced selected acquisition or mapping")
    old, new = original["child_window"], replayed["child_window"]
    report = compare_window_replay(window_profile(), old, canonical(old), new, canonical(new))
    _require(report["replay_receipt"]["outcome"] == "REPLAY_PASSED", "acquired child replay is not fresh and equal")
