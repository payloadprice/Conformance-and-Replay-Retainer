# Real pinned reconciliation occurrences

These six retained sessions were produced by CIW `create_session` and
`replay_session`, using the synthetic source and scalar estimator configuration
in CIW's `examples/telemetry/`. They are not hash-resealed mock receipts. Each
original and fresh replay includes its actual execution identities, timestamps,
provider runtime identities, CBSR receipt and passed SET verification.

| Fixture pair | Declared constraint | Maximum normalized residual | Native CBSR outcome |
| --- | --- | --- | --- |
| `accepted-*` | `C = [[1.0]], d = [2.0]` | `10.0` | Accepted; reconciled estimate `[2.0]`, covariance `[[0.0]]` |
| `held-*` | `C = [[1.0]], d = [2.0]` | `0.001` | Held; candidate retained, no reconciled state |
| `refused-*` | `C = [[0.0]], d = [1.0]` | `10.0` | Refused infeasible declaration; candidate retained, no reconciled state |

All three cases use declared exact coefficients and explicit known covariance.
State labels, units and frame are inherited from the GSIE result. A conforming
held or refused receipt is not an accepted scientific result or a state release.

The generator used clean sibling checkouts at the following exact revisions:

| Runtime | Revision |
| --- | --- |
| CIW | `eabb45d3255766d052938bd3033b1dc7027b3844` |
| PPDA | `209985a8c7482aba037021035c2f0b550c9b1ddc` |
| STFE | `54dd43b657b92d87c2fc263dfd99437c664be353` |
| GSIE | `de38873db1ba98744d395dfa7df1d3b5b7bb3059` |
| SET | `1467ec5058b3e7ebd6ba4a45f2d9b49148a2560d` |
| CBSR | `b543969cb80a69a5df1274eee10d22549bcea773` |

JSON formatting is canonical with a trailing newline; no bound field was
rewritten. Retained host checkout paths are opaque historical metadata, not
locations to open or execute. These JSON files do not authenticate the generating
CIW installation: CIW's source revision is a property of this recorded generation
procedure, not a claim retained inside the session schema.

`python scripts/check_pinned_reconciliation.py` generates new occurrences using
fresh clean checkouts of the reviewed pins, then checks conformance and replay
for every branch. It also exercises resealed unbound-source and detached-
verification faults separately, without changing these successful fixture files.
