# Geodesic reference conformance

Two compiled profiles inspect native CIW session bundles with exact source-byte,
configuration, runtime, numerical-projection and fresh-occurrence bindings.
They are separate computational references, not a coupled physical surface or
a measurement/calibration experiment.

| Profile | Native provider revision | Source tree |
|---|---|---|
| `icrh.flat-torus-reference.v1` | FTR `dc918562cd9e351a65475d29f46963c9f2fd7db8` | `1f082c6b443f2e301ac5889122912f26968ae756` |
| `icrh.curved-path-transfer.v1` | CSG `bbc535af29c30997e56fd120320c570830676462` | `181b6eb73288d001f45c39bb149b1a80a431f34b` |

The flat oracle derives the area-one lattice from the declared complex shape,
then checks winding, reduced starting point, length, unit tangent, cover and
quotient trajectories, crossing directions and the provider's geometry digest.
It permits 2–128 samples, nonzero integer winding components within ±16,
`|Re(tau)| <= 4`, `0.125 <= Im(tau) <= 8`, and starting-point components within
±8. Its fixed scalar comparison allowances are `1e-10` relative and absolute.
No covariance or physical embedding is supplied by this profile.

The curved oracle solves `j'' + K j = 0` analytically for positive, zero and
negative constant curvature. It compares all four retained RK4 transfer columns
against trigonometric, affine or hyperbolic solutions, with fixed `1e-4` relative
and absolute allowances. Eligible grids have 2–128 strictly increasing samples,
begin at zero, end at most eight, and satisfy `|K| * step² <= 0.01` (with a small
binary64 boundary allowance); `|K| <= 1`. This solver allowance is distinct from
the caller's heading-linearization `relative_tolerance`, which cannot widen it.

Declared covariance remains **assumed**, symmetric positive semidefinite, with
each entry's magnitude at most one. A separate scalar contraction checks
`Phi C0 Phiᵀ` including off-diagonal terms against the retained native transfer;
its allowances are `1e-9` relative and `1e-14` absolute. Separation, heading change
and determinant must bind to those same columns. The native transverse,
parallel-transported frame, length/angle units, curvature digest and
heading-only validity are retained. Unperformed convergence or calibration
studies cannot be relabelled as established; physical geometry remains unset.

Sources are limited to 32 KiB and session bundles to 4 MiB. JSON booleans,
nonfinite values and integers losing binary64 precision are refused as numeric
inputs. Configuration, request and numerical projections compare canonical JSON
bytes, preserving Boolean/integer/float distinctions even after outer rehashing.

```sh
icrh workbench inspect --profile profiles/flat-torus-reference.v1.json \
  --session fixtures/geodesic-reference/flat-torus-reference/original.json
icrh workbench compare --profile profiles/curved-path-transfer.v1.json \
  --session fixtures/geodesic-reference/curved-path-transfer/original.json \
  --replayed-session fixtures/geodesic-reference/curved-path-transfer/replay.json
python scripts/check_geodesic_fixtures.py --fixtures-dir fixtures/geodesic-reference
```

`inspect` reports `REPLAY_INDETERMINATE` and `execution_performed: false`.
`compare` verifies two already-produced occurrences, their exact transport byte
hashes, source/runtime identity, source-bound replay receipt, and disjoint
execution/result identities. `REPLAY_PASSED` is a comparison outcome, not a claim
that ICRH launched either provider. A retained CIW reproduction is explicitly
same-runtime and non-independent. The scalar formulas here are independently
implemented in the standard library; the harness imports neither provider nor
CIW. A caller may run the fixture script on fresh outputs from CIW's native gate
to combine actual execution with independent checking.

Committed fixtures derive from actual pinned-provider output and retain exact
synthetic source bytes. Host paths are replaced with `/fixture/...` placeholders
and affected bundle/verification/receipt identities are recomputed. These
normalized records are static regression cases, not bytes directly produced by
a provider run. Fresh native CIW gate artifacts retain their original runtime
paths and identities. Neither kind supplies hardware validation, source
authentication or state-admission authority.
