"""Instrument Conformance and Replay Harness.

The harness checks retained instrument artifacts and compares replayed
occurrences. It does not execute artifact-selected code, estimate a physical
state, authenticate evidence, or admit canonical state.
"""

from .contracts import (
    ContractRefusal,
    build_manifest,
    validate_manifest,
    validate_profile,
)
from .telemetry import (
    compare_telemetry_replay,
    inspect_telemetry_session,
)
from .scaffolds import scaffold_spec, validate_scaffold, workload_catalog
from .calibrated import compare_calibrated_replay, inspect_calibrated_session
from .identified import compare_identified_replay, inspect_identified_session

__all__ = [
    "ContractRefusal",
    "build_manifest",
    "compare_telemetry_replay",
    "inspect_telemetry_session",
    "validate_manifest",
    "validate_profile",
    "scaffold_spec",
    "validate_scaffold",
    "workload_catalog",
    "compare_calibrated_replay",
    "inspect_calibrated_session",
    "compare_identified_replay",
    "inspect_identified_session",
]

__version__ = "0.2.0"
