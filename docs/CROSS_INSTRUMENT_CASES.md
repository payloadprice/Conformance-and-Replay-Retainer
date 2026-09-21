# Pinned CBSR / FSRT / GTE comparison cases

This is a fixed CI validation runner, not a new estimator or an ICRH replay
profile. CBSR owns the scientific test file and reconciliation kernel. FSRT owns
fluid balances and camera/gauge comparison; GTE owns circle projection and its
Jacobian. ICRH verifies source identity, runs those reviewed tests, and requires
all four named cases to pass with no skips.

| CBSR-owned case | What passing establishes | What it does not establish |
| --- | --- | --- |
| Declared exact mass balance | CBSR and FSRT agree on the retained estimate, projected covariance, and normalized residual for this declared affine system. | Uncertain coefficients, full-suite FSRT status, or correctness for every affine system. |
| Camera/gauge common level | CBSR matches FSRT's combined level and covariance for the explicit joint covariance, including its cross term. | Fault isolation, unknown cross-covariance, calibration applicability, or a multi-port CIW replay. |
| Circle tangent at its basepoint | CBSR's declared affine tangent gives the same local covariance projection as GTE's Jacobian at the on-circle basepoint. | General nonlinear reconciliation or off-circle Jacobian equivalence. |
| Tangent is not a global circle | The affine result and nonlinear circle result differ on the deliberate counterexample. | Permission to substitute a tangent constraint for the global geometry law. |

## Reviewed source set

The fixed runner binds these full revisions and the exact cited file hashes in
CBSR's `validation/cross-instrument-pins.json`. It also independently binds the
CBSR test file, pin manifest, example, and kernel-file hashes. Manifest drift is
rejected before any provider test is executed.

| Source | Revision |
| --- | --- |
| Constraint-Based-State-Reconciliation | `b543969cb80a69a5df1274eee10d22549bcea773` |
| Fluid-State-Reconstruction-Testbed | `56a2bea58ad2657e5aacf0181fe2d0b982b09f3b` |
| Geometric-Telemetry-Engine | `2caabae87e467c61904df376271e6b50e36008eb` |

These are **cross-case source pins**, not CIW adapter-runtime pins. CIW at the
telemetry integration revision `eabb45d3255766d052938bd3033b1dc7027b3844`
declares FSRT adapter revision `09a756dd9cdd3a9bb6cb14b5cd498f6259937ac2` and
GTE adapter revision `e55b8be2b3ba05f7e6c6a31807c77b3e42700f07` in its
`src/ciw/adapter-runtimes.json`. Those are different revisions for a different
claim. Passing these four comparisons does not validate those CIW adapters,
advance a runtime pin, establish a CIW replay path, or authorize ESM admission.

## Run

Use Python 3.12 or later (the pinned FSRT source declares Python >=3.12):

```sh
python scripts/check_pinned_cross_instrument.py
```

The default clones the three fixed GitHub repositories into a temporary
directory and checks out their exact revisions. An optional operator-supplied
local mirror root can avoid network source retrieval:

```sh
python scripts/check_pinned_cross_instrument.py --source-root /absolute/path/to/stack
```

That directory must contain the three exact repository directory names above at
their clean reviewed revisions. The runner still makes fresh temporary clones;
it never executes directly from a caller's working tree. This argument is not
read from an evidence artifact or profile and cannot select test commands.

A disposable virtual environment receives only pinned test dependencies
`numpy==2.4.3` and `pytest==9.1.1`; provider packages are not pip-installed and
the caller's Python environment is not modified. Transitive test dependencies,
the operating system, and Python patch release are not fully locked, so this
is source-pinned validation, not a bitwise-reproducible environment claim.
Python isolated mode, disabled third-party pytest auto-loading, and the fixed
test path prevent inherited test selectors or import paths from choosing the
workload. The runner checks fresh trees before and after execution, verifies
the four exact names in the JUnit result, and refuses skipped or failed cases.

The final JSON line is a bounded CI diagnostic summary. It is not a SET
verification artifact, ICRH replay receipt, canonical-state admission, or
scientific certificate. The dedicated `pinned-cross-instrument.yml` workflow
runs this check separately from the PPDA → STFE → GSIE → SET telemetry profile.
