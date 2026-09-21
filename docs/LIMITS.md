# Limits and non-claims

ICRH v1 is intentionally narrow.

- It supports one compiled profile for CIW telemetry-to-state sessions.
- It compares provider-owned numerical projections byte-for-byte. It does not
  choose tolerances, perform a numerical oracle calculation or repair values.
- It does not execute a session, profile or artifact. CIW runs providers under
  its pinned subprocess rules and explicit operator checkout bindings.
- A retained CIW session does not identify the CIW orchestration source tree.
  The pinned integration workflow binds CIW `eabb45d3255766d052938bd3033b1dc7027b3844`
  for that workflow run; a persistent engine attestation is outside v1.
- It does not authenticate evidence, attest a machine, verify installed
  dependency binaries, establish a trusted clock, or make a source admissible.
- It does not establish physical correctness, calibration applicability, model
  adequacy, observability, identifiability, fault isolation or safety.
- It does not create canonical ESM state, activate a release, settle a budget,
  issue a CSE disposition or grant GSV write authority.
- It does not promote any geometry scaffold or implement GNSS, live DAQ,
  C++/FFT telemetry processing, nonlinear reconciliation or uncertain-row
  constraints.

A self-consistent newly generated session can pass structural conformance. It
is still a new candidate unless a separate evidence and governance process
binds it to the relevant historical source and policy.
