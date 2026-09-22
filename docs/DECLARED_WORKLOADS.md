# Declared schematic and numerical workload profiles

Two fixed profiles cover typed objects operated inside the shared CIW session:

| Profile | Native provider | Independent inspection scope |
| --- | --- | --- |
| `icrh.schematic-assessment.v1` | SRA at `a6e79585950bb6860e5edce5ebd2cce39ea481f2` | Exact declared topology, retained stale evidence, native eligibility records, two-hop retrieval, source/result/runtime/reproduction bindings |
| `icrh.numerical-heat.v1` | SCR at `a59aba283b0304faeeb3e5d305087e7709e171ca` | Native descriptor and byte commitments, source/result/runtime/reproduction bindings, independent integer Jacobi oracle |

The inspector imports neither CIW nor provider code and never executes a binary.
Profiles cannot choose a validator module or relax the compiled bounds. SRA
eligibility is retained native evidence; ICRH does not independently recalculate
eligibility, authenticate supplied certificates or assert that JSPT/PLSR ran.
SRA's native two-hop neighborhood is checked directly against declared edges.

SCR's arithmetic is integer division with truncation toward zero, fixed
endpoints and simultaneous updates from the previous row. The independent
oracle catches incorrect output even when every byte commitment and wrapper
digest has been recomputed consistently. Limits are 3–256 cells, 0–1,024 steps
and initial absolute values at most `2^40`. Unit `1` and absent covariance remain
explicit. This is not a calibrated physical thermal model.

Both retain `ciw.declared-workload-verification.v1`, including the actual fresh
reproduction step and `independent: false`. These are not SET artifacts. The
SCR engine hash binds executable bytes; its connection to the source checkout
remains operator asserted, not attested. Inspection is a content and contract
check; fresh execution is performed separately by CIW.

```sh
icrh workbench inspect \
  --profile profiles/schematic-assessment.v1.json \
  --session fixtures/declared-workloads/schematic-assessment/original.json

icrh workbench compare \
  --profile profiles/numerical-heat.v1.json \
  --session fixtures/declared-workloads/numerical-heat/original.json \
  --replayed-session fixtures/declared-workloads/numerical-heat/replay.json
```

The committed pairs were produced by actual pinned native providers. Refusal
fixtures and tests include altered topology, changed runtime, reused occurrence,
forged independent verification, executable injection and fully resealed wrong
SCR output. `compare` requires the original bundle and fresh replay together;
standalone inspection cannot establish the replay's source-bundle relationship.
Transport bytes, raw source evidence, stable native numerical identities and
fresh CIW result/execution identities remain distinct.

`python scripts/check_pinned_declared_workloads.py` runs the reviewed CIW
installed-wheel gate, builds the pinned native engine, and independently checks
the fresh emitted pairs. `--fixtures-dir PATH` only inspects previously retained
pairs and explicitly does not execute providers.

The two objects are excluded from GSIE fusion and ESM capture. No conformance
report admits canonical state, releases a result, creates sensor observations
or establishes physical truth. General symbolic computation, homology,
continuous acquisition and SRA companion execution remain separate integrations.
