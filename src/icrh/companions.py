"""Independent bounded scalar SRA/JSPT/PLSR composition checks."""
from copy import deepcopy
import json
import math
import re

from .canonical import bounded_json, canonical
from .declared import _digest, _equal, _graph, _hash, _keys, _require, _text, _without, inspect_declared_session
from .declared_profiles import profile_spec
from .integrated_profiles import PINS

POLICY = {"companion_execution": "selected_function_only", "model_semantics": "continuous_scalar_state_derivative",
          "model_parameter_uncertainty": "declared_exact", "cross_covariance": "not_applicable_single_declared_input",
          "covariance": "declared_input_only_first_order", "coordinate_metric": "declared_SI_scalar",
          "stability_scope": "continuous_linear_surrogate_e_dot_equals_J_e", "lyapunov_probe": "native_x_star_argument_in_linear_surrogate",
          "equilibrium_status": "not_established", "observability": "not_evaluated", "certificate_authentication": "not_performed", "rank_absolute_tolerance": 1e-10}
TOOLS = ("jspt.jacobian_at", "jspt.local_structure", "jspt.first_order_covariance", "lyapunov.evaluate")
JSPT = {"repo": "giasonpooni/Jacobian-Sensitivity-Propagation-Testbed", "sha": PINS["schematic-companions"]["jspt"]["revision"], "import": "sensitivity"}
PLSR = {"repo": "giasonpooni/Parameterized-Lyapunov-Stability-Runtime", "sha": PINS["schematic-companions"]["plsr"]["revision"], "import": "lyapunov"}
PROVENANCE = {"kind": "adapter_call_record", "authentication": "not_authenticated", "kernel_revision_status": "declared_pin_not_verified", "independent_verification": "not_claimed"}


def _finite(value, low=-1e6, high=1e6):
    _require(type(value) in (int, float) and math.isfinite(value) and low <= value <= high, "invalid declared scalar")


def source(raw):
    value = bounded_json(raw, max_bytes=262144)
    _keys(value, {"schema", "experiment_id", "configuration", "schematic", "function_id"})
    _require(value["schema"] == "ciw.schematic-companions-source.v1" and _equal(value["configuration"], POLICY), "unsupported companion semantics")
    _text(value["experiment_id"])
    _text(value["function_id"])
    nodes = _graph(value["schematic"])
    _require(len(nodes) <= 252 and len(value["schematic"]["edges"]) <= 1020, "insufficient certificate budget")
    target = nodes[value["function_id"]]
    attrs = target["attrs"]
    _require(set(attrs) <= {"class", "model_ref", "x_star", "c", "law", "chart", "units", "sigma_x", "rank", "invisible_dim"}, "unsupported function declarations cannot be silently ignored")
    _require(target["kind"] == "function" and attrs.get("model_ref") == "jspt.reference.quadratic_drag" and attrs.get("class") in ("nonlinear", "unknown") and attrs.get("chart") == "identity" and attrs.get("units") == "SI", "undeclared scalar companion model")
    _require(isinstance(attrs.get("x_star"), list) and len(attrs["x_star"]) == 1, "scalar companion requires one coordinate")
    _finite(attrs["x_star"][0])
    _finite(attrs.get("c"), 0)
    if "sigma_x" in attrs:
        _require(isinstance(attrs["sigma_x"], list) and len(attrs["sigma_x"]) == 1 and isinstance(attrs["sigma_x"][0], list) and len(attrs["sigma_x"][0]) == 1, "invalid declared scalar covariance")
        _finite(attrs["sigma_x"][0][0], 0, 1e12)
    for identifier in _ids(value["function_id"]):
        _require(identifier not in nodes or nodes[identifier]["kind"] == "certificate", "certificate collides with declared node")
    return value


def _ids(target):
    return tuple(prefix + target for prefix in ("cert:jspt:", "cert:jspt.structure:", "cert:jspt.cov:", "cert:lyapunov:"))


def _native(namespace, value):
    return _hash(namespace.encode() + b"\0" + json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode())


def upstream(bundle, source):
    parent = bundle["upstream_assessment"]
    inspect_declared_session(profile_spec("schematic-assessment"), parent)
    step = parent["steps"][0]
    graph = step["result"]["data"]["schematic"]
    expected = {"bundle_id": parent["bundle_digest"], "result_id": step["result_id"], "numerical_result_id": step["numerical_result_id"], "graph_digest": _digest(graph)}
    _require(_equal(bundle["upstream_binding"], expected) and _equal(source["schematic"], graph), "companion declaration differs from retained upstream assessment")


def numerical_projection(value):
    value = deepcopy(value)
    event = value["events"][0]
    if event["result"] == "SAMPLED":
        replacements = {event["detail"]["result_ref"]: "$current_jacobian_result", event["detail"]["execution_ref"]: "$current_jacobian_execution"}
        def substitute(item):
            if isinstance(item, dict): return {k: substitute(v) for k, v in item.items()}
            if isinstance(item, list): return [substitute(v) for v in item]
            return replacements.get(item, item) if isinstance(item, str) else item
        value = substitute(value)
    return {"operation_id": "ciw.schematic-companions.v1", "data": value}


def _close(actual, expected, message):
    _require(type(actual) in (int, float) and math.isfinite(actual) and math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-12), message)


def data(source, value):
    _keys(value, {"schematic", "function_id", "decisions_before", "events", "decisions_after", "scope"})
    target = source["function_id"]
    _require(value["function_id"] == target and _equal(value["scope"], POLICY), "companion result exceeds declared scope")
    original, nodes = _graph(source["schematic"]), _graph(value["schematic"])
    ids = _ids(target)
    _require(_equal(value["schematic"]["meta"], source["schematic"]["meta"]) and set(original) <= set(nodes) and not set(nodes) - set(original) - set(ids), "companion altered declared node identities")
    for identifier, old in original.items():
        if identifier in ids: continue
        new = deepcopy(nodes[identifier])
        expected = deepcopy(old)
        if identifier == target:
            for field in ("rank", "invisible_dim"):
                new["attrs"].pop(field, None)
                expected["attrs"].pop(field, None)
        if not _equal(new, expected):
            expected["attrs"].update(historical_result="SAMPLED", result="NOT_ELIGIBLE", currentness="stale", stale_reason="missing, stale, ambiguous or superseded Jacobian/covariance input binding")
            _require(old["kind"] == "certificate" and old["attrs"].get("result") == "SAMPLED" and _equal(new, expected), "companion altered unrelated evidence")
    edges = source["schematic"]["edges"]
    additions = [{"kind": "certifies" if identifier == ids[3] else "linearizes", "src": identifier, "dst": target, "attrs": {}} for identifier in ids if identifier not in original and identifier in nodes]
    _require(_equal(value["schematic"]["edges"], edges + additions), "companion changed declared topology")
    events = value["events"]
    _require(isinstance(events, list) and len(events) == 4, "missing companion outcomes")
    for i, event in enumerate(events):
        _keys(event, {"tool", "owner", "node_id", "result", "detail"})
        _require(event["tool"] == TOOLS[i] and event["owner"] == ("plsr" if i == 3 else "jspt") and event["node_id"] == target and event["result"] in ("SAMPLED", "REFUSED", "NOT_CHECKED", "NOT_ELIGIBLE") and isinstance(event["detail"], dict), "invalid native companion outcome")
        if "pin" in event["detail"]: _require(event["detail"]["pin"] == (PLSR if i == 3 else JSPT), "native event provider substitution")
    for name in ("decisions_before", "decisions_after"):
        known = original[target]["attrs"]["class"] == "nonlinear"
        required_tools = [TOOLS[0]] + (["jspt.sweep_perturbation_scale"] if known else []) + ["jspt.check_coordinate_consistency", *TOOLS[1:]]
        _require(isinstance(value[name], list) and len(value[name]) == len(required_tools), "incomplete native eligibility table")
        seen_tools = []
        for decision in value[name]:
            _keys(decision, {"tool", "owner", "node_id", "status", "reason"})
            for item in decision.values(): _text(item)
            _require(decision["node_id"] == target and decision["status"] in ("ELIGIBLE", "NOT_ELIGIBLE") and decision["owner"] == ("plsr" if decision["tool"] == "lyapunov.evaluate" else "jspt"), "eligibility cannot claim execution")
            if not known or decision["tool"] == "jspt.check_coordinate_consistency":
                _require(decision["status"] == "NOT_ELIGIBLE", "unknown model or identity chart cannot become eligible")
            elif decision["tool"] in (TOOLS[0], "jspt.sweep_perturbation_scale"):
                _require(decision["status"] == "ELIGIBLE", "declared scalar model eligibility differs")
            seen_tools.append(decision["tool"])
        _require(seen_tools == required_tools, "native eligibility tool set/order differs")
    attrs = original[target]["attrs"]
    if attrs["class"] == "unknown": _require(all(e["result"] == "NOT_ELIGIBLE" for e in events), "unknown model class executed")
    if "sigma_x" not in attrs: _require(events[2]["result"] == "NOT_ELIGIBLE", "input covariance invented")
    if events[0]["result"] != "SAMPLED":
        _require(all(e["result"] != "SAMPLED" for e in events[1:]), "dependent result lacks fresh Jacobian")
        return
    cert = nodes[ids[0]]["attrs"]
    binding = cert["binding"]
    _keys(binding, {"schema", "operation", "execution_id", "declaration_id", "call_inputs", "kernel", "provenance", "result_id"})
    _require(isinstance(binding["execution_id"], str) and re.fullmatch(r"sra-execution:[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", binding["execution_id"]), "invalid native Jacobian occurrence")
    ports = []
    for edge in edges:
        if edge["kind"] in ("input", "output", "actuates") and target in (edge["src"], edge["dst"]):
            other = original[edge["dst"] if edge["src"] == target else edge["src"]]
            ports.append({"edge": edge["kind"], "src": edge["src"], "dst": edge["dst"], "attrs": edge["attrs"], "node_kind": other["kind"], "node_attrs": other["attrs"]})
    declaration = {"target": target, "function": _without(attrs, "rank", "invisible_dim", "sigma_x"), "ports": ports}
    jacobian = -2 * float(attrs["c"]) * abs(float(attrs["x_star"][0]))
    _require(isinstance(cert["A"], list) and len(cert["A"]) == 1 and isinstance(cert["A"][0], list) and len(cert["A"][0]) == 1, "scalar derivative dimensions differ")
    _finite(cert["A"][0][0], -2e12, 0)
    _require(cert["A"] == [[jacobian]] and cert.get("fixture") is False and cert.get("owner") == "jspt" and cert.get("result") == "SAMPLED" and cert.get("tool") == TOOLS[0] and cert.get("pin") == JSPT["repo"] + "@" + JSPT["sha"], "native Jacobian differs from analytical scalar derivative")
    _require(binding["schema"] == "NsJacobianBinding@0.1" and binding["operation"] == TOOLS[0] and _equal(binding["kernel"], JSPT) and _equal(binding["provenance"], PROVENANCE) and binding["declaration_id"] == _native("sra.declaration.v1", declaration) and _equal(binding["call_inputs"], {"model_ref": attrs["model_ref"], "x_star": [float(attrs["x_star"][0])], "parameters": {"c": float(attrs["c"])}}), "native Jacobian declaration binding mismatch")
    _require(binding["result_id"] == _native("sra.jacobian-result.v1", {**_without(binding, "result_id"), "A": cert["A"]}) and events[0]["detail"].get("result_ref") == binding["result_id"] and events[0]["detail"].get("execution_ref") == binding["execution_id"] and events[0]["detail"].get("A") == cert["A"], "native Jacobian result binding mismatch")
    for i in range(1, 4):
        if events[i]["result"] != "SAMPLED": continue
        dependent = nodes[ids[i]]["attrs"]
        _require(dependent.get("source_result_ref") == binding["result_id"] and dependent.get("source_execution_ref") == binding["execution_id"] and dependent.get("tool") == TOOLS[i] and dependent.get("result") == "SAMPLED" and dependent.get("owner") == events[i]["owner"], "dependent certificate uses another Jacobian")
        if i == 1:
            rank = int(abs(jacobian) > 1e-10)
            _require(type(dependent["rank"]) is int and dependent["rank"] == rank and type(events[i]["detail"]["rank"]) is int and events[i]["detail"]["rank"] == rank and type(events[i]["detail"]["invisible_dim"]) is int and events[i]["detail"]["invisible_dim"] == 1-rank and isinstance(dependent["visible"], list) and len(dependent["visible"]) == rank and isinstance(dependent["invisible"], list) and len(dependent["invisible"]) == 1-rank and isinstance(dependent["singular_values"], list) and len(dependent["singular_values"]) == 1, "local scalar structure fails independent oracle")
            _close(dependent["singular_values"][0], abs(jacobian), "scalar singular value fails oracle")
            for basis in dependent["visible"] + dependent["invisible"]:
                _require(isinstance(basis, list) and len(basis) == 1, "scalar basis dimension mismatch")
                _require(type(basis[0]) in (int, float) and math.isfinite(basis[0]), "scalar basis must be finite nonboolean")
                _close(abs(basis[0]), 1.0, "scalar basis must have unit norm")
            _require(type(nodes[target]["attrs"].get("rank")) is int and nodes[target]["attrs"]["rank"] == rank and type(nodes[target]["attrs"].get("invisible_dim")) is int and nodes[target]["attrs"]["invisible_dim"] == 1-rank, "function structure differs from native certificate")
        elif i == 2:
            _require(_equal(dependent["sigma_x"], attrs["sigma_x"]) and dependent["exact_for_affine"] is False and _equal(events[i]["detail"]["sigma_y"], dependent["sigma_y"]), "covariance binding or nonlinear scope mismatch")
            _require(isinstance(dependent["sigma_y"], list) and len(dependent["sigma_y"]) == 1 and isinstance(dependent["sigma_y"][0], list) and len(dependent["sigma_y"][0]) == 1, "scalar covariance dimension mismatch")
            _close(dependent["sigma_y"][0][0], jacobian * attrs["sigma_x"][0][0] * jacobian, "first-order covariance fails independent oracle")
        else:
            _require(dependent["A"] == [[jacobian]] and len(dependent["P"]) == 1 and len(dependent["P"][0]) == 1, "Lyapunov surrogate mismatch")
            p = dependent["P"][0][0]
            _close(2 * jacobian * p, -1, "continuous scalar Lyapunov equation fails oracle")
            _close(dependent["V"], p * attrs["x_star"][0]**2, "Lyapunov value fails oracle")
            _close(dependent["decrease"], 2 * jacobian * p * attrs["x_star"][0]**2, "Lyapunov decrease fails oracle")
            for field in ("V", "decrease", "verdict"): _require(events[i]["detail"][field] == dependent[field], "Lyapunov event/certificate mismatch")
            _require(dependent["verdict"] == "certified" and jacobian < 0 and p > 0, "nondecaying scalar surrogate claimed certified")
