# Architecture

Status: architectural direction approved; v0.2 in development adds evidence-only richer profile/insights, opt-in local metadata enrichment with provenance, and transparent local-catalog discovery/similarity/evaluation baselines on top of the v0.1 Core SDK, CLI, SQLite store and versioned JSON export. Network providers, REST API, TypeScript SDK and reference application remain later milestones; see [USAGE.md](USAGE.md) for the implemented surface.

## Direction

Core + API + reference application. Python for Core and API; TypeScript for the reference application. The first release is the Core SDK + CLI, without a web service requirement.

## Logical flow

Authorized input -> ingestion -> normalization and identity -> catalog enrichment -> profile inference -> insights -> user correction -> new profile version.

Later: candidate retrieval -> filtering/ranking -> diversity re-ranking -> explanation -> feedback.

## Boundaries

| Module | Responsibility |
|---|---|
| ingestion | Parse, validate, normalize, report errors and import provenance |
| identity | Resolve recordings, releases and artists with uncertainty; avoid merging distinct versions |
| catalog | Retrieve and cache only permitted metadata and features |
| profile | Derive profile and apply explicit overrides through versioned rules |
| insights | Explain patterns and coverage using actual evidence |
| feedback | Model explicit feedback, corrections, exposure and revision |
| timeline | Evolve profile across time windows |
| discovery / similarity | Candidate generation, ranking and explainable similarity (later) |
| evaluation | Reproducible measurements, baselines and regression checks |

Use explicit ports for listening sources, catalog/feature providers, persistence, strategies and optional AI. Domain behavior should be independently testable without live providers. The CLI and API are adapters over the Core, not separate implementations.

Start as a modular monolith. SQLite is a persistence candidate; local files may suffice for early contracts. FastAPI/OpenAPI and React are candidates for later layers. PostgreSQL/pgvector, embeddings, cache systems, and external services require demonstrated need. No GPU, LLM, distributed system or streaming subscription is required for the first release.

Plugin interfaces should initially be explicit and trusted. Do not execute arbitrary third-party plugins from user-controlled configuration. Review dependency and data licenses.

## Security and reproducibility

Credentials stay outside profile exports and logs. Network access only when required for an authorized integration. No default telemetry. Validate untrusted input, use bounded parsing, isolate adapters and avoid unsafe serialization. Test deterministic behavior, contracts, normalization, migration, import idempotency and export round-trip with synthetic fixtures.

## Decisions recorded

Runtime, packaging and tooling are recorded in [ADR 0003](adr/0003-runtime-packaging-tooling.md); validation, storage, migrations and error contracts in [ADR 0004](adr/0004-validation-storage-errors.md). Stable public API contracts and publication/CI workflow remain open.
