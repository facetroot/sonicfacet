"""Evaluation report models comparing proposed ranking with popularity baseline."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from sonicfacet.domain.discovery import (
    EVALUATION_ALGORITHM_VERSION,
    EVALUATION_SCHEMA_VERSION,
    POPULARITY_BASELINE_VERSION,
)

EVALUATION_LIMITATIONS = (
    "labels_must_be_explicit_and_consented",
    "no_prospective_validation",
    "synthetic_or_small_catalogs_are_not_quality_proof",
)


class RankingMetrics(BaseModel):
    """Top-k relevance, diversity and novelty metrics for one ranking."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    precision_at_k: float = Field(ge=0)
    recall_at_k: float = Field(ge=0)
    ndcg_at_k: float = Field(ge=0)
    distinct_artists_at_k: int = Field(ge=0)
    distinct_genres_at_k: int = Field(ge=0)
    novel_share_at_k: float = Field(ge=0, le=1)


class EvaluationReport(BaseModel):
    """Reproducible comparison of proposed ranking and popularity baseline."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = EVALUATION_SCHEMA_VERSION
    algorithm_version: str = EVALUATION_ALGORITHM_VERSION
    k: int = Field(ge=1)
    catalog_size: int = Field(ge=0)
    relevant_count: int = Field(ge=0)
    proposed_algorithm_version: str
    baseline_algorithm_version: str = POPULARITY_BASELINE_VERSION
    proposed: RankingMetrics
    popularity_baseline: RankingMetrics
    limitations: tuple[str, ...] = EVALUATION_LIMITATIONS
