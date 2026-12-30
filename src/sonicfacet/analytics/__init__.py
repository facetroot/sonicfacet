"""Deterministic baseline profile and insight computation."""

from sonicfacet.analytics.insights import build_insights
from sonicfacet.analytics.profile import (
    DEFAULT_ARTIST_LIMIT,
    DEFAULT_TRACK_LIMIT,
    WINDOW_DAYS,
    build_profile,
)

__all__ = [
    "DEFAULT_ARTIST_LIMIT",
    "DEFAULT_TRACK_LIMIT",
    "WINDOW_DAYS",
    "build_insights",
    "build_profile",
]
