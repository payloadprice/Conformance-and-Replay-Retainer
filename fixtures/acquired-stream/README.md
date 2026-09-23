# Synthetic acquired-stream conformance evidence

These artifacts come from the installed CIW `scripts/check_acquired_stream.py`
gate at CIW commit `6c5ed7c827c9fde5ab41b1dc3faae63de8e6d54b`, invoking
pinned PPDA/SCOUT, TBRT, MCUR, STFE, GSIE, SET, OIT and FDIR code. The source
generator is `examples/acquired-window/make_source.py`; the installed gate is
`scripts/check_acquired_stream.py`, with native cases in
`tests/test_acquired_stream_gate.py` and `tests/test_residual_monitor.py`.
All input data and reference identities are synthetic. They are not measurements
from a calibrated physical instrument and confer no physical admission rights.

The three declared scalar windows cover `[0, 2)`, `[2, 4)` and `[4, 6)` seconds
relative to the retained reference epoch. They share an explicitly declared
affine calibration and the same reference prior, declared independent of each
window measurement; cross-window dependence remains unknown. Their retained prior
innovations are `0`, `0.5` and `10`; covariance is propagated and retained in
each native result. The final window crosses the declared CUSUM threshold.
Unknown temporal dependence remains explicit, and sensor/process/calibration
bias explanations remain ambiguous.

`original.json` and `replay.json` are exact generated transport bytes. Replay
creates fresh diagnostic/native child occurrences while preserving the selected
upstream artifacts. The PPDA original source and every selected snapshot remain
embedded as exact base64 bytes; no numeric reserialization was applied to them.
The accompanying `source.json` files are the exact submitted mapping/monitor
declarations. `held.json` uses an unresolved OIT conditioning policy and proves
that held rows do not advance CUSUM.

`fault.json` files are deliberately resealed synthetic mutations of actual
native originals. They are expected to be refused: acquired-window lineage is
changed in one, and a unique sensor fault is falsely nominated in the other.
They are adversarial conformance inputs, not native executions.

The trusted runner's immutable CIW revision is the reproducible code reference.
Read-only inspection of these saved files is distinct from invoking that runner
to produce fresh native executions.
