# Normalized geometry regression fixtures

The five pairs derive from CIW's native FTR/CSG run and replay paths: square and
oblique flat tori with nonzero starting points and a negative winding, and positive, zero and negative constant
curvature with declared non-diagonal starting covariance. Provider revisions
and trees are recorded in each runtime and the compiled profiles.

Only host `repository_root` and `python_executable` paths are replaced with
`/fixture/...` placeholders. Affected bundle digests, verification identities,
and replay receipt identities are then rebound. Numerical results, execution
occurrence IDs and exact synthetic `source.json` bytes remain retained from the
native runs. The resulting normalized bundles are static synthetic regression
records; their full bytes were not themselves emitted by a provider execution.

Fresh native results from CIW's geodesic gate can be checked separately with
`scripts/check_geodesic_fixtures.py --fixtures-dir <native-results-directory>`.
That script inspects supplied pairs and executes no provider.
