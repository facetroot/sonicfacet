# Usage guide — v0.5 developer preview

Status: describes the v0.5.0.dev0 (Experience) Core SDK, CLI, local REST API, TypeScript SDK, reference app and storage behavior. v0.1.0rc1 and v0.2–v0.5 development revisions are not published yet; see the [release checklist](RELEASE_CHECKLIST.md).

All examples use synthetic fixtures. Never commit personal listening history, exports, overrides, metadata, catalogs or database files. Keep private data in ignored local paths such as `.local/` or outside the repository.

## Requirements and installation

- Python 3.12, 3.13 or 3.14 (tested versions).
- [uv](https://docs.astral.sh/uv/) for the reproducible local environment and `uv.lock`.

From the repository root:

```sh
uv sync --frozen
uv run sonicfacet --version
```

`uv run` uses the project environment without activating it. To activate it manually, run `source .venv/bin/activate` and then `sonicfacet --version`.

The default database path is `~/.local/share/sonicfacet/sonicfacet.db` (or `$XDG_DATA_HOME/sonicfacet/sonicfacet.db`). Every data command accepts `--db <path>` to use another SQLite file. Migrations are forward-only and apply automatically when a store is opened.

## Quickstarts with synthetic data

```sh
bash examples/cli_quickstart.sh
uv run python examples/sdk_quickstart.py
bash examples/v0_2_quickstart.sh
bash examples/v0_3_quickstart.sh
```

The v0.2 walkthrough adds metadata enrichment, richer profile/insights, discovery, similarity and evaluation. The v0.3 walkthrough adds timeline/lifecycle, contexts, structured feedback, opt-in prospective feedback and regression comparison. All examples use synthetic fixtures and temporary directories.

## CLI

```text
sonicfacet import <file> --source <name> [--db PATH] [--json]
sonicfacet enrich <file> --source manual_json [--db PATH] [--json]
sonicfacet profile [--context TEXT] [--db PATH] [--json]
sonicfacet insights [--context TEXT] [--db PATH] [--json]
sonicfacet timeline [--days N] [--periods N] [--context TEXT] [--db PATH] [--json]
sonicfacet override add --target {artist,track} --direction {affinity,exclusion} \
    --artist TEXT [--track TEXT] [--start ISO8601] [--end ISO8601] [--context TEXT] [--db PATH] [--json]
sonicfacet override list [--all] [--db PATH] [--json]
sonicfacet override remove <override_id> [--db PATH] [--json]
sonicfacet context add --name TEXT [--description TEXT] [--db PATH] [--json]
sonicfacet context list [--all] [--db PATH] [--json]
sonicfacet context remove <context_id> [--db PATH] [--json]
sonicfacet feedback add --target {artist,track} --kind {preference_shift,revisit,avoid,note_tag} \
    --artist TEXT [--track TEXT] [--tag TAG ...] [--note TEXT] [--context TEXT] [--db PATH] [--json]
sonicfacet feedback list [--all] [--db PATH] [--json]
sonicfacet feedback remove <feedback_id> [--db PATH] [--json]
sonicfacet discover <catalog.json> [--limit N] [--context TEXT] [--record-exposure] [--db PATH] [--json]
sonicfacet similar <catalog.json> --artist TEXT --track TEXT [--limit N] [--context TEXT] [--record-exposure] [--db PATH] [--json]
sonicfacet evaluate <catalog.json> --labels <labels.json> [--k N] [--context TEXT] [--db PATH] [--json]
sonicfacet prospective feedback add --exposure-id N --kind {relevant,not_relevant,later,note} \
    [--note TEXT] [--context TEXT] [--db PATH] [--json]
sonicfacet prospective feedback list [--all] [--db PATH] [--json]
sonicfacet prospective feedback remove <feedback_id> [--db PATH] [--json]
sonicfacet prospective report [--db PATH] [--json]
sonicfacet export <path> [--db PATH] [--json]
sonicfacet restore <path> [--db PATH] [--json]
sonicfacet regress --before <db> --after <db> [--json]
sonicfacet serve [--host HOST] [--port PORT] [--db PATH] [--allow-non-local]
```

Supported listening-history `--source` adapters:

| Adapter | Input |
|---|---|
| `canonical_json` | SonicFacet JSON object with `schema_version: 1` and an `events` array |
| `generic_csv` | CSV with `timestamp,artist,track` and optional `album,source_event_id,artist_mbid,album_mbid,track_mbid` |
| `lastfm_csv` | Last.fm recent-tracks CSV (`uts,utc_time,artist,artist_mbid,album,album_mbid,track,track_mbid`); experimental, see [DATA_SOURCES.md](DATA_SOURCES.md) |

Canonical JSON event fields: `timestamp` (required, timezone-aware ISO 8601), `artist` and `track` (required), optional `album`, `source_event_id`, and `artist_mbid`, `album_mbid`, `track_mbid`. Empty, naive, sentinel (`<= 1970-01-01T00:00:01Z`) and malformed timestamps are rejected and reported; invalid MBIDs reject the row. Input is bounded to 256 MiB and 1,000,000 rows.

### Import

```sh
uv run sonicfacet import examples/fixtures/synthetic_demo.json \
  --source canonical_json --db .local/demo.db
```

The report shows the batch ID, total/accepted/rejected/duplicate counts, identity status counts, MBID coverage and row-level issues. Re-importing the same file reports duplicates and adds no events. Accepted events preserve raw values, raw timestamps, normalized matching names, provenance and identity status.

### Profile

```sh
uv run sonicfacet profile --db .local/demo.db
```

`profile` derives and persists a snapshot (`profile-baseline-v4`, profile schema `4`). Windows are anchored to the newest stored event, not wall-clock time:

- `all_time`, `90d`, `1y` include both endpoints;
- `previous_90d` and `previous_1y` are previous comparable periods, half-open `[start, end)`, so boundary events are not double-counted.

`--context NAME` selects an explicit context view: global declarations (`context_id` absent) plus declarations tagged with that context are applied and listed in the snapshot; declarations from other contexts are ignored. Raw listening events are never reclassified by contexts.

Each window reports observation counts (plays, distinct UTC days, first/last play), active UTC days, plays per active day, share-based diversity summaries (top artist, top 5 artists, top track) and truncated top signals. The profile also lists recurring artists present in at least two recent/previous windows. Plays are still not endorsement; there are no numeric affinity weights or calibrated confidence. Unsupported dimensions (`style`, `sound`, `vocal_traits`, `musical_structure`, `subjective_emotional_expression`, `exploration_preference`) remain explicitly unknown unless declared metadata supplies permitted values. `--json` prints the complete snapshot including evidence, metadata coverage and limitations.

### Insights

```sh
uv run sonicfacet insights --db .local/demo.db
```

Insights derive from the same deterministic profile inputs and cite evidence references and caveats (`insights-baseline-v3`). Current kinds: coverage summary, top artist share, most repeated track, recent-versus-all-time comparison, listening repetition pattern, diversity summary, recent-versus-previous 90-day comparison, recurring artists and (when explicit feedback is present in the selected view) explicit feedback summary. Weak or sparse cases are labeled through caveats such as `identity_uncertainty`, `single_play_evidence`, `previous_window_empty`, `previous_window_sparse` or `no_recurring_artists`.

### Metadata enrichment (local, opt-in)

```sh
uv run sonicfacet enrich examples/fixtures/synthetic_metadata.json \
  --source manual_json --db .local/demo.db
```

`manual_json` is an explicit user-supplied metadata file; no network is used. Schema version `1` root fields: `schema_version`, `source`, `license` (terms/license reference), `retrieved_at` (timezone-aware ISO 8601), optional `provenance_note`, and `records`. Each record has `entity_type` (`artist` or `track`), `artist`, `track` for tracks, optional `artist_mbid`/`track_mbid`, optional `genres`, `styles`, `release_year`, `match_status` (`matched` or `ambiguous`) and `match_reason`. Files are bounded to 64 MiB / 100,000 records; invalid records are reported with value-free messages and skipped; duplicate records are skipped idempotently.

Metadata is matched fail-closed: ambiguous-identity events are skipped; records with an MBID require that MBID rather than name-only fallback; otherwise explicit normalized names are used. `profile` and `insights` never fetch metadata: they use stored records and expose metadata coverage and separate `profile-metadata-v1` signals (genre, style, release year). Live providers such as MusicBrainz or Last.fm stay gated on terms/permission review; see [DATA_SOURCES.md](DATA_SOURCES.md).

### Discovery, similarity and evaluation

```sh
uv run sonicfacet discover examples/fixtures/synthetic_catalog.json --limit 5 --db .local/demo.db
uv run sonicfacet similar examples/fixtures/synthetic_catalog.json \
  --artist Alpha --track "Recent Song" --db .local/demo.db
uv run sonicfacet evaluate examples/fixtures/synthetic_catalog.json \
  --labels examples/fixtures/synthetic_evaluation_labels.json --k 3 --db .local/demo.db
```

Discovery reads a local candidate catalog file (schema version `1`) with catalog-level `source` and `license`, and candidates containing `candidate_id`, `artist`, `track`, optional `album`, MBIDs, `genres`, `styles`, `release_year` and `popularity` (0–100). Synthetic/local catalogs are only for contracts, examples and offline evaluation; a live catalog needs a license review. No candidate audio is fetched and no feedback is captured in v0.2.

`discover` uses transparent evidence: all-time artist/track plays from the profile plus matching genre metadata signals, with active exclusion overrides applied as hard filters, then deterministic tie-breaks by popularity and candidate ID. Every recommendation includes evidence references, a ranking score and caveats when profile signals are truncated, identity is uncertain or metadata is missing. `similar` uses available seed genres/styles (from the catalog or explicit metadata) and same-artist evidence; candidates without a shared dimension are not returned.

`evaluate` compares the proposed ranking with a popularity-only baseline using explicit relevance labels (`{"schema_version": 1, "relevant_candidate_ids": [...]}`). It reports precision@k, recall@k, nDCG@k, artist/genre diversity and novel share plus limitations. Labels are explicit user/evaluation input, never inferred from listens; synthetic metrics are not proof of real-world quality.

### Timeline and observable lifecycle labels

```sh
uv run sonicfacet timeline --periods 8 --days 90 --db .local/demo.db
uv run sonicfacet timeline --periods 4 --days 90 --context Work --db .local/demo.db
```

`timeline` derives anchored non-overlapping periods from the newest included event: period 0 is `[anchor - days, anchor]` inclusive and earlier periods are half-open, so boundary events are not double-counted. Events older than the configured period range are reported as `events_outside_periods`. Output (`timeline-baseline-v1`) includes per-period event/active-day/artist/track counts and bounded top signals, plus lifecycle labels using explicit presence/count rules (`lifecycle-presence-v1`):

- `emerging`: present only in the latest period;
- `recurring`: present in the latest and at least one previous period, below the long-running threshold;
- `long_running`: present in the latest and enough periods (`max(2, ceil(period_count/2))`);
- `temporary`: present in exactly one previous period and absent latest;
- `dormant`: present in two or more previous periods and absent latest.

Labels describe observable listening presence, never inner states or emotion. Timeline is derived on demand, not persisted. Sparse periods, truncation, identity uncertainty and out-of-range events produce explicit caveats.

### Contexts and structured feedback

```sh
uv run sonicfacet context add --name Work --description "Focus sessions" --db .local/demo.db
uv run sonicfacet feedback add --target artist --kind note_tag \
  --artist Alpha --tag focus --note "Local private note" --context Work --db .local/demo.db
uv run sonicfacet feedback list --db .local/demo.db
uv run sonicfacet feedback remove 1 --db .local/demo.db
```

Contexts are explicit user-named declarations with optional description; duplicate normalized names are rejected. Contexts only scope declarations: feedback and overrides can carry `--context NAME`; default views apply global declarations only, while `--context NAME` applies global plus that context's declarations. Contexts and feedback are soft-retracted, preserved across recomputation/export/restore and never mutate raw events.

Structured feedback kinds: `preference_shift`, `revisit`, `avoid`, `note_tag`. `note_tag` requires at least one `--tag` or a note. Optional notes are capped at 500 characters, kept locally, never interpreted automatically or sent externally; summaries report counts/kinds/contexts without reproducing note text. Feedback never fabricates plays, evidence or numeric affinity weights.

### Overrides

```sh
uv run sonicfacet override add \
  --target artist --direction exclusion --artist "Second Demo Artist" --db .local/demo.db
uv run sonicfacet override list --db .local/demo.db
uv run sonicfacet override remove 1 --db .local/demo.db
```

- `exclusion` removes matching events from profile calculations; `--target artist` matches by normalized artist and `--target track` requires `--track` and matches normalized artist + track. Optional `--start`/`--end` (timezone-aware ISO 8601) scope the exclusion to a UTC interval. Discovery treats active exclusions as hard filters regardless of time scope.
- `affinity` is recorded as an explicit user declaration alongside the profile without fabricating plays, weights or evidence.
- `remove` is a soft retraction: the override stays stored with `retracted_at_utc` set, is excluded from active calculations, and is visible with `override list --all`.
- `--context NAME` tags the override to an explicit context; it applies only in that context view plus global-override scope. Discovery treats active exclusions as hard filters regardless of time/context scope.
- Re-run `profile` after changing overrides; snapshots record the active overrides used.

### Opt-in prospective feedback and regression monitoring

```sh
uv run sonicfacet discover examples/fixtures/synthetic_catalog.json --limit 2 \
  --record-exposure --db .local/demo.db --json
uv run sonicfacet prospective feedback add --exposure-id 1 --kind relevant --db .local/demo.db
uv run sonicfacet prospective feedback list --db .local/demo.db
uv run sonicfacet prospective report --db .local/demo.db
uv run sonicfacet regress --before .local/demo.db --after .local/restored.db
```

`--record-exposure` is explicit opt-in: it stores local exposure records (candidate/rank/mode/algorithm/catalog provenance/time) and outputs `exposure_ids` in JSON; no background or network collection exists. Prospective feedback kinds are `relevant`, `not_relevant`, `later`, `note`, optionally tied to a context/note and soft-retracted. `prospective report` (`prospective-evaluation-v1`) summarizes exposures, responded exposures, response rate, active feedback counts and relevant share with limitations: local opt-in only, small samples are not statistical proof, and labels are never inferred from listens.

`regress` (`regression-check-v1`) compares profiles derived from two local stores and reports schema/algorithm changes, event and exclusion deltas, per-window event/top-artist changes, metadata signal changes, whether overrides were preserved and plain-language explanations. It detects changes; it is not a quality score.

### Export and restore

```sh
uv run sonicfacet export .local/private-export.json --db .local/demo.db
uv run sonicfacet restore .local/private-export.json --db .local/restored.db
```

`export` writes a complete private JSON bundle (export schema `3`) containing import batches, events with provenance and identity status, overrides/contexts/feedback (including retracted ones), profile snapshots, metadata records, discovery exposures and prospective feedback. The file is written atomically with owner-only permissions (`0600`). It contains personal listening data and local notes: never share or commit it.

`restore` validates the bundle (maximum 512 MiB) and applies it transactionally and idempotently. Restore accepts schemas `1` (v0.1), `2` (v0.2) and `3` (v0.3); missing newer fields default empty. Repeating the same restore skips existing records. Restoring into a non-empty store adds missing records and remaps batch, override and snapshot references to existing IDs where records already exist.

### Exit codes

| Code | Meaning |
|---|---|
| `0` | Success |
| `2` | Invalid input or validation failure (including invalid declaration/context input, limits, unknown context/exposure, labels referencing missing candidates and missing IDs) |
| `3` | Unreadable, malformed or unsupported source/export/catalog/metadata/label file |
| `4` | Storage or migration failure |
| `1` | Unexpected failure |

Errors go to stderr; results, including `--json` output, go to stdout.

## Local REST API and TypeScript SDK (v0.4)

Optional API dependencies:

```sh
uv sync --frozen --extra api
uv run sonicfacet serve --host 127.0.0.1 --port 8000 --db .local/demo.db
```

- API prefix `/api/v1`; OpenAPI docs at `http://127.0.0.1:8000/docs` when running, and the tracked contract artifact is [openapi.json](openapi.json).
- The API calls the same Core SDK operations as the CLI (no duplicated domain logic).
- **Security:** loopback binding by default. Non-loopback hosts require `--allow-non-local` plus `SONICFACET_API_TOKEN` in the environment; when set, every `/api/v1/*` request requires `Authorization: Bearer <token>`. No broad CORS, telemetry or credentials in logs/exports. Uploads are bounded and written to temporary paths.
- **Errors:** JSON `{"error":{"type":"...","message":"..."}}` with value-free messages; validation/source-format -> 422, duplicate/conflict -> 409, not found -> 404, payload too large -> 413, storage/migration -> 503.

Endpoints:

| Method/path | Purpose |
|---|---|
| `GET /api/v1/health`, `GET /api/v1/version` | Health/version and algorithm/schema identifiers |
| `POST /api/v1/imports` | Upload history file (`source` + `file` multipart) |
| `POST /api/v1/metadata/enrich` | Upload `manual_json` metadata file |
| `GET /api/v1/profile?context=`, `GET /api/v1/insights?context=`, `GET /api/v1/timeline?days=&periods=&context=` | Derived profile/insights/timeline |
| `GET/POST/DELETE /api/v1/overrides`, `/contexts`, `/feedback` | Declaration management (soft retraction) |
| `POST /api/v1/discovery/discover`, `/similar`, `/evaluate` | Local catalog discovery/similarity/evaluation (multipart) |
| `GET/POST/DELETE /api/v1/prospective/feedback`, `GET /api/v1/prospective/report` | Opt-in local prospective feedback/report |
| `GET /api/v1/export`, `POST /api/v1/restore`, `POST /api/v1/regress` | Private export/restore (bounded) and regression comparison |

TypeScript SDK in `packages/sdk` (private ESM package, standard `fetch`, no runtime dependencies):

```sh
cd packages/sdk
npm install
npm run build
npm test
```

```ts
import { SonicFacetClient } from "./packages/sdk/dist/index.js";

const client = new SonicFacetClient({ baseUrl: "http://127.0.0.1:8000" });
const health = await client.health();
const profile = await client.getProfile();
const overrides = await client.listOverrides();
```

No new live provider adapters are enabled in v0.4; ListenBrainz/MusicBrainz/Last.fm/Spotify/Apple etc remain behind terms/license review.

## Reference application (v0.5)

With the local API running:

```sh
uv run sonicfacet serve --host 127.0.0.1 --port 8000 --db .local/demo.db
cd apps/web
npm install
npm run dev   # http://127.0.0.1:5173, proxies /api to 127.0.0.1:8000
```

Checks from `apps/web`:

```sh
npm run typecheck
npm run build
npm test
npm run preview
```

The app is a local-first React + TypeScript single-page experience using the v0.4 SDK. It loads only local API endpoints and bundled synthetic demo fixtures (`/demo/...`, copied from `examples/fixtures`) — no external fonts/CDNs/telemetry. Views cover import and metadata upload with reports, profile overview/windows/coverage, insights and timeline/lifecycle with caveats, contexts/overrides/feedback with soft retraction, local catalog discovery/similarity with opt-in exposure recording, prospective feedback/report, export/restore/regression, and About/privacy/version information. Export and notes are labeled private; structured notes stay local and uninterpreted. The app assumes a localhost API binding; bearer-token/non-loopback API setups are documented for API users, not embedded in client builds. Diverse-user usability validation has not been run yet; this is a developer preview, not a hosted service.

## Core SDK

The CLI is a thin adapter over the Core SDK; the same flow is available in Python:

```python
from datetime import UTC, datetime
from pathlib import Path

from sonicfacet.analytics import build_insights, build_profile
from sonicfacet.discovery import discover, find_similar, load_catalog_file
from sonicfacet.domain.feedback import OverrideDirection, OverrideDraft, OverrideTarget
from sonicfacet.evaluation import evaluate_discovery, load_evaluation_labels_file
from sonicfacet.export import export_to_file, restore_from_file
from sonicfacet.feedback import create_override
from sonicfacet.ingestion import CanonicalJsonAdapter, import_file_to_store
from sonicfacet.metadata import load_manual_metadata_file
from sonicfacet.storage import SqliteStore

with SqliteStore(Path(".local/demo.db")) as store:
    import_file_to_store(
        Path("examples/fixtures/synthetic_profile.json"),
        CanonicalJsonAdapter(),
        store,
        imported_at=datetime(2026, 7, 1, 12, 0, tzinfo=UTC),
    )
    metadata = load_manual_metadata_file(Path("examples/fixtures/synthetic_metadata.json"))
    store.insert_metadata_records(metadata.records)

    profile = build_profile(
        store.iter_events(),
        overrides=store.list_overrides(),
        metadata_records=store.list_metadata_records(),
    )
    snapshot = store.save_profile_snapshot(profile)
    insights = build_insights(profile)

    catalog = load_catalog_file(Path("examples/fixtures/synthetic_catalog.json"))
    results = discover(profile, catalog, metadata_signals=profile.metadata_signals)
    labels = load_evaluation_labels_file(Path("examples/fixtures/synthetic_evaluation_labels.json"))
    evaluation = evaluate_discovery(
        profile,
        catalog,
        labels,
        metadata_signals=profile.metadata_signals,
        k=3,
    )
    export_to_file(store, Path(".local/private-export.json"))

with SqliteStore(Path(".local/restored.db")) as target:
    report = restore_from_file(target, Path(".local/private-export.json"))
```

Public modules:

| Module | Main entry points |
|---|---|
| `sonicfacet.domain` | event, profile, insight, override/context/feedback, metadata, discovery, timeline and prospective models |
| `sonicfacet.ingestion` | `CanonicalJsonAdapter`, `GenericCsvAdapter`, `LastfmCsvAdapter`, `import_file`, `import_file_to_store` |
| `sonicfacet.identity` | `normalize_name`, `resolve_identities` |
| `sonicfacet.analytics` | `build_profile`, `build_insights`, `build_timeline` |
| `sonicfacet.metadata` | `load_manual_metadata_file`, `make_metadata_record`, `resolve_seed_genres` |
| `sonicfacet.feedback` | `create_override`, `create_context`, `create_feedback` |
| `sonicfacet.discovery` | `load_catalog_file`, `discover`, `find_similar` |
| `sonicfacet.evaluation` | `load_evaluation_labels_file`, `evaluate_discovery`, `build_prospective_report`, `compare_profiles` |
| `sonicfacet.prospective` | `record_exposures`, `record_prospective_feedback` |
| `sonicfacet.api` | optional `create_app(db_path, token=...)` FastAPI adapter |
| `sonicfacet.storage` | `SqliteStore`, `connect`, `migrate`, store protocols |
| `sonicfacet.export` | `build_export`, `export_to_file`, `restore_from_file`, export models |
| `sonicfacet.errors` | `SonicFacetError` hierarchy: `ValidationError`, `SourceFormatError`, `IdentityResolutionError`, `StorageError`, `MigrationError` |
| `sonicfacet.config` | `default_data_dir`, `default_database_path` |

`sonicfacet` is importable as a package, and `python -m sonicfacet` runs the same CLI entry point.

## Known limitations (v0.5)

- Profile/insights/timeline remain deterministic evidence baselines; no numeric affinity weights, calibrated confidence, acoustic analysis, embeddings or LLM inference.
- Timeline periods are anchored sliding windows only (not UTC calendar periods) and are derived, not persisted; temporary/enduring labels are observable presence rules, not psychological states.
- Contexts scope declarations only; listening events are never tagged or reclassified. Default views apply global declarations only, while selected context views apply global plus that context's declarations.
- Optional feedback notes are local-only plain text without interpretation or semantic search; prospective report samples are descriptive and small samples are not statistical proof.
- Metadata is limited to the local `manual_json` provider. Live MusicBrainz/Last.fm metadata, automatic catalog enrichment and Spotify/Apple Music integrations are not implemented; source terms review remains pending where applicable.
- Discovery uses local candidate catalog files with synthetic/authorized provenance only. There is no live catalog, audio playback/fetching or learned ranking; evaluation labels must be explicit and prospective validation is still required.
- Basic genre/style matching depends on optional metadata coverage; missing dimensions remain unknown and cause caveats rather than guesses.
- Time windows are anchored to the newest event; day boundaries are UTC. Identity resolution still uses valid MBIDs and normalized names only, with conflicting MBIDs flagged ambiguous.
- Last.fm recent-tracks CSV support remains experimental while terms review is pending.
- Recommendation, Similar to This and discovery here are small explainable baselines, not proof of real-world quality; the TypeScript reference application is the next milestone.
- v0.4 API is a local single-user adapter (no multi-tenant auth/cloud hosting); SDK is private and not published to npm.
- v0.5 reference app is a localhost developer preview; no cloud sync, mobile app, audio player, multi-user auth, telemetry or diverse-user usability proof yet. Production app build requires serving static assets alongside the API or a local preview server.
- There is no hard-deletion command yet; exports contain all locally stored personal data/notes and should be protected like the database itself.

## Development checks

```sh
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
```

Release checks and privacy review are listed in [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md).
