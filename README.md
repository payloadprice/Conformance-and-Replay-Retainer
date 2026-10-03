# Replay Test

**Check retained-session conformance and compare a run with a separately produced fresh replay.**

| NET micro-tool | Identity and scope |
| --- | --- |
| User-facing name | **Replay Test** |
| Proposed NET operation | `test.replay` |
| Implementation repository | `Instrument-Conformance-and-Replay-Harness` |
| Existing provider and CLI | Instrument Conformance and Replay Harness / ICRH; `icrh` |
| Current boundary | Profile-bound inspection and comparison of retained original/replayed sessions; provider execution stays in NET/CIW |

`test.replay` is the friendly NET-facing operation target, **not a newly
registered command or a promise of identical behavior for arbitrary simulations**.
The current harness consumes session bytes; it does not launch code selected by
an artifact. NET must produce the fresh replay through its existing execution
boundary before ICRH compares it. Use the existing `icrh` commands below.

The repository URL, CLI, profiles, versioned schemas and historical provider pins
remain unchanged. Evidence, operation specifications, execution occurrences,
results and verification records remain distinct. Passing replay establishes
only the declared computational comparison, not physical validity or admission.
Existing licensing and publication boundaries remain in force.

## Organization

**Notation Systems Inc** is a scientific computing and systems engineering company developing computational instruments, software, and interactive environments for understanding and building physical and virtual systems.

Its development direction connects measurement, state estimation and sensor fusion, scientific modelling, simulation, and execution, from materials and machines to interactive worlds.

As the parent organization, it operates through three divisions:

| Division | Focus |
| --- | --- |
| **Notations Gaming** | Games, graphics, world building, interactive environments, and gameplay simulation |
| **Notations Manufacturing** | Design, machinery integration, process development, fabrication, and production systems |
| **Notations Laboratories** | Research and experimental validation in scientific computing, measurement, physics and chemistry modelling, materials, and simulation |

**Repository role:** **Notation Systems Inc**. Replay Test supplies shared retained-session conformance inspection and comparison with independently produced fresh computational replays. It supports repeatable scientific and simulation workflows while NET retains provider execution. Passing replay establishes the declared computational comparison; physical validity and state admission require their separate evidence and verification paths.

[Notations Engineering Terminal (CIW)](https://github.com/giasonpooni/Notations-Engineering-Terminal) · [State Ledger / Evidence and State Management (ESM)](https://github.com/giasonpooni/Evidence-and-State-Management)

The Instrument Conformance and Replay Harness (ICRH) checks whether a retained
computational-instrument session is internally bound, conforms to a declared
profile, and agrees with a separately produced fresh replay.

It is a contract and comparison instrument. It does not estimate state, execute
artifact-selected code, validate a physical model, authenticate a source,
admit canonical state, release a result, or replace CIW, SET, PPDA, STFE, GSIE,
CBSR, SCR, CSE or ESM.

Notations Engineering Terminal, the existing CIW workbench, owns provider
execution and saved sessions. ICRH consumes original and freshly replayed CIW
session bytes. SET's retained record is checked as part of conformance, not
treated as independent proof. ESM's separate candidate-evidence path consumes
native CIW bundles; it does not currently consume ICRH reports. The `ciw`
namespace, session schemas and historical provider pins retain their identities.

Fourteen compiled profiles inspect CIW instrument sessions. The base
`icrh.telemetry-to-state.v1` covers PPDA → STFE → GSIE; the separate
`icrh.telemetry-reconciled.v1` adds CBSR `affine-exact.v1`. Both require the
retained SET verification over the complete operation graph. They pin the
provider revisions that CIW's published telemetry path already uses:

| Provider | Revision |
|---|---|
| PPDA | `209985a8c7482aba037021035c2f0b550c9b1ddc` |
| STFE | `54dd43b657b92d87c2fc263dfd99437c664be353` |
| GSIE | `de38873db1ba98744d395dfa7df1d3b5b7bb3059` |
| SET | `1467ec5058b3e7ebd6ba4a45f2d9b49148a2560d` |
| CBSR (reconciled profile only) | `b543969cb80a69a5df1274eee10d22549bcea773` |

The [calibrated observable profile](docs/CALIBRATED_OBSERVABLE_PROFILE.md),
`icrh.calibrated-observable-telemetry.v1`, adds a separate two-channel process
experiment: FSRT declaration → TBRT clock mapping → MCUR calibration → OIT
observability → GSIE → CBSR → FDIR, with SET verification. Its reviewed provider
pins are recorded in [the profile](profiles/calibrated-observable-telemetry.v1.json).
Unknown covariance cannot silently become independence, and full rank alone
does not pass the observability gate.

The [identified budgeted observation profile](docs/IDENTIFIED_DESIGN_PROFILE.md)
connects that retained process experiment to SIDT model identification, OIT
candidate observability, GSIE prediction, EDSPT uncertainty/cost ranking and
YWIR token advice. It protects unknown parameter covariance and keeps observation
costs separate from inference-token budgets. It adds a connected executable
workload without changing the earlier profile pins.

The [workload catalog](docs/SCAFFOLDS.md) separates these compiled profiles from
three non-executable specifications for calibrated balance, circle
reconciliation and existing ESM candidate-evidence envelopes. The
[FSRT/GTE cross-cases](docs/CROSS_INSTRUMENT_CASES.md) exercise CBSR's own pinned
mathematical comparisons; they are not additional CIW replay profiles.

The [calibrated window profile](docs/CALIBRATED_WINDOW_PROFILE.md),
`icrh.calibrated-window-to-state.v1`, binds TBRT → MCUR → STFE → GSIE and SET
inside CIW's shared session. It checks shared clock/calibration parameter
covariance, affine/mean compatibility and exact derived-sample lineage.
Nominal time-grid semantics stay explicit; this profile does not assert an OIT
observability assessment, fault isolation or ESM admission.

The [declared workload profiles](docs/DECLARED_WORKLOADS.md) add SRA typed
schematic assessment and SCR native integer diffusion in the same CIW bench.
They check retained topology, runtime and occurrence bindings; the SCR profile
also independently recomputes the bounded integer result. These profiles use
explicit CIW reproduction records, not SET verification or sensor-fusion claims.

The [integrated module profiles](docs/INTEGRATED_MODULES.md) connect retained
SRA assessment to actual JSPT/PLSR companions, exact IFC and scalar measurement
bytes to CSE quantity conditioning, and append-only offline snapshots to PPDA
acquisition. Independent scalar and lineage checks supplement fresh native
reproduction. A separate read-only geographic view check preserves source,
frame, validity and explicit constant-state declarations for GSV; it invents
no numerical execution or replay identity.

The [geodesic reference profiles](docs/GEODESIC_REFERENCES.md) independently
check native area-one flat-torus geometry and constant-curvature Jacobi transfer.
They retain quotient crossings, coordinate/units declarations, assumed starting
covariance and fresh reproduction identities. Closed-form scalar oracles check
the numerical results; no physical geometry, measured uncertainty or new
provider execution is asserted by inspecting the retained records.

## What v1 checks

- exact retained evidence bytes and byte digest;
- supplied session bytes that decode to exactly the session being checked;
- raw telemetry to PPDA observation-batch binding;
- declared identity clock/frame mappings and known cross-covariance policy;
- ordered PPDA → STFE → GSIE operation graph and input references;
- request, result and CIW numerical-projection digests;
- provider-native result identities and a required passed SET verification binding;
- host-path-free runtime-pin projections;
- fresh execution/result occurrence identities against a separately produced
  CIW replay, while numerical projections compare byte-for-byte.

The synthetic reference session has values `2, 4` with covariance
`[[1, 0.25], [0.25, 1]]`. It verifies:

\[
\bar y=3,\qquad \operatorname{Var}(\bar y)=0.625,\qquad
\hat x=\frac{24}{13},\qquad P=\frac{5}{13}.
\]

The first profile is deliberately scalar: its retained source is exactly one
regular causal window and its GSIE declaration is a one-state, one-feature
linear update. A broader instrument needs a new profile and fixtures.

## Use

```sh
python -m pip install -e '.[dev]'

icrh validate-profile \
  --profile profiles/telemetry-to-state.v1.json

icrh telemetry inspect \
  --profile profiles/telemetry-to-state.v1.json \
  --session fixtures/telemetry/telemetry-session.v1.json

icrh telemetry compare \
  --profile profiles/telemetry-to-state.v1.json \
  --session fixtures/telemetry/telemetry-session.v1.json \
  --replayed-session fixtures/telemetry/telemetry-replayed-session.v1.json
```

`inspect` is read-only and returns `REPLAY_INDETERMINATE`. `compare` accepts two
already produced CIW session occurrences and returns `REPLAY_PASSED` or
`REPLAY_FAILED`; it never launches a provider from a session artifact.
CLI exit codes are `0` for a successful check, `1` for `REPLAY_FAILED`, and `2`
for a contract/input refusal. A reproducible CBSR scientific refusal can still
pass replay; it does not produce an accepted corrected state.

```sh
icrh telemetry compare \
  --profile profiles/telemetry-reconciled.v1.json \
  --session fixtures/telemetry-reconciled/accepted-session.v1.json \
  --replayed-session fixtures/telemetry-reconciled/accepted-replayed-session.v1.json

icrh telemetry compare \
  --profile profiles/calibrated-observable-telemetry.v1.json \
  --session fixtures/calibrated-observable/original-session.v1.json \
  --replayed-session fixtures/calibrated-observable/replayed-session.v1.json

icrh catalog
icrh scaffold --id icrh.circle-reconciliation.v1
icrh validate-scaffold --spec scaffolds/circle-reconciliation.v1.json
```

The same reconciled comparison is covered by `held-*` and `refused-*` fixture
pairs. See [reconciliation semantics](docs/RECONCILIATION_PROFILE.md). Scaffold
inspection reports `NOT_IMPLEMENTED`; scaffold validation is `METADATA_VALID`,
never instrument conformance or permission to execute.

Synthetic faults are allowlisted and produce a new local test artifact only:

```sh
icrh fault apply \
  --session fixtures/telemetry/telemetry-session.v1.json \
  --scenario fixtures/faults/runtime-pin-drift.v1.json \
  --output results/faulted-session.json
```

The normal inspect command refuses that output before replay.

## Identity model

| Identity | Owner | ICRH treatment |
|---|---|---|
| Evidence bytes | PPDA / source owner | Recompute and bind byte digest |
| Operation | Provider / CIW | Check fixed profile operation graph |
| Execution occurrence | CIW | Require fresh replay occurrence IDs |
| Result | Provider | Recompute native result artifact identity where defined |
| Numerical content | CIW/provider | Compare the CIW-declared numerical projection exactly |
| Verification | SET | Check its retained binding; never call it independent |
| Reconciliation | CBSR | Bind candidate, declared law, native status, numerical ID and optional output-state ID |
| Harness report | ICRH | Create a separate report/replay identity only |

See [the contract](docs/CONTRACT.md), [the telemetry profile](docs/TELEMETRY_PROFILE.md), [stack role](docs/STACK_ROLE.md), and [limits](docs/LIMITS.md).

The [acquired streaming profiles](docs/ACQUIRED_STREAM.md) connect retained PPDA
rows to calibrated windows and inspect OIT-gated FDIR residual/CUSUM monitoring.
Both use the shared `icrh workbench inspect/compare` interface. Their checks
preserve the child SET verification scope, declared covariance and ambiguity
when fault or temporal dependence is unknown.

## Verification

```sh
python -m pytest -q
python scripts/check_pinned_telemetry.py
python scripts/check_pinned_reconciliation.py
python scripts/check_pinned_cross_instrument.py
python scripts/check_pinned_calibrated_observable.py
python scripts/check_pinned_acquired_stream.py
```

The integration scripts are explicitly invoked, reviewed test programs; they
are not selected by a profile or saved session. The cross-case gate requires
Python 3.12+ for its pinned FSRT source. These gates establish computational
properties only, not instrument calibration, independent attestation or
operational qualification.

## License

This repository is licensed under the [Mozilla Public License 2.0](LICENSE).
