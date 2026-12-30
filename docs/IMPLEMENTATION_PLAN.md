# v0.1 Implementation Plan — draft for discussion

- Status: approved by maintainer 2026-12-30; implementation of slices starts only after explicit go-ahead for S0.
- Date: 2026-12-30
- Scope: first developer preview (v0.1 Understand): Python Core SDK + CLI + documentation for a traceable taste profile and Music Insights.
- Related: [ROADMAP.md](../ROADMAP.md), [ARCHITECTURE.md](ARCHITECTURE.md), [TASTE_PROFILE.md](TASTE_PROFILE.md), [EVALUATION.md](EVALUATION.md), [ADR 0001](adr/0001-foundation.md), [ADR 0002](adr/0002-event-schema.md), [ADR 0003](adr/0003-runtime-packaging-tooling.md), [ADR 0004](adr/0004-validation-storage-errors.md).

## Goal

Deliver one coherent vertical slice: an authorized listening-history file goes in, a traceable and user-correctable taste profile plus evidence-based insights come out, and the result survives export/re-import without losing provenance or corrections. Everything runs locally with no mandatory network, AI or paid service.

## Non-goals for v0.1

- Recommendation ranking, candidate retrieval, Similar to This, Taste Match.
- REST API, self-hosting, TypeScript SDK or reference application.
- Audio analysis, acoustic features, embeddings or LLMs.
- Streaming/player features, mobile, social features, telemetry.
- Claiming production-ready Last.fm, ListenBrainz, Apple Music or Spotify integrations before terms and schema review.

## User-visible scope

Two deliverables with the same behavior:

- **Core SDK (`sonicfacet` Python package)** — primary deliverable and public API. Typed, documented functions/services to import events, derive profiles, generate insights, manage overrides and export/restore state, usable independently of the CLI.
- **CLI (`sonicfacet` command)** — thin adapter over the Core SDK, with no domain logic of its own. Every CLI operation maps to an SDK operation, and SDK operations not yet exposed in the CLI are tracked as gaps.

Proposed SDK surface (names provisional until implementation review): import module/service with a source adapter, profile builder, insights generator, feedback/override service, and export/restore service. The CLI is implemented after the SDK slice for each capability.

Command-line entry point `sonicfacet` over the Core SDK:

| Command | Purpose |
|---|---|
| `sonicfacet import <file> --source <name>` | Import listening events into the local database; print a structured report |
| `sonicfacet profile [--json]` | Derive and display the current taste profile with evidence and coverage |
| `sonicfacet insights [--json]` | Display deterministic insights with evidence and limitations |
| `sonicfacet override add/list/remove` | Record, inspect and retract explicit user corrections |
| `sonicfacet export <path>` | Export the complete private profile/state as versioned JSON |
| `sonicfacet restore <path>` | Re-import an export idempotently, preserving corrections |

Proposed input adapters for v0.1:

1. **Canonical JSON** — the project's own normalized event format (synthetic fixtures and future adapters).
2. **Generic CSV** — documented column mapping for simple listening exports.
3. **Last.fm recent-tracks CSV** — authorized personal export adapter following the format notes in [DATA_SOURCES.md](DATA_SOURCES.md). Terms review remains a gate before public release or redistribution; only private personal use is proposed during the pilot.
4. **ListenBrainz** — investigated as a candidate; included only if schema and permissions are verified during the pilot. No network is required for v0.1 core flows.

## Proposed package layout

```text
pyproject.toml
src/sonicfacet/
  __init__.py
  config.py            # local paths and explicit configuration; no secrets in logs
  errors.py            # SonicFacetError hierarchy (ADR 0004)
  domain/              # pure models and functions; no I/O
    events.py          # ListeningEvent and provenance
    identity.py        # entity references, status and confidence
    profile.py         # preference signals, TasteProfile, snapshots
    insights.py        # Insight and evidence references
    feedback.py        # UserOverride and revision semantics
  ingestion/           # source adapters and import orchestration
    base.py            # adapter port
    canonical_json.py
    generic_csv.py
    lastfm_csv.py
  identity/            # normalization and resolution rules
  analytics/           # deterministic baseline profile and insights
  feedback/            # applying, scoping and reverting overrides
  storage/             # repository ports, SQLite implementation, migrations
  export/              # versioned private export/restore
  cli/                 # argparse adapter over Core
tests/
  fixtures/            # synthetic, small, license-safe inputs only
  unit/ integration/ contract/
```

Core modules must stay free of CLI, web and provider imports. External boundaries (file systems, network if later added, storage) are ports.

## Event ingestion and identity

Follow [ADR 0002](adr/0002-event-schema.md):

1. Read the source with bounded parsing; never execute or trust input content.
2. Validate raw rows, preserve raw values and raw timestamps, derive UTC timestamps.
3. Reject sentinel/invalid timestamps and report them with row references.
4. Compute the deterministic idempotency key; skip exact duplicates and same-import repeats without collapsing legitimate plays at different timestamps.
5. Normalize names (case, whitespace, Unicode) for matching only.
6. Resolve identifiers: use provided MBIDs when valid; treat conflicting MBIDs as ambiguous; otherwise mark unresolved rather than guessing from track name alone.
7. Persist events and provenance in one transaction, with an import batch record (adapter name/version, file hash, counts).
8. Return a structured report: accepted, rejected by reason, duplicates skipped, unresolved/ambiguous identities and coverage.

Identity matching thresholds beyond exact MBID and normalized-name equality are out of scope for the first slice and must be proposed with evidence before adding fuzzy matching.

## Baseline profile

The first profile is a transparent deterministic summary, not a learned model. Proposed building blocks:

- Evidence per artist and per recording: play count, distinct listening days, first/last play, and window-specific counts.
- Time windows: all-time and recent windows derived relative to the newest event in the dataset (not wall-clock time), so results are reproducible offline. Candidate windows (e.g. 90 days, 1 year) will be documented with the algorithm version.
- Explicit distinction between observation counts and derived preference signals; confidence reflects evidence quantity and is not the same as affinity strength.
- Unsupported dimensions (genre, acoustic traits, vocals, emotion, etc.) are explicitly `unknown`, never inferred from names or missing data.
- A listen is not endorsement; high play counts alone are not labeled as strong preference without evidence rationale.
- Every signal records source evidence references, window, method and algorithm version.
- Profile output includes coverage and limitations.

The baseline is compared against a simple top-artists/top-tracks summary ([EVALUATION.md](EVALUATION.md)) before richer representations are considered. Proposed scoring formulas and window choices are open for discussion in this plan.

## User corrections (overrides)

- Overrides are stored separately from inferred signals and never silently overwritten by recomputation.
- Supported initial operations: declare affinity or exclusion toward an artist or recording, with optional time scope, and retract an override.
- Rebuilding a profile applies active overrides deterministically and records that the resulting snapshot used them.
- Negative declarations remain visible; missing data is never treated as negative.
- Overrides are included in private export and preserved through restore.

## Storage, versions and export

Follow [ADR 0004](adr/0004-validation-storage-errors.md). Proposed conceptual tables (concrete DDL during implementation):

- `schema_migrations` / `PRAGMA user_version`
- `import_batch`
- `listening_event` (raw fields, normalized timestamps, idempotency key, identity status)
- `override`
- `profile_snapshot` (algorithm version, window, created time, serialized profile)
- optional cached insight rows only if deterministic regeneration is insufficient

Migrations are forward-only and transactional. The default database path is explicit via config/flag in early versions; a platform default can be decided separately.

Private export JSON includes `schema_version`, `algorithm_version`, exported timestamp, events with provenance/identity status, overrides and profile snapshots. No credentials or unnecessary personal identifiers are written to logs, errors or exports.

## Testing and evaluation

- Synthetic fixtures only in the repository; real personal exports stay in ignored local storage.
- Unit tests for parsing/validation, idempotency-key stability, timestamp sentinel rejection, normalization, identity ambiguity, override semantics and insight evidence.
- Integration tests for import → profile → insights → override → rebuild → export → restore using SQLite.
- Contract tests for source adapters, export schema round-trip and structured import reports.
- Migration test from an empty database and from the previous schema version.
- Determinism tests: same inputs and algorithm version produce identical results; no wall-clock or network dependence.
- Baseline comparison against simple top-artist/top-track summaries using synthetic or consented aggregate fixtures; no invented metrics or targets.
- No personal pilot data in public tests or reports.

## Delivery slices (proposed order)

| Slice | Deliverable | Exit check |
|---|---|---|
| S0 | SDK package scaffold, public module skeleton, tooling config, empty CLI adapter, error hierarchy | Installable with uv; SDK importable; lint/type/test commands run |
| S1 | Domain event schema + canonical JSON/CSV ingestion + import report | Synthetic fixtures import; invalid/duplicate cases reported deterministically |
| S2 | SQLite repository + migrations + idempotent re-import | Re-import adds no duplicates; transaction rollback tested |
| S3 | Last.fm CSV adapter behind the adapter port | Format anomalies from the private sample handled and reported; synthetic tests |
| S4 | Identity normalization/resolution + coverage reporting | MBID conflicts flagged; case variants grouped; unknowns explicit |
| S5 | Baseline profile + snapshots + `profile` CLI | Deterministic profile with evidence, windows and limitations |
| S6 | Insights + `insights` CLI | Insights cite evidence and coverage; weak/outdated cases labeled |
| S7 | Overrides + rebuild semantics + `override` CLI | Corrections persist across rebuilds; retraction works |
| S8 | Versioned export/restore | Full round-trip preserves events, provenance, overrides, snapshots |
| S9 | Docs/examples with synthetic fixtures, release checks | Reproducible install, documented limitations, all checks pass |

Each slice ends with a review from the maintainer before the next begins.

## Acceptance criteria for v0.1

Mapped to [ROADMAP.md](../ROADMAP.md):

- Reproducible install from the repository with documented commands.
- Idempotent, auditable imports with invalid/unresolved records reported.
- Profile signals traceable to evidence, windows, method and version; missing dimensions marked unknown.
- Insights explain evidence, coverage and limitations without overstating.
- User overrides preserved across recomputation, export and restore.
- Private export/restore round-trip preserves corrections and provenance.
- No mandatory paid service, network, LLM or GPU; telemetry disabled by default.
- Tests and docs cover the implemented behavior with synthetic fixtures only.

## Decisions recorded (2026-12-30)

| Question | Decision |
|---|---|
| Profile windows | All-time plus 90-day and 1-year windows derived from the newest event; fixed and documented in v0.1, configurable later |
| Initial preference signal | Simple evidence counts (plays, distinct days, first/last play, window counts); numeric weights/scale not approved yet |
| ListenBrainz in v0.1 | Investigation only; not part of v0.1 delivery (CSV/JSON/Last.fm cover the slice) |
| Default database path | XDG-style `~/.local/share/sonicfacet/sonicfacet.db`; overridable by `--db` and configuration |
| Profile/insights commands | Separate `profile` and `insights` commands, matching the SDK services |
| Last.fm adapter in public repo | Included as experimental adapter with terms review pending; no real personal data committed; private pilot use only until review completes |

## Remaining open questions

- Exact baseline signal formula details and confidence labels (must not imply unapproved numeric scales).
- Error-message and import-report schema details during S1/S2 planning.
- Publication path and CI workflow, deferred until after S0.
