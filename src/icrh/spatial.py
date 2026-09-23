"""Read-only geographic source/view conformance, without execution identities."""
from datetime import datetime
import math
import re

from .canonical import ContractRefusal, bounded_json, canonical
from .declared import _equal, _hash, _keys, _require, _without
from .integrated import _decode

POLICY = "declared_constant_over_inclusive_time_range"
AUTHORITY = {"read_only": True, "coordinate_transform": "not_performed", "sensor_fusion": "not_performed", "state_admission": "not_performed", "execution": "not_performed", "verification": "not_performed", "physical_authenticity": "not_established", "covariance": "not_supplied"}
COLLECTIONS = ("routes", "flows", "commodities", "events", "constraints", "assertions", "observations", "cityLights")
KINDS = {"port", "airport", "rail_terminal", "trucking_hub", "warehouse", "distribution_center", "border_crossing", "mine", "oil_field", "gas_field", "agricultural_region", "refinery", "smelter", "chemical_plant", "steel_mill", "processing_facility", "factory", "industrial_park", "manufacturing_cluster", "consumption_center", "city", "chokepoint"}
STATUSES = {"active", "inactive", "planned", "degraded", "disrupted", "unknown"}


def _text(value, maximum=256, identity=False):
    _require(isinstance(value, str) and bool(value.strip()) and len(value) <= maximum and all(ord(c) >= 32 and ord(c) != 127 for c in value) and (not identity or not any(c.isspace() for c in value)), "invalid geographic text/identity")


def _time(value):
    _require(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,3})?Z", value), "explicit UTC geographic time required")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _number(value, low, high):
    _require(type(value) in (int, float) and math.isfinite(value) and low <= value <= high, "geographic number out of bounds")


def source(raw):
    value = bounded_json(raw, max_bytes=262144)
    _keys(value, {"schema", "coordinate_frame", "state_policy", "snapshot", "states"})
    _require(value["schema"] == "ciw.geographic-context.v1" and value["state_policy"] == POLICY, "unsupported geographic declaration")
    frame = value["coordinate_frame"]
    _keys(frame, {"id", "axes", "unit", "authority_ref"})
    _require(frame["id"] == "OGC:CRS84" and frame["axes"] == ["longitude", "latitude"] and frame["unit"] == "deg", "undeclared geographic coordinates")
    _text(frame["authority_ref"], identity=True)
    snapshot = value["snapshot"]
    _keys(snapshot, {"nodes", "timeRange", "meta", *COLLECTIONS})
    _require(all(snapshot[name] == [] for name in COLLECTIONS) and isinstance(snapshot["nodes"], list) and 1 <= len(snapshot["nodes"]) <= 128, "geographic profile supports bounded declared points only")
    times = snapshot["timeRange"]
    _keys(times, {"start", "end", "now"})
    start, end, now = [_time(times[k]) for k in ("start", "end", "now")]
    _require(start < end and start <= now <= end, "invalid geographic time range")
    _keys(snapshot["meta"], {"label", "disclaimer", "generatedAt"})
    for name in ("label", "disclaimer"): _text(snapshot["meta"][name], 4096)
    _time(snapshot["meta"]["generatedAt"])
    nodes = {}
    for node in snapshot["nodes"]:
        _keys(node, {"id", "kind", "name", "geometry", "status", "provenance", "importance"}, {"country", "tags"})
        _text(node["id"], identity=True)
        _text(node["name"], 4096)
        _require(node["id"] not in nodes and isinstance(node["kind"], str) and node["kind"] in KINDS and isinstance(node["status"], str) and node["status"] in STATUSES, "invalid declared facility identity/kind/status")
        _number(node["importance"], 0, 1)
        geometry = node["geometry"]
        _keys(geometry, {"type", "coordinates"})
        _require(geometry["type"] == "Point" and isinstance(geometry["coordinates"], list) and len(geometry["coordinates"]) == 2, "geographic point required")
        _number(geometry["coordinates"][0], -180, 180)
        _number(geometry["coordinates"][1], -90, 90)
        provenance = node["provenance"]
        _keys(provenance, {"source", "knownAt", "evidence", "validFrom", "validTo"}, {"confidence"})
        _text(provenance["source"], 4096)
        _time(provenance["knownAt"])
        _require(_time(provenance["validFrom"]) <= start and _time(provenance["validTo"]) > end, "facility validity fails inclusive view range")
        _require(isinstance(provenance["evidence"], list) and 1 <= len(provenance["evidence"]) <= 64 and frame["authority_ref"] in provenance["evidence"], "missing declared frame authority reference")
        for ref in provenance["evidence"]: _text(ref, 4096)
        if "confidence" in provenance: _number(provenance["confidence"], 0, 1)
        if "country" in node: _require(isinstance(node["country"], str) and re.fullmatch("[A-Z]{2}", node["country"]), "invalid declared country")
        if "tags" in node:
            _require(isinstance(node["tags"], list) and len(node["tags"]) <= 64, "geographic tag budget exceeded")
            for tag in node["tags"]: _text(tag, 4096)
        nodes[node["id"]] = node
    _require(isinstance(value["states"], list) and len(value["states"]) == len(nodes), "missing declared facility states")
    seen = set()
    for state in value["states"]:
        _keys(state, {"entityId", "t", "utilization", "congestion", "status", "activeEventIds"})
        _text(state["entityId"], identity=True)
        _require(state["entityId"] in nodes and state["entityId"] not in seen and state["t"] == times["now"] and state["status"] == nodes[state["entityId"]]["status"] and state["activeEventIds"] == [], "facility state differs from its declared point")
        for name in ("utilization", "congestion"): _number(state[name], 0, 1)
        seen.add(state["entityId"])
    return value


def inspect_spatial_view(value, *, subject_bytes=None):
    try:
        if subject_bytes is not None: _require(_equal(bounded_json(subject_bytes, max_bytes=524288), value), "spatial transport differs from subject")
        _keys(value, {"schema", "source", "coordinate_frame", "state_policy", "authority"})
        _require(value["schema"] == "ciw.spatial-view.v1" and value["state_policy"] == POLICY and _equal(value["authority"], AUTHORITY), "spatial view exceeds read-only authority")
        descriptor = value["source"]
        _keys(descriptor, {"schema", "kind", "label", "source_schema", "evidence_id", "byte_count", "source_id", "bytes_b64"})
        _text(descriptor["label"], 512)
        raw = _decode(descriptor["bytes_b64"], 262144)
        _require(descriptor["schema"] == "ciw.workbench-source.v1" and descriptor["kind"] == "geographic-context" and descriptor["source_schema"] == "ciw.geographic-context.v1" and descriptor["evidence_id"] == _hash(raw) and type(descriptor["byte_count"]) is int and descriptor["byte_count"] == len(raw) and descriptor["source_id"] == "source:" + _hash(canonical(_without(descriptor, "source_id", "bytes_b64"))), "spatial evidence byte/descriptor identity mismatch")
        declaration = source(raw)
        _require(_equal(value["coordinate_frame"], declaration["coordinate_frame"]), "view relabelled geographic frame")
        return {"schema": "icrh.spatial-view-report.v1", "status": "CONFORMANT", "source_ref": descriptor["source_id"], "evidence_ref": descriptor["evidence_id"], "authority": dict(AUTHORITY), "gsv_native_execution": "not_performed_by_inspection", "replay": "not_applicable_read_only_projection"}
    except (KeyError, TypeError, ValueError, IndexError, OverflowError, RecursionError, AttributeError) as exc:
        raise ContractRefusal(str(exc)) from exc
