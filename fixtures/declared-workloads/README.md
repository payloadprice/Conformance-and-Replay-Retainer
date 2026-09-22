# Native declared-workload fixtures

Each directory contains an actual pinned-provider `original.json`, fresh native
`replay.json`, and deliberately resealed `fault.json`.

The SRA pair assesses its declared quadratic-drag schematic and retains native
eligibility and two-hop retrieval without executing JSPT/PLSR. Its fault deletes
a declared edge from both result and reproduction, then reseals their wrappers.
ICRH refuses the topology change.

The SCR pair invokes the compiled Rust engine for `[0, 0, 64, 0, 0]` over two
integer Jacobi steps, returning `[0, 16, 24, 16, 0]`. Its fault changes the center
to `999` in both runs and recomputes output, computation, result, bundle and
verification commitments. ICRH's independent integer oracle refuses it.

Provider revisions are fixed by the corresponding compiled profiles. Absolute
host paths are retained historical metadata, never instructions. The engine
hash describes the tested local build and is not a universal distribution pin.
Fresh runs on another host must be compared to their own original, with the
same bound runtime. These synthetic fixtures establish no physical truth,
certificate authentication, independent execution proof or state admission.
