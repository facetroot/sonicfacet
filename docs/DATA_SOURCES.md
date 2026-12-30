# Data sources and permitted use

Status: local file adapters are implemented for listening history (canonical JSON, generic CSV and an experimental Last.fm recent-tracks CSV adapter) and for v0.2 local metadata enrichment (`manual_json`, explicit user-supplied declarations with source and license/terms reference). No network integration, provider catalog enrichment or live discovery catalog is implemented; ListenBrainz, MusicBrainz and the remaining sources stay investigation candidates until reviewed.

The Last.fm adapter is included for private, authorized personal use only while its terms review remains pending; no personal export is committed to the repository.

v0.2 discovery reads a local candidate catalog file carrying catalog-level `source` and `license` fields. Synthetic/local catalogs are for contracts, examples and offline evaluation only; a live catalog requires a separate license and field-provenance review before use. No relevance labels may be inferred from listens or committed as personal data.

Code licensing, provider terms, dataset licensing, model licensing, copyright, privacy, and redistribution are separate concerns. Apache-2.0 does not override third-party terms.

| Source | Candidate use | Required gate |
|---|---|---|
| CSV / JSON | Universal import | Verify formats on authorized samples and document provenance |
| ListenBrainz | Initial history integration candidate | Confirm permissions, dump/API schema, field licenses and coverage |
| MusicBrainz | Identity and enrichment | Prefer CC0 core data; supplemental data has different conditions |
| Last.fm | History and related metadata | Review terms; contact provider before commercial/research use as requested by its documentation |
| Apple Music | Personal exports and MusicKit | Verify actual export fields, scope, purpose, credentials and retention constraints |
| Spotify | Potential integration | Restrictions on ML/AI ingestion; no presumed right to train or use API content; assess personal exports separately |
| AcousticBrainz | Historical acoustic attributes | CC0 historical records; collection ended in 2022; measure coverage before relying on features |

A candidate source is not a release commitment. Check current terms before implementing or redistributing any field. For each field, record source, allowed purpose, access basis, license, attribution, cache/retention restrictions, redistribution status, review date and evidence link. Block unknown or disallowed uses.

## Identity and quality

Preserve original source IDs and timestamps; normalize time zones consistently. Use recording identifiers such as MBID and ISRC when available; match with evidence and confidence. Distinguish recordings, versions, releases and artists; report ambiguous matches. Avoid collapsing legitimate repeated listens when deduplicating across sources. Make imports repeatable and report unresolved, malformed or missing data.

History is not a discovery catalog. Candidate retrieval needs a separately verified catalog and permission to use its relations/features. Measure coverage by source, region, era and attribute, including underrepresented recordings.

Never fetch protected recordings for analysis. Only use user-provided authorized material if audio analysis is later approved. Use synthetic data in public examples, tests and reports. Do not publish personal histories or feedback texts. Publicly accessible listening data can still implicate privacy.

## Last.fm recent-tracks CSV — preliminary format notes

Status: experimental local adapter implemented in v0.1 (`lastfm_csv`) behind the adapter port; Last.fm integration is not declared supported. These are format observations from one authorized private sample, not a license grant. Personal exports stay private and must never be used as public fixtures. Last.fm terms of service review and the data-use gate remain pending before any public release or redistribution.

- Columns: 8 — `uts`, `utc_time`, `artist`, `artist_mbid`, `album`, `album_mbid`, `track`, `track_mbid`.
- `uts` is epoch seconds in UTC; `utc_time` is minute-truncated.
- Timestamps are monotonic descending. No event ID column exists.
- Exact duplicate rows are possible, and many events may share the same `uts` (minute granularity or batching).
- Sentinel or otherwise invalid timestamps may occur.
- MBID fields are optional and may be empty or missing. A given artist + track may carry multiple distinct track MBIDs.
- Artist names show case and spacing variants.
- No duration, source, timezone, or export metadata columns are present.

## v0.2 metadata and catalog gates

- **Manual metadata (`manual_json`)**: explicit user-provided file; every record inherits root `source`, `license`/terms reference, `retrieved_at` and optional provenance note. Stored locally, included in private export/restore, matched fail-closed; no network. Users are responsible for having the right to use any file they supply.
- **Live metadata providers**: disabled until the exact fields, permissions, attribution, retention and redistribution conditions are recorded in this document (for example MusicBrainz or Last.fm tags/similar artists; Last.fm terms review remains pending).
- **Candidate catalogs**: local versioned JSON with catalog-level source/license; synthetic fixtures do not imply permission to use any real catalog. Candidate audio is never fetched.

## Primary references (reviewed during discovery, 2026-12-29)

- [MusicBrainz data license](https://musicbrainz.org/doc/About/Data_License)
- [ListenBrainz data dumps](https://listenbrainz.readthedocs.io/en/latest/users/listenbrainz-dumps.html)
- [Last.fm API](https://www.last.fm/api) and [terms](https://www.last.fm/api/tos)
- [Apple MusicKit](https://developer.apple.com/musickit/)
- [Spotify Developer Policy](https://developer.spotify.com/policy)
- [AcousticBrainz](https://acousticbrainz.org/)

No production access, real export validation, or legally conclusive source audit has been completed.
