# v0.1 release checklist

Status: working checklist for the v0.1 developer preview. A checked item must be verified on the exact revision being released; do not publish, tag, register a package name or push release artifacts without explicit maintainer approval.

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
- [ ] Both synthetic examples run and print import, profile, insight, export/restore results.
- [ ] Default database path and `--db` override behave as documented.

## Quality gates

```sh
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
```

- [ ] Format, lint and strict type checks pass.
- [ ] Full test suite passes; count reported honestly.
- [ ] Tests cover import validation/idempotency, identity ambiguity, profile determinism, insights evidence/caveats, override semantics, migrations, export/restore round-trip and CLI exit codes.
- [ ] Round-trip test with private data (if performed) stays outside tracked files and is reported separately.

## Privacy and security review

- [ ] `git status` and `git ls-files` show no `.local/`, `.env*`, `*.db`, private exports, personal histories or credentials.
- [ ] Examples, tests and docs use synthetic fixtures only.
- [ ] Export files are created with owner-only permissions (`0600`); error messages and reports contain no secrets or raw personal payloads.
- [ ] No network calls, telemetry, external AI, GPU or paid service are required.
- [ ] License headers/metadata, `LICENSE`, third-party dependency licenses and source terms (especially Last.fm) are reviewed before publication.

## Publication gate (requires explicit approval)

- [ ] Version number finalized (`pyproject.toml`, `__version__`, changelog if added).
- [ ] Build artifact verified (for example `uv build`) and wheel installed in a clean environment.
- [ ] Tag, release notes, package publication and any announcement approved by the maintainer.
- [ ] No domain, package name or trademark claim is made without verified clearance.
