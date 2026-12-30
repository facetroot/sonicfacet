# Release checklist (v0.1 and v0.2)

Status: working checklist for developer previews. A checked item must be verified on the exact revision being released; do not publish, tag, register a package name or push release artifacts without explicit maintainer approval. For v0.2, additionally verify the metadata provenance/catalog license gates and discovery/evaluation limitations described in [ADR 0006](adr/0006-metadata-enrichment.md) and [ADR 0007](adr/0007-discovery-evaluation.md). For v0.3, also verify timeline/lifecycle caveats, explicit declaration/context privacy, opt-in local prospective feedback and regression checks from [ADR 0008](adr/0008-v0.3-timeline-lifecycle.md)–[ADR 0010](adr/0010-v0.3-prospective-regression.md). For v0.4, verify API contract/OpenAPI, loopback/token security, bounded uploads, error mapping and TypeScript SDK build/tests from [ADR 0011](adr/0011-v0.4-api-sdk.md). For v0.5, verify reference-app build/typecheck/tests, local-only network behavior (no external fonts/CDNs/telemetry), synthetic demo fixtures, privacy warnings and honest limitations from [ADR 0012](adr/0012-v0.5-reference-app.md).

## Scope and acceptance

- [ ] Deliverables are the Python Core SDK, CLI and docs for profile + insights + overrides + private export/restore; no recommendation, API, TypeScript or UI claims.
- [ ] README and docs distinguish implemented v0.1 behavior from planned milestones.
- [ ] Known limitations in [USAGE.md](USAGE.md) and algorithm/schema versions are accurate.
- [ ] Last.fm adapter is still labeled experimental with terms review pending; no real personal data is present in tracked files.
- [ ] ADRs and implementation plan reflect accepted decisions and actual implementation.

## Reproducible install

Run from a clean clone on Python 3.12/3.13/3.14 with `uv`:

```sh
uv sync --frozen
uv run sonicfacet --version
bash examples/cli_quickstart.sh
uv run python examples/sdk_quickstart.py
```

- [ ] `uv sync --frozen` succeeds without modifying `uv.lock`.
- [ ] `sonicfacet --version` reports the intended version.
- [ ] Synthetic examples run: v0.1 import/profile/insight/export/restore, v0.2 enrich/profile/insights/discover/similar/evaluate and v0.3 timeline/context/feedback/prospective/regress.
- [ ] Default database path and `--db` override behave as documented.
- [ ] v0.2 metadata provider is local/opt-in only and no unreviewed live provider or catalog is enabled.
- [ ] v0.3 notes/prospective feedback stay local-only; no automatic note interpretation, telemetry or background capture; contexts never reclassify raw events.
- [ ] v0.4 API binds loopback by default; non-loopback requires explicit opt-in + environment bearer token; upload bounds/error mapping and TS SDK build/tests pass.
- [ ] v0.5 app builds/typechecks/tests with npm; no external network requests/telemetry; synthetic demo fixtures only; export/notes/privacy warnings visible; manual walkthrough notes and limitations documented (no claim of diverse-user validation).

## Quality gates

```sh
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
```

- [ ] Format, lint and strict type checks pass.
- [ ] Full test suite passes; count reported honestly.
- [ ] Tests cover import validation/idempotency, identity ambiguity, profile determinism and richer windows/diversity/recurrence, insights evidence/caveats, metadata provenance/fail-closed matching, discovery/similarity/exclusions/evaluation, override semantics, migrations, export/restore (including metadata and legacy schema) and CLI exit codes.
- [ ] Round-trip test with private data (if performed) stays outside tracked files and is reported separately.

## Privacy and security review

- [ ] `git status` and `git ls-files` show no `.local/`, `.env*`, `*.db`, private exports, personal histories or credentials.
- [ ] Examples, tests and docs use synthetic fixtures only; candidate catalogs and metadata fixtures carry explicit synthetic source/license provenance.
- [ ] Export files are created with owner-only permissions (`0600`); error messages and reports contain no secrets or raw personal payloads.
- [ ] Metadata/catalog permission gates are accurate: `manual_json` and local catalogs only; MusicBrainz/Last.fm/live catalog integrations remain unimplemented or unenabled pending review.
- [ ] No network calls, telemetry, external AI, GPU or paid service are required.
- [ ] License headers/metadata, `LICENSE`, third-party dependency licenses and source terms (especially Last.fm) are reviewed before publication.

## Publication gate (requires explicit approval)

- [ ] Version number finalized (`pyproject.toml`, `__version__`, changelog if added).
- [ ] Build artifact verified (for example `uv build`) and wheel installed in a clean environment.
- [ ] Tag, release notes, package publication and any announcement approved by the maintainer.
- [ ] No domain, package name or trademark claim is made without verified clearance.
