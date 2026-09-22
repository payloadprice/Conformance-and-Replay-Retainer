"""Read-only conformance and replay comparison for CIW's telemetry session."""

from __future__ import annotations

import base64
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from fractions import Fraction
import math
import re
from typing import Any

from .canonical import (
    ContractRefusal,
    bounded_json,
    bytes_digest,
    canonical,
    content_digest,
    domain_digest,
    identity_digest,
    require_digest,
    require_exact_keys,
)
from .contracts import (
    CLAIM_SCOPE,
    REPLAY_SCHEMA,
    build_manifest,
    build_report,
    is_reconciled_profile,
    profile_digest,
    runtime_projection,
    validate_manifest,
    validate_profile,
)
from .reconciliation import (
    cbsr_numerical_projection,
    compare_cbsr_states,
    validate_cbsr_step,
    validate_declaration,
    validate_native_identity as validate_cbsr_native_identity,
)


CIW_SESSION_SCHEMA = "ciw.telemetry-session.v1"
CIW_SOURCE_SCHEMA = "ciw.telemetry-source.v1"
RESULT_SCHEMA = "notation.instrument.result-artifact.v1"
VERIFICATION_SCHEMA = "notation.instrument.verification-artifact.v1"
MAX_SOURCE_BYTES = 1_048_576


# `set:replay-binding.v1` is a fixed verifier contract in this profile.  Its
# bases and limitations are part of the verifier identity, rather than
# claimant-provided prose that can be resealed into a stronger assertion.
SET_REPLAY_BINDING_CHECKS = [
    {
        "name": "retained-content-and-exchange-binding",
        "outcome": "passed",
        "basis": "Exact evidence bytes, source batch, request/result digests, operation/runtime pins and ordered input graph.",
    },
    {
        "name": "numerical-replay",
        "outcome": "passed",
        "basis": "Exact canonical numerical-output comparison against caller-controlled fresh replay; SET does not execute producers.",
    },
]
SET_REPLAY_BINDING_LIMITATIONS = [
    "Computational binding/replay only; no physical truth, calibration, model adequacy, unique fault isolation, or admission authority.",
    "Runtime declarations must be checked against independently configured trusted source/interpreter pins by the replay executor.",
    "A replay receipt is not a signature or independent attestation; do not trust a receipt supplied by the subject.",
]


def _b64(value: Any, *, name: str, max_bytes: int = MAX_SOURCE_BYTES) -> bytes:
    if not isinstance(value, str):
        raise ContractRefusal(f"{name} must be base64 text")
    try:
        raw = base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as exc:
        raise ContractRefusal(f"{name} is not valid base64") from exc
    if len(raw) > max_bytes:
        raise ContractRefusal(f"{name} exceeds {max_bytes} bytes")
    return raw


def _finite(value: Any, name: str) -> float | int:
    if type(value) not in (int, float):
        raise ContractRefusal(f"{name} must be a finite real number")
    try:
        finite = math.isfinite(value)
    except (OverflowError, ValueError) as exc:
        raise ContractRefusal(f"{name} must be a finite real number") from exc
    if not finite:
        raise ContractRefusal(f"{name} must be a finite real number")
    return value


def _instant(epoch: str, seconds: float | int) -> str:
    _utc(epoch, "telemetry epoch")
    _finite(seconds, "mapped time")
    try:
        start = datetime.fromisoformat(epoch.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractRefusal("telemetry epoch is invalid") from exc
    try:
        mapped = start + timedelta(seconds=seconds)
    except OverflowError as exc:
        raise ContractRefusal("mapped time is outside the supported UTC range") from exc
    if (mapped - start).total_seconds() != seconds:
        raise ContractRefusal("mapped time cannot be represented at microsecond precision")
    return mapped.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _utc(value: Any, name: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?Z", value
    ):
        raise ContractRefusal(f"{name} must be an explicit UTC date and time")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractRefusal(f"{name} is invalid") from exc
    if parsed.tzinfo is None:
        raise ContractRefusal(f"{name} must include UTC")
    return value


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ContractRefusal(f"{name} must be a nonempty string")
    return value


def _validate_source(source: Any) -> dict[str, Any]:
    source = require_exact_keys(
        source,
        {
            "schema", "samples", "channel_id", "frame", "clock_basis", "epoch",
            "clock_mapping_ref", "frame_mapping_ref", "mappings", "crosscov_policy",
            "covariance_status", "covariance", "calibration_refs", "admission_ref",
        },
        name="retained telemetry source",
    )
    if source["schema"] != CIW_SOURCE_SCHEMA:
        raise ContractRefusal("unsupported retained telemetry source schema")
    samples = source["samples"]
    if not isinstance(samples, list) or not 1 <= len(samples) <= 32:
        raise ContractRefusal("telemetry source must contain 1 to 32 samples")
    units: set[str] = set()
    for index, sample in enumerate(samples):
        sample = require_exact_keys(sample, {"name", "value", "unit", "event_time", "received_at"}, name="telemetry sample")
        _text(sample["name"], "telemetry sample name")
        _text(sample["unit"], "telemetry sample unit")
        _finite(sample["value"], "telemetry sample value")
        _finite(sample["event_time"], "telemetry sample event_time")
        _finite(sample["received_at"], "telemetry sample received_at")
        _instant(source["epoch"], sample["event_time"])
        _instant(source["epoch"], sample["received_at"])
        units.add(sample["unit"])
    if len(units) != 1:
        raise ContractRefusal("bounded telemetry profile accepts one scalar unit per window")
    frame = require_exact_keys(source["frame"], {"id", "semantics"}, name="telemetry frame")
    _text(frame["id"], "telemetry frame id")
    _text(frame["semantics"], "telemetry frame semantics")
    _text(source["clock_basis"], "telemetry clock basis")
    _text(source["channel_id"], "telemetry channel_id")
    _text(source["clock_mapping_ref"], "telemetry clock_mapping_ref")
    _text(source["frame_mapping_ref"], "telemetry frame_mapping_ref")
    _text(source["admission_ref"], "telemetry admission_ref")
    expected_maps = {
        "clock": {"ref": source["clock_mapping_ref"], "kind": "identity",
                  "source": source["clock_basis"], "target": source["clock_basis"], "epoch": source["epoch"]},
        "frame": {"ref": source["frame_mapping_ref"], "kind": "identity",
                  "source": frame["id"], "target": frame["id"]},
    }
    if source["mappings"] != expected_maps:
        raise ContractRefusal("v1 telemetry profile requires fully declared identity clock and frame mappings")
    if source["crosscov_policy"] not in {"declared", "declared_zero"}:
        raise ContractRefusal("unknown cross-covariance cannot enter the telemetry profile")
    if source["covariance_status"] not in {"reported", "estimated", "propagated"} or source["covariance"] is None:
        raise ContractRefusal("telemetry profile requires declared source covariance")
    covariance = source["covariance"]
    if not isinstance(covariance, list) or len(covariance) != len(samples):
        raise ContractRefusal("telemetry covariance dimensions differ from samples")
    for row in covariance:
        if not isinstance(row, list) or len(row) != len(samples):
            raise ContractRefusal("telemetry covariance must be a full square matrix")
        for entry in row:
            _finite(entry, "telemetry covariance entry")
    for i, row in enumerate(covariance):
        for j, entry in enumerate(row):
            if entry != covariance[j][i]:
                raise ContractRefusal("telemetry covariance must be explicitly symmetric")
    if source["crosscov_policy"] == "declared_zero" and any(
        covariance[i][j] != 0 for i in range(len(covariance)) for j in range(len(covariance)) if i != j
    ):
        raise ContractRefusal("declared-zero source cross-covariance has a nonzero off-diagonal")
    if not isinstance(source["calibration_refs"], list) or any(
        not isinstance(reference, str) or not reference for reference in source["calibration_refs"]
    ):
        raise ContractRefusal("telemetry calibration or admission declaration is invalid")
    return source


def _validate_source_batch(source: dict[str, Any], batch: Any, evidence_ref: str) -> dict[str, Any]:
    batch = require_exact_keys(
        batch,
        {
            "schema", "batch_id", "observed_at", "received_at", "clock_basis", "components",
            "covariance", "source_artifact_refs", "admission_ref", "admission_status",
            "calibration_refs", "telemetry",
        },
        name="PPDA observation batch",
    )
    if batch["schema"] != "notation.instrument.observation-batch.v1":
        raise ContractRefusal("PPDA result has unsupported observation schema")
    if batch["batch_id"] != "batch:" + evidence_ref.split(":", 1)[-1]:
        raise ContractRefusal("PPDA batch_id is not bound to retained evidence")
    expected_components = [{key: sample[key] for key in ("name", "value", "unit")} for sample in source["samples"]]
    if batch["components"] != expected_components:
        raise ContractRefusal("PPDA components differ from retained source samples")
    if batch["clock_basis"] != source["clock_basis"] or batch["calibration_refs"] != source["calibration_refs"]:
        raise ContractRefusal("PPDA clock or calibration binding differs from source")
    if batch["admission_ref"] != source["admission_ref"] or batch["admission_status"] != "reference_only":
        raise ContractRefusal("PPDA admission declaration differs from retained source semantics")
    if batch["source_artifact_refs"] != [evidence_ref]:
        raise ContractRefusal("PPDA source artifact binding is unresolved")
    telemetry = batch["telemetry"]
    expected_telemetry = {
        "channel_id": source["channel_id"],
        "sample_times": [sample["event_time"] for sample in source["samples"]],
        "received_times": [sample["received_at"] for sample in source["samples"]],
        "clock_mapping_ref": source["clock_mapping_ref"],
        "frame_mapping_ref": source["frame_mapping_ref"],
        "crosscov_policy": source["crosscov_policy"],
        "epoch": source["epoch"],
    }
    if telemetry != expected_telemetry:
        raise ContractRefusal("PPDA telemetry declarations differ from raw source")
    expected_covariance = {
        "status": source["covariance_status"],
        "variables": [sample["name"] for sample in source["samples"]],
        "units": [sample["unit"] for sample in source["samples"]],
        "matrix": source["covariance"],
        "frame": source["frame"],
        "method": "caller-declared full temporal covariance",
        "source_refs": [evidence_ref],
        "calibration_refs": source["calibration_refs"],
        "numerical_status": "unchecked",
    }
    if batch["covariance"] != expected_covariance:
        raise ContractRefusal("PPDA covariance differs from retained source declaration")
    expected_observed = _instant(source["epoch"], max(sample["event_time"] for sample in source["samples"]))
    expected_received = _instant(source["epoch"], max(sample["received_at"] for sample in source["samples"]))
    if batch["observed_at"] != expected_observed or batch["received_at"] != expected_received:
        raise ContractRefusal("PPDA batch timestamps differ from retained raw observations")
    return batch


def _expected_ppda_request(source: dict[str, Any], evidence_ref: str) -> dict[str, Any]:
    samples = source["samples"]
    return {
        "batch_id": "batch:" + evidence_ref.split(":", 1)[-1],
        "observed_at": _instant(source["epoch"], max(row["event_time"] for row in samples)),
        "received_at": _instant(source["epoch"], max(row["received_at"] for row in samples)),
        "clock_basis": source["clock_basis"],
        "components": [{key: row[key] for key in ("name", "value", "unit")} for row in samples],
        "covariance_status": source["covariance_status"],
        "covariance": deepcopy(source["covariance"]),
        "frame": deepcopy(source["frame"]),
        "covariance_method": "caller-declared full temporal covariance",
        "covariance_source_refs": [evidence_ref],
        "source_artifact_refs": [evidence_ref],
        "admission_ref": source["admission_ref"],
        "calibration_refs": deepcopy(source["calibration_refs"]),
        "telemetry": {
            "channel_id": source["channel_id"],
            "sample_times": [row["event_time"] for row in samples],
            "received_times": [row["received_at"] for row in samples],
            "clock_mapping_ref": source["clock_mapping_ref"],
            "frame_mapping_ref": source["frame_mapping_ref"],
            "crosscov_policy": source["crosscov_policy"],
            "epoch": source["epoch"],
        },
    }


def _vector(value: Any, name: str, *, count: int | None = None) -> list[float | int]:
    if not isinstance(value, list) or not value or len(value) > 64:
        raise ContractRefusal(f"{name} must be a nonempty vector of at most 64 finite numbers")
    if count is not None and len(value) != count:
        raise ContractRefusal(f"{name} has an unsupported dimension")
    for item in value:
        _finite(item, name)
    return value


def _matrix(value: Any, name: str, *, rows: int, columns: int, symmetric: bool = False) -> list[list[float | int]]:
    if not isinstance(value, list) or len(value) != rows:
        raise ContractRefusal(f"{name} has an unsupported row dimension")
    for row in value:
        if not isinstance(row, list) or len(row) != columns:
            raise ContractRefusal(f"{name} has an unsupported column dimension")
        for item in row:
            _finite(item, name)
    if symmetric:
        if rows != columns or any(value[i][j] != value[j][i] for i in range(rows) for j in range(columns)):
            raise ContractRefusal(f"{name} must be explicitly symmetric")
        if any(value[index][index] < 0 for index in range(rows)):
            raise ContractRefusal(f"{name} has a negative diagonal")
    return value


def _string_vector(value: Any, name: str, *, count: int) -> list[str]:
    if not isinstance(value, list) or len(value) != count:
        raise ContractRefusal(f"{name} has an unsupported dimension")
    if any(not isinstance(item, str) or not item for item in value):
        raise ContractRefusal(f"{name} must contain nonempty strings")
    return value


def _validate_configuration(configuration: Any, *, reconciled: bool = False) -> dict[str, Any]:
    """Validate the scalar fixed CIW configuration before following its links."""
    configuration = require_exact_keys(
        configuration, {"window", "gsie"} | ({"cbsr"} if reconciled else set()), name="telemetry configuration"
    )
    if reconciled:
        validate_declaration(configuration["cbsr"])
    window = require_exact_keys(
        configuration["window"],
        {"start", "end", "received_by", "decision_time", "sample_period", "max_lateness"},
        name="telemetry window",
    )
    for key, value in window.items():
        _finite(value, f"telemetry window {key}")
    start, end = window["start"], window["end"]
    if start >= end or window["sample_period"] <= 0 or window["max_lateness"] < 0:
        raise ContractRefusal("telemetry window has invalid duration, period, or lateness")
    if not end <= window["received_by"] <= window["decision_time"]:
        raise ContractRefusal("telemetry window violates causal receipt and decision ordering")
    try:
        positions = (Fraction(end) - Fraction(start)) / Fraction(window["sample_period"])
    except (OverflowError, ZeroDivisionError, ValueError) as exc:
        raise ContractRefusal("telemetry window has unsupported numerical coordinates") from exc
    if positions.denominator != 1 or not 1 <= positions <= 32:
        raise ContractRefusal("telemetry window must contain 1 to 32 exact regular positions")

    gsie = require_exact_keys(
        configuration["gsie"],
        {
            "prior", "dynamics", "observation_model", "target_time", "variables", "frame",
            "prior_measurement_crosscov_policy", "feature_observation_semantics",
        },
        name="GSIE declaration",
    )
    prior = require_exact_keys(
        gsie["prior"], {"time", "mean", "covariance", "frame_id", "units", "state_id"}, name="GSIE prior"
    )
    _finite(prior["time"], "GSIE prior time")
    mean = _vector(prior["mean"], "GSIE prior mean")
    # This initial profile admits a scalar state and a scalar STFE feature only.
    if len(mean) != 1:
        raise ContractRefusal("telemetry v1 requires a scalar GSIE state")
    _matrix(prior["covariance"], "GSIE prior covariance", rows=1, columns=1, symmetric=True)
    _text(prior["frame_id"], "GSIE prior frame_id")
    _string_vector(prior["units"], "GSIE prior units", count=1)
    _text(prior["state_id"], "GSIE prior state_id")

    dynamics = require_exact_keys(
        gsie["dynamics"], {"matrix", "process_covariance", "model_id"}, name="GSIE dynamics"
    )
    _matrix(dynamics["matrix"], "GSIE dynamics matrix", rows=1, columns=1)
    _matrix(dynamics["process_covariance"], "GSIE process covariance", rows=1, columns=1, symmetric=True)
    _text(dynamics["model_id"], "GSIE dynamics model_id")

    observation_model = require_exact_keys(
        gsie["observation_model"], {"matrix", "model_id"}, name="GSIE observation model"
    )
    _matrix(observation_model["matrix"], "GSIE observation matrix", rows=1, columns=1)
    _text(observation_model["model_id"], "GSIE observation model_id")

    _finite(gsie["target_time"], "GSIE target_time")
    if gsie["target_time"] != end or gsie["target_time"] <= prior["time"]:
        raise ContractRefusal("GSIE target_time must equal the window end and follow the prior")
    if gsie["prior_measurement_crosscov_policy"] != "declared_zero":
        raise ContractRefusal("telemetry profile requires declared-zero prior-feature cross-covariance")
    if gsie["feature_observation_semantics"] != "window_mean_observes_declared_state_at_window_end":
        raise ContractRefusal("telemetry profile requires its declared feature-to-state semantics")
    _string_vector(gsie["variables"], "GSIE variables", count=1)
    frame = require_exact_keys(gsie["frame"], {"id", "semantics"}, name="GSIE output frame")
    if not all(isinstance(frame[key], str) and frame[key] for key in frame):
        raise ContractRefusal("GSIE output frame is invalid")
    if prior["frame_id"] != frame["id"]:
        raise ContractRefusal("GSIE prior and output frames differ")
    return configuration


def _selected_sample_indexes(source: dict[str, Any], window: dict[str, Any]) -> list[int]:
    selected = [
        index for index, sample in enumerate(source["samples"])
        if window["start"] <= sample["event_time"] < window["end"]
    ]
    try:
        expected_count = int((Fraction(window["end"]) - Fraction(window["start"])) /
                             Fraction(window["sample_period"]))
        expected_times = [Fraction(window["start"]) + index * Fraction(window["sample_period"])
                          for index in range(expected_count)]
    except (OverflowError, ZeroDivisionError, ValueError) as exc:
        raise ContractRefusal("telemetry window has unsupported numerical coordinates") from exc
    if len(selected) != expected_count:
        raise ContractRefusal("telemetry source does not fill the declared regular window")
    if len(selected) != len(source["samples"]):
        raise ContractRefusal("telemetry v1 source must contain only the declared regular window")
    previous_received: Fraction | None = None
    names: set[str] = set()
    for position, sample_index in enumerate(selected):
        sample = source["samples"][sample_index]
        event = Fraction(sample["event_time"])
        received = Fraction(sample["received_at"])
        if event != expected_times[position]:
            raise ContractRefusal("telemetry source sample times are not the declared regular grid")
        if not event <= received <= Fraction(window["received_by"]):
            raise ContractRefusal("telemetry source violates event/receipt/cutoff ordering")
        if received - event > Fraction(window["max_lateness"]):
            raise ContractRefusal("telemetry source exceeds declared maximum lateness")
        if previous_received is not None and received < previous_received:
            raise ContractRefusal("telemetry source delivery order is not nondecreasing")
        if sample["name"] in names:
            raise ContractRefusal("telemetry source repeats a consumed observation reference")
        names.add(sample["name"])
        previous_received = received
    return selected


def _expected_stfe_request(source: dict[str, Any], batch: dict[str, Any], configuration: dict[str, Any],
                           selected: list[int], runtime: dict[str, Any], execution_id: str,
                           created_at: str) -> dict[str, Any]:
    window = configuration["window"]
    covariance = batch["covariance"]["matrix"]
    return {
        "operation_id": "stfe.window-mean.v1",
        "source_batch_ref": batch["batch_id"],
        "source_batch_digest": content_digest(batch),
        "samples": [
            {
                "observation_ref": component["name"],
                "event_time": source["samples"][index]["event_time"],
                "received_at": source["samples"][index]["received_at"],
                "value": component["value"],
                "missing": False,
            }
            for index, component in enumerate(batch["components"])
        ],
        "window": deepcopy(window),
        "channel_id": source["channel_id"],
        "value_unit": batch["components"][0]["unit"],
        "frame": batch["covariance"]["frame"]["id"],
        "clock_basis": batch["clock_basis"],
        "clock_mapping_ref": batch["telemetry"]["clock_mapping_ref"],
        "frame_mapping_ref": batch["telemetry"]["frame_mapping_ref"],
        "calibration_refs": deepcopy(batch["calibration_refs"]),
        "uncertainty": {
            "status": "known",
            "crosscov_policy": batch["telemetry"]["crosscov_policy"],
            "matrix": [[covariance[i][j] for j in selected] for i in selected],
            "observation_refs": [batch["components"][i]["name"] for i in selected],
        },
        "execution_id": execution_id,
        "created_at": created_at,
        "implementation_revision": runtime["revision"],
    }


def _expected_feature_batch(feature: dict[str, Any], source: dict[str, Any], configuration: dict[str, Any]) -> dict[str, Any]:
    artifact = feature["result_artifact"]
    return {
        "schema": "notation.instrument.observation-batch.v1",
        "batch_id": "feature-observation:" + artifact["result_id"].split(":", 1)[-1],
        "observed_at": _instant(source["epoch"], configuration["gsie"]["target_time"]),
        "received_at": _instant(source["epoch"], configuration["window"]["received_by"]),
        "clock_basis": source["clock_basis"],
        "components": deepcopy(artifact["components"]),
        "covariance": deepcopy(artifact["covariance"]),
        "source_artifact_refs": [artifact["result_id"]],
        "admission_ref": "ciw:feature-transport-only",
        "admission_status": "reference_only",
        "calibration_refs": deepcopy(artifact["calibration_refs"]),
    }


def _stfe_reference(prefix: str, value: dict[str, Any]) -> str:
    return prefix + content_digest(value).split(":", 1)[1]


def _stfe_operation_config(request: dict[str, Any]) -> dict[str, Any]:
    return {
        "operation_id": "stfe.window-mean.v1",
        "mode": "causal",
        "window": {key: float(value) for key, value in request["window"].items()},
        "support": "half_open",
        "channel_id": request["channel_id"],
        "value_unit": request["value_unit"],
        "frame": request["frame"],
        "clock_basis": request["clock_basis"],
        "clock_mapping_ref": request["clock_mapping_ref"],
        "frame_mapping_ref": request["frame_mapping_ref"],
        "sample_order": "event_and_receipt_nondecreasing",
        "missingness_policy": "reject",
        "late_data_policy": "reject_beyond_bound",
        "out_of_order_policy": "reject",
        "padding": "none",
        "detrending": "none",
        "window_function": "rectangular",
        "state": "stateless",
        "hop": "caller_declared_window",
        "feature": "arithmetic_mean",
        "backend": "python-fraction-binary64.v1",
    }


def _validate_stfe_receipt(step: dict[str, Any], batch: dict[str, Any], runtime: dict[str, Any],
                           *, source_identity_field: str = "batch_id") -> None:
    """Check STFE's retained provenance records without recomputing its mean."""
    request = step["request"]
    result = require_exact_keys(
        step["result"],
        {"schema", "operation_id", "result_artifact", "window", "quality", "execution", "numerical_result", "numerical_result_id"},
        name="STFE result receipt",
    )
    config = _stfe_operation_config(request)
    config_ref = _stfe_reference("stfe-config:", config)
    samples = deepcopy(request["samples"])
    # STFE's native number reader converts accepted integer tokens to binary64.
    # Hash the native representation while retaining exact request bytes above.
    for sample in samples:
        for key in ("event_time", "received_at", "value"):
            sample[key] = float(sample[key])
    uncertainty = deepcopy(request["uncertainty"])
    if uncertainty["matrix"] is not None:
        uncertainty["matrix"] = [[float(v) for v in row] for row in uncertainty["matrix"]]
    references = [sample["observation_ref"] for sample in samples]
    window = {
        "schema": "notation.stfe.telemetry-window.v1",
        "source_batch_ref": request["source_batch_ref"],
        "source_batch_digest": request["source_batch_digest"],
        "source_observation_refs": references,
        "samples": samples,
        "sample_count": len(samples),
        "missing_count": 0,
        "operation_config": config,
        "calibration_refs": deepcopy(request["calibration_refs"]),
        "uncertainty": uncertainty,
    }
    window["window_id"] = _stfe_reference("stfe-window:", window)
    execution = require_exact_keys(
        result["execution"],
        {
            "execution_id", "operation_id", "operation_config_ref", "implementation_revision", "backend",
            "python_version", "created_at", "reference_status", "replay_ref",
        },
        name="STFE execution record",
    )
    _text(execution["python_version"], "STFE execution python_version")
    if execution["python_version"] != runtime["python_version"]:
        raise ContractRefusal("STFE execution python_version differs from its declared runtime")
    expected_execution = {
        "execution_id": request["execution_id"],
        "operation_id": request["operation_id"],
        "operation_config_ref": config_ref,
        "implementation_revision": request["implementation_revision"],
        "backend": "python-fraction-binary64.v1",
        "python_version": runtime["python_version"],
        "created_at": request["created_at"],
        "reference_status": "caller_declared_not_scr_committed",
        "replay_ref": None,
    }
    if execution != expected_execution or result["window"] != window:
        raise ContractRefusal("STFE receipt provenance differs from its retained request")
    quality = {
        "schema": "notation.stfe.stream-quality.v1",
        "window_ref": window["window_id"],
        "operation_ref": request["operation_id"],
        "execution_ref": request["execution_id"],
        "sample_count": len(samples),
        "missing_count": 0,
        "warmup_status": "complete",
        "sample_period": float(request["window"]["sample_period"]),
        "time_unit": "s",
        "status": "nominal_under_declared_grid",
        "physical_validity": "not_established",
        "clock_mapping_validity": "caller_declared",
    }
    quality["quality_id"] = _stfe_reference("stfe-quality:", quality)
    if result["quality"] != quality:
        raise ContractRefusal("STFE quality record differs from its retained request")
    numerical = require_exact_keys(
        result["numerical_result"],
        {
            "schema", "operation_id", "config", "sample_values", "sample_event_times", "covariance_status",
            "crosscov_policy", "input_covariance", "mean", "variance",
        },
        name="STFE numerical result",
    )
    expected_numerical_bindings = {
        "schema": "notation.stfe.numerical-result.v1",
        "operation_id": request["operation_id"],
        "config": config,
        "sample_values": [sample["value"] for sample in samples],
        "sample_event_times": [sample["event_time"] for sample in samples],
        "covariance_status": request["uncertainty"]["status"],
        "crosscov_policy": request["uncertainty"]["crosscov_policy"],
        "input_covariance": request["uncertainty"]["matrix"],
    }
    if any(numerical[key] != value for key, value in expected_numerical_bindings.items()):
        raise ContractRefusal("STFE numerical record differs from its retained request")
    _finite(numerical["mean"], "STFE numerical mean")
    _finite(numerical["variance"], "STFE numerical variance")
    if numerical["variance"] < 0:
        raise ContractRefusal("STFE propagated variance is negative")
    native_numerical_id = _stfe_reference("stfe-numerical:", numerical)
    if result["numerical_result_id"] != native_numerical_id:
        raise ContractRefusal("STFE numerical result identity does not bind its native numerical record")
    artifact = result["result_artifact"]
    if not isinstance(artifact, dict):
        raise ContractRefusal("STFE result lacks a native artifact")
    if canonical(artifact.get("authority")) != canonical({
        "independent_verification": "not_performed", "may_authorize": False,
    }):
        raise ContractRefusal("STFE artifact authority declaration differs from the fixed telemetry operation")
    if artifact.get("applicability") != "Scalar regular-grid causal window mean; no estimator or physical truth claim":
        raise ContractRefusal("STFE artifact applicability differs from the fixed telemetry operation")
    if canonical(artifact.get("source_binding")) != canonical({
        "batch_ref": batch[source_identity_field], "canonical_json_digest": content_digest(batch),
        "status": "caller_supplied_digest_not_source_authentication",
    }):
        raise ContractRefusal("STFE artifact source binding cannot claim source authentication or admission")
    feature_name = request["channel_id"] + ".mean"
    expected_feature_covariance = {
        "status": "propagated",
        "matrix": [[numerical["variance"]]],
        "variables": [feature_name],
        "units": [request["value_unit"]],
        "frame": {
            "id": "stfe-feature:" + request["frame"],
            "semantics": "feature_space",
            "basis": [feature_name],
        },
        "method": "exact-binary64-rational w R w^T, w_i=1/N; final binary64 rounding",
        "source_refs": [batch[source_identity_field], window["window_id"]],
        "calibration_refs": deepcopy(request["calibration_refs"]),
        "crosscov_policy": request["uncertainty"]["crosscov_policy"],
    }
    if (artifact.get("components") != [{"name": feature_name, "value": numerical["mean"], "unit": request["value_unit"]}]
            or artifact.get("covariance") != expected_feature_covariance):
        raise ContractRefusal("STFE artifact values or covariance differ from its native numerical record")
    expected_inputs = [batch[source_identity_field], window["window_id"], *references]
    expected_models = [request["operation_id"], config_ref, request["clock_mapping_ref"], request["frame_mapping_ref"]]
    require_exact_keys(artifact, {
        "schema", "result_id", "execution_ref", "input_refs", "model_refs", "calibration_refs",
        "created_at", "window_ref", "quality_ref", "numerical_result_id", "components", "covariance",
        "authority", "applicability", "execution_binding", "source_binding",
    }, name="STFE native artifact")
    if (artifact["input_refs"] != expected_inputs or artifact["model_refs"] != expected_models
            or artifact["calibration_refs"] != request["calibration_refs"]
            or artifact["created_at"] != request["created_at"] or artifact["window_ref"] != window["window_id"]
            or artifact["quality_ref"] != quality["quality_id"]
            or artifact["numerical_result_id"] != native_numerical_id):
        raise ContractRefusal("STFE artifact provenance differs from its retained request")


def _validate_gsie_artifact(step: dict[str, Any], feature_batch: dict[str, Any],
                            feature_artifact: dict[str, Any], configuration: dict[str, Any]) -> None:
    """Bind GSIE's typed export and replay snapshot to the declared scalar update."""
    declaration = configuration["gsie"]
    artifact = step["result"]["result_artifact"]
    if not isinstance(artifact, dict):
        raise ContractRefusal("GSIE result lacks a native artifact")
    required = {
        "state_id", "predecessor_state_id", "numerical_result_id", "input_refs", "model_refs", "calibration_refs",
        "components", "covariance", "created_at", "adapter_version", "observation_binding", "replay_binding",
        "diagnostics", "execution_binding", "authority", "applicability",
        "schema", "result_id", "execution_ref", "operation_ref",
    }
    require_exact_keys(artifact, required, name="GSIE native artifact")
    component = artifact["components"]
    if not isinstance(component, list) or len(component) != 1:
        raise ContractRefusal("telemetry v1 GSIE artifact must contain one state component")
    component = require_exact_keys(component[0], {"name", "value", "unit"}, name="GSIE state component")
    if component["name"] != declaration["variables"][0] or component["unit"] != declaration["prior"]["units"][0]:
        raise ContractRefusal("GSIE output component differs from its scalar declaration")
    _finite(component["value"], "GSIE state component value")

    covariance = require_exact_keys(
        artifact["covariance"],
        {"status", "variables", "units", "matrix", "frame", "method", "source_refs", "calibration_refs", "numerical_status"},
        name="GSIE covariance export",
    )
    if (covariance["status"] != "estimated" or covariance["variables"] != declaration["variables"]
            or covariance["units"] != declaration["prior"]["units"]
            or covariance["frame"] != declaration["frame"]
            or covariance["method"] != "Joseph posterior covariance from the declared local linear update"
            or covariance["numerical_status"] != "eligible_under_pinned_exchange_checker"):
        raise ContractRefusal("GSIE covariance metadata differs from its declaration")
    _matrix(covariance["matrix"], "GSIE output covariance", rows=1, columns=1, symmetric=True)
    if covariance["calibration_refs"] != feature_artifact["calibration_refs"]:
        raise ContractRefusal("GSIE covariance calibration references differ from the feature")
    if artifact["calibration_refs"] != feature_artifact["calibration_refs"]:
        raise ContractRefusal("GSIE artifact calibration references differ from the feature")
    if artifact["created_at"] != step["request"]["created_at"]:
        raise ContractRefusal("GSIE artifact created_at differs from its execution request")
    if artifact["adapter_version"] != "geometric-state-inference.exchange.v1":
        raise ContractRefusal("GSIE artifact adapter version is unsupported")
    if artifact["applicability"] != "declared scalar telemetry feature observation model only":
        raise ContractRefusal("GSIE artifact applicability differs from the fixed telemetry operation")
    if artifact["execution_binding"] != {
        "reference_status": "caller_declared",
        "behavior_status": "unverified",
        "components_status": "caller_declared_interpretation",
    }:
        raise ContractRefusal("GSIE artifact execution binding differs from the fixed telemetry operation")
    if canonical(artifact["authority"]) != canonical({
        "may_authorize": False,
        "source_admission": "not_assessed",
        "independent_verification": "not_performed",
    }):
        raise ContractRefusal("GSIE artifact authority declaration differs from the fixed telemetry operation")

    observation_binding = require_exact_keys(
        artifact["observation_binding"],
        {"batch_ref", "canonical_json_digest", "time_origin_utc", "elapsed_seconds", "source_snapshot", "status"},
        name="GSIE observation binding",
    )
    if observation_binding != {
        "batch_ref": feature_batch["batch_id"],
        "canonical_json_digest": content_digest(feature_batch),
        "time_origin_utc": step["request"]["epoch"],
        "elapsed_seconds": declaration["target_time"],
        "source_snapshot": feature_batch,
        "status": "supplied_content_bound_not_authenticated",
    }:
        raise ContractRefusal("GSIE artifact feature observation binding differs from its request")

    replay_binding = require_exact_keys(
        artifact["replay_binding"],
        {"status", "snapshot", "canonical_json_digest", "verification_independence"},
        name="GSIE replay binding",
    )
    if replay_binding["status"] != "local_replay_matched" or replay_binding["verification_independence"] != "not_established":
        raise ContractRefusal("GSIE replay binding has unsupported status")
    snapshot = require_exact_keys(
        replay_binding["snapshot"],
        {"schema", "operation_ref", "prior", "observation", "model", "state_geometry", "noise_policy"},
        name="GSIE replay snapshot",
    )
    if (snapshot["schema"] != "geometric-state-inference.replay.v1"
            or snapshot["operation_ref"] != "geometric-state-inference.update.v1"
            or snapshot["state_geometry"] != "euclidean.v1"
            or snapshot["noise_policy"] != "measurement_independent_of_prior"):
        raise ContractRefusal("GSIE replay snapshot is not the declared scalar update")
    if replay_binding["canonical_json_digest"] != content_digest(snapshot):
        raise ContractRefusal("GSIE replay binding digest does not bind its snapshot")

    prior = require_exact_keys(
        snapshot["prior"],
        {"time", "mean", "covariance", "frame_id", "units", "state_id", "dynamics_model_id", "predecessor_state_id", "operation_ref", "replay"},
        name="GSIE predicted prior snapshot",
    )
    _finite(prior["time"], "GSIE predicted prior time")
    _vector(prior["mean"], "GSIE predicted prior mean", count=1)
    _matrix(prior["covariance"], "GSIE predicted prior covariance", rows=1, columns=1, symmetric=True)
    if (prior["time"] != declaration["target_time"] or prior["frame_id"] != declaration["frame"]["id"]
            or prior["units"] != declaration["prior"]["units"]
            or prior["dynamics_model_id"] != declaration["dynamics"]["model_id"]
            or prior["predecessor_state_id"] != declaration["prior"]["state_id"]
            or prior["operation_ref"] != "geometric-state-inference.predict.v1"):
        raise ContractRefusal("GSIE predicted prior differs from the declared prior and dynamics")
    prediction = require_exact_keys(
        prior["replay"], {"schema", "operation_ref", "prior", "time", "dynamics", "state_geometry"},
        name="GSIE prediction replay snapshot",
    )
    expected_initial_prior = {
        "time": declaration["prior"]["time"],
        "mean": declaration["prior"]["mean"],
        "covariance": declaration["prior"]["covariance"],
        "frame_id": declaration["prior"]["frame_id"],
        "units": declaration["prior"]["units"],
        "state_id": declaration["prior"]["state_id"],
        "dynamics_model_id": None,
        "predecessor_state_id": None,
        "operation_ref": None,
        "replay": None,
    }
    if prediction != {
        "schema": "geometric-state-inference.replay.v1",
        "operation_ref": "geometric-state-inference.predict.v1",
        "prior": expected_initial_prior,
        "time": declaration["target_time"],
        "dynamics": deepcopy(declaration["dynamics"]),
        "state_geometry": "euclidean.v1",
    }:
        raise ContractRefusal("GSIE prediction replay snapshot differs from the declared prior and dynamics")
    expected_prior_state_id = domain_digest(
        "geometric-state-inference.state-transition.v1",
        {"configuration": prediction, "mean": prior["mean"], "covariance": prior["covariance"]},
    )
    if prior["state_id"] != expected_prior_state_id or artifact["predecessor_state_id"] != expected_prior_state_id:
        raise ContractRefusal("GSIE predecessor state identity is not bound to the declared prediction")

    observation = require_exact_keys(
        snapshot["observation"], {"time", "values", "covariance", "frame_id", "units", "observation_id", "evidence_refs"},
        name="GSIE replay observation",
    )
    expected_observation = {
        "time": declaration["target_time"],
        "values": [feature_batch["components"][0]["value"]],
        "covariance": feature_batch["covariance"]["matrix"],
        "frame_id": feature_batch["covariance"]["frame"]["id"],
        "units": feature_batch["covariance"]["units"],
        "observation_id": feature_batch["batch_id"],
        "evidence_refs": [feature_artifact["result_id"]],
    }
    if observation != expected_observation:
        raise ContractRefusal("GSIE replay observation differs from the retained STFE feature")
    model = require_exact_keys(
        snapshot["model"], {"matrix", "model_id", "measurement_geometry", "measurement_units", "measurement_frame_id"},
        name="GSIE replay observation model",
    )
    expected_model = {
        "matrix": declaration["observation_model"]["matrix"],
        "model_id": declaration["observation_model"]["model_id"],
        "measurement_geometry": "euclidean.v1",
        "measurement_units": declaration["prior"]["units"],
        "measurement_frame_id": declaration["frame"]["id"],
    }
    if model != expected_model:
        raise ContractRefusal("GSIE replay observation model differs from its declaration")
    expected_inputs = [expected_prior_state_id, feature_batch["batch_id"], feature_artifact["result_id"]]
    if artifact["input_refs"] != expected_inputs or covariance["source_refs"] != expected_inputs:
        raise ContractRefusal("GSIE artifact input references differ from the declared prediction and feature")
    if artifact["model_refs"] != [declaration["observation_model"]["model_id"], declaration["dynamics"]["model_id"]]:
        raise ContractRefusal("GSIE artifact model references differ from its declaration")

    diagnostics = require_exact_keys(
        artifact["diagnostics"],
        {
            "measurement_variables", "measurement_units", "measurement_frame", "innovation", "innovation_covariance",
            "posterior_residual", "normalized_innovation_squared", "calibration_validity", "observability", "physical_validity",
        },
        name="GSIE diagnostics",
    )
    if (diagnostics["measurement_variables"] != [feature_batch["components"][0]["name"]]
            or diagnostics["measurement_units"] != feature_batch["covariance"]["units"]
            or diagnostics["measurement_frame"] != feature_batch["covariance"]["frame"]
            or diagnostics["calibration_validity"] != "not_established"
            or diagnostics["observability"] != "not_evaluated"
            or diagnostics["physical_validity"] != "not_established"):
        raise ContractRefusal("GSIE diagnostics metadata differs from the retained feature")
    _vector(diagnostics["innovation"], "GSIE innovation", count=1)
    _matrix(diagnostics["innovation_covariance"], "GSIE innovation covariance", rows=1, columns=1, symmetric=True)
    if diagnostics["innovation_covariance"][0][0] <= 0:
        raise ContractRefusal("GSIE innovation covariance must be strictly positive")
    _vector(diagnostics["posterior_residual"], "GSIE posterior residual", count=1)
    _finite(diagnostics["normalized_innovation_squared"], "GSIE normalized innovation squared")
    if diagnostics["normalized_innovation_squared"] < 0:
        raise ContractRefusal("GSIE normalized innovation squared is negative")
    expected_numerical_id = domain_digest(
        "geometric-state-inference.numerical-result.v1",
        {
            "time": float(declaration["target_time"]),
            "mean": [component["value"]],
            "covariance": covariance["matrix"],
            "frame_id": declaration["frame"]["id"],
            "units": declaration["prior"]["units"],
            "innovation": diagnostics["innovation"],
            "innovation_covariance": diagnostics["innovation_covariance"],
            "residual": diagnostics["posterior_residual"],
            "nis": diagnostics["normalized_innovation_squared"],
        },
    )
    if artifact["numerical_result_id"] != expected_numerical_id:
        raise ContractRefusal("GSIE numerical result identity does not bind its typed output")
    expected_state_id = domain_digest(
        "geometric-state-inference.state-transition.v1",
        {"configuration": snapshot, "mean": [component["value"]], "covariance": covariance["matrix"]},
    )
    if artifact["state_id"] != expected_state_id or artifact["state_id"] == artifact["predecessor_state_id"]:
        raise ContractRefusal("GSIE state identity does not bind its declared transition")


def _validate_configuration_links(session: dict[str, Any], source: dict[str, Any], batch: dict[str, Any],
                                  steps: list[dict[str, Any]], evidence_ref: str, *, reconciled: bool = False) -> None:
    """Bind declared configuration to the fixed CIW requests and result provenance."""
    configuration = _validate_configuration(session["configuration"], reconciled=reconciled)
    if not isinstance(session["created_at"], str) or not session["created_at"]:
        raise ContractRefusal("telemetry session created_at is invalid")
    selected = _selected_sample_indexes(source, configuration["window"])
    if configuration["gsie"]["prior"]["units"] != [batch["components"][0]["unit"]]:
        raise ContractRefusal("GSIE prior units differ from the scalar telemetry feature")
    if steps[0]["request"] != _expected_ppda_request(source, evidence_ref):
        raise ContractRefusal("PPDA request differs from retained raw source or evidence binding")
    stfe = steps[1]
    expected_stfe = _expected_stfe_request(
        source, batch, configuration, selected, session["runtimes"]["stfe"], stfe["execution_id"],
        session["created_at"]
    )
    if stfe["request"] != expected_stfe:
        raise ContractRefusal("STFE request differs from retained source, configuration, or runtime pin")
    _validate_stfe_receipt(stfe, batch, session["runtimes"]["stfe"])
    feature_artifact = stfe["result"]["result_artifact"]
    source_binding = feature_artifact.get("source_binding")
    if not isinstance(source_binding, dict) or source_binding.get("batch_ref") != batch["batch_id"]:
        raise ContractRefusal("STFE artifact does not bind the PPDA batch")
    if source_binding.get("canonical_json_digest") != content_digest(batch):
        raise ContractRefusal("STFE artifact PPDA batch digest mismatch")

    gsie = steps[2]
    feature_batch = _expected_feature_batch(stfe["result"], source, configuration)
    expected_gsie = {
        "declaration": deepcopy(configuration["gsie"]),
        "epoch": source["epoch"],
        "observation_batch": feature_batch,
        "execution_id": gsie["execution_id"],
        "created_at": session["created_at"],
    }
    if gsie["request"] != expected_gsie:
        raise ContractRefusal("GSIE request differs from retained feature, configuration, or occurrence")
    estimate_artifact = gsie["result"]["result_artifact"]
    observation_binding = estimate_artifact.get("observation_binding")
    if not isinstance(observation_binding, dict):
        raise ContractRefusal("GSIE artifact lacks its feature observation binding")
    if observation_binding.get("batch_ref") != feature_batch["batch_id"]:
        raise ContractRefusal("GSIE artifact feature batch reference mismatch")
    if observation_binding.get("canonical_json_digest") != content_digest(feature_batch):
        raise ContractRefusal("GSIE artifact feature batch digest mismatch")
    if observation_binding.get("source_snapshot") != feature_batch:
        raise ContractRefusal("GSIE artifact feature batch snapshot mismatch")
    if observation_binding.get("elapsed_seconds") != configuration["gsie"]["target_time"]:
        raise ContractRefusal("GSIE artifact elapsed time differs from its declaration")
    if observation_binding.get("time_origin_utc") != source["epoch"]:
        raise ContractRefusal("GSIE artifact time origin differs from retained source")
    model_refs = estimate_artifact.get("model_refs")
    expected_models = [
        configuration["gsie"]["observation_model"].get("model_id"),
        configuration["gsie"]["dynamics"].get("model_id"),
    ]
    if model_refs != expected_models:
        raise ContractRefusal("GSIE artifact model references differ from its declaration")
    _validate_gsie_artifact(gsie, feature_batch, feature_artifact, configuration)
    if reconciled:
        validate_cbsr_step(steps[3], configuration["cbsr"], gsie)


def _native_result_identity(result: dict[str, Any], *, role: str, operation: str,
                            execution_id: str, runtime: dict[str, Any]) -> str:
    if role == "cbsr":
        return validate_cbsr_native_identity(result, operation=operation, execution_id=execution_id)
    artifact = result.get("result_artifact")
    if not isinstance(artifact, dict) or artifact.get("schema") != RESULT_SCHEMA:
        raise ContractRefusal(f"{operation} does not retain a native result artifact")
    expected = identity_digest(RESULT_SCHEMA, artifact, "result_id")
    if artifact.get("result_id") != expected:
        raise ContractRefusal(f"{operation} native result_id does not bind artifact content")
    if artifact.get("execution_ref") != execution_id:
        raise ContractRefusal(f"{operation} native artifact does not bind its execution occurrence")
    if role == "stfe":
        if result.get("schema") != "notation.stfe.window-mean-receipt.v1" or result.get("operation_id") != operation:
            raise ContractRefusal("STFE native result has an unsupported schema or operation")
        for name, execution in (("STFE execution", result.get("execution")),
                                ("STFE artifact execution binding", artifact.get("execution_binding"))):
            if not isinstance(execution, dict):
                raise ContractRefusal(f"{name} is missing")
            if execution.get("operation_id") != operation or execution.get("execution_id") != execution_id:
                raise ContractRefusal(f"{name} differs from the CIW step")
            if execution.get("implementation_revision") != runtime["revision"]:
                raise ContractRefusal(f"{name} differs from the pinned STFE revision")
            if execution.get("python_version") != runtime["python_version"]:
                raise ContractRefusal(f"{name} differs from the pinned STFE python version")
        if result["execution"] != artifact["execution_binding"]:
            raise ContractRefusal("STFE result execution record and artifact binding differ")
    elif role == "gsie":
        if result.get("schema") != "ciw.estimation-step.v1" or result.get("operation_id") != operation:
            raise ContractRefusal("GSIE native result has an unsupported schema or operation")
        if result.get("component_operations") != [
            "geometric-state-inference.predict.v1", "geometric-state-inference.update.v1"
        ]:
            raise ContractRefusal("GSIE native result has unsupported component operations")
        if artifact.get("operation_ref") != "geometric-state-inference.update.v1":
            raise ContractRefusal("GSIE artifact does not identify its update operation")
    else:
        raise ContractRefusal(f"unsupported native telemetry runtime role: {role}")
    return expected


def _numerical_projection(step: dict[str, Any]) -> dict[str, Any]:
    """CIW-owned projection used to bind replay equivalence; no math is recomputed."""
    role = step["runtime_ref"]
    result = step["result"]
    if role == "ppda":
        return deepcopy(result)
    if role == "stfe":
        if not isinstance(result, dict) or "numerical_result" not in result:
            raise ContractRefusal("STFE result lacks its declared numerical projection")
        return deepcopy(result["numerical_result"])
    if role == "cbsr":
        return cbsr_numerical_projection(result)
    if role == "gsie":
        artifact = result.get("result_artifact") if isinstance(result, dict) else None
        if not isinstance(artifact, dict):
            raise ContractRefusal("GSIE result lacks its native artifact")
        try:
            return {
                "components": deepcopy(artifact["components"]),
                "covariance": deepcopy(artifact["covariance"]["matrix"]),
                "frame": deepcopy(artifact["covariance"]["frame"]),
                "diagnostics": deepcopy(artifact["diagnostics"]),
                "time": artifact["observation_binding"]["elapsed_seconds"],
            }
        except (KeyError, TypeError) as exc:
            raise ContractRefusal("GSIE artifact lacks the CIW numerical projection fields") from exc
    raise ContractRefusal(f"unsupported telemetry runtime role: {role}")


def _validate_steps(session: dict[str, Any], profile: dict[str, Any], evidence_ref: str, batch: dict[str, Any]) -> list[dict[str, Any]]:
    steps = session["steps"]
    profile_steps = profile["ordered_steps"]
    if not isinstance(steps, list) or len(steps) != len(profile_steps):
        raise ContractRefusal("session step count differs from profile")
    expected_runtime_roles = {step["runtime_ref"] for step in profile_steps} | {"set"}
    if set(session["runtimes"]) != expected_runtime_roles:
        raise ContractRefusal("session runtime roles differ from profile")
    for role, runtime in session["runtimes"].items():
        runtime_projection(runtime, role=role, profile=profile)

    prior_ids = {evidence_ref}
    execution_ids: set[str] = set()
    result_ids: set[str] = set()
    session_id = session["session_id"]
    for index, (step, declaration) in enumerate(zip(steps, profile_steps)):
        step = require_exact_keys(
            step,
            {
                "runtime_ref", "operation_id", "execution_id", "input_refs", "request", "request_sha256",
                "result", "result_sha256", "result_id", "numerical_result", "numerical_result_id",
            },
            name="CIW telemetry step",
        )
        if (step["runtime_ref"], step["operation_id"]) != (declaration["runtime_ref"], declaration["operation_id"]):
            raise ContractRefusal("session operation order differs from profile")
        if not isinstance(step["execution_id"], str) or not step["execution_id"]:
            raise ContractRefusal("step execution_id is invalid")
        if step["execution_id"] in execution_ids or step["execution_id"] == session_id or step["execution_id"] in prior_ids:
            raise ContractRefusal("execution occurrence identity is duplicate or aliases an input")
        if step["request_sha256"] != content_digest(step["request"]):
            raise ContractRefusal("step request digest does not bind request content")
        if step["result_sha256"] != content_digest(step["result"]):
            raise ContractRefusal("step result digest does not bind result content")
        if step["numerical_result_id"] != content_digest(step["numerical_result"]):
            raise ContractRefusal("step numerical digest does not bind numerical projection")
        if step["numerical_result"] != _numerical_projection(step):
            raise ContractRefusal("step numerical projection differs from CIW's declared projection")
        expected_inputs = [evidence_ref] if index == 0 else [steps[index - 1]["result_id"]]
        if step["input_refs"] != expected_inputs or not set(step["input_refs"]) <= prior_ids:
            raise ContractRefusal("step input graph is incomplete or reordered")

        if step["runtime_ref"] == "ppda":
            if step["result"] != batch or step["result_id"] != batch["batch_id"]:
                raise ContractRefusal("PPDA step result does not bind retained source batch")
        else:
            native_id = _native_result_identity(
                step["result"], role=step["runtime_ref"], operation=step["operation_id"],
                execution_id=step["execution_id"], runtime=session["runtimes"][step["runtime_ref"]]
            )
            if step["result_id"] != native_id:
                raise ContractRefusal("outer step result_id differs from native result artifact identity")
        if (step["result_id"] == step["execution_id"] or step["result_id"] in prior_ids
                or step["result_id"] in result_ids or step["result_id"] in execution_ids
                or step["result_id"] == session_id):
            raise ContractRefusal("result identity is duplicate or aliases another identity domain")
        execution_ids.add(step["execution_id"])
        result_ids.add(step["result_id"])
        prior_ids.add(step["result_id"])
    return steps


def _validate_set_verification(session: dict[str, Any], steps: list[dict[str, Any]], evidence_ref: str,
                               *, expected_checks: list[dict[str, str]] | None = None) -> None:
    verification = session.get("verification")
    if verification is None:
        raise ContractRefusal("telemetry profile requires a retained SET verification artifact")
    verification = require_exact_keys(
        verification,
        {
            "schema", "subject_ref", "verifier_ref", "created_at", "checks", "outcome", "independent",
            "limitations", "binding", "verification_id",
        },
        name="SET verification artifact",
    )
    if verification["schema"] != VERIFICATION_SCHEMA:
        raise ContractRefusal("telemetry verification has unsupported schema")
    _utc(verification["created_at"], "SET verification created_at")
    if verification["subject_ref"] != session["bundle_digest"]:
        raise ContractRefusal("SET verification subject differs from telemetry session")
    if verification["verification_id"] != identity_digest(VERIFICATION_SCHEMA, verification, "verification_id"):
        raise ContractRefusal("SET verification_id does not bind artifact content")
    if verification["independent"] is not False:
        raise ContractRefusal("telemetry verification cannot claim independent verification")
    if verification["outcome"] != "passed":
        raise ContractRefusal("telemetry profile requires a passed SET verification artifact")
    if verification["verifier_ref"] != "set:replay-binding.v1":
        raise ContractRefusal("telemetry profile requires SET's replay-binding verifier")
    if verification["checks"] != (SET_REPLAY_BINDING_CHECKS if expected_checks is None else expected_checks):
        raise ContractRefusal("SET verification checks differ from the fixed replay verifier")
    if verification["limitations"] != SET_REPLAY_BINDING_LIMITATIONS:
        raise ContractRefusal("SET verification limitations differ from the fixed replay verifier")
    binding = require_exact_keys(
        verification["binding"],
        {"bundle_digest", "evidence_digests", "operation_pins", "numerical_result_ids", "configuration_digest", "execution_ids"},
        name="SET verification binding",
    )
    if binding.get("bundle_digest") != session["bundle_digest"]:
        raise ContractRefusal("SET verification binding lacks current bundle digest")
    if binding.get("configuration_digest") != content_digest(session["configuration"]):
        raise ContractRefusal("SET verification configuration binding mismatch")
    expected_evidence = {evidence_ref: evidence_ref}
    if binding.get("evidence_digests") != expected_evidence:
        raise ContractRefusal("SET verification evidence binding mismatch")
    expected_operations = [
        {
            "operation_id": step["operation_id"],
            "runtime_ref": step["runtime_ref"],
            "runtime_digest": content_digest(session["runtimes"][step["runtime_ref"]]),
            "request_digest": step["request_sha256"],
        }
        for step in steps
    ]
    if binding.get("operation_pins") != expected_operations:
        raise ContractRefusal("SET verification operation/runtime binding mismatch")
    expected_numerical = {step["execution_id"]: step["numerical_result_id"] for step in steps}
    if binding.get("numerical_result_ids") != expected_numerical:
        raise ContractRefusal("SET verification numerical binding mismatch")
    if binding["execution_ids"] != sorted(expected_numerical):
        raise ContractRefusal("SET verification occurrence binding mismatch")


def _validate_session(session: Any, profile: dict[str, Any], *, subject_bytes: bytes) -> tuple[dict[str, Any], list[dict[str, Any]], str]:
    profile = validate_profile(profile)
    if not isinstance(subject_bytes, bytes):
        raise ContractRefusal("supplied session must be retained bytes")
    if len(subject_bytes) > profile["limits"]["max_session_bytes"]:
        raise ContractRefusal("session exceeds profile byte limit")
    retained = bounded_json(subject_bytes, max_bytes=profile["limits"]["max_session_bytes"])
    if canonical(retained) != canonical(session):
        raise ContractRefusal("supplied session bytes do not encode the supplied session object")
    session = require_exact_keys(
        session,
        {"schema", "session_id", "created_at", "source", "configuration", "runtimes", "steps", "bundle_digest"},
        {"verification", "replay_receipts"},
        name="CIW telemetry session",
    )
    if session["schema"] != profile["subject_schema"] or session["schema"] != CIW_SESSION_SCHEMA:
        raise ContractRefusal("session schema differs from telemetry profile")
    if not isinstance(session["session_id"], str) or not session["session_id"]:
        raise ContractRefusal("telemetry session_id is invalid")
    _utc(session["created_at"], "telemetry session created_at")
    reconciled = is_reconciled_profile(profile)
    if not isinstance(session["configuration"], dict):
        raise ContractRefusal("telemetry configuration must be an object")
    if "cbsr" in session["configuration"] and not reconciled:
        raise ContractRefusal("base telemetry-to-state profile does not include a reconciliation stage")
    if reconciled and "cbsr" not in session["configuration"]:
        raise ContractRefusal("reconciled telemetry profile requires its CBSR declaration")
    expected_bundle_digest = content_digest({
        key: value for key, value in session.items() if key not in {"bundle_digest", "verification", "replay_receipts"}
    })
    if session["bundle_digest"] != expected_bundle_digest:
        raise ContractRefusal("bundle_digest does not bind retained telemetry session")

    source_record = require_exact_keys(session["source"], {"batch", "batch_sha256", "batch_bytes_b64", "evidence"}, name="telemetry source record")
    if not isinstance(source_record["evidence"], list) or len(source_record["evidence"]) != 1:
        raise ContractRefusal("telemetry session must retain exactly one evidence object")
    evidence = require_exact_keys(source_record["evidence"][0], {"artifact_ref", "sha256", "bytes_b64"}, name="telemetry evidence")
    raw = _b64(evidence["bytes_b64"], name="telemetry evidence bytes")
    if evidence["artifact_ref"] != evidence["sha256"] or evidence["sha256"] != bytes_digest(raw):
        raise ContractRefusal("evidence reference does not bind its retained bytes")
    if session["session_id"] == evidence["artifact_ref"]:
        raise ContractRefusal("telemetry session identity aliases retained evidence")
    source = _validate_source(bounded_json(raw, max_bytes=MAX_SOURCE_BYTES))
    batch_bytes = _b64(source_record["batch_bytes_b64"], name="PPDA batch bytes")
    batch = bounded_json(batch_bytes, max_bytes=MAX_SOURCE_BYTES)
    if batch != source_record["batch"] or source_record["batch_sha256"] != content_digest(batch):
        raise ContractRefusal("retained PPDA batch bytes or digest differ from batch object")
    if batch_bytes != canonical(batch):
        raise ContractRefusal("retained PPDA batch bytes must use CIW canonical encoding")
    batch = _validate_source_batch(source, batch, evidence["artifact_ref"])
    steps = _validate_steps(session, profile, evidence["artifact_ref"], batch)
    _validate_configuration_links(session, source, batch, steps, evidence["artifact_ref"], reconciled=reconciled)
    _validate_set_verification(session, steps, evidence["artifact_ref"])
    return session, steps, evidence["artifact_ref"]


def inspect_telemetry_session(profile: dict[str, Any], session: dict[str, Any], *, subject_bytes: bytes) -> dict[str, Any]:
    """Inspect a CIW session without executing a provider or accepting its verdict."""
    session, steps, _ = _validate_session(session, profile, subject_bytes=subject_bytes)
    manifest = build_manifest(
        profile,
        subject=session,
        subject_bytes=subject_bytes,
        evidence=[{"artifact_ref": entry["artifact_ref"], "sha256": entry["sha256"]}
                  for entry in session["source"]["evidence"]],
        runtimes=session["runtimes"],
        steps=steps,
    )
    validate_manifest(manifest, profile, subject_bytes=subject_bytes)
    checks = [
        {"name": "profile-binding", "outcome": "passed", "basis": "Fixed compiled telemetry graph and immutable runtime requirements."},
        {"name": "retained-evidence-and-graph", "outcome": "passed", "basis": "Exact raw bytes, batch projection, step digests, identities and ordered inputs."},
        {"name": "retained-set-verification", "outcome": "passed" if "verification" in session else "indeterminate", "basis": "Retained SET identity/bindings are checked; no verifier is rerun."},
        {"name": "fresh-replay", "outcome": "indeterminate", "basis": "Inspection does not execute CIW or providers."},
    ]
    if is_reconciled_profile(profile):
        checks.append({
            "name": "reconciliation-status-and-binding", "outcome": "passed",
            "basis": (f"Retained CBSR status is {steps[3]['result']['status']}; candidate, declared law, source, "
                      "native identities and state-promotion semantics are bound. No reconciliation is recomputed."),
        })
    report = build_report(
        profile=profile,
        manifest=manifest,
        checks=checks,
        outcome="CONFORMANCE_PASSED",
        replay_status="REPLAY_INDETERMINATE",
        subject_bytes_sha256=bytes_digest(subject_bytes),
    )
    return {"manifest": manifest, "report": report}


def compare_telemetry_replay(profile: dict[str, Any], original: dict[str, Any], original_bytes: bytes,
                             replayed: dict[str, Any], replayed_bytes: bytes) -> dict[str, Any]:
    """Compare two valid CIW occurrences; CIW remains responsible for execution."""
    original_view = inspect_telemetry_session(profile, original, subject_bytes=original_bytes)
    replayed_view = inspect_telemetry_session(profile, replayed, subject_bytes=replayed_bytes)
    original_session, original_steps, evidence_ref = _validate_session(original, profile, subject_bytes=original_bytes)
    replayed_session, replayed_steps, replayed_evidence = _validate_session(replayed, profile, subject_bytes=replayed_bytes)
    mismatch: list[str] = []
    if evidence_ref != replayed_evidence or original_session["source"]["evidence"][0]["bytes_b64"] != replayed_session["source"]["evidence"][0]["bytes_b64"]:
        mismatch.append("retained evidence bytes differ")
    if original_session["configuration"] != replayed_session["configuration"]:
        mismatch.append("configuration differs")
    original_pins = original_view["manifest"]["runtime_pins"]
    if original_pins != replayed_view["manifest"]["runtime_pins"]:
        mismatch.append("runtime pin projection differs")

    fresh_session_identity = original_session["session_id"] != replayed_session["session_id"]
    if not fresh_session_identity:
        mismatch.append("session identity was reused")
    fresh_execution_ids = True
    numerical_match = True
    occurrence_result_match = True
    state_occurrence_identity_fresh = True
    predecessor_state_identity_match = True
    original_execution_ids = {step["execution_id"] for step in original_steps}
    for index, (old, new, declaration) in enumerate(zip(original_steps, replayed_steps, profile["ordered_steps"])):
        if new["execution_id"] in original_execution_ids:
            fresh_execution_ids = False
            mismatch.append(f"{declaration['runtime_ref']} execution identity was reused from the source session")
        if old["numerical_result_id"] != new["numerical_result_id"]:
            numerical_match = False
            mismatch.append(f"{declaration['runtime_ref']} numerical projection differs")
        if declaration["occurrence_result_identity"] == "occurrence_bound_fresh" and old["result_id"] == new["result_id"]:
            occurrence_result_match = False
            mismatch.append(f"{declaration['runtime_ref']} result identity was reused")
        if declaration["occurrence_result_identity"] == "evidence_derived_stable" and old["result_id"] != new["result_id"]:
            occurrence_result_match = False
            mismatch.append(f"{declaration['runtime_ref']} evidence-derived result identity changed")
        if index == 2:
            old_artifact = old["result"]["result_artifact"]
            new_artifact = new["result"]["result_artifact"]
            if old_artifact.get("state_id") == new_artifact.get("state_id"):
                state_occurrence_identity_fresh = False
                mismatch.append("GSIE output state identity was reused")
            if old_artifact.get("predecessor_state_id") != new_artifact.get("predecessor_state_id"):
                predecessor_state_identity_match = False
                mismatch.append("GSIE predecessor state identity differs")

    reconciliation = None
    if is_reconciled_profile(profile):
        reconciliation = compare_cbsr_states(original_steps[3], replayed_steps[3])
        if not reconciliation["status_match"]:
            mismatch.append("CBSR scientific status differs")
        if not reconciliation["state_identity_match"]:
            mismatch.append("CBSR accepted state identity was reused or nonaccepted state was promoted")

    outcome = "REPLAY_PASSED" if not mismatch else "REPLAY_FAILED"
    receipt = {
        "schema": REPLAY_SCHEMA,
        "profile_id": profile["profile_id"],
        "profile_digest": profile_digest(profile),
        "source_subject_ref": original_session["bundle_digest"],
        "replayed_subject_ref": replayed_session["bundle_digest"],
        "source_manifest_id": original_view["manifest"]["manifest_id"],
        "replayed_manifest_id": replayed_view["manifest"]["manifest_id"],
        "fresh_session_identity": fresh_session_identity,
        "fresh_execution_ids": fresh_execution_ids,
        "occurrence_result_identity_match": occurrence_result_match,
        "numerical_match": numerical_match,
        "state_occurrence_identity_fresh": state_occurrence_identity_fresh,
        "predecessor_state_identity_match": predecessor_state_identity_match,
        "outcome": outcome,
        "mismatches": mismatch,
        "claim_scope": CLAIM_SCOPE,
        "admission": "not_performed",
    }
    if reconciliation is not None:
        receipt["reconciliation"] = reconciliation
    receipt["replay_id"] = identity_digest(REPLAY_SCHEMA, receipt | {"replay_id": ""}, "replay_id")
    report = build_report(
        profile=profile,
        manifest=original_view["manifest"],
        checks=[
            {"name": "fresh-occurrence-identities", "outcome": "passed" if fresh_session_identity and fresh_execution_ids else "failed", "basis": "Replay must use a new session and step occurrences."},
            {"name": "occurrence-result-identities", "outcome": "passed" if occurrence_result_match else "failed", "basis": "Profile declares stable PPDA and fresh downstream result identities."},
            {"name": "numerical-projection", "outcome": "passed" if numerical_match else "failed", "basis": "CIW owner-defined numerical projections compare byte-for-byte."},
            {"name": "GSIE-state-identity", "outcome": "passed" if state_occurrence_identity_fresh and predecessor_state_identity_match else "failed", "basis": "Fresh observation output produces a new state identity while retaining the declared predecessor."},
        ],
        outcome=outcome,
        replay_status=outcome,
        subject_bytes_sha256=bytes_digest(original_bytes),
    )
    return {"source": original_view, "replayed": replayed_view, "replay_receipt": receipt, "report": report}
