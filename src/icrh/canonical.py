"""Strict bounded JSON and domain-separated content identities."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import math
import re
from typing import Any


MAX_JSON_BYTES = 4 * 1024 * 1024
MAX_JSON_DEPTH = 64
MAX_JSON_NODES = 50_000
SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


class ContractRefusal(ValueError):
    """A bounded contract check refused an artifact before any execution."""


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ContractRefusal(f"duplicate JSON member: {key}")
        value[key] = item
    return value


def _constant(value: str) -> None:
    raise ContractRefusal(f"nonfinite JSON number: {value}")


def _float(text: str) -> float:
    """Reject overflow and nonzero decimal literals that underflow to zero."""
    try:
        decimal = Decimal(text)
    except InvalidOperation as exc:
        raise ContractRefusal("invalid JSON decimal") from exc
    if not decimal.is_finite():
        raise ContractRefusal("JSON number is not finite")
    try:
        value = float(decimal)
    except OverflowError as exc:
        raise ContractRefusal("JSON number overflows binary64") from exc
    if not math.isfinite(value):
        raise ContractRefusal("JSON number overflows binary64")
    if value == 0.0 and decimal != 0:
        raise ContractRefusal("nonzero JSON decimal underflows binary64")
    return value


def bounded_json(raw: bytes | str, *, max_bytes: int = MAX_JSON_BYTES) -> Any:
    """Parse a bounded JSON document without duplicate or lossy float members."""
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    if not isinstance(raw, bytes) or len(raw) > max_bytes:
        raise ContractRefusal(f"JSON input exceeds {max_bytes} bytes")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_object,
                           parse_constant=_constant, parse_float=_float)
    except ContractRefusal:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise ContractRefusal("input must be bounded UTF-8 JSON") from exc
    _walk(value)
    return value


def _walk(value: Any) -> None:
    pending: list[tuple[Any, int]] = [(value, 0)]
    seen = 0
    while pending:
        node, depth = pending.pop()
        seen += 1
        if seen > MAX_JSON_NODES:
            raise ContractRefusal("JSON node budget exceeded")
        if depth > MAX_JSON_DEPTH:
            raise ContractRefusal("JSON nesting budget exceeded")
        if isinstance(node, dict):
            if any(not isinstance(key, str) for key in node):
                raise ContractRefusal("JSON object keys must be strings")
            pending.extend((item, depth + 1) for item in node.values())
        elif isinstance(node, (list, tuple)):
            pending.extend((item, depth + 1) for item in node)
        elif isinstance(node, float) and not math.isfinite(node):
            raise ContractRefusal("JSON number is not finite")
        elif not isinstance(node, (str, int, float, bool, type(None))):
            raise ContractRefusal("artifact contains a non-JSON value")


def canonical(value: Any) -> bytes:
    """Return a deterministic UTF-8 representation after bounded JSON checks."""
    _walk(value)
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ContractRefusal("artifact cannot be canonically represented as JSON") from exc


def content_digest(value: Any) -> str:
    return "sha256:" + sha256(canonical(value)).hexdigest()


def domain_digest(schema: str, value: Any) -> str:
    """Return a content digest that cannot be confused with another schema's ID."""
    if not isinstance(schema, str) or not schema:
        raise ContractRefusal("identity schema must be a nonempty string")
    return "sha256:" + sha256(schema.encode("utf-8") + b"\x00" + canonical(value)).hexdigest()


def bytes_digest(raw: bytes) -> str:
    if not isinstance(raw, bytes):
        raise ContractRefusal("evidence must be retained bytes")
    return "sha256:" + sha256(raw).hexdigest()


def identity_digest(schema: str, value: dict[str, Any], field: str) -> str:
    """Recompute an artifact identity in its schema's independent domain."""
    if not isinstance(schema, str) or not schema:
        raise ContractRefusal("identity schema must be a nonempty string")
    if not isinstance(value, dict) or field not in value:
        raise ContractRefusal(f"artifact lacks identity field: {field}")
    payload = {key: item for key, item in value.items() if key != field}
    return "sha256:" + sha256(schema.encode("utf-8") + b"\x00" + canonical(payload)).hexdigest()


def require_digest(value: Any, *, field: str = "digest") -> str:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise ContractRefusal(f"{field} must be a lowercase sha256: digest")
    return value


def require_exact_keys(value: Any, required: set[str], optional: set[str] | None = None, *, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ContractRefusal(f"{name} must be an object")
    optional = optional or set()
    keys = set(value)
    if not required <= keys <= required | optional:
        missing = sorted(required - keys)
        extra = sorted(keys - required - optional)
        detail = []
        if missing:
            detail.append("missing " + ", ".join(missing))
        if extra:
            detail.append("unexpected " + ", ".join(extra))
        raise ContractRefusal(f"{name} has invalid fields: {'; '.join(detail)}")
    return value
