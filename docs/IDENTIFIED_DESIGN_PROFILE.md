# Identified model and budgeted observation profile

`icrh.identified-budgeted-observation.v1` checks the connected workload retained
as `ciw.identified-design-session.v1`. Eleven pinned provider roles participate
across the original calibrated experiment and its five-operation extension.

```mermaid
flowchart TD
    U["Calibrated original and replay"] --> P["Retained GSIE prior"]
    D["Declared training trajectory"] --> I["SIDT identified point model"]
    I --> O["OIT candidate observability"]
    I --> G["GSIE one-step prediction"]
    P --> G
    G --> R["EDSPT budgeted observation ranking"]
    O --> R
    R --> Y["YWIR token advice"]
    R --> H["ICRH retained binding and fresh replay"]
    Y --> H
```

The original calibrated session is retained intact. Its embedded fresh replay
must pass the existing calibrated profile, including exact evidence, covariance,
provider pin, observability, residual and verification bindings. The new source
has its own exact byte evidence identity. A new dynamics hypothesis never
rewrites the previous stationary time-alignment experiment.

The fixed extension is SIDT declaration → candidate OIT assessment → GSIE
prediction → EDSPT ranking → YWIR advisory token admission. Every request is
reconstructed from retained source and preceding results. Each result envelope
uses the existing `notation.instrument.result-artifact.v1` contract. SET checks
those envelopes; the retained numerical replay verification is explicitly owned
by CIW and declares `independent: false`.

## Scientific boundaries

SIDT identifies a fully observed discrete linear point model with explicit
training times, coordinates and evidence references. Rank/conditioning must
permit an identified candidate. A holdout remains caller-declared disjoint
evidence. Model parameter covariance stays `unknown`; residuals do not become
parameter uncertainty.

GSIE predicts one step from the retained unreconciled GSIE prior with declared
process covariance, declared zero process/prior cross-covariance and an explicit
zero input. Its uncertainty is `conditional_on_identified_point_model`.
The profile binds the complete GSIE replay snapshot and content-derived state
identity without running the estimator.

OIT assesses each exact proposed observation matrix against the identified
transition over the declared finite horizon. Only `observable` candidates enter
EDSPT. Rank-deficient, poorly conditioned and unresolved candidates retain their
diagnostics and cannot become eligible by relabelling a result.

EDSPT ranks one candidate measurement block by either covariance-trace reduction
or precision-log-determinant gain in declared scaled coordinates. Cost is a
feasibility constraint. Equal gains use candidate ID order. The ranking retains
over-budget alternatives without selecting them. Unknown prior/measurement
cross-covariance refuses information addition.

YWIR evaluates a separate budget measured in `inference_token`. Its output
binds the EDSPT selection and remains advice. Token admission does not reserve
tokens, fund a measurement, dispatch a sensor or authorize state admission.

## Inspection and replay

```sh
icrh telemetry inspect \
  --profile profiles/identified-budgeted-observation.v1.json \
  --session fixtures/identified-design/original-session.v1.json

icrh telemetry compare \
  --profile profiles/identified-budgeted-observation.v1.json \
  --session fixtures/identified-design/original-session.v1.json \
  --replayed-session fixtures/identified-design/replayed-session.v1.json
```

Inspection performs no provider execution and reports `REPLAY_INDETERMINATE`.
Comparison requires identical source and upstream evidence, exact stable
numerical projections, matching runtime identities and fresh session,
execution, result and verification occurrence identities. The newly embedded
upstream replay must also use fresh occurrences; copying its earlier replay
does not pass comparison of the connected workload.

The trusted pinned gate builds and installs CIW from its reviewed revision,
executes the original and replay outside artifact-selected code, then invokes
this independent inspector. The profile itself contains no executable hooks.
The reviewed CIW revision is `e7e1cf8c78713ccc0305a1284390a8b350c0ac52`;
the provider revisions are fixed in the compiled profile and its JSON projection.
`python3.12 scripts/check_pinned_identified_design.py` creates an isolated
interpreter, installs the reviewed CIW wheel, and checks normal and closed-token
replay plus the three missing-dependence/budget source refusals.

No pass establishes physical model adequacy, authenticates calibration or
trajectory evidence, estimates omitted parameter uncertainty, spends a budget,
or admits physical state into ESM.
