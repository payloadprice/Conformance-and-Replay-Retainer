# Limits and non-claims

ICRH v1 is intentionally narrow.

- It supports two compiled scalar CIW telemetry profiles: base estimation and
  estimation followed by declared affine-exact reconciliation.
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
- CBSR `accepted` is a declared-law numerical disposition, not state admission.
  `held` and `refused` can be replay-conformant diagnostics but have no corrected
  state. An accepted result's rational closure flag is distinct from closure of
  the encoded output; ICRH preserves both.
- Calibrated-balance, circle-reconciliation and candidate-evidence-binding
  specifications are not implemented ICRH validators. ESM already supplies
  candidate inspection/capture; this repository does not replace that seam.
- Pinned FSRT/GTE cross-cases test provider-owned mathematical assertions, not
  the FSRT/GTE workspace replay scaffolds. Their historical pins are distinct
  from CIW's adapter pins.
- It does not promote any geometry scaffold or implement GNSS, live DAQ,
  C++/FFT telemetry processing, nonlinear reconciliation or uncertain-row
  constraints.

A self-consistent newly generated session can pass structural conformance. It
is still a new candidate unless a separate evidence and governance process
binds it to the relevant historical source and policy.
