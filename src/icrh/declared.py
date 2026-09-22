"""Independent, read-only conformance for declared workbench workloads.

No CIW or native provider imports and no subprocess execution. The heat profile
includes a small integer oracle. SRA eligibility is retained provider evidence;
this inspector checks its graph and bindings, not solver authorization or truth.
"""
import base64
from copy import deepcopy
from hashlib import sha256
import re
import struct

from .canonical import ContractRefusal, bounded_json, canonical, require_exact_keys
from .contracts import runtime_projection, validate_profile
from .declared_profiles import PINS, profiles

_AUTHORITY = {"state_admission": "not_performed", "sensor_fusion": "not_performed", "physical_truth": "not_established"}
_POLICIES = {
    "schematic-assessment": {"companion_execution": "not_performed", "certificate_authentication": "not_performed",
                             "observability": "not_evaluated", "retrieval": "declared_two_hop_neighborhood"},
    "numerical-heat": {"unit": "1", "arithmetic": "signed_integer_truncation_toward_zero", "boundary": "fixed_endpoints",
                       "alpha": "1/4", "covariance_status": "not_applicable"},
}
_RESULT = "ciw.declared-workload-result.v1"
_VERIFY = "ciw.declared-workload-verification.v1"
_GRAPH = "NsObservabilitySchematic@0.1"
_EDGES = {"input": ("variable", "function"), "output": ("function", "variable"), "measures": ("measurement", "variable"),
          "actuates": ("variable", "function"), "binds": ("evidence", "measurement"), "linearizes": ("certificate", "function"),
          "certifies": ("certificate", "function"), "observes": ("observer", "function"), "senses": ("observer", "measurement"), "composed_in": ("function", "function")}


def _require(condition, message):
    if not condition:
        raise ContractRefusal(message)


def _keys(value, fields, optional=()):
    _require(isinstance(value, dict), "expected an object")
    _require(set(fields) <= value.keys() <= set(fields) | set(optional), "unexpected or missing workload fields")


def _text(value):
    _require(isinstance(value, str) and bool(value.strip()) and len(value) <= 512, "invalid bounded text")


def _hash(raw):
    return "sha256:" + sha256(raw).hexdigest()


def _digest(value):
    return _hash(canonical(value))


def _without(value, *keys):
    return {k: v for k, v in value.items() if k not in keys}


def _equal(left, right):
    return canonical(left) == canonical(right)


def _graph(value):
    _keys(value, {"schema", "meta", "nodes", "edges"})
    _require(value["schema"] == _GRAPH and isinstance(value["meta"], dict) and value["meta"].get("schema") == _GRAPH, "unrecognized declared graph")
    _require(isinstance(value["nodes"], list) and 1 <= len(value["nodes"]) <= 256 and isinstance(value["edges"], list) and len(value["edges"]) <= 1024, "graph exceeds budget")
    nodes = {}
    for node in value["nodes"]:
        _keys(node, {"id", "kind", "attrs"})
        _text(node["id"])
        _require(node["id"] not in nodes and node["kind"] in ("variable", "function", "measurement", "prior", "constraint", "certificate", "observer", "evidence") and isinstance(node["attrs"], dict), "invalid typed node")
        if node["kind"] == "function":
            _require(node["attrs"].get("class", "unknown") in ("linear", "lpv", "nonlinear", "unknown"), "invalid function class")
        if node["kind"] == "certificate":
            _require(node["attrs"].get("owner") in ("jspt", "plsr", "rci", "cse"), "invalid certificate owner")
        nodes[node["id"]] = node
    for edge in value["edges"]:
        _keys(edge, {"kind", "src", "dst", "attrs"})
        _require(isinstance(edge["kind"], str) and edge["kind"] in _EDGES and isinstance(edge["src"], str) and isinstance(edge["dst"], str) and edge["src"] in nodes and edge["dst"] in nodes and isinstance(edge["attrs"], dict), "invalid edge")
        _require((nodes[edge["src"]]["kind"], nodes[edge["dst"]]["kind"]) == _EDGES[edge["kind"]], "edge violates declared types")
    return nodes


def _source(kind, raw):
    _require(len(raw) <= 262144, "workload source exceeds byte budget")
    source = bounded_json(raw, max_bytes=262144)
    _keys(source, {"schema", "experiment_id", "configuration"} | ({"schematic", "queries"} if kind == "schematic-assessment" else {"steps", "initial_values"}))
    _require(source["schema"] == "ciw." + kind + "-source.v1" and _equal(source["configuration"], _POLICIES[kind]), "undeclared workload semantics")
    _text(source["experiment_id"])
    if kind == "schematic-assessment":
        nodes = _graph(source["schematic"])
        queries = source["queries"]
        _require(isinstance(queries, list) and len(queries) <= 16 and all(isinstance(q, str) and q in nodes for q in queries) and len(queries) == len(set(queries)), "invalid graph retrieval query")
    else:
        values = source["initial_values"]
        _require(isinstance(values, list) and 3 <= len(values) <= 256 and all(type(v) is int and abs(v) <= 2**40 for v in values) and type(source["steps"]) is int and 0 <= source["steps"] <= 1024, "invalid integer workload budget")
    return source


def _commit(name, *fields):
    tag = ("scout.execution." + name + ".v1").encode()
    parts = [struct.pack("<Q", len(tag)), tag, struct.pack("<Q", len(fields))]
    for field in fields:
        parts.extend([struct.pack("<Q", len(field)), field])
    return sha256(b"".join(parts)).hexdigest()


def _data(kind, source, data):
    if kind == "schematic-assessment":
        _keys(data, {"schematic", "decisions", "neighborhoods", "next_step"})
        original = source["schematic"]
        nodes = _graph(data["schematic"])
        _require(_equal(original["edges"], data["schematic"]["edges"]) and _equal(original["meta"], data["schematic"]["meta"]) and list(nodes) == [n["id"] for n in original["nodes"]], "assessment changed declared topology")
        for old in original["nodes"]:
            new = nodes[old["id"]]
            if not _equal(new, old):
                attrs = {**old["attrs"], "historical_result": "SAMPLED", "result": "NOT_ELIGIBLE", "currentness": "stale",
                         "stale_reason": "missing, stale, ambiguous or superseded Jacobian/covariance input binding"}
                _require(old["kind"] == "certificate" and old["attrs"].get("result") == "SAMPLED" and _equal(new, {**old, "attrs": attrs}), "assessment discarded or changed evidence")
        _require(isinstance(data["decisions"], list) and len(data["decisions"]) <= 4096, "invalid decision budget")
        for decision in data["decisions"]:
            _keys(decision, {"tool", "owner", "status", "node_id", "reason"})
            for v in decision.values(): _text(v)
            _require(decision["node_id"] in nodes and decision["status"] in ("ELIGIBLE", "NOT_ELIGIBLE"), "assessment cannot claim companion execution")
        adjacency = {node: set() for node in nodes}
        for edge in original["edges"]:
            adjacency[edge["src"]].add(edge["dst"])
            adjacency[edge["dst"]].add(edge["src"])
        expected = {q: sorted({q} | adjacency[q] | {n for first in adjacency[q] for n in adjacency[first]}) for q in source["queries"]}
        _require(data["neighborhoods"] == expected, "retrieval differs from declared topology")
        _text(data["next_step"])
        return
    _keys(data, {"specification", "specification_identity", "program_identity", "input_identity", "engine_occurrence", "status", "exit_code", "output", "output_identity", "computation_identity", "detail", "values"})
    _keys(data["specification"], {"program", "configuration", "input_payload"})
    program = bytes.fromhex(data["specification"]["program"])
    _require(program.hex() == data["specification"]["program"] and sha256(program).hexdigest() == "223827f3570c6a265a172ddd08d4f6eb7ab5e73c87398087410fad988893d234", "unapproved heat descriptor")
    values = source["initial_values"][:]
    inputs = struct.pack("<II", source["steps"], len(values)) + struct.pack("<" + "q" * len(values), *values)
    _require(data["specification"]["configuration"] == "" and data["specification"]["input_payload"] == inputs.hex(), "native specification differs from declaration")
    # Separate integer oracle: immutable previous row, exact truncation toward
    # zero (Python // alone would incorrectly floor negative differences).
    for _ in range(source["steps"]):
        following = values[:]
        for i in range(1, len(values) - 1):
            numerator = values[i - 1] + values[i + 1] - 2 * values[i]
            following[i] += (1 if numerator >= 0 else -1) * (abs(numerator) // 4)
        values = following
    output = struct.pack("<" + "q" * len(values), *values)
    _require(_equal(data["values"], values) and data["output"] == output.hex(), "native output fails independent integer Jacobi oracle")
    _require(data["status"] == "completed" and type(data["exit_code"]) is int and data["exit_code"] == 0 and type(data["engine_occurrence"]) is int and data["engine_occurrence"] == 0 and data["detail"] is None, "invalid native completion")
    identities = {"program_identity": _commit("program", program), "input_identity": _commit("input", inputs),
                  "output_identity": _commit("output", output), "specification_identity": _commit("specification", program, b"", inputs)}
    identities["computation_identity"] = _commit("computation", *(bytes.fromhex(identities[k]) for k in ("program_identity", "input_identity", "output_identity")), struct.pack("<I", 0))
    _require(all(data[k] == v for k, v in identities.items()), "native byte commitment mismatch")


def _step(kind, source, evidence, step):
    role = PINS[kind][0]
    operation = "ciw." + kind + ".v1"
    _keys(step, {"runtime_ref", "operation_id", "execution_id", "input_refs", "request", "request_sha256", "result", "result_sha256", "result_id", "numerical_result", "numerical_result_id"})
    _require(step["runtime_ref"] == role and step["operation_id"] == operation and step["input_refs"] == [evidence] and _equal(step["request"], source), "step request or lineage mismatch")
    _require(isinstance(step["execution_id"], str) and re.fullmatch("execution-[a-f0-9]{32}", step["execution_id"]), "invalid execution occurrence")
    result = step["result"]
    _keys(result, {"schema", "operation_id", "execution_ref", "input_refs", "data", "authority", "result_id"})
    _require(result["schema"] == _RESULT and result["operation_id"] == operation and result["execution_ref"] == step["execution_id"] and result["input_refs"] == [evidence] and result["authority"] == _AUTHORITY, "result identity or authority mismatch")
    _data(kind, source, result["data"])
    _require(result["result_id"] == _digest(_without(result, "result_id")) == step["result_id"] and _equal(step["numerical_result"], {"operation_id": operation, "data": result["data"]}), "numerical result projection mismatch")
    for key, value in (("request_sha256", source), ("result_sha256", result), ("numerical_result_id", step["numerical_result"])):
        _require(step[key] == _digest(value), "step content binding mismatch")


def _verification(kind, source, evidence, bundle, value):
    _keys(value, {"schema", "subject_ref", "outcome", "independent", "method", "runtime_digest", "reproduction", "authority", "verification_id"})
    _require(value["schema"] == _VERIFY and value["subject_ref"] == bundle["bundle_digest"] and value["outcome"] == "passed" and value["independent"] is False and value["method"] == "same_runtime_fresh_occurrence_reproduction" and value["runtime_digest"] == _digest(bundle["runtimes"]) and value["authority"] == _AUTHORITY, "verification exceeds authority or has wrong subject")
    _require(value["verification_id"] == _hash(_VERIFY.encode() + b"\0" + canonical(_without(value, "verification_id"))), "verification content mismatch")
    new, old = value["reproduction"], bundle["steps"][0]
    _step(kind, source, evidence, new)
    _require(new["execution_id"] != old["execution_id"] and new["result_id"] != old["result_id"] and _equal(new["numerical_result"], old["numerical_result"]), "reproduction must be fresh and numerically equal")


def _inspect(profile, bundle):
    validate_profile(profile)
    _require(profile["profile_id"] in profiles(), "select a declared workload profile")
    kind = profile["profile_id"][5:-3]
    role = PINS[kind][0]
    _keys(bundle, {"schema", "session_id", "created_at", "source", "configuration", "runtimes", "steps", "bundle_digest", "verification"}, {"replay_receipts"})
    _require(len(canonical(bundle)) <= 4194304 and bundle["schema"] == profile["subject_schema"] and bundle["bundle_digest"] == _digest(_without(bundle, "bundle_digest", "verification", "replay_receipts")), "bundle content mismatch")
    _require(isinstance(bundle["session_id"], str) and re.fullmatch("session-[a-f0-9]{32}", bundle["session_id"]), "invalid session occurrence")
    _text(bundle["created_at"])
    evidence, = bundle["source"]["evidence"]
    raw = base64.b64decode(evidence["bytes_b64"], validate=True)
    _require(evidence == {"artifact_ref": _hash(raw), "sha256": _hash(raw), "bytes_b64": base64.b64encode(raw).decode()}, "exact evidence byte binding mismatch")
    source = _source(kind, raw)
    _require(bundle["source"] == {"experiment_id": source["experiment_id"], "experiment_digest": _digest(source), "evidence": [evidence]} and _equal(bundle["configuration"], source["configuration"]), "source/configuration mismatch")
    _require(set(bundle["runtimes"]) == {role}, "unexpected native providers")
    runtime = bundle["runtimes"][role]
    projection = runtime_projection(_without(runtime, "engine") if role == "scr" else runtime, role=role, profile=profile)
    if role == "scr":
        engine = runtime["engine"]
        _keys(engine, {"sha256", "byte_count", "source_binding"})
        _require(isinstance(engine["sha256"], str) and re.fullmatch("sha256:[a-f0-9]{64}", engine["sha256"]) and type(engine["byte_count"]) is int and 1 <= engine["byte_count"] <= 33554432 and engine["source_binding"] == "operator_asserted_not_attested", "invalid engine identity")
        projection["engine"] = engine
    step, = bundle["steps"]
    _step(kind, source, evidence["artifact_ref"], step)
    _verification(kind, source, evidence["artifact_ref"], bundle, bundle["verification"])
    receipts = bundle.get("replay_receipts", [])
    _require(isinstance(receipts, list) and len(receipts) <= 1, "invalid replay receipt count")
    for receipt in receipts:
        _keys(receipt, {"schema", "source_bundle_digest", "replayed_bundle_digest", "numerical_match", "verification", "admission", "replay_id"})
        _require(receipt["schema"] == "ciw." + kind + "-replay.v1" and receipt["replayed_bundle_digest"] == bundle["bundle_digest"] and receipt["source_bundle_digest"] != bundle["bundle_digest"] and receipt["numerical_match"] is True and receipt["admission"] == "not_performed" and receipt["replay_id"] == _digest(_without(receipt, "replay_id")), "replay receipt content mismatch")
        _require(receipt["verification"]["subject_ref"] == receipt["source_bundle_digest"] and _equal(receipt["verification"]["reproduction"], step), "replay verification differs from fresh step")
        # Source verification requires the original bundle in compare(); still
        # reject a forged authority claim during standalone inspection.
        v = receipt["verification"]
        _require(v.get("schema") == _VERIFY and v.get("independent") is False and v.get("authority") == _AUTHORITY and v.get("outcome") == "passed" and v.get("method") == "same_runtime_fresh_occurrence_reproduction" and v.get("verification_id") == _hash(_VERIFY.encode() + b"\0" + canonical(_without(v, "verification_id"))), "invalid replay verification")
    return kind, source, evidence["artifact_ref"], projection


def inspect_declared_session(profile, session, *, subject_bytes=None):
    try:
        if subject_bytes is not None:
            _require(_equal(bounded_json(subject_bytes, max_bytes=4194304), session), "transport bytes differ from inspected subject")
        kind, _, _, runtime = _inspect(profile, session)
        return {"schema": "icrh.declared-workload-report.v1", "status": "CONFORMANT", "profile_id": profile["profile_id"],
                "subject_ref": session["bundle_digest"], "runtime": runtime, "numerical_replay": "not_performed_by_inspection",
                "behavior_check": "independent_integer_jacobi_oracle" if kind == "numerical-heat" else "native_eligibility_not_independently_recomputed",
                "replay_source_binding": "requires_original_bundle" if session.get("replay_receipts") else "not_applicable",
                "authority": deepcopy(_AUTHORITY)}
    except (KeyError, TypeError, ValueError, IndexError, OverflowError, RecursionError) as exc:
        raise ContractRefusal(str(exc)) from exc


def compare_declared_replay(profile, original, original_bytes, replayed, replayed_bytes):
    try:
        first = inspect_declared_session(profile, original, subject_bytes=original_bytes)
        second = inspect_declared_session(profile, replayed, subject_bytes=replayed_bytes)
        kind, source, evidence, _ = _inspect(profile, original)
        receipt, = replayed["replay_receipts"]
        _require(receipt["source_bundle_digest"] == original["bundle_digest"] and _equal(first["runtime"], second["runtime"]) and _equal(original["source"], replayed["source"]) and original["session_id"] != replayed["session_id"], "replay changed source/runtime or reused occurrence")
        _verification(kind, source, evidence, original, receipt["verification"])
        old_occurrences = {original["steps"][0]["execution_id"], original["verification"]["reproduction"]["execution_id"]}
        new_occurrences = {replayed["steps"][0]["execution_id"], replayed["verification"]["reproduction"]["execution_id"]}
        _require(old_occurrences.isdisjoint(new_occurrences), "replay reused a prior reproduction occurrence")
        return {"schema": "icrh.declared-workload-comparison.v1", "profile_id": profile["profile_id"],
                "replay_receipt": {"outcome": "REPLAY_PASSED", "source_ref": original["bundle_digest"], "replayed_ref": replayed["bundle_digest"]},
                "authority": deepcopy(_AUTHORITY)}
    except (KeyError, TypeError, ValueError, IndexError, OverflowError, RecursionError) as exc:
        raise ContractRefusal(str(exc)) from exc
