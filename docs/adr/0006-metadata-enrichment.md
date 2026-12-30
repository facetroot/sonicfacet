# ADR 0006 — Authorized metadata enrichment and provenance

- Status: accepted (approved as part of the v0.2 implementation plan, 2026-12-30)
- Date: 2026-12-30

## Context

Workstream B allows genre/style/release-year metadata to enter the profile only when an authorized source supplies it with provenance. Last.fm terms review is pending; MusicBrainz fields and other catalogs require their own review. Network access must remain optional and disabled by default.

## Decision

- Implement a local, file-based **manual metadata provider** first (`manual_json`, schema version `1`). Users supply explicit records with source, license/terms reference, retrieval timestamp, optional note and entity fields (`artist` or `track`, names, optional MBIDs, genres, styles, release year). Optional live providers stay gated on source/terms review and explicit opt-in; no network adapter is enabled by this ADR.
- Validate metadata files with bounded parsing (64 MiB / 100,000 records). Invalid root/schema/encoding fails the file (`SourceFormatError`); invalid records are reported as value-free issues and skipped; duplicates within a file are reported.
- Persist metadata records locally behind a storage port with normalization for matching only. Private export schema `2` includes metadata records with provenance and restore preserves them idempotently.
- Match metadata to included events fail-closed: ambiguous event identities are skipped; a record that specifies an MBID requires the matching MBID rather than falling back to name-only matching; otherwise explicit normalized names are used. Multiple matching records contribute unique values per event so plays are not double counted by duplicate records.
- Metadata coverage and `MetadataSignal` aggregations are separate from observation counts and clearly versioned (`profile-metadata-v1`). Unmatched or unsupported values remain unknown; no genre/style/emotion inference from names or missing data.

## Alternatives

- Enable MusicBrainz or Last.fm network lookups now: rejected until their field/terms permissions are reviewed and recorded in [DATA_SOURCES.md](../DATA_SOURCES.md).
- Infer genre from artist/track names or external LLM calls: rejected due to missing provenance, quality and privacy risks.
- Store metadata only in memory: rejected because profile generation, export/restore and audits need reproducible provenance.
- Silently overwrite conflicting metadata: rejected; records are explicit inputs and provenance is retained.

## Consequences

Users can enrich profiles offline with declared metadata while external providers remain future gates. Coverage and ambiguity are visible; absent or conflicting metadata cannot silently inflate the profile.
