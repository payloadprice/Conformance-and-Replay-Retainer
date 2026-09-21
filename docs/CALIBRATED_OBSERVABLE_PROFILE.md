# Calibrated observable telemetry v1

`icrh.calibrated-observable-telemetry.v1` checks the retained CIW session for
the synthetic, time-aligned two-reservoir mass experiment. Its seven operations
are implemented by their instrument owners. ICRH inspects the returned evidence,
operation graph and replay; it does not execute an artifact-selected provider.

```mermaid
flowchart TD
    E[Raw two-channel experiment] --> F[FSRT declaration]
    F --> T[TBRT clock reconciliation]
    T --> M[MCUR calibration]
    M --> O[OIT observability gate]
    O --> G[GSIE state and residual covariance]
    G --> C[CBSR conservation assessment]
    G --> D[FDIR residual and isolability]
    C --> D
    D --> V[SET retained binding]
    V --> I[ICRH conformance and replay]
```

| Owner | Retained contract |
| --- | --- |
| FSRT | Raw measurements, clock and calibration evidence, ordered channel identity and declared process law |
| TBRT | Raw device time, affine map, map validity and uncertainty; no timestamp replacement |
| MCUR | Indicated measurement, calibration coefficients, validity, joint covariance and explicit dependence policy |
| OIT | Finite-horizon rank, conditioning, threshold and `observable`, `unobservable`, `ill_conditioned` or `unresolved` status |
| GSIE | An observable assessment bound to the declared model before state update; retained innovation and covariance |
| CBSR | Candidate state, covariance, exact conservation law and accepted/held/refused state semantics |
| FDIR | Retained GSIE residual and covariance; detection statistic and declared signature compatibility |
| SET | Evidence bytes, operation/runtime identities and numerical replay binding |

Unknown calibration cross-covariance, an absent clock map, expired calibration,
or a non-observable OIT status blocks the informative chain. Unknown FDIR
cross-covariance permits an ambiguity report, never unique sensor nomination.
FDIR consumes the retained covariance and does not build another estimator.

The profile treats a successful inspection as `CONFORMANCE_PASSED` with
`REPLAY_INDETERMINATE`. A supplied, independently executed fresh CIW session can
then establish `REPLAY_PASSED` through exact numerical comparison and fresh
occurrence identities. A subject-supplied verification does not establish
independence, physical truth, causal diagnosis or canonical-state admission.

The old `calibrated-balance.v1` scaffold describes the separate RCI workspace
route and remains unavailable. It is not silently promoted by this profile.
ESM remains at candidate-evidence retention. Geometry research remains deferred
until a concrete GSIE, GTE or CBSR operation needs it.

The reviewed executable integration gate pins CIW
`cb8ece17dc83aeb5d37423f578edef77847a31a8` and the eight provider revisions
compiled into this profile. It creates fresh original/replay and ambiguity
occurrences, checks them through ICRH, and reproduces the ten retained source
refusals. A saved session does not by itself attest the CIW engine source.
