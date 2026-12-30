"""Deterministic identity resolution over a batch of normalized events.

Resolution uses normalized names for grouping and provided MBIDs as evidence.
Conflicting identifiers are marked ambiguous instead of silently choosing one.
Cross-import conflict detection is intentionally out of scope for this slice.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from sonicfacet.domain.events import IdentityStatus, ListeningEvent


def resolve_identities(events: Sequence[ListeningEvent]) -> tuple[ListeningEvent, ...]:
    """Return events with identity status and reason set from batch evidence."""
    track_mbids: dict[tuple[str, str], set[str]] = defaultdict(set)
    artist_mbids: dict[str, set[str]] = defaultdict(set)

    for event in events:
        if event.track_mbid is not None:
            track_key = (event.normalized_artist, event.normalized_track)
            track_mbids[track_key].add(event.track_mbid)
        if event.artist_mbid is not None:
            artist_mbids[event.normalized_artist].add(event.artist_mbid)

    resolved: list[ListeningEvent] = []
    for event in events:
        track_key = (event.normalized_artist, event.normalized_track)
        if len(track_mbids.get(track_key, ())) > 1:
            status = IdentityStatus.AMBIGUOUS
            reason = "conflicting_track_mbids"
        elif len(artist_mbids.get(event.normalized_artist, ())) > 1:
            status = IdentityStatus.AMBIGUOUS
            reason = "conflicting_artist_mbids"
        elif event.track_mbid is not None:
            status = IdentityStatus.RESOLVED
            reason = "track_mbid_present"
        else:
            status = IdentityStatus.UNRESOLVED
            reason = "missing_track_mbid"
        resolved.append(
            event.model_copy(
                update={"identity_status": status, "identity_reason": reason},
            )
        )
    return tuple(resolved)
