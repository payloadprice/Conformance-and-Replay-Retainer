# ICRH v1 contract

ICRH consumes retained records. Its profile is non-executable and its command
line does not load an adapter, module, repository path, interpreter path or
shell command from a profile or session.

CIW remains the execution substrate. PPDA, STFE, GSIE and CBSR retain scientific
operation authority. SET retains replay-verification authority. ICRH reports
whether the retained records are internally conformant and whether two CIW
occurrences satisfy the declared replay relation.

## Artifacts

| Artifact | Schema | Meaning |
|---|---|---|
| Instrument profile | `icrh.instrument-profile.v1` | Fixed engine, provider pin requirements, ordered graph, refusal cases and limits |
| Harness manifest | `icrh.harness-manifest.v1` | Profile digest, subject bytes/digest, evidence, host-path-free runtime pins and operation graph |
| Harness report | `icrh.harness-report.v1` | Static conformance result and explicit replay status |
| Replay receipt | `icrh.replay-receipt.v1` | Comparison of two separately produced CIW occurrences |
| Fault scenario | `icrh.fault-scenario.v1` | One allowlisted synthetic mutation for regression testing |
| Workload scaffold | `icrh.workload-scaffold.v1` | Fixed missing-validator specification, always `NOT_IMPLEMENTED` |
| Workload catalog | `icrh.workload-catalog.v1` | Package capabilities and explicitly unavailable scaffolds; not a conformance report |

JSON Schema shape files live in [`schemas/`](../schemas). The Python validator is
normative for v1 because it performs bounded parsing and semantic identity
checks that JSON Schema cannot express.

## Identity rules

1. Raw evidence has a byte digest. Parsing it produces a source projection; the
   digest does not authenticate authorship or calibration.
2. Each operation ID is fixed by the profile. It is not an executable selector.
3. CIW execution IDs identify occurrences. They must be unique and must not
   alias evidence, result or session identifiers.
4. PPDA's `batch_id` is evidence-derived and remains stable across a fresh
   occurrence. Native STFE and GSIE result artifact IDs are occurrence-bound.
5. CIW numerical-result IDs identify the provider-declared numerical projection
   and are compared exactly. ICRH does not supply numerical tolerances or
   recompute the instrument mathematics.
6. A passed SET `set:replay-binding.v1` verification is required with
   `independent: false`; its `subject_ref`, named checks, operation/runtime
   pins, numerical IDs and verifier identity are checked.
7. ICRH report and replay IDs occupy a separate domain. They cannot satisfy a
   provider result identity, SET verification identity or ESM admission rule.

ICRH-owned content identities use UTF-8 JSON with sorted keys, compact
separators, `allow_nan=False`, and `sha256(schema + NUL + canonical-body)` when
the schema owns an identity. This establishes content consistency, not a
signature or cross-platform JCS conformance claim.

Native provider conventions are preserved. In particular, CBSR hashes sorted
ASCII-escaped JSON, normalizes accepted numeric spellings for its native
numerical ID, and excludes occurrence/evidence fields from that numerical
identity. Its receipt, numerical content, output state and CIW wrapper therefore
have different identities. ICRH checks these formulas; it does not replace them
with its own canonicalization or recalculate the projection.

## Outcomes

| Outcome | Meaning |
|---|---|
| `CONFORMANCE_PASSED` + `REPLAY_INDETERMINATE` | Retained content and a passed SET verification are internally bound; no fresh replay was supplied |
| `CONTRACT_REFUSED` | Profile, source, graph, identity, runtime pin or retained verification is invalid |
| `REPLAY_PASSED` | Separate valid CIW occurrences have the required fresh/stable IDs and equal numerical projections |
| `REPLAY_FAILED` | Separate valid occurrences disagree on configured, runtime, numerical or identity behavior |

None of these outcomes grants canonical state admission, release, CSE ACCEPT,
physical truth, calibration validity, model adequacy, observability or fault
isolation.

## Boundaries

ICRH intentionally does **not** define a generic execution-record schema. CIW
and each provider already retain execution and result records. A duplicate
generic record would risk merging the identities that the stack keeps distinct.

The base telemetry profile still refuses any CBSR stage. The separately
compiled `icrh.telemetry-reconciled.v1` requires exactly one CBSR step after
GSIE and binds SET to all four steps. Its accepted/held/refused semantics and
six real pinned CIW fixture occurrences are described in
[the reconciliation profile](RECONCILIATION_PROFILE.md).

Scaffold specifications are a different schema. Exact metadata checks reject
edited/resealed maturity or authority claims. They cannot pass profile
validation, register a provider, select an import or trigger execution.
