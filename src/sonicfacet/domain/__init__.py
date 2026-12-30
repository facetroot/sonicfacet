"""Pure domain models and functions; no I/O or external dependencies."""

from sonicfacet.domain.events import IdentityStatus, ListeningEvent
from sonicfacet.domain.profile import (
    EvidenceSummary,
    PreferenceSignal,
    ProfileCoverage,
    ProfileSnapshot,
    SignalEntityType,
    TasteProfile,
    WindowProfile,
)

__all__ = [
    "EvidenceSummary",
    "IdentityStatus",
    "ListeningEvent",
    "PreferenceSignal",
    "ProfileCoverage",
    "ProfileSnapshot",
    "SignalEntityType",
    "TasteProfile",
    "WindowProfile",
]
