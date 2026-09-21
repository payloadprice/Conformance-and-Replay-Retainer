# Calibrated observable process fixtures

These are actual CIW executions of the synthetic FSRT two-reservoir source with
immutable provider revisions from the compiled profile. Original source bytes,
runtime identities, operation requests/results and SET verification are retained
as returned. Fresh replay occurrences preserve numerical identities.

| Pair | Declared behavior |
| --- | --- |
| `original-session` / `replayed-session` | Clocks map to 5 s; calibration yields 52 and 46 kg; the observable model updates the state; CBSR closes the 100 kg balance; one declared FDIR signature is compatible |
| `ambiguous-session` / `ambiguous-replayed-session` | The same numerical residual is detected, but unknown FDIR cross-covariance prevents unique sensor nomination |
| `held-session` | A stricter declared conservation-residual threshold holds the candidate, with no corrected state; retained residual evidence remains available to FDIR |

The raw device times (1005 s and 2004 s), raw ADC-like readings (51000 and 45000),
indicated masses, clock evidence and calibration evidence are retained. This is
a stationary synthetic experiment with nominal time alignment and explicit time
uncertainty, not a physical calibration certificate or a causal diagnosis.

Source-refusal records retain the exact submitted source bytes and observed
executor refusal code. Static shape checks do not verify those refusal claims;
the separately invoked pinned integration program reruns each declared case.
No refusal record is a passed SET verification or a complete result session.
