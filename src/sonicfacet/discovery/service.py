"""Deterministic discovery and similarity baselines with transparent evidence.

Ranking is a simple documented sum of observed counts; no learned weights or
invented reasons. Active exclusion overrides are hard filters regardless of
their recorded time scope.
"""

from __future__ import annotations

from collections.abc import Sequence

from sonicfacet.domain.discovery import (
    DISCOVERY_ALGORITHM_VERSION,
    SIMILARITY_ALGORITHM_VERSION,
    Candidate,
    CandidateCatalog,
    DiscoveryCaveat,
    DiscoveryMode,
    DiscoveryResult,
    Recommendation,
    RecommendationEvidence,
)
from sonicfacet.domain.events import IdentityStatus
from sonicfacet.domain.feedback import OverrideDirection, OverrideTarget
from sonicfacet.domain.metadata import MetadataDimension, MetadataSignal
from sonicfacet.domain.profile import (
    SignalEntityType,
    TasteProfile,
    WindowProfile,
)
from sonicfacet.identity.normalization import normalize_name

_CAVEAT_ORDER = (
    DiscoveryCaveat.NO_EVENTS,
    DiscoveryCaveat.TRUNCATED_PROFILE_SIGNALS,
    DiscoveryCaveat.METADATA_MISSING,
    DiscoveryCaveat.IDENTITY_UNCERTAINTY,
    DiscoveryCaveat.SIMILARITY_NO_GENRES,
    DiscoveryCaveat.NO_CANDIDATES_MATCHED,
)


def _all_time_window(profile: TasteProfile) -> WindowProfile | None:
    for window in profile.windows:
        if window.name == "all_time":
            return window
    return None


def _signal_maps(
    profile: TasteProfile,
    metadata_signals: Sequence[MetadataSignal],
) -> tuple[dict[str, int], dict[tuple[str, str], int], dict[str, int], dict[str, int]]:
    window = _all_time_window(profile)
    artist_plays: dict[str, int] = {}
    track_plays: dict[tuple[str, str], int] = {}
    genre_signals: dict[str, int] = {}
    style_signals: dict[str, int] = {}
    if window is not None:
        for signal in window.artist_signals:
            artist_plays[signal.normalized_artist] = signal.evidence.plays
        for signal in window.track_signals:
            if signal.entity_type is SignalEntityType.TRACK and signal.normalized_track is not None:
                key = (signal.normalized_artist, signal.normalized_track)
                track_plays[key] = signal.evidence.plays
    for metadata_signal in metadata_signals:
        norm_value = normalize_name(metadata_signal.value)
        if not norm_value:
            continue
        if metadata_signal.dimension is MetadataDimension.GENRE:
            genre_signals[norm_value] = (
                genre_signals.get(norm_value, 0) + metadata_signal.play_count
            )
        elif metadata_signal.dimension is MetadataDimension.STYLE:
            style_signals[norm_value] = (
                style_signals.get(norm_value, 0) + metadata_signal.play_count
            )
    return artist_plays, track_plays, genre_signals, style_signals


def _exclusion_filter(profile: TasteProfile) -> tuple[set[str], set[tuple[str, str]]]:
    excluded_artists: set[str] = set()
    excluded_tracks: set[tuple[str, str]] = set()
    for override in profile.overrides:
        if not override.is_active or override.direction is not OverrideDirection.EXCLUSION:
            continue
        normalized_artist = normalize_name(override.artist)
        if override.target_type is OverrideTarget.ARTIST:
            excluded_artists.add(normalized_artist)
        else:
            normalized_track = (
                normalize_name(override.track)
                if override.track is not None
                else (override.normalized_track or "")
            )
            if normalized_track:
                excluded_tracks.add((normalized_artist, normalized_track))
    return excluded_artists, excluded_tracks


def _is_hard_excluded(
    candidate: Candidate,
    excluded_artists: set[str],
    excluded_tracks: set[tuple[str, str]],
) -> bool:
    artist = normalize_name(candidate.artist)
    track = normalize_name(candidate.track)
    return artist in excluded_artists or (artist, track) in excluded_tracks


def _profile_caveats(
    profile: TasteProfile, metadata_signals: Sequence[MetadataSignal]
) -> list[DiscoveryCaveat]:
    caveats: list[DiscoveryCaveat] = []
    if profile.coverage.events_included == 0:
        caveats.append(DiscoveryCaveat.NO_EVENTS)
    if any(window.artists_truncated or window.tracks_truncated for window in profile.windows):
        caveats.append(DiscoveryCaveat.TRUNCATED_PROFILE_SIGNALS)
    if not metadata_signals:
        caveats.append(DiscoveryCaveat.METADATA_MISSING)
    ambiguous = profile.coverage.identity_status_counts.get(IdentityStatus.AMBIGUOUS.value, 0)
    unresolved = profile.coverage.identity_status_counts.get(IdentityStatus.UNRESOLVED.value, 0)
    if ambiguous + unresolved > 0:
        caveats.append(DiscoveryCaveat.IDENTITY_UNCERTAINTY)
    return caveats


def _finalize_caveats(caveats: Sequence[DiscoveryCaveat]) -> tuple[DiscoveryCaveat, ...]:
    present = set(caveats)
    return tuple(caveat for caveat in _CAVEAT_ORDER if caveat in present)


def _dedupe_refs(refs: Sequence[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for ref in refs:
        if ref not in seen:
            seen.add(ref)
            ordered.append(ref)
    return tuple(ordered)


def _sort_key(score: int, candidate: Candidate) -> tuple[int, float, str]:
    popularity = candidate.popularity if candidate.popularity is not None else -1.0
    return (-score, -popularity, candidate.candidate_id)


def _format_explanation(
    *,
    artist: str,
    track: str,
    artist_plays: int,
    track_plays: int,
    shared_genres: Sequence[str],
    shared_styles: Sequence[str],
    same_artist: bool,
    popularity: float | None,
    mode: DiscoveryMode,
) -> str:
    parts: list[str] = []
    if artist_plays > 0:
        parts.append(f"artist '{artist}' has {artist_plays} all-time play(s)")
    if track_plays > 0:
        parts.append(f"track '{track}' has {track_plays} all-time play(s)")
    if shared_genres:
        parts.append("shares genres: " + ", ".join(shared_genres))
    if shared_styles:
        parts.append("shares styles: " + ", ".join(shared_styles))
    if same_artist and mode is DiscoveryMode.SIMILAR:
        parts.append("same artist as seed")
    if popularity is not None:
        parts.append(f"catalog popularity {popularity:g}")
    if not parts:
        return "no matched listening evidence in profile; ranked by deterministic tie-break"
    return "; ".join(parts)


def discover(
    profile: TasteProfile,
    catalog: CandidateCatalog,
    *,
    metadata_signals: Sequence[MetadataSignal] = (),
    limit: int = 20,
) -> DiscoveryResult:
    """Rank catalog candidates from all-time artist/track plays and genre signals.

    Score = track_plays * 3 + artist_plays + genre_overlap_plays, where
    genre_overlap_plays sums play counts of matching GENRE metadata signals.
    Styles are reported as evidence but do not contribute to the score.
    Active exclusion overrides are hard filters regardless of their scope.
    """
    if limit < 1:
        raise ValueError("limit must be at least 1")

    artist_plays, track_plays, genre_signals, style_signals = _signal_maps(
        profile, metadata_signals
    )
    excluded_artists, excluded_tracks = _exclusion_filter(profile)
    excluded_candidates = 0
    scored: list[tuple[Recommendation, int]] = []
    for candidate in catalog.candidates:
        if _is_hard_excluded(candidate, excluded_artists, excluded_tracks):
            excluded_candidates += 1
            continue
        norm_artist = normalize_name(candidate.artist)
        norm_track = normalize_name(candidate.track)
        candidate_artist_plays = artist_plays.get(norm_artist, 0)
        candidate_track_plays = track_plays.get((norm_artist, norm_track), 0)
        shared_genres: list[str] = []
        shared_styles: list[str] = []
        genre_overlap_plays = 0
        refs: list[str] = []
        for genre in candidate.genres:
            key = normalize_name(genre)
            if key in genre_signals:
                shared_genres.append(genre)
                genre_overlap_plays += genre_signals[key]
                refs.append(f"metadata.genre:{key}")
        for style in candidate.styles:
            key = normalize_name(style)
            if key in style_signals:
                shared_styles.append(style)
                refs.append(f"metadata.style:{key}")
        if candidate_artist_plays > 0:
            refs.insert(0, f"all_time.artist:{norm_artist}")
        if candidate_track_plays > 0:
            track_ref = f"all_time.track:{norm_artist}/{norm_track}"
            if track_ref not in refs:
                refs.insert(0, track_ref)
        score = candidate_track_plays * 3 + candidate_artist_plays + genre_overlap_plays
        evidence = RecommendationEvidence(
            artist_plays=candidate_artist_plays,
            track_plays=candidate_track_plays,
            genre_overlap_plays=genre_overlap_plays,
            shared_genres=tuple(shared_genres),
            shared_styles=tuple(shared_styles),
            popularity=candidate.popularity,
            already_heard_artist=candidate_artist_plays > 0,
            already_heard_track=candidate_track_plays > 0,
            ranking_score=score,
        )
        explanation = _format_explanation(
            artist=candidate.artist,
            track=candidate.track,
            artist_plays=candidate_artist_plays,
            track_plays=candidate_track_plays,
            shared_genres=shared_genres,
            shared_styles=shared_styles,
            same_artist=False,
            popularity=candidate.popularity
            if candidate.popularity is not None and score == 0
            else None,
            mode=DiscoveryMode.DISCOVER,
        )
        refs.append(f"candidate:{candidate.candidate_id}")
        recommendation = Recommendation(
            rank=1,
            candidate=candidate,
            evidence=evidence,
            explanation=explanation,
            evidence_refs=_dedupe_refs(refs),
        )
        scored.append((recommendation, score))

    scored.sort(key=lambda item: _sort_key(item[1], item[0].candidate))
    selected = scored[:limit]
    recommendations = tuple(
        recommendation.model_copy(update={"rank": rank})
        for rank, (recommendation, _) in enumerate(selected, start=1)
    )

    caveats = _profile_caveats(profile, metadata_signals)
    if not recommendations or all(item.evidence.ranking_score == 0 for item in recommendations):
        caveats.append(DiscoveryCaveat.NO_CANDIDATES_MATCHED)

    return DiscoveryResult(
        algorithm_version=DISCOVERY_ALGORITHM_VERSION,
        mode=DiscoveryMode.DISCOVER,
        profile_algorithm_version=profile.algorithm_version,
        catalog_source=catalog.source,
        catalog_license=catalog.license,
        catalog_size=len(catalog.candidates),
        excluded_candidates=excluded_candidates,
        recommendations=recommendations,
        caveats=_finalize_caveats(caveats),
    )


def find_similar(
    profile: TasteProfile,
    catalog: CandidateCatalog,
    *,
    seed_artist: str,
    seed_track: str,
    seed_genres: Sequence[str] = (),
    metadata_signals: Sequence[MetadataSignal] = (),
    limit: int = 20,
) -> DiscoveryResult:
    """Find similar catalog candidates from a seed's genres, styles and artist.

    Seed genres/styles come from the matching catalog candidate when present,
    unioned with explicit ``seed_genres``. The seed candidate itself is always
    excluded. Active exclusion overrides remain hard filters.
    """
    if limit < 1:
        raise ValueError("limit must be at least 1")
    cleaned_artist = seed_artist.strip()
    cleaned_track = seed_track.strip()
    if not cleaned_artist or not cleaned_track:
        raise ValueError("seed artist and track must not be blank")
    norm_seed_artist = normalize_name(cleaned_artist)
    norm_seed_track = normalize_name(cleaned_track)

    seed_candidate: Candidate | None = None
    for candidate in catalog.candidates:
        if (
            normalize_name(candidate.artist) == norm_seed_artist
            and normalize_name(candidate.track) == norm_seed_track
        ):
            seed_candidate = candidate
            break

    seed_genre_norms: set[str] = set()
    seed_style_norms: set[str] = set()
    for genre in seed_genres:
        stripped = genre.strip()
        if stripped:
            seed_genre_norms.add(normalize_name(stripped))
    if seed_candidate is not None:
        for genre in seed_candidate.genres:
            seed_genre_norms.add(normalize_name(genre))
        for style in seed_candidate.styles:
            seed_style_norms.add(normalize_name(style))
    seed_genre_norms.discard("")
    seed_style_norms.discard("")
    has_seed_dimensions = bool(seed_genre_norms or seed_style_norms)

    artist_plays, track_plays, _, _ = _signal_maps(profile, metadata_signals)
    excluded_artists, excluded_tracks = _exclusion_filter(profile)
    excluded_candidates = 0
    scored: list[tuple[Recommendation, int]] = []

    if has_seed_dimensions:
        for candidate in catalog.candidates:
            if candidate is seed_candidate or (
                seed_candidate is None
                and normalize_name(candidate.artist) == norm_seed_artist
                and normalize_name(candidate.track) == norm_seed_track
            ):
                continue
            if _is_hard_excluded(candidate, excluded_artists, excluded_tracks):
                excluded_candidates += 1
                continue
            norm_artist = normalize_name(candidate.artist)
            norm_track = normalize_name(candidate.track)
            shared_genres = [
                genre for genre in candidate.genres if normalize_name(genre) in seed_genre_norms
            ]
            shared_styles = [
                style for style in candidate.styles if normalize_name(style) in seed_style_norms
            ]
            same_artist = norm_artist == norm_seed_artist
            if not (shared_genres or shared_styles or same_artist):
                continue
            candidate_artist_plays = artist_plays.get(norm_artist, 0)
            candidate_track_plays = track_plays.get((norm_artist, norm_track), 0)
            score = len(shared_genres) * 2 + len(shared_styles) + (1 if same_artist else 0)
            refs: list[str] = []
            for genre in shared_genres:
                refs.append(f"metadata.genre:{normalize_name(genre)}")
            for style in shared_styles:
                refs.append(f"metadata.style:{normalize_name(style)}")
            if candidate_track_plays > 0:
                refs.insert(0, f"all_time.track:{norm_artist}/{norm_track}")
            if candidate_artist_plays > 0:
                refs.insert(0, f"all_time.artist:{norm_artist}")
            refs.append(f"candidate:{candidate.candidate_id}")
            evidence = RecommendationEvidence(
                artist_plays=candidate_artist_plays,
                track_plays=candidate_track_plays,
                shared_genres=tuple(shared_genres),
                shared_styles=tuple(shared_styles),
                same_artist=same_artist,
                popularity=candidate.popularity,
                already_heard_artist=candidate_artist_plays > 0,
                already_heard_track=candidate_track_plays > 0,
                ranking_score=score,
            )
            explanation = _format_explanation(
                artist=candidate.artist,
                track=candidate.track,
                artist_plays=candidate_artist_plays,
                track_plays=candidate_track_plays,
                shared_genres=shared_genres,
                shared_styles=shared_styles,
                same_artist=same_artist,
                popularity=None,
                mode=DiscoveryMode.SIMILAR,
            )
            recommendation = Recommendation(
                rank=1,
                candidate=candidate,
                evidence=evidence,
                explanation=explanation,
                evidence_refs=_dedupe_refs(refs),
            )
            scored.append((recommendation, score))
    else:
        for candidate in catalog.candidates:
            if _is_hard_excluded(candidate, excluded_artists, excluded_tracks):
                excluded_candidates += 1

    scored.sort(key=lambda item: _sort_key(item[1], item[0].candidate))
    selected = scored[:limit]
    recommendations = tuple(
        recommendation.model_copy(update={"rank": rank})
        for rank, (recommendation, _) in enumerate(selected, start=1)
    )

    caveats = _profile_caveats(profile, metadata_signals)
    if not has_seed_dimensions:
        caveats.append(DiscoveryCaveat.SIMILARITY_NO_GENRES)
    if not recommendations:
        caveats.append(DiscoveryCaveat.NO_CANDIDATES_MATCHED)

    return DiscoveryResult(
        algorithm_version=SIMILARITY_ALGORITHM_VERSION,
        mode=DiscoveryMode.SIMILAR,
        profile_algorithm_version=profile.algorithm_version,
        catalog_source=catalog.source,
        catalog_license=catalog.license,
        catalog_size=len(catalog.candidates),
        excluded_candidates=excluded_candidates,
        recommendations=recommendations,
        caveats=_finalize_caveats(caveats),
    )
