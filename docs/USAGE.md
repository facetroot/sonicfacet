# Usage guide — v0.2 developer preview

Status: describes the v0.2.0.dev0 (Understand + Discover baselines) Core SDK, CLI and storage behavior. The v0.1.0rc1 release candidate remains the last tagged/publishable revision until v0.2 is reviewed; see the [release checklist](RELEASE_CHECKLIST.md).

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
```

The v0.2 walkthrough adds metadata enrichment, richer profile/insights, discovery, similarity and evaluation. All examples use synthetic fixtures and temporary directories.

## CLI

```text
sonicfacet import <file> --source <name> [--db PATH] [--json]
sonicfacet enrich <file> --source manual_json [--db PATH] [--json]
sonicfacet profile [--db PATH] [--json]
sonicfacet insights [--db PATH] [--json]
sonicfacet override add --target {artist,track} --direction {affinity,exclusion} \
    --artist TEXT [--track TEXT] [--start ISO8601] [--end ISO8601] [--db PATH] [--json]
sonicfacet override list [--all] [--db PATH] [--json]
sonicfacet override remove <override_id> [--db PATH] [--json]
sonicfacet discover <catalog.json> [--limit N] [--db PATH] [--json]
sonicfacet similar <catalog.json> --artist TEXT --track TEXT [--limit N] [--db PATH] [--json]
sonicfacet evaluate <catalog.json> --labels <labels.json> [--k N] [--db PATH] [--json]
sonicfacet export <path> [--db PATH] [--json]
sonicfacet restore <path> [--db PATH] [--json]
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

`profile` derives and persists a snapshot (`profile-baseline-v3`, profile schema `3`). Windows are anchored to the newest stored event, not wall-clock time:

- `all_time`, `90d`, `1y` include both endpoints;
- `previous_90d` and `previous_1y` are previous comparable periods, half-open `[start, end)`, so boundary events are not double-counted.

Each window reports observation counts (plays, distinct UTC days, first/last play), active UTC days, plays per active day, share-based diversity summaries (top artist, top 5 artists, top track) and truncated top signals. The profile also lists recurring artists present in at least two recent/previous windows. Plays are still not endorsement; there are no numeric affinity weights or calibrated confidence. Unsupported dimensions (`style`, `sound`, `vocal_traits`, `musical_structure`, `subjective_emotional_expression`, `exploration_preference`) remain explicitly unknown unless declared metadata supplies permitted values. `--json` prints the complete snapshot including evidence, metadata coverage and limitations.

### Insights

```sh
uv run sonicfacet insights --db .local/demo.db
```

Insights derive from the same deterministic profile inputs and cite evidence references and caveats (`insights-baseline-v2`). Current kinds: coverage summary, top artist share, most repeated track, recent-versus-all-time comparison, listening repetition pattern, diversity summary, recent-versus-previous 90-day comparison and recurring artists. Weak or sparse cases are labeled through caveats such as `identity_uncertainty`, `single_play_evidence`, `previous_window_empty`, `previous_window_sparse` or `no_recurring_artists`.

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
- Re-run `profile` after changing overrides; snapshots record the active overrides used.

### Export and restore

```sh
uv run sonicfacet export .local/private-export.json --db .local/demo.db
uv run sonicfacet restore .local/private-export.json --db .local/restored.db
```

`export` writes a complete private JSON bundle (export schema `2`) containing import batches, events with provenance and identity status, overrides (including retracted ones), profile snapshots and metadata records with provenance. The file is written atomically with owner-only permissions (`0600`). It contains personal listening data: never share or commit it.

`restore` validates the bundle (maximum 512 MiB) and applies it transactionally and idempotently. Restore accepts schema `1` (v0.1) bundles as well as schema `2`; missing metadata defaults to empty. Repeating the same restore skips existing records. Restoring into a non-empty store adds missing records and remaps batch, override and snapshot references to existing IDs where records already exist.

### Exit codes

| Code | Meaning |
|---|---|
| `0` | Success |
| `2` | Invalid input or validation failure (including invalid override input, limits, labels referencing missing candidates and missing override ID) |
| `3` | Unreadable, malformed or unsupported source/export/catalog/metadata/label file |
| `4` | Storage or migration failure |
| `1` | Unexpected failure |

Errors go to stderr; results, including `--json` output, go to stdout.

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
| `sonicfacet.domain` | event, profile, insight, override, metadata and discovery models |
| `sonicfacet.ingestion` | `CanonicalJsonAdapter`, `GenericCsvAdapter`, `LastfmCsvAdapter`, `import_file`, `import_file_to_store` |
| `sonicfacet.identity` | `normalize_name`, `resolve_identities` |
| `sonicfacet.analytics` | `build_profile`, `build_insights` |
| `sonicfacet.metadata` | `load_manual_metadata_file`, `make_metadata_record`, `resolve_seed_genres` |
| `sonicfacet.feedback` | `create_override` |
| `sonicfacet.discovery` | `load_catalog_file`, `discover`, `find_similar` |
| `sonicfacet.evaluation` | `load_evaluation_labels_file`, `evaluate_discovery` |
| `sonicfacet.storage` | `SqliteStore`, `connect`, `migrate`, store protocols |
| `sonicfacet.export` | `build_export`, `export_to_file`, `restore_from_file`, export models |
| `sonicfacet.errors` | `SonicFacetError` hierarchy: `ValidationError`, `SourceFormatError`, `IdentityResolutionError`, `StorageError`, `MigrationError` |
| `sonicfacet.config` | `default_data_dir`, `default_database_path` |

`sonicfacet` is importable as a package, and `python -m sonicfacet` runs the same CLI entry point.

## Known limitations (v0.2)

- Profile and insights remain deterministic evidence baselines; no numeric affinity weights, calibrated confidence, acoustic analysis, embeddings or LLM inference.
- Metadata is limited to the local `manual_json` provider. Live MusicBrainz/Last.fm metadata, automatic catalog enrichment and Spotify/Apple Music integrations are not implemented; source terms review remains pending where applicable.
- Discovery uses local candidate catalog files with synthetic/authorized provenance only. There is no live catalog, audio playback/fetching, feedback capture or learned ranking; evaluation labels must be explicit and prospective validation is still required.
- Basic genre/style matching depends on optional metadata coverage; missing dimensions remain unknown and cause caveats rather than guesses.
- Time windows are anchored to the newest event; day boundaries are UTC. Identity resolution still uses valid MBIDs and normalized names only, with conflicting MBIDs flagged ambiguous.
- Last.fm recent-tracks CSV support remains experimental while terms review is pending.
- Recommendation, Similar to This and discovery here are small explainable baselines, not proof of real-world quality; the REST API, TypeScript SDK and reference application are later milestones.
- There is no deletion command yet; exports contain all locally stored personal data and should be protected like the database itself.

## Development checks

```sh
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
```

Release checks and privacy review are listed in [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md).
