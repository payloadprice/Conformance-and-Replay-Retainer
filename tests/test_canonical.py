from __future__ import annotations

import pytest

from icrh.canonical import ContractRefusal, bounded_json, canonical, content_digest, identity_digest


def test_canonical_identity_is_stable_and_schema_separated():
    value = {"b": [2, 4], "a": {"x": 1.0}}
    assert canonical(value) == b'{"a":{"x":1.0},"b":[2,4]}'
    assert content_digest(value) == content_digest({"a": {"x": 1.0}, "b": [2, 4]})
    first = identity_digest("one.v1", {"schema": "one.v1", "id": "", "value": 1}, "id")
    second = identity_digest("two.v1", {"schema": "one.v1", "id": "", "value": 1}, "id")
    assert first != second


@pytest.mark.parametrize("raw", [
    b'{"a":1,"a":2}',
    b'{"a":NaN}',
    b'{"a":Infinity}',
    b'{"a":1e-999}',
])
def test_bounded_json_refuses_duplicate_nonfinite_and_lossy_numbers(raw):
    with pytest.raises(ContractRefusal):
        bounded_json(raw)


def test_bounded_json_accepts_literal_zero_with_tiny_exponent():
    assert bounded_json(b'{"zero":0e-999}') == {"zero": 0.0}


def test_bounded_json_refuses_an_integer_that_exceeds_python_parser_limits():
    raw = b'{"integer":' + b"9" * 5_000 + b'}'
    with pytest.raises(ContractRefusal, match="bounded UTF-8 JSON"):
        bounded_json(raw)
