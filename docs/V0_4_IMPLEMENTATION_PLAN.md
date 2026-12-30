# v0.4 Implementation Plan — Connect: local REST API and TypeScript SDK (draft for discussion)

- Status: **scope approved by maintainer 2026-12-30 with recommended defaults: FastAPI + Uvicorn optional API extra, loopback default plus bearer-token opt-in for non-loopback, no unreviewed live adapters, ESM TypeScript SDK in `packages/sdk`, version `0.4.0.dev0`; S25–S31 implemented in working tree, awaiting review/commit.**
- Date: 2026-12-30
- Scope: v0.4 Connect, delivered as **A. local REST API over Core**, **B. TypeScript SDK**, **C. security/deployment and adapter/license gates**.
- Related: [ROADMAP.md](../ROADMAP.md), [v0.3 plan](V0_3_IMPLEMENTATION_PLAN.md), [ARCHITECTURE.md](ARCHITECTURE.md), [DATA_SOURCES.md](DATA_SOURCES.md), ADRs [0001](adr/0001-foundation.md)–[0010](adr/0010-v0.3-prospective-regression.md).

## Goal

Expose SonicFacet's Core SDK through a local, self-hosted HTTP API with a versioned contract and a typed TypeScript client, without making the Core depend on a web framework, without enabling unreviewed providers, and without weakening local-first privacy.

## Non-goals for v0.4

- No hosted/cloud service, multi-tenant auth, public internet exposure by default, telemetry, or mandatory network.
- No audio playback/fetching, streaming integration, LLM or embedding services.
- No live Last.fm/Spotify/Apple Music/ListenBrainz/catalog adapter before terms/schema/permission review.
- No full consumer UI (that is v0.5); v0.4 only provides API, SDK and minimal API docs/examples.
- No stable public contract guarantee yet; v0.4 stays a development preview.

## Workstream A — local REST API over Core

### Proposed stack and boundaries

- Keep Core free of web frameworks. Add the API as an optional adapter package/module (for example `sonicfacet.api`) with optional dependencies (proposed FastAPI + Uvicorn; OpenAPI generated from Pydantic models). CLI may expose a thin `serve` entry point if approved.
- API calls the same Core SDK functions as the CLI; no domain logic duplicated in routes. SQLite store is configured by explicit `--db`/env path; no implicit remote database.
- Versioned prefix `/api/v1`; OpenAPI document exported to the repository as a contract artifact for client generation/review.
- Bounded uploads/JSON bodies and value-free errors mapped consistently to HTTP statuses (400/413/422/404/409/503 style mapping to be approved in an ADR); no secrets/raw personal payloads in logs.

### Candidate endpoints (mapped to existing Core operations)

- `GET /api/v1/health`, `GET /api/v1/version`
- `POST /api/v1/imports` (upload file + `source`; returns import report)
- `POST /api/v1/metadata/enrich` (upload local manual metadata JSON)
- `GET /api/v1/profile`, `GET /api/v1/insights`, `GET /api/v1/timeline` (optional context selector)
- `GET/POST/DELETE /api/v1/overrides`, `GET/POST/DELETE /api/v1/contexts`, `GET/POST/DELETE /api/v1/feedback` (soft retract semantics)
- `POST /api/v1/discovery/discover`, `POST /api/v1/discovery/similar`, `POST /api/v1/evaluation/labels` or catalog-upload helpers
- `GET/POST/DELETE /api/v1/prospective/...`, `GET /api/v1/prospective/report`
- `POST /api/v1/export`, `POST /api/v1/restore` (bounded, atomic, owner-only temp handling)
- `POST /api/v1/regress` (compare two configured stores or uploaded profiles; exact contract in AP ADR)

## Workstream B — TypeScript SDK

- Typed fetch client in `packages/sdk` (or approved path) matching the OpenAPI contract; no runtime dependency beyond standard `fetch`.
- Public client exposes typed methods for every v0.4 endpoint plus explicit error shapes; no hidden retry/telemetry; user controls base URL/token if any.
- Build/typecheck with TypeScript; contract tests against OpenAPI/fixtures, and optional integration test against a locally started API using synthetic data.
- Package name/version alignment documented; npm publication is a later explicit gate (not in v0.4 unless approved).

## Workstream C — security, deployment and adapter gates

- Bind to loopback (`127.0.0.1`/`::1`) by default. Non-loopback binding requires explicit opt-in and (recommended) a bearer token configured outside logs/exports; CORS restricted to the local reference-app origin or explicit config.
- No credentials or personal data in logs/errors/OpenAPI examples; synthetic fixtures only in tests/examples.
- Rate/size bounds on uploads and JSON; safe temp files for export; no path traversal or arbitrary server-side path reads.
- Additional listening/metadata adapters remain behind the existing source/terms/license review. v0.4 may document adapter contracts and safe local fixture adapters; live providers are not enabled without a separate approved ADR/data-source record.
- Update CONTRIBUTING/SECURITY/deployment docs, release checklist, CI workflow with API tests (when CI recovers).

## Proposed slices

| Slice | Deliverable | Exit check |
|---|---|---|
| S25 | ADR(s): API stack, HTTP contract/error mapping, local security/auth, TS SDK packaging, adapter gate | Maintainer approval of open questions |
| S26 | FastAPI app skeleton, health/version, store lifecycle, OpenAPI export, error mapping | API tests with synthetic store; OpenAPI artifact generated |
| S27 | Core endpoints: import/enrich/profile/insights/timeline | Contract/integration tests match CLI/Core outputs |
| S28 | Declarations/contexts/feedback and discovery/prospective endpoints | Retraction/context/opt-in semantics preserved through HTTP |
| S29 | Export/restore/regress endpoints + upload/security limits | Bounded, idempotent, atomic behavior verified; no personal data leaks |
| S30 | TypeScript SDK implementation + typecheck/contract tests | SDK covers endpoints; tests pass offline |
| S31 | Deployment/security docs, CI updates, v0.4 release checks | All checks pass; limitations documented |

## Open questions for maintainer decision

1. API stack: FastAPI + Uvicorn optional group (recommended for OpenAPI/validation) vs stdlib-only implementation.
2. Local security: loopback-only default + explicit opt-in token for non-loopback (recommended) vs no token support at all.
3. New adapters in v0.4: defer all live/unreviewed providers (recommended; keep local fixtures/contracts) vs pick one source for a terms review now.
4. TypeScript SDK path/package layout (`packages/sdk` proposed) and whether it is ESM-only.
5. Versioning: `0.4.0.dev0`.
