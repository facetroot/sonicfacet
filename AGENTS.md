# AGENTS.md — SonicFacet

These instructions apply to the entire SonicFacet repository unless a more specific AGENTS.md applies. SonicFacet is an independent open-source project under the FacetRoot organization.

## Project intent and current stage

SonicFacet is a local-first, platform-independent engine for understanding, representing, and evolving musical taste. It is not a streaming service, an audio player, or a personality test.

The project is in Foundation / technical discovery. The first developer preview (v0.1, Understand) is a Python Core SDK, CLI, and documentation for a traceable taste profile (Music DNA) and Music Insights. Recommendation ranking, Similar to This, the public API, TypeScript SDK, and reference application follow later milestones. Do not present planned features, package installation commands, integrations, benchmark results, or public endpoints as implemented.

Start by reading README.md, ROADMAP.md, and the relevant documents in docs/. Approved decisions are recorded in docs/adr/. Distinguish confirmed decisions from hypotheses and technical candidates. The private discovery, if available in .local/, is context only and must never be published.

## Working with the maintainer

- Discuss major choices, trade-offs, risks, and missing evidence before implementation. Ask for approval before changing roadmap scope, architecture, public interfaces, data permissions, licensing, or governance.
- Do not start production implementation until the maintainer explicitly approves the implementation phase. Small research artifacts or experimental plans may be proposed without claiming a working feature.
- Work incrementally; prefer a small vertical slice over speculative abstractions. Avoid drive-by changes.
- Inspect current files and Git status before editing. Preserve unrelated changes; do not rewrite history, force-push, commit, publish, release, create resources, or deploy without explicit authorization.
- Never expose credentials, private data or provider tokens; report deviations and unverified assumptions honestly.

## Architecture and technology

- Python Core and future Python API; TypeScript reference application. Core must not depend on UI, web frameworks, network, mandatory cloud services, external AI, or a particular streaming service.
- CLI and future API share Core behavior through explicit interfaces. Use modular boundaries for ingestion, identity, catalog metadata, profile, insights, feedback, evaluation, and later discovery/similarity/timeline.
- Prefer deterministic and explainable baselines first. Add embeddings, collaborative models or LLMs only after permitted data, benchmark evidence and architectural review. LLMs must be optional and replaceable; no external processing of private feedback without explicit opt-in.
- SQLite, FastAPI, React, vector databases and specific dependencies are candidates, not settled requirements. Record important decisions in ADRs; avoid microservices, mandatory GPU and unnecessary infrastructure.
- Reuse existing open-source components where appropriate, review maintenance, security and compatibility, and document licenses.

## Data, consent and music rights

- Respect source-specific terms, copyright, user authorization, privacy and redistribution restrictions. Apache-2.0 applies to project code, not automatically to API content, data, recordings, or model weights.
- Review current official terms before adding an adapter; record field provenance, purpose, access basis, license, retention, attribution and permitted redistribution in docs/DATA_SOURCES.md. Restrict unknown uses until reviewed.
- CSV/JSON, ListenBrainz, MusicBrainz, Last.fm, Apple Music and Spotify are investigation candidates, not supported integrations. Spotify ML/AI restrictions and Last.fm research/commercial terms require particular review. Never bypass API access restrictions or fetch protected recordings.
- Use synthetic fixtures by default; do not commit real listening histories, personal diary entries, credentials, protected audio, proprietary catalog dumps, or identifying feedback. Keep private pilot material in ignored local storage. No telemetry by default; explicit consent for external access or sharing.
- Preserve source provenance, timestamps and identity uncertainty. Distinguish recordings/versions; deduplicate cautiously; imports should be idempotent and report invalid or unresolved records.
- Separate observation, inference and explicit declaration; never silently overwrite corrections. Unknown is not dislike; a listen is not endorsement. Record evidence, confidence, time window and algorithm version. Do not infer personal emotions or acoustic properties without evidence.

## Engineering quality and testing

- When implementation is approved: keep interfaces typed, modular, simple, testable, and documented. Select supported runtime versions and tooling via ADR instead of inventing standards now.
- Favor small pure domain functions, dependency injection at external boundaries, bounded input parsing, safe serialization and explicit errors. Prevent credentials in logs, exports and exceptions.
- Add deterministic unit, integration and contract tests appropriate to changes. Test identity ambiguities, duplicate imports, missing values, user overrides, reproducibility, migration and export/re-import fidelity. Never use live protected or personal data as test fixtures.
- Evaluate profile quality against simple summaries; later benchmark recommendations against documented baselines, use temporal splits without leakage, and distinguish relevance, novelty, diversity, uncertainty and explanation fidelity. Report limitations and coverage; do not invent metrics or passing tests.
- Run the available tests/lint/type checks for modified behavior and report actual results; if no tooling exists, say so. Do not add infrastructure or dependencies merely to satisfy a premature convention.

## Documentation and open-source collaboration

- Public documentation, issues, ADRs, comments and identifiers should be in English. User-facing collaboration can follow the maintainer's language.
- Keep README and roadmap accurate; document changes to contracts, examples, limitations and compatibility. Use relative links where possible.
- Follow CONTRIBUTING.md, CODE_OF_CONDUCT.md and SECURITY.md. Treat potential vulnerabilities privately; do not publish exploitation details or user data.
- Use Apache License 2.0 for project code. Validate dependencies and attribution/NOTICE obligations separately. Do not impose a CLA/DCO or governance policy unless explicitly agreed by the maintainer.
- Domain registration is deferred. Never purchase domains, reserve package names, or claim legal trademark clearance without approval and verified information.

## Definition of done for each task

1. The requested scope is implemented or documented without unrelated changes.
2. Relevant decisions, data permissions and privacy considerations are addressed.
3. Changes and verification are summarized honestly, with tests or checks actually run.
4. Outstanding unknowns and follow-up decisions are recorded, not silently assumed.
5. Private material remains outside tracked files and no external side effects occur without authorization.
