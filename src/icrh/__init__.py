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

__all__ = [
    "ContractRefusal",
    "build_manifest",
    "compare_telemetry_replay",
    "inspect_telemetry_session",
    "validate_manifest",
    "validate_profile",
]

__version__ = "0.1.0"
