"""Offline evaluation harness over explicit consented relevance labels."""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from pathlib import Path

from sonicfacet.discovery.service import _all_time_window, discover
from sonicfacet.domain.discovery import (
    Candidate,
    CandidateCatalog,
    DiscoveryResult,
)
from sonicfacet.domain.metadata import MetadataSignal
from sonicfacet.domain.profile import TasteProfile
from sonicfacet.errors import SourceFormatError, ValidationError
from sonicfacet.evaluation.models import EvaluationReport, RankingMetrics
from sonicfacet.identity.normalization import normalize_name

MAX_LABELS_BYTES = 16 * 1024 * 1024


def load_evaluation_labels_file(
    path: Path, *, max_bytes: int = MAX_LABELS_BYTES
) -> tuple[str, ...]:
    """Load and validate a relevance-label JSON file.

    Root: ``{"schema_version": 1, "relevant_candidate_ids": [...]}``.
    Values are stripped, non-blank, unique strings; an empty list is allowed.
    Errors never include raw candidate identifiers or personal data.
    """
    path = Path(path)
    try:
        size = path.stat().st_size
        if size > max_bytes:
            raise SourceFormatError("labels file exceeds the maximum supported size")
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SourceFormatError(f"cannot read labels file: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise SourceFormatError(f"labels file is not valid UTF-8: {exc}") from exc

    try:
        raw = json.loads(content)
    except json.JSONDecodeError as exc:
        raise SourceFormatError(f"labels file is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise SourceFormatError("labels root must be an object")
    if raw.get("schema_version") != 1:
        raise SourceFormatError("unsupported labels schema_version")
    values = raw.get("relevant_candidate_ids")
    if not isinstance(values, list):
        raise SourceFormatError("labels 'relevant_candidate_ids' must be a list")

    seen: set[str] = set()
    labels: list[str] = []
    for index, item in enumerate(values):
        if not isinstance(item, str):
            raise SourceFormatError(f"labels relevant_candidate_ids[{index}] must be a string")
        stripped = item.strip()
        if not stripped:
            raise SourceFormatError(f"labels relevant_candidate_ids[{index}] must not be blank")
        if stripped in seen:
            raise SourceFormatError(f"labels relevant_candidate_ids[{index}] is a duplicate")
        seen.add(stripped)
        labels.append(stripped)
    return tuple(labels)


def _metrics(
    ranking: Sequence[Candidate],
    relevant: set[str],
    *,
    k: int,
    profile: TasteProfile,
) -> RankingMetrics:
    top = list(ranking[:k])
    hits = sum(1 for candidate in top if candidate.candidate_id in relevant)
    precision = hits / k
    recall = hits / len(relevant) if relevant else 0.0

    dcg = 0.0
    for rank, candidate in enumerate(top, start=1):
        if candidate.candidate_id in relevant:
            dcg += 1.0 / math.log2(rank + 1)
    ideal_hits = min(len(relevant), k)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    ndcg = dcg / idcg if idcg > 0 else 0.0

    distinct_artists = len({normalize_name(candidate.artist) for candidate in top})
    distinct_genres = len(
        {normalize_name(genre) for candidate in top for genre in candidate.genres}
    )

    heard_tracks: set[tuple[str, str]] = set()
    window = _all_time_window(profile)
    if window is not None:
        for signal in window.track_signals:
            if signal.normalized_track is not None:
                heard_tracks.add((signal.normalized_artist, signal.normalized_track))
    if top:
        novel = sum(
            1
            for candidate in top
            if (
                normalize_name(candidate.artist),
                normalize_name(candidate.track),
            )
            not in heard_tracks
        )
        novel_share = novel / len(top)
    else:
        novel_share = 0.0

    return RankingMetrics(
        precision_at_k=precision,
        recall_at_k=recall,
        ndcg_at_k=ndcg,
        distinct_artists_at_k=distinct_artists,
        distinct_genres_at_k=distinct_genres,
        novel_share_at_k=novel_share,
    )


def evaluate_discovery(
    profile: TasteProfile,
    catalog: CandidateCatalog,
    relevant_candidate_ids: Sequence[str],
    *,
    metadata_signals: Sequence[MetadataSignal] = (),
    k: int = 10,
) -> EvaluationReport:
    """Compare proposed discovery ranking with a popularity-only baseline."""
    if k < 1:
        raise ValueError("k must be at least 1")
    known_ids = {candidate.candidate_id for candidate in catalog.candidates}
    relevant: set[str] = set()
    for candidate_id in relevant_candidate_ids:
        if candidate_id not in known_ids:
            raise ValidationError("relevant candidate id is not present in the catalog")
        relevant.add(candidate_id)

    proposed_result: DiscoveryResult = discover(
        profile,
        catalog,
        metadata_signals=metadata_signals,
        limit=max(len(catalog.candidates), 1),
    )
    proposed_ranking = [rec.candidate for rec in proposed_result.recommendations]
    baseline_ranking = sorted(
        catalog.candidates,
        key=lambda candidate: (
            -(candidate.popularity if candidate.popularity is not None else -1.0),
            candidate.candidate_id,
        ),
    )

    return EvaluationReport(
        k=k,
        catalog_size=len(catalog.candidates),
        relevant_count=len(relevant),
        proposed_algorithm_version=proposed_result.algorithm_version,
        proposed=_metrics(proposed_ranking, relevant, k=k, profile=profile),
        popularity_baseline=_metrics(baseline_ranking, relevant, k=k, profile=profile),
    )
