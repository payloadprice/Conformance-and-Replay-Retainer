# Integrated workbench modules

These profiles extend the retained CIW substrate. Inspectors import neither
CIW nor providers and never run source-selected code. Exact evidence bytes,
canonical result content, execution occurrences, native identities and CIW
verification identities remain separate.

| Profile | Retained evidence and independent checks | Limits |
|---|---|---|
| `icrh.schematic-companions.v1` | Exact selected upstream SRA assessment; native SRA/JSPT/PLSR revisions; graph preservation; current Jacobian occurrence/declaration binding; scalar derivative, absolute rank threshold, covariance propagation and Lyapunov relation | One declared continuous quadratic-drag scalar; local linear surrogate only; no equilibrium, nonlinear region or observability assertion |
| `icrh.bim-quantity.v1` | Exact IFC and scalar-observation bytes; explicit target/frame/unit/cross-covariance policy; little-endian native belief/world commitments; native ledger/report/error hashes; independent raw Gaussian scalar conditioning | Native IFC lowering and derived geometry are retained evidence; frame is declared, not surveyed; quantity conditioning is not construction acceptance |
| `icrh.acquired-dataset.v1` | Exact append-only offline snapshots; all PPDA/vendor revisions; native source/document/record/observation identities; checkpoint continuity and restored-pool fingerprint | Declared acquisition sequence is not event-time order; missingness and unknown covariance remain unchanged; no live network acquisition |

All three retain CIW's `independent: false` fresh native reproduction. ICRH's
scalar or lineage oracle checks are narrower than an independent provider
implementation and do not authenticate native execution origin or physical
measurements. No profile admits canonical state or releases results.

Companion numerical replay normalizes only the fresh current Jacobian's native
execution/result references. Historical certificate identities are retained.
The explicit step inputs bind both source evidence and the selected upstream
assessment result. Original, reproduction, replay and replay reproduction must
have distinct outer occurrences; sampled native Jacobian occurrences must
also be distinct.

CSE held and refused conditions preserve the exact prior state. Unknown
cross-covariance, mismatched frame/target/IFC bytes or assumed units cannot become
accepted conditioning. A native invariant rejection has a failed candidate
report and a retained unchanged current world; its final world report may pass.
Full and raw covariance positive-semidefiniteness is checked by pivoted symmetric
elimination in correlation coordinates with tolerance `1e-10`; zero-variance
rows must be exactly zero. Scalar conditioning comparisons
use relative tolerance `1e-10` and absolute tolerance `1e-12`. These numerical
bounds are fixed by the inspector, never chosen by a submitted artifact.

## Commands

```sh
icrh workbench inspect \
  --profile profiles/schematic-companions.v1.json \
  --session fixtures/integrated-modules/schematic-companions/original.json

icrh workbench compare \
  --profile profiles/bim-quantity.v1.json \
  --session fixtures/integrated-modules/bim-quantity/original.json \
  --replayed-session fixtures/integrated-modules/bim-quantity/replay.json

icrh spatial-view \
  --view fixtures/integrated-modules/geographic-context/spatial-view.json
```

The geographic command checks a retained view rather than an execution profile.
The source must declare CRS84 longitude/latitude degrees, a per-node frame
reference, point validity covering the entire inclusive view range, and a full
constant state for each node. Dynamic collections are empty. The check does not
execute GSV or establish coordinate authenticity. Source bytes and source
descriptor identities are checked separately; execution/result/verification
fields are refused.

`scripts/check_pinned_integrated_modules.py` executes the reviewed exact CIW
revision's installed-wheel provider gate in an isolated checkout, then runs
these inspectors on newly emitted original/replay and held/refused artifacts.
`--fixtures-dir` performs only read-only inspection of supplied fixtures.

The fixtures retain native provider output and synthetic declarations. Named
fault files are resealed adversarial copies, not native provider results.
Ordinary tests run without any provider installation; the pinned gate is the
separate executable integration check.
