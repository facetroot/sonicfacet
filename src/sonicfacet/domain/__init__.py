"""Pure domain models and functions; no I/O or external dependencies."""

from sonicfacet.domain.events import IdentityStatus, ListeningEvent
from sonicfacet.domain.feedback import (
    OverrideDirection,
    OverrideDraft,
    OverrideTarget,
    UserOverride,
)
from sonicfacet.domain.insights import (
    Insight,
    InsightCaveat,
    InsightKind,
    InsightReport,
)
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
    "Insight",
    "InsightCaveat",
    "InsightKind",
    "InsightReport",
    "ListeningEvent",
    "OverrideDirection",
    "OverrideDraft",
    "OverrideTarget",
    "PreferenceSignal",
    "ProfileCoverage",
    "ProfileSnapshot",
    "SignalEntityType",
    "TasteProfile",
    "UserOverride",
    "WindowProfile",
]
