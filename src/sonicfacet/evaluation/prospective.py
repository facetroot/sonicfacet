"""Deterministic prospective evaluation over explicit local discovery feedback."""

from __future__ import annotations

from collections.abc import Sequence

from sonicfacet.domain.prospective import (
    PROSPECTIVE_ALGORITHM_VERSION,
    PROSPECTIVE_LIMITATIONS,
    DiscoveryExposure,
    ProspectiveFeedback,
    ProspectiveFeedbackKind,
    ProspectiveReport,
)
from sonicfacet.errors import ValidationError


def build_prospective_report(
    exposures: Sequence[DiscoveryExposure],
    feedback: Sequence[ProspectiveFeedback],
) -> ProspectiveReport:
    """Summarize explicit feedback for a set of recorded exposures.

    Every feedback record must reference a known exposure. Retracted feedback
    stays counted in ``feedback_total`` but is ignored for response counts,
    active feedback counts, kind counts, response rate and relevant share.
    """
    exposure_ids = {exposure.exposure_id for exposure in exposures}
    for record in feedback:
        if record.exposure_id not in exposure_ids:
            raise ValidationError("prospective feedback references an unknown exposure")

    active = [record for record in feedback if record.is_active]
    responded_exposures = len({record.exposure_id for record in active})

    kind_counter: dict[str, int] = {}
    for record in active:
        key = record.kind.value
        kind_counter[key] = kind_counter.get(key, 0) + 1
    kind_counts = {key: kind_counter[key] for key in sorted(kind_counter)}

    relevant = kind_counter.get(ProspectiveFeedbackKind.RELEVANT.value, 0)
    not_relevant = kind_counter.get(ProspectiveFeedbackKind.NOT_RELEVANT.value, 0)
    denominator = relevant + not_relevant
    relevant_share = relevant / denominator if denominator > 0 else None

    exposures_total = len(exposures)
    response_rate = responded_exposures / exposures_total if exposures_total else 0.0

    return ProspectiveReport(
        algorithm_version=PROSPECTIVE_ALGORITHM_VERSION,
        exposures_total=exposures_total,
        responded_exposures=responded_exposures,
        response_rate=response_rate,
        feedback_total=len(feedback),
        active_feedback_total=len(active),
        kind_counts=kind_counts,
        relevant_share=relevant_share,
        limitations=PROSPECTIVE_LIMITATIONS,
    )
