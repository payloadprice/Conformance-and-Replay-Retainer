# Workload scaffolds and promotion gates

The catalog is package-capability metadata. It is neither a live CI status nor
evidence that a supplied instrument result conforms. `icrh catalog` lists the
fourteen compiled instrument profiles, a read-only geographic view check, the
provider-owned cross-case validation suite, and three explicitly unavailable
harness specifications.

| Scaffold | Existing upstream capability | Missing ICRH work |
|---|---|---|
| `icrh.calibrated-balance.v1` | Pinned CIW two-reservoir RCI v2 → FSRT v2 workspace | Bounded workspace parser; raw/calibration/covariance links; held/refused fixtures; appended replay identities |
| `icrh.circle-reconciliation.v1` | Pinned CIW `gte.project-circle.v1` workspace | Full-batch geometry/covariance binding; policy and selection checks; eligible/held/refused history; replay comparison |
| `icrh.candidate-evidence-binding.v1` | Existing ESM instrument-result inspection and candidate capture | Envelope/session/policy/retraction/readback bindings and fixtures; no admission implementation |

These are committed under [`scaffolds/`](../scaffolds), separately from runnable
[`profiles/`](../profiles). Their Python validator accepts only the reviewed
specification, including its pinned source references and missing requirements.
Changing `profile_available`, removing gates or adding a command is refused even
if the caller recalculates the scaffold digest.

```sh
icrh scaffold --id icrh.calibrated-balance.v1
icrh validate-scaffold --spec scaffolds/calibrated-balance.v1.json
```

The former reports `NOT_IMPLEMENTED`; the latter reports `METADATA_VALID` and
`conformance: not_evaluated`. Exit zero means the metadata query/check succeeded,
not that a scientific workload was run. Supplying a scaffold as a telemetry
profile is a contract refusal. No metadata file registers an engine.

## Distinct persistence and pin boundaries

FSRT and GTE currently use `workspace_version: 2` with `run.v1`,
`ciw.execution.v1` and `ciw.operation-result.v1`. They are not telemetry-session
records, do not carry the telemetry profile's passed SET receipt, and append
replay occurrences to a history. Their harness cannot be implemented by
relabelling a telemetry bundle.

The separate [calibrated-observable process profile](CALIBRATED_OBSERVABLE_PROFILE.md)
has its own `ciw.calibrated-observable-session.v1` format and a retained SET
binding. It does not implement the older RCI/FSRT workspace scaffold.

The scaffold references CIW's adapter pins: RCI `f863bdd69d49224e0cdc871943bbb052e5b0a975`,
FSRT `09a756dd9cdd3a9bb6cb14b5cd498f6259937ac2`, and GTE
`e55b8be2b3ba05f7e6c6a31807c77b3e42700f07`. CBSR's
[mathematical cross-cases](CROSS_INSTRUMENT_CASES.md) intentionally use different
FSRT/GTE revisions. A cross-case pass does not close either workspace scaffold.

The calibrated-balance source path is a two-tank snapshot, not a camera/gauge
CIW route. Cross-assembly independence must stay explicit; a shared calibration
model must not be inferred from missing cross-covariance terms.

## Candidate evidence is already an ESM capability

At the source revision recorded in the scaffold, ESM already replays native CIW
telemetry, obtains fresh SET verification and optionally captures a
`payload.instrument-candidate-evidence.v1` envelope through its existing store.
The missing work here is a read-only ICRH validator for that retained envelope.

Original bytes, semantic bundle digest, numerical identity, verification
occurrence, source policy, knowledge-time retractions and storage receipt remain
distinct. ESM's candidate stays `UNADMITTED`, with `canonicalAdmission: REFUSED`.
No conformance pass or CBSR acceptance supplies the domain assertion, identity,
clocks, evidence class or admission authority needed to change that outcome.

## Promotion is a code change, not a status edit

A scaffold becomes a compiled profile only after its bounded parser, native
identity bindings, immutable original/replay fixtures, adversarial refusals and
real pinned integration gate exist and pass. That change must update the
compiled profile registry, schemas, tests, documentation and catalog together.
It must retain upstream numerical ownership and existing governance boundaries.

Covariance geometry, intrinsic-mesh geodesics and translation-surface dynamics
remain deferred until a concrete GSIE, GTE or CBSR workload requires them. This
release adds no geometry research engine or generic scientific megapackage.
