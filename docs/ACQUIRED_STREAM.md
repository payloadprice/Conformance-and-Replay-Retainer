# Acquisition, calibrated windows and retained residual monitoring

Two compiled profiles connect the existing acquisition, clock, calibration,
feature and state contracts. They inspect retained content with the Python
standard library; neither artifact selects executable provider code.

| Profile | Independent checks | Retained provider authority |
| --- | --- | --- |
| `icrh.acquired-calibrated-window.v1` | Exact PPDA snapshot/record/observation lineage, explicit sample mapping, unchanged child window, original/replay identity binding | PPDA acquisition is retained; TBRT/MCUR/STFE/GSIE execute the child window and SET verifies that child only |
| `icrh.residual-monitor.v1` | Selected window order, alias refusal, scalar observability, retained innovations/covariance, NIS and CUSUM recurrences | OIT evaluates the declared model and FDIR consumes retained residuals; no estimator is reconstructed |

The acquired-window mapping names each native observation, record, document,
snapshot and row. The snapshot bytes remain exact evidence. PPDA's acquisition
sequence is not an event-time clock. The child window independently checks the
declared affine clock, calibration applicability, full joint covariance and
nominal sampling grid. Replay retains the selected acquisition and creates new
child execution/result identities. A wrapper binding check is not a new SET
verification and does not establish verifier independence.

The residual monitor selects retained windows explicitly. It uses the GSIE
**prior innovation and its declared covariance**, not a posterior residual with
invented uncertainty. The profile checks the finite-horizon scalar OIT result
before accepting a row as informative. A held row preserves the CUSUM state
and cannot become an informative drift candidate.
Unknown dependence remains declared across time and between fault explanations.
An alarm is a threshold crossing; it establishes neither a false-alarm
probability nor physical sensor drift. Collinear sensor, process and calibration
bias signatures cannot uniquely isolate a faulty instrument.

```sh
icrh workbench inspect --profile profiles/acquired-calibrated-window.v1.json \
  --session fixtures/acquired-stream/acquired-calibrated-window/original.json
icrh workbench compare --profile profiles/residual-monitor.v1.json \
  --session fixtures/acquired-stream/residual-monitor/original.json \
  --replayed-session fixtures/acquired-stream/residual-monitor/replay.json
python scripts/check_pinned_acquired_stream.py
```

The trusted runner checks out one reviewed CIW commit, runs its installed native
gate, and independently inspects the resulting artifacts. Its `--fixtures-dir`
mode is read-only inspection and does not claim fresh provider execution.

No result admits canonical state, changes a calibration, closes an estimator
feedback loop, releases evidence, or authorizes physical intervention.
