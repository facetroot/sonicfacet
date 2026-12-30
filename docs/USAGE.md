# Usage guide — v0.1 developer preview

Status: describes the implemented v0.1.0rc1 (Understand) Core SDK, CLI and storage behavior. Install from the repository; see the [release checklist](RELEASE_CHECKLIST.md) for publication status.

All examples use synthetic fixtures. Never commit personal listening history, exports, overrides or database files. Keep private data in ignored local paths such as `.local/` or outside the repository.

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

## Quickstart with synthetic data

The repository includes a synthetic fixture, a shell walkthrough and a Python SDK walkthrough:

```sh
bash examples/cli_quickstart.sh
uv run python examples/sdk_quickstart.py
```

They use the same fixture, `examples/fixtures/synthetic_demo.json`, and write only to temporary directories. The fixture intentionally contains a duplicate row and a sentinel timestamp so the import report shows both cases.

## CLI

```text
sonicfacet import <file> --source <name> [--db PATH] [--json]
sonicfacet profile [--db PATH] [--json]
sonicfacet insights [--db PATH] [--json]
sonicfacet override add --target {artist,track} --direction {affinity,exclusion} \
    --artist TEXT [--track TEXT] [--start ISO8601] [--end ISO8601] [--db PATH] [--json]
sonicfacet override list [--all] [--db PATH] [--json]
sonicfacet override remove <override_id> [--db PATH] [--json]
sonicfacet export <path> [--db PATH] [--json]
sonicfacet restore <path> [--db PATH] [--json]
```

Supported `--source` adapters:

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

`profile` derives and persists a snapshot (`profile-baseline-v2`, profile schema `2`). It computes `all_time`, `90d` and `1y` windows anchored to the newest stored event, not wall-clock time. Each signal reports observation counts: plays, distinct UTC days, first and last play. Plays are not endorsement; there are no numeric affinity weights. Unsupported dimensions (`style`, `sound`, `vocal_traits`, `musical_structure`, `subjective_emotional_expression`, `exploration_preference`) are always explicitly unknown. `--json` prints the complete snapshot including evidence and limitations.

### Insights

```sh
uv run sonicfacet insights --db .local/demo.db
```

Insights derive from the same deterministic profile inputs and cite evidence references and caveats (`insights-baseline-v1`). Current kinds: coverage summary, top artist share, most repeated track and recent-versus-all-time activity comparison. Weak or uncertain cases are labeled through caveats such as `identity_uncertainty` or `single_play_evidence`.

### Overrides

```sh
uv run sonicfacet override add \
  --target artist --direction exclusion --artist "Second Demo Artist" --db .local/demo.db
uv run sonicfacet override list --db .local/demo.db
uv run sonicfacet override remove 1 --db .local/demo.db
```

- `exclusion` removes matching events from profile calculations; `--target artist` matches by normalized artist and `--target track` requires `--track` and matches normalized artist + track. Optional `--start`/`--end` (timezone-aware ISO 8601) scope the exclusion to a UTC interval.
- `affinity` is recorded as an explicit user declaration alongside the profile without fabricating plays, weights or evidence.
- `remove` is a soft retraction: the override stays stored with `retracted_at_utc` set, is excluded from active calculations, and is visible with `override list --all`.
- Re-run `profile` after changing overrides; snapshots record the active overrides used.

### Export and restore

```sh
uv run sonicfacet export .local/private-export.json --db .local/demo.db
uv run sonicfacet restore .local/private-export.json --db .local/restored.db
```

`export` writes a complete private JSON bundle (export schema `1`) containing import batches, events with provenance and identity status, overrides (including retracted ones) and profile snapshots. The file is written atomically with owner-only permissions (`0600`). It contains personal listening data: never share or commit it.

`restore` validates the bundle (maximum 512 MiB) and applies it transactionally and idempotently. Repeating the same restore skips existing records. Restoring into a non-empty store adds missing records and remaps batch, override and snapshot references to existing IDs where records already exist.

### Exit codes

| Code | Meaning |
|---|---|
| `0` | Success |
| `2` | Invalid input or validation failure (including invalid override input and missing override ID) |
| `3` | Unreadable, malformed or unsupported source/export file |
| `4` | Storage or migration failure |
| `1` | Unexpected failure |

Errors go to stderr; results, including `--json` output, go to stdout.

## Core SDK

The CLI is a thin adapter over the Core SDK; the same flow is available in Python:

```python
from datetime import UTC, datetime
from pathlib import Path

from sonicfacet.analytics import build_insights, build_profile
from sonicfacet.domain.feedback import OverrideDirection, OverrideDraft, OverrideTarget
from sonicfacet.export import export_to_file, restore_from_file
from sonicfacet.feedback import create_override
from sonicfacet.ingestion import CanonicalJsonAdapter, import_file_to_store
from sonicfacet.storage import SqliteStore

with SqliteStore(Path(".local/demo.db")) as store:
    persisted = import_file_to_store(
        Path("examples/fixtures/synthetic_demo.json"),
        CanonicalJsonAdapter(),
        store,
        imported_at=datetime(2026, 7, 1, 12, 0, tzinfo=UTC),
    )
    print(persisted.result.report.accepted, persisted.result.report.rejected)

    create_override(
        store,
        OverrideDraft(
            target_type=OverrideTarget.ARTIST,
            direction=OverrideDirection.EXCLUSION,
            artist="Second Demo Artist",
        ),
    )

    profile = build_profile(store.iter_events(), overrides=store.list_overrides())
    snapshot = store.save_profile_snapshot(profile)
    insights = build_insights(profile)
    export_to_file(store, Path(".local/private-export.json"))

with SqliteStore(Path(".local/restored.db")) as target:
    report = restore_from_file(target, Path(".local/private-export.json"))
```

Public modules:

| Module | Main entry points |
|---|---|
| `sonicfacet.domain` | `ListeningEvent`, `TasteProfile`, `ProfileSnapshot`, `UserOverride`, `InsightReport`, enums |
| `sonicfacet.ingestion` | `CanonicalJsonAdapter`, `GenericCsvAdapter`, `LastfmCsvAdapter`, `import_file`, `import_file_to_store` |
| `sonicfacet.identity` | `normalize_name`, `resolve_identities` |
| `sonicfacet.analytics` | `build_profile`, `build_insights` |
| `sonicfacet.feedback` | `create_override` |
| `sonicfacet.storage` | `SqliteStore`, `connect`, `migrate`, store protocols |
| `sonicfacet.export` | `build_export`, `export_to_file`, `restore_from_file`, export models |
| `sonicfacet.errors` | `SonicFacetError` hierarchy: `ValidationError`, `SourceFormatError`, `IdentityResolutionError`, `StorageError`, `MigrationError` |
| `sonicfacet.config` | `default_data_dir`, `default_database_path` |

`sonicfacet` is importable as a package, and `python -m sonicfacet` runs the same CLI entry point. SDK operations not exposed by the CLI are tracked as gaps; currently the CLI covers import, profile, insights, override add/list/remove, export and restore.

## Known limitations (v0.1)

- The profile is a transparent evidence-count baseline, not a learned or calibrated preference model; no acoustic, genre, emotional or style inference exists.
- Time windows are fixed at all-time, 90 days and 1 year, anchored to the newest event; day boundaries are UTC.
- Identity resolution uses valid MBIDs and normalized-name grouping only. Conflicting MBIDs are flagged ambiguous; missing MBIDs remain unresolved; no fuzzy matching or catalog lookup is performed.
- Only the three local file adapters exist. No network access, streaming provider integration, ListenBrainz adapter or catalog enrichment is implemented.
- Last.fm recent-tracks CSV support is experimental while terms review is pending; use it only with your own authorized export in private local storage.
- Recommendation, similarity, timeline/discovery, REST API, TypeScript SDK and reference application are not part of v0.1.
- There is no deletion command yet; export contains all locally stored data and should be protected like the database itself.

## Development checks

```sh
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
```

Release checks and privacy review are listed in [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md).
