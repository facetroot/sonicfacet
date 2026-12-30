/**
 * JSON contract types for the SonicFacet v0.4 local REST API.
 *
 * These mirror the Core Pydantic models and API response shapes. The API is a
 * development preview; fields may evolve before v1.
 */

export type JsonPrimitive = string | number | boolean | null;
export type JsonValue = JsonPrimitive | JsonValue[] | { [key: string]: JsonValue };

// ---------------------------------------------------------------------------
// Health and version
// ---------------------------------------------------------------------------

export interface HealthResponse {
  status: string;
  version: string;
}

export interface VersionInfo {
  version: string;
  profile_schema_version: string;
  profile_algorithm_version: string;
  insights_algorithm_version: string;
  export_schema_version: string;
}

// ---------------------------------------------------------------------------
// Imports and metadata enrichment
// ---------------------------------------------------------------------------

export type ImportSource = "canonical_json" | "generic_csv" | "lastfm_csv";

export type ImportIssueKind = "rejected" | "duplicate";

export interface ImportIssue {
  kind: ImportIssueKind;
  row_number: number;
  code: string;
  message: string;
}

export interface ImportReport {
  source: string;
  adapter_version: string;
  total_rows: number;
  accepted: number;
  rejected: number;
  duplicates: number;
  identity_status_counts: Record<string, number>;
  mbid_coverage: Record<string, number>;
  issues: ImportIssue[];
}

export interface ImportResponse {
  batch_id: number;
  report: ImportReport;
}

export interface EnrichIssue {
  row_number: number;
  code: string;
  message: string;
}

export interface EnrichResponse {
  source: string;
  total_records: number;
  accepted: number;
  rejected: number;
  duplicates: number;
  issues: EnrichIssue[];
}

// ---------------------------------------------------------------------------
// Profile
// ---------------------------------------------------------------------------

export type SignalEntityType = "artist" | "track";

export interface EvidenceSummary {
  plays: number;
  distinct_days: number;
  first_played_utc: string;
  last_played_utc: string;
}

export interface PreferenceSignal {
  entity_type: SignalEntityType;
  artist: string;
  track: string | null;
  normalized_artist: string;
  normalized_track: string | null;
  window: string;
  method: string;
  algorithm_version: string;
  evidence: EvidenceSummary;
}

export interface DiversitySummary {
  top_artist_share: number | null;
  top_5_artists_share: number | null;
  top_track_share: number | null;
}

export interface WindowProfile {
  name: string;
  start_utc: string | null;
  end_utc: string | null;
  end_exclusive: boolean;
  event_count: number;
  total_unique_artists: number;
  total_unique_tracks: number;
  artists_truncated: boolean;
  tracks_truncated: boolean;
  artist_signals: PreferenceSignal[];
  track_signals: PreferenceSignal[];
  active_days: number;
  plays_per_active_day: number | null;
  diversity: DiversitySummary;
}

export interface ArtistRecurrence {
  artist: string;
  normalized_artist: string;
  periods: string[];
  is_recurring: boolean;
  plays: number;
  distinct_days: number;
  first_played_utc: string;
  last_played_utc: string;
  method: string;
  algorithm_version: string;
}

export interface ProfileCoverage {
  events_included: number;
  excluded_by_override: number;
  identity_status_counts: Record<string, number>;
  mbid_coverage: Record<string, number>;
  source_counts: Record<string, number>;
  unsupported_dimensions: string[];
  limitations: string[];
}

export type MetadataEntityType = "artist" | "track";
export type MetadataMatchStatus = "matched" | "ambiguous";
export type MetadataDimension = "genre" | "style" | "release_year";

export interface MetadataCoverage {
  records_total: number;
  events_with_metadata: number;
  events_without_metadata: number;
  events_skipped_ambiguous: number;
  source_counts: Record<string, number>;
}

export interface MetadataSignal {
  dimension: MetadataDimension;
  value: string;
  play_count: number;
  artist_count: number;
  sources: string[];
  method: string;
  algorithm_version: string;
}

export interface MetadataRecord {
  metadata_id: number;
  entity_type: MetadataEntityType;
  artist: string;
  track: string | null;
  artist_mbid: string | null;
  track_mbid: string | null;
  genres: string[];
  styles: string[];
  release_year: number | null;
  source: string;
  license: string;
  retrieved_at_utc: string;
  provenance_note: string | null;
  match_status: MetadataMatchStatus;
  match_reason: string | null;
  normalized_artist: string;
  normalized_track: string | null;
}

export interface TasteProfile {
  schema_version: string;
  algorithm_version: string;
  window_days: Record<string, number>;
  anchor_utc: string | null;
  artist_limit: number;
  track_limit: number;
  windows: WindowProfile[];
  coverage: ProfileCoverage;
  overrides: UserOverride[];
  feedback: UserFeedback[];
  contexts: UserContext[];
  context_id: number | null;
  metadata_coverage: MetadataCoverage;
  metadata_signals: MetadataSignal[];
  recurrence_limit: number;
  recurrence_artists: ArtistRecurrence[];
  recurrence_truncated: boolean;
}

export interface ProfileSnapshot {
  snapshot_id: number;
  created_at: string;
  profile: TasteProfile;
}

// ---------------------------------------------------------------------------
// Insights
// ---------------------------------------------------------------------------

export type InsightKind =
  | "coverage_summary"
  | "top_artist_share"
  | "top_track_repeat"
  | "recent_activity_comparison"
  | "period_comparison"
  | "artist_recurrence"
  | "diversity_summary"
  | "repetition_pattern"
  | "feedback_summary";

export type InsightCaveat =
  | "no_events"
  | "single_event_evidence"
  | "single_play_evidence"
  | "identity_uncertainty"
  | "all_time_top_not_in_recent_top"
  | "recent_top_signals_truncated"
  | "previous_window_empty"
  | "previous_window_sparse"
  | "no_recurring_artists"
  | "no_diversity_signal";

export interface Insight {
  kind: InsightKind;
  title: string;
  description: string;
  windows: string[];
  evidence_refs: string[];
  caveats: InsightCaveat[];
}

export interface InsightReport {
  schema_version: string;
  algorithm_version: string;
  profile_algorithm_version: string;
  anchor_utc: string | null;
  coverage: ProfileCoverage;
  insights: Insight[];
}

// ---------------------------------------------------------------------------
// Timeline
// ---------------------------------------------------------------------------

export type LifecycleStatus =
  | "emerging"
  | "recurring"
  | "long_running"
  | "temporary"
  | "dormant";

export interface TimelineSignal {
  entity_type: SignalEntityType;
  artist: string;
  track: string | null;
  normalized_artist: string;
  normalized_track: string | null;
  plays: number;
  distinct_days: number;
  share: number;
  method: string;
  algorithm_version: string;
}

export interface TimelinePeriod {
  index: number;
  name: string;
  start_utc: string | null;
  end_utc: string | null;
  end_exclusive: boolean;
  event_count: number;
  active_days: number;
  total_unique_artists: number;
  total_unique_tracks: number;
  artists_truncated: boolean;
  tracks_truncated: boolean;
  artist_signals: TimelineSignal[];
  track_signals: TimelineSignal[];
}

export interface LifecycleSignal {
  entity_type: SignalEntityType;
  artist: string;
  track: string | null;
  normalized_artist: string;
  normalized_track: string | null;
  label: LifecycleStatus;
  periods_present: number;
  latest_period_plays: number;
  total_plays: number;
  first_period_index: number;
  last_period_index: number;
  rule_version: string;
  method: string;
}

export type TimelineCaveat =
  | "no_events"
  | "sparse_periods"
  | "truncated_period_signals"
  | "truncated_lifecycle"
  | "identity_uncertainty"
  | "events_outside_periods";

export type TimelineInsightKind =
  | "lifecycle_summary"
  | "period_shift"
  | "recurring_artists";

export interface TimelineInsight {
  kind: TimelineInsightKind;
  title: string;
  description: string;
  evidence_refs: string[];
  caveats: TimelineCaveat[];
}

export interface TimelineCoverage {
  events_included: number;
  excluded_by_override: number;
  events_outside_periods: number;
  identity_status_counts: Record<string, number>;
}

export interface TimelineReport {
  schema_version: string;
  algorithm_version: string;
  lifecycle_rule_version: string;
  anchor_utc: string | null;
  period_days: number;
  period_count: number;
  context_id: number | null;
  coverage: TimelineCoverage;
  periods: TimelinePeriod[];
  lifecycle: LifecycleSignal[];
  lifecycle_truncated: boolean;
  caveats: TimelineCaveat[];
  insights: TimelineInsight[];
}

// ---------------------------------------------------------------------------
// Declarations: overrides, contexts, feedback
// ---------------------------------------------------------------------------

export type OverrideTarget = "artist" | "track";
export type OverrideDirection = "affinity" | "exclusion";

export interface OverrideCreateRequest {
  target_type: OverrideTarget;
  direction: OverrideDirection;
  artist: string;
  track?: string;
  scope_start_utc?: string;
  scope_end_utc?: string;
  context?: string;
}

export interface UserOverride {
  override_id: number;
  target_type: OverrideTarget;
  direction: OverrideDirection;
  artist: string;
  track: string | null;
  scope_start_utc: string | null;
  scope_end_utc: string | null;
  context_id: number | null;
  normalized_artist: string;
  normalized_track: string | null;
  created_at_utc: string;
  retracted_at_utc: string | null;
}

export interface ContextCreateRequest {
  name: string;
  description?: string;
}

export interface UserContext {
  context_id: number;
  name: string;
  description: string | null;
  normalized_name: string;
  created_at_utc: string;
  retracted_at_utc: string | null;
}

export type FeedbackKind = "preference_shift" | "revisit" | "avoid" | "note_tag";

export interface FeedbackCreateRequest {
  target_type: OverrideTarget;
  kind: FeedbackKind;
  artist: string;
  track?: string;
  tags?: string[];
  note?: string;
  context?: string;
}

export interface UserFeedback {
  feedback_id: number;
  target_type: OverrideTarget;
  kind: FeedbackKind;
  artist: string;
  track: string | null;
  tags: string[];
  note: string | null;
  context_id: number | null;
  normalized_artist: string;
  normalized_track: string | null;
  created_at_utc: string;
  retracted_at_utc: string | null;
}

// ---------------------------------------------------------------------------
// Discovery and evaluation
// ---------------------------------------------------------------------------

export type DiscoveryMode = "discover" | "similar";

export type DiscoveryCaveat =
  | "no_events"
  | "truncated_profile_signals"
  | "metadata_missing"
  | "no_candidates_matched"
  | "identity_uncertainty"
  | "similarity_no_genres";

export interface Candidate {
  candidate_id: string;
  artist: string;
  track: string;
  album: string | null;
  artist_mbid: string | null;
  track_mbid: string | null;
  genres: string[];
  styles: string[];
  release_year: number | null;
  popularity: number | null;
}

export interface RecommendationEvidence {
  artist_plays: number;
  track_plays: number;
  genre_overlap_plays: number;
  shared_genres: string[];
  shared_styles: string[];
  same_artist: boolean;
  popularity: number | null;
  already_heard_artist: boolean;
  already_heard_track: boolean;
  ranking_score: number;
}

export interface Recommendation {
  rank: number;
  candidate: Candidate;
  evidence: RecommendationEvidence;
  explanation: string;
  evidence_refs: string[];
  caveats: DiscoveryCaveat[];
}

export interface DiscoveryResult {
  schema_version: string;
  algorithm_version: string;
  mode: DiscoveryMode;
  profile_algorithm_version: string;
  catalog_source: string;
  catalog_license: string;
  catalog_size: number;
  excluded_candidates: number;
  recommendations: Recommendation[];
  caveats: DiscoveryCaveat[];
}

export interface DiscoveryResponse {
  result: DiscoveryResult;
  exposure_ids: number[];
}

export interface RankingMetrics {
  precision_at_k: number;
  recall_at_k: number;
  ndcg_at_k: number;
  distinct_artists_at_k: number;
  distinct_genres_at_k: number;
  novel_share_at_k: number;
}

export interface EvaluationReport {
  schema_version: string;
  algorithm_version: string;
  k: number;
  catalog_size: number;
  relevant_count: number;
  proposed_algorithm_version: string;
  baseline_algorithm_version: string;
  proposed: RankingMetrics;
  popularity_baseline: RankingMetrics;
  limitations: string[];
}

// ---------------------------------------------------------------------------
// Prospective feedback and regression
// ---------------------------------------------------------------------------

export type ProspectiveFeedbackKind = "relevant" | "not_relevant" | "later" | "note";

export interface ProspectiveFeedbackCreateRequest {
  exposure_id: number;
  kind: ProspectiveFeedbackKind;
  note?: string;
  context?: string;
}

export interface ProspectiveFeedback {
  feedback_id: number;
  exposure_id: number;
  kind: ProspectiveFeedbackKind;
  note: string | null;
  context_id: number | null;
  created_at_utc: string;
  retracted_at_utc: string | null;
}

export interface DiscoveryExposure {
  exposure_id: number;
  candidate_id: string;
  artist: string;
  track: string;
  mode: DiscoveryMode;
  rank: number;
  algorithm_version: string;
  catalog_source: string;
  catalog_license: string;
  profile_algorithm_version: string;
  shown_at_utc: string;
}

export interface ProspectiveReport {
  schema_version: string;
  algorithm_version: string;
  exposures_total: number;
  responded_exposures: number;
  response_rate: number;
  feedback_total: number;
  active_feedback_total: number;
  kind_counts: Record<string, number>;
  relevant_share: number | null;
  limitations: string[];
}

export interface RegressionWindowChange {
  window: string;
  before_events: number;
  after_events: number;
  before_top_artist: string | null;
  after_top_artist: string | null;
  changed: boolean;
}

export interface ProfileRegressionReport {
  schema_version: string;
  algorithm_version: string;
  changed: boolean;
  schema_changed: boolean;
  algorithm_changed: boolean;
  events_delta: number;
  excluded_by_override_delta: number;
  windows: RegressionWindowChange[];
  metadata_signals_changed: boolean;
  overrides_preserved: boolean;
  explanations: string[];
}

// ---------------------------------------------------------------------------
// Export and restore
// ---------------------------------------------------------------------------

/** Listening event JSON shape; kept permissive because nested detail is large. */
export interface ListeningEvent {
  event_id?: number;
  timestamp_utc?: string;
  artist?: string;
  track?: string;
  album?: string | null;
  artist_mbid?: string | null;
  album_mbid?: string | null;
  track_mbid?: string | null;
  source?: string;
  source_event_id?: string | null;
  identity_status?: string;
  [key: string]: unknown;
}

export interface ExportedImportBatch {
  source_batch_id: number;
  source: string;
  adapter_version: string;
  source_file_hash: string;
  imported_at_utc: string;
  report: ImportReport;
}

export interface ExportedEvent {
  import_batch_id: number;
  event: ListeningEvent;
}

export interface ExportedProfileSnapshot {
  snapshot_id: number;
  created_at_utc: string;
  profile: TasteProfile;
}

export interface ExportBundle {
  schema_version: string;
  exported_at_utc: string;
  application_version: string;
  import_batches: ExportedImportBatch[];
  events: ExportedEvent[];
  overrides: UserOverride[];
  profile_snapshots: ExportedProfileSnapshot[];
  metadata_records: MetadataRecord[];
  contexts: UserContext[];
  user_feedback: UserFeedback[];
  discovery_exposures: DiscoveryExposure[];
  prospective_feedback: ProspectiveFeedback[];
}

export interface RestoreReport {
  import_batches_restored: number;
  import_batches_skipped: number;
  events_restored: number;
  events_skipped: number;
  overrides_restored: number;
  overrides_skipped: number;
  profile_snapshots_restored: number;
  profile_snapshots_skipped: number;
  metadata_records_restored: number;
  metadata_records_skipped: number;
  contexts_restored: number;
  contexts_skipped: number;
  feedback_restored: number;
  feedback_skipped: number;
  discovery_exposures_restored: number;
  discovery_exposures_skipped: number;
  prospective_feedback_restored: number;
  prospective_feedback_skipped: number;
}

// ---------------------------------------------------------------------------
// Client options
// ---------------------------------------------------------------------------

/** Uploadable file content: Blob/File, raw bytes, or a string body. */
export type FileInput = Blob | Uint8Array | string;

export interface SonicFacetClientOptions {
  baseUrl: string;
  token?: string;
  fetch?: typeof fetch;
}

export interface TimelineOptions {
  days?: number;
  periods?: number;
  context?: string;
}

export interface DiscoverOptions {
  limit?: number;
  context?: string;
  recordExposure?: boolean;
}

export interface SimilarOptions {
  artist: string;
  track: string;
  limit?: number;
  context?: string;
  recordExposure?: boolean;
}

export interface EvaluateOptions {
  k?: number;
  context?: string;
}
