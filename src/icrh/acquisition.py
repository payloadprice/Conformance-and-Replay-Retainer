"""Independent reconstruction of retained offline PPDA lineage and cursors."""
from datetime import datetime
from hashlib import sha256
import json
import re

from .canonical import bounded_json, canonical
from .declared import _equal, _hash, _keys, _require, _text
from .integrated import _decode

POLICY = {"mode": "incremental", "source_format": "json_records_with_declared_sequence", "replay_scope": "isolated_offline_reacquisition", "event_time_order": "not_inferred", "sensor_fusion": "not_performed"}


def source(raw):
    value = bounded_json(raw, max_bytes=262144)
    _keys(value, {"schema", "experiment_id", "source", "plan_id", "snapshots", "configuration"})
    _require(value["schema"] == "ciw.acquired-dataset-source.v1" and _equal(value["configuration"], POLICY), "undeclared acquisition semantics")
    _text(value["experiment_id"])
    _keys(value["source"], {"source_id", "name", "domain"})
    for item in value["source"].values(): _text(item)
    _require(isinstance(value["plan_id"], str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value["plan_id"]), "invalid acquisition plan identity")
    _require(isinstance(value["snapshots"], list) and 1 <= len(value["snapshots"]) <= 8, "invalid snapshot budget")
    previous, previous_time = [], None
    for snapshot in value["snapshots"]:
        _keys(snapshot, {"requested_at", "bytes_b64"})
        at = datetime.fromisoformat(snapshot["requested_at"].replace("Z", "+00:00"))
        _require(at.utcoffset() is not None and (previous_time is None or previous_time < at), "request occurrences require increasing timezone-aware times")
        records = bounded_json(_decode(snapshot["bytes_b64"], 65536), max_bytes=65536)
        _require(isinstance(records, list) and 1 <= len(records) <= 64 and _equal(records[:len(previous)], previous), "snapshots must be bounded append-only record arrays")
        cursor = -1
        for record in records:
            _require(isinstance(record, dict) and type(record.get("sequence")) is int and cursor < record["sequence"] <= 999999999999, "record requires explicit increasing sequence")
            cursor = record["sequence"]
        previous, previous_time = records, at
    return value


def _native(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()).hexdigest()


def data(source, value):
    _keys(value, {"schema", "scope", "source_definition", "plan", "adapter_version", "runs", "evidence", "checkpoint", "restored_pool_fingerprint"})
    _require(value["schema"] == "ciw.ppda-acquisition.v1" and _equal(value["scope"], POLICY) and value["adapter_version"] == "352e01125ba1fe5c751ab78bd70740f8ab999590c8ef253068d07213d7a7cdf7", "native acquisition scope or adapter binding mismatch")
    filename = "dataset-" + sha256(canonical(source["source"])).hexdigest() + ".json"
    definition = {**source["source"], "adapter_id": "incremental-dataset", "configuration": {}, "capabilities": ["incremental"], "required_parameters": ["path"], "enabled": True}
    plan = {"plan_id": source["plan_id"], "source_id": source["source"]["source_id"], "parameters": {"path": filename}, "enabled": True, "schedule": None, "mode": "incremental", "interval_seconds": None}
    _require(_equal(value["source_definition"], definition) and _equal(value["plan"], plan), "source registry or plan differs from declaration")
    origin = {"kind": "incremental-dataset", "name": source["source"]["name"]}
    origin["id"] = _native(origin)
    retained = {"sources": [origin], "documents": [], "records": [], "observations": []}
    runs, cursor, checkpoint = [], -1, None
    for i, snapshot in enumerate(source["snapshots"]):
        raw = _decode(snapshot["bytes_b64"], 65536)
        rows = bounded_json(raw, max_bytes=65536)
        artifacts = []
        for row in rows:
            if row["sequence"] <= cursor: continue
            content = json.dumps(row, sort_keys=True, ensure_ascii=True, allow_nan=False)
            locator = filename + "#" + format(row["sequence"], "012d")
            document = {"source_id": origin["id"], "raw_content": content, "retrieval_method": "file:incremental_json_v1", "retrieved_at": snapshot["requested_at"]}
            document["id"] = _native({"source_id": origin["id"], "content_hash": _native(content), "retrieval_method": document["retrieval_method"]})
            record = {"document_id": document["id"], "locator": locator, "raw_content": content}
            record["id"] = _native(record)
            observation = {"record_ids": [record["id"]], "extraction_method": "json:local_dataset_v1", "content": row}
            observation["id"] = _native(observation)
            observation.update(confidence=1.0, extracted_at=snapshot["requested_at"])
            for category, item in (("documents", document), ("records", record), ("observations", observation)):
                retained[category].append(item)
            artifacts.append({"artifact_id": _native({"source_id": origin["id"], "locator": locator}), "version_id": document["id"], "is_new": True, "locator": locator, "raw_content": content})
            cursor = row["sequence"]
        fingerprint_material = {k: sorted(item["id"] for item in items) for k, items in retained.items()}
        fingerprint_material.update(referents=[], claimed_relationships=[], derived_values=[], derived_groundings=[])
        next_checkpoint = {"plan_id": source["plan_id"], "source_id": source["source"]["source_id"], "position": format(cursor, "012d"), "updated_at": snapshot["requested_at"]}
        runs.append({"snapshot_index": i, "snapshot_sha256": _hash(raw), "requested_at": snapshot["requested_at"], "result": {"source_id": source["source"]["source_id"], "outcome": "acquired", "artifacts": artifacts, "admission_failures": [], "error": None}, "checkpoint_before": checkpoint, "checkpoint_after": next_checkpoint, "pool_fingerprint": _native(fingerprint_material)})
        checkpoint = next_checkpoint
    retained = {k: sorted(items, key=lambda item: item["id"]) for k, items in retained.items()}
    _require(_equal(value["runs"], runs) and _equal(value["evidence"], retained) and _equal(value["checkpoint"], checkpoint) and value["restored_pool_fingerprint"] == runs[-1]["pool_fingerprint"], "native acquisition record lineage or checkpoint mismatch")
