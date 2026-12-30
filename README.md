# SonicFacet

> Your music taste. Your data. Your discovery.

An open-source, platform-independent engine for understanding, representing, and evolving musical taste.

Music taste is more than a list of favorite genres and artists. SonicFacet aims to transform listening history, explicit preferences, and feedback into a portable, inspectable, and evolving taste profile that applications can use to create meaningful musical experiences.

## What SonicFacet is

- **Understand:** build a multidimensional taste profile and derive understandable insights.
- **Discover:** explore relevant new music through explainable, adjustable recommendations.
- **Evolve:** distinguish enduring preferences from temporary phases, and learn from corrections over time.

SonicFacet is not a streaming service, an audio player, or a personality test. It runs locally, without mandatory cloud services or generative AI.

## Project status

**v0.5.0.dev0 in development in the repository** (v0.1.0rc1 and v0.2–v0.4 development revisions are not published yet). The implemented scope is a Python Core SDK, a thin `sonicfacet` CLI, a local optional REST API, a private TypeScript SDK, a React + TypeScript reference application and documentation for:

- idempotent local imports from canonical JSON, generic CSV and an experimental Last.fm recent-tracks CSV adapter;
- a deterministic, traceable baseline taste profile (`profile-baseline-v4`) with all-time, 90-day, 1-year and previous-period windows anchored to the newest event, diversity and recurrence summaries;
- evidence-based insights with caveats (`insights-baseline-v3`);
- local opt-in metadata enrichment (`manual_json`) with explicit source, license/terms provenance and fail-closed matching;
- explainable discovery/similarity baselines over local permitted candidate catalogs and an offline evaluation harness against a popularity baseline;
- explicit user overrides (affinity or exclusion) with soft retraction and optional explicit contexts;
- a derived anchored timeline (`timeline-baseline-v1`) with observable lifecycle labels (emerging, recurring, long-running, temporary, dormant);
- structured qualitative feedback (`preference_shift`, `revisit`, `avoid`, `note_tag`), optional local-only uninterpreted notes, explicit contexts, opt-in local discovery exposure/prospective feedback and deterministic regression comparison;
- versioned private JSON export (schema `3`, backward-compatible restore for schemas `1`/`2`) and idempotent restore;
- a local-loopback REST API (`/api/v1`, optional `api` extra) and typed ESM TypeScript SDK in `packages/sdk`;
- a local-first React + TypeScript reference application in `apps/web` covering import, profile, insights, timeline, corrections/contexts, discovery/prospective feedback, export/restore/regression and privacy/version views.

The package is not published to PyPI yet. Recommendations remain transparent baselines without live catalog integration; live metadata/catalog providers require terms/license review. The reference app is a localhost developer preview, not a hosted service; diverse-user usability validation remains future work. See [ROADMAP.md](ROADMAP.md), the [v0.1 plan](docs/IMPLEMENTATION_PLAN.md), [v0.2](docs/V0_2_IMPLEMENTATION_PLAN.md), [v0.3](docs/V0_3_IMPLEMENTATION_PLAN.md), [v0.4](docs/V0_4_IMPLEMENTATION_PLAN.md) and [v0.5](docs/V0_5_IMPLEMENTATION_PLAN.md) plans.

## Quickstart

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/). From the repository root:

```sh
uv sync --frozen
uv run sonicfacet --version
bash examples/cli_quickstart.sh
uv run python examples/sdk_quickstart.py
bash examples/v0_2_quickstart.sh
bash examples/v0_3_quickstart.sh
```

Local API (optional `api` extra, loopback by default; `SONICFACET_API_TOKEN` required for non-loopback):

```sh
uv sync --frozen --extra api
uv run sonicfacet serve --host 127.0.0.1 --port 8000 --db .local/demo.db
# API docs: http://127.0.0.1:8000/docs
```

TypeScript SDK:

```sh
cd packages/sdk
npm install
npm run build
```

Reference application (with the API running on loopback):

```sh
uv run sonicfacet serve --host 127.0.0.1 --port 8000 --db .local/demo.db
cd apps/web
npm install
npm run dev   # http://127.0.0.1:5173, proxies /api to 127.0.0.1:8000
```

The examples use synthetic fixtures only and write to temporary directories. Full command, adapter, metadata, discovery, evaluation, timeline, feedback, contexts, API, SDK, app and limitation details are in [docs/USAGE.md](docs/USAGE.md). Release verification steps are in [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md).

## Principles

- Users own and control their profiles and listening data.
- Observations, inferences, and explicit user corrections remain distinguishable.
- Evidence and uncertainty are surfaced rather than hidden.
- Missing information is unknown, not a negative preference.
- Streaming providers and AI models are optional dependencies, not the foundation.
- Code, data, APIs, and model licenses are evaluated separately.
- Personal data stays private by default.

## Documentation

- [Usage guide](docs/USAGE.md)
- [Product discovery](docs/PRODUCT_DISCOVERY.md)
- [Taste profile specification](docs/TASTE_PROFILE.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Data sources and permissions](docs/DATA_SOURCES.md)
- [Discovery and recommendation strategy](docs/RECOMMENDATION_ENGINE.md)
- [Evaluation](docs/EVALUATION.md)
- [v0.1 implementation plan](docs/IMPLEMENTATION_PLAN.md)
- [v0.2 implementation plan](docs/V0_2_IMPLEMENTATION_PLAN.md)
- [v0.3 implementation plan](docs/V0_3_IMPLEMENTATION_PLAN.md)
- [v0.4 implementation plan](docs/V0_4_IMPLEMENTATION_PLAN.md)
- [v0.5 implementation plan](docs/V0_5_IMPLEMENTATION_PLAN.md)
- [Roadmap and release gates](ROADMAP.md)
- [OpenAPI contract](docs/openapi.json)
- [Release checklist](docs/RELEASE_CHECKLIST.md)
- Architecture decisions: [0001](docs/adr/0001-foundation.md), [0002](docs/adr/0002-event-schema.md), [0003](docs/adr/0003-runtime-packaging-tooling.md), [0004](docs/adr/0004-validation-storage-errors.md), [0005](docs/adr/0005-v0.2-analysis.md), [0006](docs/adr/0006-metadata-enrichment.md), [0007](docs/adr/0007-discovery-evaluation.md), [0008](docs/adr/0008-v0.3-timeline-lifecycle.md), [0009](docs/adr/0009-v0.3-feedback-contexts.md), [0010](docs/adr/0010-v0.3-prospective-regression.md), [0011](docs/adr/0011-v0.4-api-sdk.md), [0012](docs/adr/0012-v0.5-reference-app.md)

## Participation

SonicFacet is intended to be developed in public from its foundation. Read [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), and [SECURITY.md](SECURITY.md) before contributing. No personal listening histories, credentials, or copyrighted recordings should be attached to public issues or commits.

## License

The project code is distributed under the [Apache License 2.0](LICENSE). Third-party content, data, model weights, and services remain governed by their own terms and licenses. Do not assume that an openly licensed adapter grants permission to reuse its data.
