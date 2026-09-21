# Telemetry-to-state profile

`icrh.telemetry-to-state.v1` is a fixed profile for one CIW session schema:

```text
retained raw telemetry
  → PPDA observation batch
  → STFE causal window mean
  → GSIE predict/update
  → SET retained replay verification
```

It requires one scalar channel with one declared unit, a source that is exactly
one regular causal window of one to 32 samples, a full temporal covariance
matrix, a declared cross-covariance policy, and named identity clock/frame
mappings. It carries a one-state, one-feature linear GSIE declaration. The
source must also explicitly state that the GSIE prior-feature cross-covariance
is `declared_zero` and that the window mean observes the declared state at the
window end.

These are caller declarations. ICRH checks that they are retained and connected
to the CIW graph; it does not turn them into a calibration or model-validity
claim.

## Static inspection

Static inspection verifies the retained session without starting CIW or any
provider. It checks source bytes, source batch, PPDA/STFE/GSIE request links,
step/result/numerical digests, native result identities, fixed operation order,
graph edges, runtime pins and a required passed SET binding. Its replay status
remains `REPLAY_INDETERMINATE`.

## Fresh replay comparison

CIW is invoked by an operator with explicit local checkouts at the profile pins.
It produces a fresh session. ICRH then compares the original and fresh sessions:

| Fact | Expected relation |
|---|---|
| Raw evidence bytes | Equal |
| Configuration | Equal |
| Runtime pin projection | Equal |
| Session identity | Different |
| PPDA batch identity | Equal; it is evidence-derived |
| STFE / GSIE execution IDs | Different |
| STFE / GSIE result IDs | Different |
| CIW numerical result IDs | Equal |
| GSIE output state ID | Different; its observation artifact is a fresh occurrence |
| GSIE predecessor state ID | Equal |

The supplied synthetic fixture is synthetic and explicitly non-physical. It is
an analytic conformance vector, not a sensor calibration result.
