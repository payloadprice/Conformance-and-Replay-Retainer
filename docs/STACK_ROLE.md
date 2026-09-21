# Stack role

ICRH is a harness specification and comparison layer inside the computational
instrumentation stack. It plugs into CIW; it is not a scientific megapackage or
a replacement control plane.

| Layer | Existing owner | ICRH role |
|---|---|---|
| Acquire / record | PPDA, RCI | Bind exact retained bytes and declared source metadata |
| Condition | STFE | Check the fixed request/result graph; do not filter data |
| Estimate | GSIE, FSRT | Check owner-defined result and numerical identities; do not estimate |
| Geometry | GTE, JSPT, Curved | GTE circle scaffold and provider-owned tangent cross-case; no geometry engine |
| Reconcile | CBSR | Separate affine-exact telemetry profile; preserve accepted/held/refused and native identity semantics |
| Evaluate | SET, PLSR | Retain/check verification binding; do not replace evaluation |
| Identify / select | SIDT, OIT, EDSPT | Bind conditional model, observability, uncertainty reduction and observation-cost feasibility |
| Computation budget | YWIR | Bind advisory inference-token decisions separately from measurement budgets |
| Execute / inspect | CIW, SCR | CIW executes; ICRH inspects and compares retained occurrences |
| Govern / admit | ESM, CSE | Scaffold inspection of existing ESM candidate-evidence envelopes; no admission, disposition or release |
| Display | GSV | No display authority |

The initial profile gives future instruments a concrete admission test to the
public stack: provide a bounded, pinned, evidence-connected session that can
survive static inspection, controlled faults and a fresh replay comparison.

The [workload scaffolds](SCAFFOLDS.md) name their missing validators and promotion
gates. Upstream executable code is not represented as an implemented harness
profile. The three geometry research repositories remain deferred.
