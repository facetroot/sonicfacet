"""Application services for explicit local discovery exposures and feedback."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Protocol

from sonicfacet.domain.prospective import (
    DiscoveryExposure,
    DiscoveryExposureDraft,
    ProspectiveFeedback,
    ProspectiveFeedbackDraft,
)


class ExposureStore(Protocol):
    """Port for persisting explicit local discovery exposures."""

    def insert_discovery_exposures(
        self,
        drafts: Sequence[DiscoveryExposureDraft],
    ) -> tuple[DiscoveryExposure, ...]: ...


class ProspectiveFeedbackStore(Protocol):
    """Port for persisting explicit local feedback on recorded exposures."""

    def insert_prospective_feedback(
        self,
        draft: ProspectiveFeedbackDraft,
        *,
        created_at: datetime,
    ) -> ProspectiveFeedback: ...


def record_exposures(
    store: ExposureStore,
    drafts: Sequence[DiscoveryExposureDraft],
) -> tuple[DiscoveryExposure, ...]:
    """Persist explicit, opt-in exposure records."""
    return store.insert_discovery_exposures(drafts)


def record_prospective_feedback(
    store: ProspectiveFeedbackStore,
    draft: ProspectiveFeedbackDraft,
    *,
    created_at: datetime | None = None,
) -> ProspectiveFeedback:
    """Persist explicit feedback on a previously recorded exposure."""
    timestamp = created_at if created_at is not None else datetime.now(UTC)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("created_at must be timezone-aware")
    return store.insert_prospective_feedback(draft, created_at=timestamp.astimezone(UTC))
