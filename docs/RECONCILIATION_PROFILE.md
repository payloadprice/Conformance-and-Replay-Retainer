# Reconciled telemetry profile

`icrh.telemetry-reconciled.v1` extends the scalar CIW telemetry path with one
explicit `cbsr.affine-exact.v1` step after GSIE. It uses the existing
`ciw.telemetry-session.v1` format and existing inspect/compare APIs; the base
telemetry profile remains unchanged and continues to reject CBSR.

The profile pins CBSR `b543969cb80a69a5df1274eee10d22549bcea773`, with CIW
`eabb45d3255766d052938bd3033b1dc7027b3844` used by its integration program.
The provider receives one scalar state and one caller-declared exact
affine row. It does not infer a law or turn a measured coefficient into an
exact constant. The harness does not perform CBSR's projection mathematics.

## Required bindings

The GSIE result artifact determines CBSR's candidate estimate and covariance,
state labels/units/frame, input-state identity, evidence/source-result reference
and source-result digest. CIW's retained declaration determines the constraint
identity, exact coefficients, right-hand side, row units, dependence policy and
normalized-residual threshold. Neither side can be replaced by resealing the
outer bundle or a supplied verification receipt.

ICRH binds the native CBSR request digest, candidate, full receipt ID, normalized
native numerical ID, execution occurrence and optional output state. SET's
retained verification must bind the complete four-step graph. The existing
source bytes and all upstream checks remain required.

| CBSR disposition | Corrected state | Meaning of a conformance/replay pass |
|---|---|---|
| `accepted` | Present, with output state bound to parent state and native numerical ID | Internally typed/bound declared-law result reproduced; no admission |
| `held` | Null; candidate and policy diagnostics retained | Reproduced hold, not accepted correction |
| `refused` | Null; candidate and refusal reason retained | Reproduced scientific refusal, not a harness contract failure |

Malformed bindings are `CONTRACT_REFUSED`, regardless of the claimed scientific
status. Unknown CBSR dependence remains a scientific refusal. Successful scalar
receipt diagnostics must be compatible with their declared threshold and rank.
The harness preserves rational closure separately from encoded-output closure;
it does not claim that rounding leaves an accepted output exactly on the law.

## Replay

Both occurrences must independently pass inspection. Source bytes,
configuration, runtime projections and numerical IDs must match. Session,
execution and occurrence-bound result identities must be fresh. CBSR status
must remain the same. An accepted output state must be freshly derived from
the fresh GSIE state; held/refused output-state IDs must stay null.

The replay receipt adds a `reconciliation` object only for this profile, with
the two native statuses, `status_match` and `state_identity_match`. A
`REPLAY_PASSED` receipt is not an independent attestation or an ESM ruling.

## Cases and verification

Six unmodified CIW occurrences are retained in
[`fixtures/telemetry-reconciled/`](../fixtures/telemetry-reconciled): original
and replay for each status. The shared source has values 2 and 4 with explicit
cross-covariance. The accepted case declares scalar state equal to 2; the held
case uses the same law with a stricter residual threshold; the refused case
declares the infeasible equation zero equals one.

```sh
python scripts/check_pinned_reconciliation.py
```

The reviewed test script creates each case through pinned CIW, executes a fresh
CIW replay, applies ICRH inspection/comparison, and challenges source and
verification binding. Successful fixtures are not synthetic resealings; hostile
resealing is used only in explicitly negative tests. Provider execution occurs
in the test program through CIW, never through an artifact-selected ICRH loader.
