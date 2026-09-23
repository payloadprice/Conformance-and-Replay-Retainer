"""Read-only IFC quantity evidence and native scalar-conditioning checks.

The scalar Gaussian oracle is independent of CSE. IFC lowering, geometric
invariants, and physical frame authority are not independently established.
"""
from hashlib import sha256
import math
import re
import struct

from .canonical import bounded_json, canonical
from .declared import _digest, _equal, _hash, _keys, _require, _text, _without
from .integrated import _decode

POLICY = {"observation_model": "native_raw_quantity", "geometry_authority": "QUANTITY_ONLY",
          "cross_covariance": "explicit_independent_or_hold", "frame_transform": "not_performed", "state_admission": "not_performed"}


def _number(value, positive=False):
    _require(type(value) in (int, float) and math.isfinite(value) and abs(value) <= 1e12 and (not positive or value >= 1e-20), "invalid bounded BIM quantity")


def _target(value):
    _keys(value, {"ifc_class", "global_id", "quantity"})
    for field in value.values(): _text(field)


def observation(source):
    value = bounded_json(_decode(source["observation_bytes_b64"], 4096), max_bytes=4096)
    _keys(value, {"schema", "value", "variance", "unit", "frame", "ifc_sha256", "ifc_class", "global_id", "quantity", "cross_covariance_policy"})
    _require(value["schema"] == "ciw.bim-scalar-observation.v1" and value["cross_covariance_policy"] in ("independent", "unknown"), "undeclared BIM observation policy")
    _number(value["value"])
    _number(value["variance"], positive=True)
    _target({k: value[k] for k in ("ifc_class", "global_id", "quantity")})
    _text(value["unit"])
    if value["frame"] is not None: _text(value["frame"])
    _require(isinstance(value["ifc_sha256"], str) and re.fullmatch("sha256:[a-f0-9]{64}", value["ifc_sha256"]), "observation lacks declared IFC byte identity")
    return value


def source(raw):
    value = bounded_json(raw, max_bytes=131072)
    _keys(value, {"schema", "experiment_id", "configuration", "ifc_bytes_b64", "observation_bytes_b64", "target", "model_frame"})
    _require(value["schema"] == "ciw.bim-quantity-source.v1" and _equal(value["configuration"], POLICY), "undeclared BIM operation policy")
    _text(value["experiment_id"])
    _target(value["target"])
    if value["model_frame"] is not None: _text(value["model_frame"])
    text = _decode(value["ifc_bytes_b64"], 65536).decode("utf-8")
    _require(bool(text) and len(re.findall(r"#\d+\s*=", text)) <= 256, "IFC record budget exceeded")
    observation(value)
    return value


def _hex(value):
    _require(isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value), "invalid native digest")


def _float_bytes(values):
    return struct.pack("<" + "d" * len(values), *values)


def _positive_semidefinite(matrix):
    """Correlation-scaled pivoted elimination; no covariance repair."""
    positive = []
    for i, row in enumerate(matrix):
        if row[i] == 0:
            _require(all(cell == 0 for cell in row), "zero-variance coordinate has nonzero covariance")
        else: positive.append(i)
    work = [[matrix[i][j] / math.sqrt(matrix[i][i]) / math.sqrt(matrix[j][j]) for j in positive] for i in positive]
    tolerance = 1e-10
    while work:
        pivot = max(range(len(work)), key=lambda i: work[i][i])
        work[0], work[pivot] = work[pivot], work[0]
        for row in work: row[0], row[pivot] = row[pivot], row[0]
        diagonal = work[0][0]
        _require(diagonal >= -tolerance, "native covariance is not positive semidefinite")
        if diagonal <= tolerance:
            _require(all(abs(v) <= tolerance for row in work for v in row), "native covariance is not positive semidefinite")
            return
        work = [[work[i][j] - work[i][0] * work[0][j] / diagonal for j in range(1, len(work))] for i in range(1, len(work))]


def _state(value, module_digest):
    _keys(value, {"world_digest", "belief_digest", "quantities", "mean", "covariance"})
    _hex(value["world_digest"])
    _hex(value["belief_digest"])
    quantities, means, covariance = value["quantities"], value["mean"], value["covariance"]
    _require(isinstance(quantities, list) and 1 <= len(quantities) <= 64, "invalid BIM state budget")
    count = len(quantities)
    _require(isinstance(means, list) and len(means) == count and isinstance(covariance, list) and len(covariance) == count, "BIM state dimensions differ")
    seen, raw, saw_derived = set(), [], False
    for i, quantity in enumerate(quantities):
        _keys(quantity, {"ifc_class", "global_id", "quantity", "unit", "role"})
        _target({k: quantity[k] for k in ("ifc_class", "global_id", "quantity")})
        _text(quantity["unit"])
        identity = tuple(quantity[k] for k in ("ifc_class", "global_id", "quantity"))
        _require(identity not in seen and quantity["role"] in ("raw", "derived"), "invalid native quantity identity")
        seen.add(identity)
        if quantity["role"] == "raw":
            _require(not saw_derived, "raw native variables must precede derived variables")
            raw.append(i)
        else: saw_derived = True
        _number(means[i])
        _require(isinstance(covariance[i], list) and len(covariance[i]) == count, "BIM covariance dimensions differ")
        for cell in covariance[i]: _number(cell)
    for i in range(count):
        _require(covariance[i][i] >= 0 and all(covariance[i][j] == covariance[j][i] for j in range(count)), "invalid native covariance symmetry")
    _require(bool(raw), "native state has no raw quantities")
    _positive_semidefinite(covariance)
    _positive_semidefinite([[covariance[i][j] for j in raw] for i in raw])
    # This profile retains the provider's little-endian float64 state encoding.
    belief = _float_bytes([means[i] for i in raw]) + _float_bytes([covariance[i][j] for i in raw for j in raw])
    world = module_digest.encode() + _float_bytes(means) + _float_bytes([cell for row in covariance for cell in row])
    _require(value["belief_digest"] == sha256(belief).hexdigest() and value["world_digest"] == sha256(world).hexdigest(), "native state bytes differ from belief/world identity")
    return raw


def _verification(value):
    _keys(value, {"passed", "results"})
    _require(type(value["passed"]) is bool and isinstance(value["results"], list) and bool(value["results"]), "invalid native invariant report")
    statuses = []
    for result in value["results"]:
        _keys(result, {"invariant_id", "status", "subject", "residual", "detail"})
        _text(result["invariant_id"])
        _require(result["status"] in ("PASS", "WARN", "FAIL") and isinstance(result["subject"], str) and isinstance(result["detail"], str), "invalid native invariant result")
        _number(result["residual"])
        statuses.append(result["status"])
    _require(value["passed"] == ("FAIL" not in statuses), "native invariant aggregate differs from results")


def _ledger(value, source, result, observation):
    _keys(value, {"format", "schema_version", "runtime_contract", "events", "integrity"})
    _require(value["format"] == "gat-execution-ledger" and type(value["schema_version"]) is int and value["schema_version"] == 1 and value["runtime_contract"] == "gat-world-v1", "unsupported native ledger")
    events, previous = value["events"], "0" * 64
    count = 1 if result["status"] == "held" else 2
    _require(isinstance(events, list) and len(events) == count, "invalid native ledger topology")
    for i, event in enumerate(events):
        _keys(event, {"seq", "kind", "operation", "provenance", "prior_world_digest", "result_world_digest", "verification", "verification_digest", "error_type", "error_message", "error_digest", "previous_hash", "event_hash"})
        _require(type(event["seq"]) is int and event["seq"] == i and event["previous_hash"] == previous and event["event_hash"] == sha256(canonical(_without(event, "event_hash"))).hexdigest(), "native ledger chain/content mismatch")
        _hex(event["prior_world_digest"])
        _hex(event["result_world_digest"])
        _verification(event["verification"])
        _require(event["verification_digest"] == sha256(canonical(event["verification"])).hexdigest(), "native invariant report identity mismatch")
        if event["kind"] == "rejection":
            _require(event["error_type"] == "VerificationError" and isinstance(event["error_message"], str) and event["error_digest"] == sha256((event["error_type"] + "\0" + event["error_message"]).encode()).hexdigest() and event["verification"]["passed"] is False, "invalid native rejection evidence")
        else:
            _require(all(event[k] is None for k in ("error_type", "error_message", "error_digest")), "non-rejection carries error evidence")
        previous = event["event_hash"]
    genesis = events[0]
    _require(genesis["kind"] == "genesis" and genesis["prior_world_digest"] == genesis["result_world_digest"] == result["prior"]["world_digest"], "native genesis world mismatch")
    _keys(genesis["operation"], {"module_digest", "belief_digest", "configuration_digest", "runtime_contract"})
    for name in ("module_digest", "belief_digest", "configuration_digest"): _hex(genesis["operation"][name])
    _require(genesis["operation"]["runtime_contract"] == "gat-world-v1" and genesis["operation"]["belief_digest"] == result["prior"]["belief_digest"], "native genesis belief mismatch")
    _require(value["integrity"] == {"algorithm": "sha256", "head": previous} and events[-1]["result_world_digest"] == result["posterior"]["world_digest"], "native ledger final binding mismatch")
    if count == 2:
        event, target = events[1], source["target"]
        expected = {"op": "observe_quantity", "measurements": [{"var": {"entity": {"ifc_class": target["ifc_class"], "global_id": target["global_id"]}, "quantity": target["quantity"]}, "value": float(observation["value"]), "noise_sigma": math.sqrt(observation["variance"])}]}
        provenance = {"ifc_sha256": result["ifc_sha256"], "observation_sha256": result["observation_sha256"], "model_frame": source["model_frame"], "frame_authority": "declared_not_surveyed", "cross_covariance_policy": observation["cross_covariance_policy"]}
        _require(_equal(event["operation"], expected) and _equal(event["provenance"], provenance) and event["kind"] == ("transition" if result["status"] == "accepted" else "rejection") and event["prior_world_digest"] == result["prior"]["world_digest"], "native operation/provenance differs from declared observation")
        if result["status"] == "accepted": _require(event["verification"]["passed"] is True, "accepted state lacks passing native invariant evidence")
    expected_replay = {"world_digest": result["posterior"]["world_digest"], "accepted": int(result["status"] == "accepted"), "rejected": int(result["status"] == "refused"), "non_state": 0, "events_replayed": count - 1, "head": previous}
    _require(_equal(result["ledger_replay"], expected_replay), "native replay aggregate mismatch")
    return genesis["operation"]["module_digest"]


def data(source, result):
    _keys(result, {"status", "reason", "ifc_sha256", "observation_sha256", "target", "model_frame", "geometry_authority", "unit_context", "prior", "posterior", "ledger", "ledger_replay", "invariants", "native_error"})
    _require(result["status"] in ("accepted", "held", "refused") and _equal(result["target"], source["target"]) and result["model_frame"] == source["model_frame"] and result["geometry_authority"] == "QUANTITY_ONLY" and result["ifc_sha256"] == _hash(_decode(source["ifc_bytes_b64"], 65536)) and result["observation_sha256"] == _hash(_decode(source["observation_bytes_b64"], 4096)), "native BIM evidence or authority mismatch")
    if result["reason"] == "native_refusal":
        _require(result["status"] == "refused" and isinstance(result["native_error"], str) and bool(result["native_error"]) and all(result[k] is None for k in ("posterior", "ledger", "ledger_replay", "invariants")), "native refusal claims a completed state")
        return
    _require(result["native_error"] is None, "unbound native error")
    obs = observation(source)
    module = _ledger(result["ledger"], source, result, obs)
    raw = _state(result["prior"], module)
    _state(result["posterior"], module)
    _require(_equal(result["prior"]["quantities"], result["posterior"]["quantities"]), "conditioning changed quantity identities")
    units = result["unit_context"]
    _keys(units, {"scale_to_metres", "kind", "name", "prefix", "source_step_id", "assumed"})
    _number(units["scale_to_metres"], positive=True)
    _require(type(units["assumed"]) is bool, "invalid native unit assumption")
    quantities = result["prior"]["quantities"]
    found = [i for i, q in enumerate(quantities) if all(q[k] == v for k, v in source["target"].items())]
    index = found[0] if found else None
    blockers = [(obs["cross_covariance_policy"] == "unknown", "unknown_cross_covariance"),
                (source["model_frame"] is None or obs["frame"] is None, "frame_unresolved"),
                (obs["frame"] != source["model_frame"], "frame_mismatch"),
                (obs["ifc_sha256"] != result["ifc_sha256"], "ifc_binding_mismatch"),
                (any(obs[k] != v for k, v in source["target"].items()), "target_binding_mismatch"),
                (index is None, "target_missing")]
    if index is not None:
        blockers += [(quantities[index]["role"] != "raw", "derived_quantity_unsupported"), (quantities[index]["unit"] != "m" or obs["unit"] != "m", "unit_mismatch")]
    blockers += [(units["assumed"], "source_units_assumed"), (not result["ledger"]["events"][0]["verification"]["passed"], "initial_invariants_failed")]
    reason = next((name for condition, name in blockers if condition), None)
    if reason:
        _require(result["status"] == "held" and result["reason"] == reason, "inapplicable observation promoted")
    else:
        _require(result["status"] in ("accepted", "refused") and result["reason"] == ("conditioned" if result["status"] == "accepted" else "invariant_rejection"), "native conditioning outcome mismatch")
    _verification(result["invariants"])
    expected_invariants = result["ledger"]["events"][-1 if result["status"] == "accepted" else 0]["verification"]
    _require(_equal(result["invariants"], expected_invariants), "final invariants differ from retained current world")
    if result["status"] != "accepted":
        _require(_equal(result["prior"], result["posterior"]), "held/refused evidence changed state")
        return
    # Independently condition the retained raw Gaussian. Derived variables and
    # IFC lowering remain native evidence; no second geometry engine is invented.
    prior, posterior = result["prior"], result["posterior"]
    denominator = prior["covariance"][index][index] + obs["variance"]
    for i in raw:
        gain = prior["covariance"][i][index] / denominator
        expected_mean = prior["mean"][i] + gain * (obs["value"] - prior["mean"][index])
        _require(math.isclose(posterior["mean"][i], expected_mean, rel_tol=1e-10, abs_tol=1e-12), "scalar conditioning mean fails independent oracle")
        for j in raw:
            expected_covariance = prior["covariance"][i][j] - gain * prior["covariance"][index][j]
            _require(math.isclose(posterior["covariance"][i][j], expected_covariance, rel_tol=1e-10, abs_tol=1e-12), "scalar conditioning covariance fails independent oracle")
