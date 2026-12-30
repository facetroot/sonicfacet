"""Opt-in local prospective feedback services for discovery results."""

from sonicfacet.prospective.service import (
    ExposureStore,
    ProspectiveFeedbackStore,
    record_exposures,
    record_prospective_feedback,
)

__all__ = [
    "ExposureStore",
    "ProspectiveFeedbackStore",
    "record_exposures",
    "record_prospective_feedback",
]
