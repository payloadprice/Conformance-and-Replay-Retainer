# Calibrated window conformance and replay

`icrh.calibrated-window-to-state.v1` checks the fixed CIW shared operation
`ciw.calibrated-window.v1`: TBRT mapping, MCUR affine calibration, STFE mean,
GSIE scalar hold-model update and SET verification. It never imports or executes
CIW or a numerical provider during inspection.

The retained source contains exact raw samples, one clock model, one affine
profile and the full covariance of device times, clock skew/offset, raw
indications and shared gain/offset. ICRH independently checks native marginal
bindings and full joint Jacobian propagation, including correlations across
samples and time/value blocks. It checks calibration validity at nominal mapped
acquisition times, input applicability, affine/mean compatibility, grid support,
lateness, native feature/state artifacts, provider pins and SET scope.

The original/replay fixtures come from the isolated installed CIW gate and
actual pinned providers. Raw values 2 and 4 map to 5 and 9. The calibrated mean
is 7 with variance 5.25, including shared gain/offset effects. The posterior is
1.12 with variance 0.84. Device times 10/12 map to reference times 0/1; the
retained timing covariance is `[[0.25,0.25],[0.25,0.5]]`. Raw source bytes are
unchanged by these derived coordinates.

```sh
icrh telemetry inspect --profile profiles/calibrated-window-to-state.v1.json \
  --session fixtures/calibrated-window/original-session.v1.json
icrh telemetry compare --profile profiles/calibrated-window-to-state.v1.json \
  --session fixtures/calibrated-window/original-session.v1.json \
  --replayed-session fixtures/calibrated-window/replayed-session.v1.json
```

`inspect` establishes content conformance, with numerical execution still
`REPLAY_INDETERMINATE`. `compare` additionally requires fresh occurrences,
matching source/configuration/runtime pins, stable numerical content and a SET
replay receipt bound to the supplied original. The fixture fault cases exercise
unknown cross-covariance, covariance substitution, expired calibration, missing
clock evidence, incompatible transformations and false verification authority.

This is first-order propagation conditional on the declared nominal grid.
Probabilistic support membership, physical traceability, live acquisition,
observability, drift isolation and canonical admission are not established.
ESM's existing schema allowlist does not include this bundle. The established
two-channel calibrated-observable profile and its pins remain unchanged.

`python scripts/check_pinned_calibrated_window.py` clones the reviewed CIW
commit, runs its isolated installed-wheel gate against the five pinned native
providers, then independently inspects the newly produced original/replay pair.
`--fixtures-dir PATH` performs inspection only on existing gate outputs and
explicitly reports that no providers were executed by that invocation.
