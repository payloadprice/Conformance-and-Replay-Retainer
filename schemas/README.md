# ICRH schema catalogue

The JSON Schema files provide portable shape constraints. The Python validator
is normative for v1 because it also performs bounded parsing, canonical digest
recomputation, profile pin checks, CIW graph checks and identity checks.

`icrh.instrument-profile.v1` is intentionally non-executable. It cannot carry
commands, provider paths, Python modules selected by artifacts or a generic
plugin declaration. Provider execution remains with CIW and its pinned adapter
configuration.

ICRH does not introduce an `execution-record` schema. CIW and the scientific
provider own their existing execution and result records. ICRH retains only a
derived manifest, conformance report and replay receipt, each with a separate
identity domain.

`icrh.calibrated-window-replay.v1` records matching source, configuration and
runtime pins, fresh occurrence identities and stable numerical results for the
explicit affine-clock/calibration/window composition. Its compiled comparator
also verifies the SET replay receipt against the supplied original bundle.

`icrh.workload-scaffold.v1` is metadata for an unavailable validator, not a
profile. Its status is always `NOT_IMPLEMENTED`; validation means only
`METADATA_VALID`. The compiled metadata validator also compares the entire
record to its reviewed specification, so resealing a maturity edit cannot
register or promote an engine. The catalog emitted by `icrh catalog` lists
package capabilities, not current test results or conformance of a subject.

The replay-receipt schema requires a `reconciliation` status/identity relation
only for `icrh.telemetry-reconciled.v1`; the base profile keeps its existing
receipt shape.

`icrh.calibrated-replay-receipt.v1` separately reports fresh execution/result
occurrences and stable content-bound GSIE state identity. The calibrated process
uses numerical calibration and observability identities in its state snapshot;
replay therefore preserves the state content identity while minting fresh
operation occurrence identities.

`icrh.identified-design-replay-receipt.v1` also requires a fresh verification
identity. Its connected session preserves the calibrated upstream original
and replay, while new SIDT/OIT/GSIE/EDSPT/YWIR numerical projections remain
stable. `icrh.identified-source-refusal.v1` preserves submitted design bytes and
the observed executor exception; it is not a successful session or verification.
