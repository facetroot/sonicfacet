# ADR 0004 — Validation, storage, migrations and error contracts (proposal)

- Status: accepted (approved by maintainer 2026-12-30)
- Date: 2026-12-30

## Context

[ARCHITECTURE.md](../ARCHITECTURE.md) lists schema validation, storage format, migration mechanism and error contracts as decisions still needed. The minimum event schema in [ADR 0002](0002-event-schema.md) requires idempotent imports, preserved provenance, identity uncertainty, versioned exports and preservation of user corrections. Implementation has not started.

## Decision

- **Boundary validation:** `pydantic` v2 models validate untrusted input (import adapters, serialized profile/export files) at the boundary. Domain computations stay plain functions working on validated data. Serialized records carry an explicit `schema_version`; JSON Schema can be generated from the models for portability documentation.
- **Persistence:** SQLite via standard-library `sqlite3`, with no ORM. Foreign keys enabled, explicit transactions, WAL mode. A local database is the working store; profile snapshots, events, provenance and user overrides are persisted in normalized tables.
- **Portability:** full private export/import as JSON (optionally compressed), versioned independently of SQLite internals. Export must round-trip events, provenance, identity status, overrides and profile snapshots. Re-import is idempotent and never silently drops corrections.
- **Migrations:** forward-only, ordered SQL migrations tracked by `PRAGMA user_version`, applied in a transaction and failing safely. Downgrades are not supported; backward compatibility is provided through export/import. Migration failures are reported without mutating prior data.
- **Error contracts:** a small hierarchy rooted at `SonicFacetError`:
  - `ValidationError` for malformed or out-of-bounds input;
  - `SourceFormatError` for unsupported or unreadable source files;
  - `IdentityResolutionError` for ambiguous or conflicting identifiers;
  - `StorageError` for persistence failures;
  - `MigrationError` for failed schema migrations.
  Import operations return a structured report (accepted, rejected with reasons, duplicates skipped, unresolved identities, coverage) instead of only raising on the first bad row. Secrets and unnecessary personal identifiers never appear in exceptions, logs or exports.
- **CLI exit codes:** `0` success, `2` invalid input/validation, `3` import/source format errors, `4` storage/migration errors, `1` unexpected failure; error messages go to stderr, structured results to stdout.

## Alternatives

- `dataclasses` + hand-written validation: fewer dependencies, but more boundary code and weaker JSON Schema generation.
- Plain JSON files as primary store: simplest early, but weaker for idempotent imports, corrections, snapshots and transactional updates.
- ORM such as SQLAlchemy/Alembic: richer migrations, but heavier for a local single-user store and a small schema.
- Pydantic only inside Core: leaks validation concerns into domain logic and couples pure functions to the library.

## Consequences

The design stays local-first and inspectable, with SQLite as an implementation detail behind a repository port and JSON as the portable contract. Concrete table layout, database path/configuration precedence, performance limits and backup strategy remain for the implementation plan. No code is implemented by this proposal.
