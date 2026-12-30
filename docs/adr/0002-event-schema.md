# ADR 0002 — Minimum listening event schema and idempotent import (proposal)

- Status: accepted (approved by maintainer 2026-12-30)
- Date: 2026-12-30

## Context

The v0.1 (Understand) release needs a minimum normalized representation for imported listening events. Survey of the Last.fm recent-tracks CSV plus general CSV/JSON findings show that sources commonly provide no native event ID, timestamp granularity is ambiguous, identifiers such as MBIDs are optional, and artist/track names vary in case and spacing. See [DATA_SOURCES.md](../DATA_SOURCES.md) for the generic format observations.

[TASTE_PROFILE.md](../TASTE_PROFILE.md) separates observation from inference and explicit declaration: an imported listen is an observation, not endorsement, and missing information must be distinguished from negative preference. Repository constraints require preserving provenance, timestamps and identity uncertainty; careful deduplication; idempotent imports; and reporting of invalid or unresolved records. This proposal defines only a conceptual schema; concrete types and storage await later decisions.

## Decision

Define a conceptual, versioned minimum normalized `ListeningEvent` record with the fields below. The schema is a proposal and is not implemented.

| Candidate field | Purpose |
|---|---|
| Event identity / idempotency key | Deterministic composite hash from source, source identity, raw timestamp and stable normalized fields |
| Source name | Provenance of the adapter or source |
| Source event ID | Native identifier when the source provides one; absent otherwise |
| Raw timestamp | Original timestamp as provided, preserved verbatim for audit |
| Normalized UTC timestamp | Derived timestamp used for ordering and deduplication |
| Raw artist name | Source artist string, preserved verbatim |
| Raw track name | Source track string, preserved verbatim |
| Raw album name | Source album string, preserved verbatim (when provided) |
| Optional MBIDs | Artist, track and album identifiers when provided; never assumed present |
| Identity confidence / status | Resolved, ambiguous or unresolved, with reason where available |
| Import batch / provenance | Adapter version, import time and source file hash |

Fields for duration, context and timezone are reserved as unknown and are explicitly not invented; they may be added only when a source provides evidence.

Rules:

- Preserve raw values verbatim. Normalize names (case and whitespace) for matching only, never replacing raw values.
- Deduplicate within an import and across re-imports idempotently.
- Preserve legitimate repeated listens at different timestamps.
- Reject timestamps identified as sentinels or invalid; report them rather than silently dropping.
- Flag conflicting MBIDs for the same event or track as ambiguous instead of choosing silently.
- Never merge distinct recordings or versions.
- Treat missing information as unknown, not as negative preference or dislike.
- Version the event schema separately from profile algorithm versions.
- Never store secrets or personal narrative context in the event record.

## Alternatives

- Use source timestamp as unique key: rejected because many events may share a timestamp or have coarse granularity.
- Require MBIDs for every event: rejected because coverage is optional and incomplete.
- Keep raw values only with no normalization: rejected as insufficient for matching and profile computation.
- Full acoustic or feature schema now: rejected as premature before permitted data, evidence and architectural review.

## Consequences

Ingestion becomes bounded, auditable and repeatable; invalid records, duplicates and unresolved identities are reportable with coverage. Adapters must conform to an explicit contract. Schema validation approach, storage format and concrete Python types remain open decisions to be recorded in later ADRs. No code is implemented by this proposal.
