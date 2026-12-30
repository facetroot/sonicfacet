"""Deterministic insight generation from the baseline taste profile."""

from __future__ import annotations

from collections import Counter

from sonicfacet.domain.insights import (
    INSIGHTS_ALGORITHM_VERSION,
    INSIGHTS_SCHEMA_VERSION,
    Insight,
    InsightCaveat,
    InsightKind,
    InsightReport,
)
from sonicfacet.domain.profile import (
    PreferenceSignal,
    TasteProfile,
    WindowProfile,
)


def build_insights(profile: TasteProfile) -> InsightReport:
    """Generate evidence-based insights from a derived profile."""
    insights: list[Insight] = [_coverage_insight(profile)]
    all_time = _window(profile, "all_time")
    recent = _window(profile, "90d")

    if all_time is not None and all_time.artist_signals:
        insights.append(_top_artist_insight(profile, all_time))
    if all_time is not None and all_time.track_signals:
        insights.append(_top_track_insight(all_time))
    if profile.coverage.events_included > 0 and all_time is not None and recent is not None:
        insights.append(_recent_comparison_insight(all_time, recent))

    if profile.coverage.events_included > 0 and all_time is not None:
        insights.append(_repetition_insight(all_time))
        insights.append(_diversity_insight(all_time))
        previous = _window(profile, "previous_90d")
        if recent is not None and previous is not None:
            insights.append(_period_comparison_insight(recent, previous))
        insights.append(_recurrence_insight(profile))
    if profile.feedback:
        insights.append(_feedback_summary_insight(profile))

    return InsightReport(
        schema_version=INSIGHTS_SCHEMA_VERSION,
        algorithm_version=INSIGHTS_ALGORITHM_VERSION,
        profile_algorithm_version=profile.algorithm_version,
        anchor_utc=profile.anchor_utc,
        coverage=profile.coverage,
        insights=tuple(insights),
    )


def _window(profile: TasteProfile, name: str) -> WindowProfile | None:
    for window in profile.windows:
        if window.name == name:
            return window
    return None


def _coverage_insight(profile: TasteProfile) -> Insight:
    coverage = profile.coverage
    identity = coverage.identity_status_counts
    resolved = identity.get("resolved", 0)
    ambiguous = identity.get("ambiguous", 0)
    unresolved = identity.get("unresolved", 0)
    caveats: list[InsightCaveat] = []
    if coverage.events_included == 0:
        caveats.append(InsightCaveat.NO_EVENTS)
    elif coverage.events_included == 1:
        caveats.append(InsightCaveat.SINGLE_EVENT_EVIDENCE)
    if ambiguous + unresolved > 0:
        caveats.append(InsightCaveat.IDENTITY_UNCERTAINTY)

    sources = ", ".join(f"{source}={count}" for source, count in coverage.source_counts.items())
    description = (
        f"Profile derived from {coverage.events_included} listening event(s); "
        f"identity resolved={resolved}, ambiguous={ambiguous}, unresolved={unresolved}; "
        f"sources: {sources or 'none'}. Unsupported dimensions remain unknown."
    )
    return Insight(
        kind=InsightKind.COVERAGE_SUMMARY,
        title="Data coverage",
        description=description,
        windows=tuple(window.name for window in profile.windows),
        evidence_refs=(
            "coverage.events_included",
            "coverage.identity_status_counts",
            "coverage.source_counts",
            "coverage.unsupported_dimensions",
        ),
        caveats=tuple(caveats),
    )


def _top_artist_insight(profile: TasteProfile, window: WindowProfile) -> Insight:
    top = window.artist_signals[0]
    event_count = window.event_count
    share = (top.evidence.plays / event_count * 100.0) if event_count > 0 else 0.0
    caveats: list[InsightCaveat] = []
    if event_count == 1:
        caveats.append(InsightCaveat.SINGLE_EVENT_EVIDENCE)
    description = (
        f"{top.artist} accounts for {top.evidence.plays} of {event_count} plays "
        f"({share:.1f}%) in the all-time window."
    )
    return Insight(
        kind=InsightKind.TOP_ARTIST_SHARE,
        title="Top artist share (all-time)",
        description=description,
        windows=(window.name,),
        evidence_refs=(
            f"all_time.artist:{top.normalized_artist}",
            "all_time.event_count",
        ),
        caveats=tuple(caveats),
    )


def _top_track_insight(window: WindowProfile) -> Insight:
    top = window.track_signals[0]
    caveats: list[InsightCaveat] = []
    if top.evidence.plays == 1:
        caveats.append(InsightCaveat.SINGLE_PLAY_EVIDENCE)
    description = (
        f"{top.artist} - {top.track} has {top.evidence.plays} play(s) across "
        f"{top.evidence.distinct_days} distinct UTC day(s) in the all-time window; "
        f"last played {top.evidence.last_played_utc.isoformat()}."
    )
    track_ref = f"all_time.track:{top.normalized_artist}/{top.normalized_track}"
    return Insight(
        kind=InsightKind.TOP_TRACK_REPEAT,
        title="Most played track (all-time)",
        description=description,
        windows=(window.name,),
        evidence_refs=(track_ref, "all_time.event_count"),
        caveats=tuple(caveats),
    )


def _recent_comparison_insight(all_time: WindowProfile, recent: WindowProfile) -> Insight:
    caveats: list[InsightCaveat] = []
    all_top: PreferenceSignal | None = (
        all_time.artist_signals[0] if all_time.artist_signals else None
    )
    recent_top: PreferenceSignal | None = (
        recent.artist_signals[0] if recent.artist_signals else None
    )

    if all_top is None or recent_top is None:
        return Insight(
            kind=InsightKind.RECENT_ACTIVITY_COMPARISON,
            title="Recent versus all-time activity",
            description=(
                f"The 90-day window has {recent.event_count} event(s); "
                "no comparable top artists are available."
            ),
            windows=("all_time", "90d"),
            evidence_refs=("all_time.event_count", "90d.event_count"),
            caveats=(InsightCaveat.SINGLE_EVENT_EVIDENCE,),
        )

    same_artist = all_top.normalized_artist == recent_top.normalized_artist
    recent_artist_keys = {signal.normalized_artist for signal in recent.artist_signals}
    if recent.event_count == 1:
        caveats.append(InsightCaveat.SINGLE_EVENT_EVIDENCE)
    if not same_artist and all_top.normalized_artist not in recent_artist_keys:
        caveats.append(InsightCaveat.ALL_TIME_TOP_NOT_IN_RECENT_TOP)
        if recent.artists_truncated:
            caveats.append(InsightCaveat.RECENT_TOP_SIGNALS_TRUNCATED)

    if same_artist:
        title = "Recent top artist matches all-time top artist"
        description = (
            f"{recent_top.artist} leads both all-time ({all_top.evidence.plays} plays) "
            f"and the 90-day window ({recent_top.evidence.plays} plays across "
            f"{recent.event_count} events)."
        )
    else:
        title = "Recent top artist differs from all-time top artist"
        description = (
            f"{recent_top.artist} leads the 90-day window ({recent_top.evidence.plays} plays), "
            f"while {all_top.artist} leads all-time ({all_top.evidence.plays} plays)."
        )
    return Insight(
        kind=InsightKind.RECENT_ACTIVITY_COMPARISON,
        title=title,
        description=description,
        windows=("all_time", "90d"),
        evidence_refs=(
            f"all_time.artist:{all_top.normalized_artist}",
            f"90d.artist:{recent_top.normalized_artist}",
            "90d.event_count",
        ),
        caveats=tuple(caveats),
    )


def _repetition_insight(window: WindowProfile) -> Insight:
    caveats: list[InsightCaveat] = []
    if window.event_count == 1:
        caveats.append(InsightCaveat.SINGLE_EVENT_EVIDENCE)
        caveats.append(InsightCaveat.SINGLE_PLAY_EVIDENCE)
    if window.active_days == 0 or window.plays_per_active_day is None:
        description = "No event(s) are available to describe listening repetition."
    else:
        description = (
            f"{window.event_count} event(s) across {window.active_days} active UTC day(s) "
            f"average {window.plays_per_active_day:.2f} play(s) per active day in the "
            "all-time window."
        )
    return Insight(
        kind=InsightKind.REPETITION_PATTERN,
        title="Listening repetition pattern (all-time)",
        description=description,
        windows=("all_time",),
        evidence_refs=(
            "all_time.event_count",
            "all_time.active_days",
            "all_time.plays_per_active_day",
        ),
        caveats=tuple(caveats),
    )


def _format_share(share: float | None) -> str:
    return "n/a" if share is None else f"{share * 100.0:.1f}%"


def _diversity_insight(window: WindowProfile) -> Insight:
    caveats: list[InsightCaveat] = []
    if window.event_count == 0:
        caveats.append(InsightCaveat.NO_EVENTS)
    diversity = window.diversity
    if (
        window.event_count == 0
        or diversity.top_artist_share is None
        or diversity.top_track_share is None
    ):
        caveats.append(InsightCaveat.NO_DIVERSITY_SIGNAL)
    description = (
        f"The all-time window spans {window.total_unique_artists} unique artist(s) and "
        f"{window.total_unique_tracks} unique track(s) over {window.event_count} event(s); "
        f"top artist share={_format_share(diversity.top_artist_share)}, "
        f"top 5 artists share={_format_share(diversity.top_5_artists_share)}, "
        f"top track share={_format_share(diversity.top_track_share)}."
    )
    return Insight(
        kind=InsightKind.DIVERSITY_SUMMARY,
        title="Diversity summary (all-time)",
        description=description,
        windows=("all_time",),
        evidence_refs=(
            "all_time.total_unique_artists",
            "all_time.total_unique_tracks",
            "all_time.event_count",
            "all_time.diversity.top_artist_share",
            "all_time.diversity.top_5_artists_share",
            "all_time.diversity.top_track_share",
        ),
        caveats=tuple(caveats),
    )


def _period_comparison_insight(recent: WindowProfile, previous: WindowProfile) -> Insight:
    caveats: list[InsightCaveat] = []
    if previous.event_count == 0:
        caveats.append(InsightCaveat.PREVIOUS_WINDOW_EMPTY)
    elif previous.event_count == 1:
        caveats.append(InsightCaveat.PREVIOUS_WINDOW_SPARSE)
    if recent.event_count == 1:
        caveats.append(InsightCaveat.SINGLE_EVENT_EVIDENCE)

    recent_top: PreferenceSignal | None = (
        recent.artist_signals[0] if recent.artist_signals else None
    )
    previous_top: PreferenceSignal | None = (
        previous.artist_signals[0] if previous.artist_signals else None
    )
    delta = recent.event_count - previous.event_count
    description = (
        f"The 90-day window has {recent.event_count} event(s) versus "
        f"{previous.event_count} in the previous 90-day window "
        f"(change of {delta:+d} event(s))."
    )
    if recent_top is not None and previous_top is not None:
        description += (
            f" Top artist is {recent_top.artist} ({recent_top.evidence.plays} play(s)) "
            f"in the recent window versus {previous_top.artist} "
            f"({previous_top.evidence.plays} play(s)) in the previous window."
        )
    elif recent_top is not None:
        description += (
            f" Top artist is {recent_top.artist} ({recent_top.evidence.plays} play(s)) "
            "in the recent window; the previous window has no comparable top artist."
        )
    elif previous_top is not None:
        description += (
            f" The previous window top artist is {previous_top.artist} "
            f"({previous_top.evidence.plays} play(s)); the recent window has no "
            "comparable top artist."
        )
    else:
        description += " No comparable top artists are available."

    evidence_refs: list[str] = ["90d.event_count", "previous_90d.event_count"]
    if recent_top is not None:
        evidence_refs.append(f"90d.artist:{recent_top.normalized_artist}")
    if previous_top is not None:
        evidence_refs.append(f"previous_90d.artist:{previous_top.normalized_artist}")
    return Insight(
        kind=InsightKind.PERIOD_COMPARISON,
        title="Recent 90 days versus previous 90 days",
        description=description,
        windows=("previous_90d", "90d"),
        evidence_refs=tuple(evidence_refs),
        caveats=tuple(caveats),
    )


def _feedback_summary_insight(profile: TasteProfile) -> Insight:
    kind_counts = Counter(item.kind.value for item in profile.feedback)
    kinds = ", ".join(f"{kind}={count}" for kind, count in sorted(kind_counts.items()))
    context_ids = sorted(
        {item.context_id for item in profile.feedback if item.context_id is not None}
    )
    contexts = ", ".join(str(context_id) for context_id in context_ids) or "none"
    description = (
        f"{len(profile.feedback)} explicit feedback declaration(s): {kinds or 'none'}; "
        f"contexts: {contexts}. Declarations are kept separate from inferred evidence "
        "and note text is not interpreted."
    )
    return Insight(
        kind=InsightKind.FEEDBACK_SUMMARY,
        title="Explicit feedback summary",
        description=description,
        windows=tuple(window.name for window in profile.windows),
        evidence_refs=("profile.feedback", "profile.contexts"),
        caveats=(),
    )


def _recurrence_insight(profile: TasteProfile) -> Insight:
    recurrences = profile.recurrence_artists
    caveats: list[InsightCaveat] = []
    if not recurrences:
        caveats.append(InsightCaveat.NO_RECURRING_ARTISTS)
        description = (
            "No artist appears across at least two recent windows "
            "(90d, previous 90d, 1y, previous 1y)."
        )
    else:
        top = recurrences[0]
        periods = ", ".join(top.periods)
        description = (
            f"{len(recurrences)} recurring artist(s) appear across multiple recent windows; "
            f"top recurring artist is {top.artist} with {top.plays} play(s) in periods: "
            f"{periods}."
        )
        if profile.recurrence_truncated:
            description += (
                f" Recurrence list was truncated to the configured limit of "
                f"{profile.recurrence_limit}."
            )
    return Insight(
        kind=InsightKind.ARTIST_RECURRENCE,
        title="Recurring artists",
        description=description,
        windows=("all_time", "90d", "previous_90d", "1y", "previous_1y"),
        evidence_refs=(
            "profile.recurrence_artists",
            "all_time",
            "90d",
            "previous_90d",
            "1y",
            "previous_1y",
        ),
        caveats=tuple(caveats),
    )
