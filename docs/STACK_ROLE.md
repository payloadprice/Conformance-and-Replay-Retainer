# Stack role

ICRH is a harness specification and comparison layer inside the computational
instrumentation stack. It plugs into CIW; it is not a scientific megapackage or
a replacement control plane.

| Layer | Existing owner | ICRH role |
|---|---|---|
| Acquire / record | PPDA, RCI | Bind exact retained bytes and declared source metadata |
| Condition | STFE | Check the fixed request/result graph; do not filter data |
| Estimate | GSIE, FSRT | Check owner-defined result and numerical identities; do not estimate |
| Geometry | GTE, JSPT, Curved | Future profile subject; no v1 geometry implementation |
| Reconcile | CBSR | Future profile subject; v1 does not reinterpret reconciliation status |
| Evaluate | SET, PLSR | Retain/check verification binding; do not replace evaluation |
| Execute / inspect | CIW, SCR | CIW executes; ICRH inspects and compares retained occurrences |
| Govern / admit | ESM, CSE | Produce no canonical admission, disposition or release |
| Display | GSV | No display authority |

The initial profile gives future instruments a concrete admission test to the
public stack: provide a bounded, pinned, evidence-connected session that can
survive static inspection, controlled faults and a fresh replay comparison.
