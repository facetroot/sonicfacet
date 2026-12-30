# ADR 0003 — Runtime, packaging and developer tooling (proposal)

- Status: accepted (approved by maintainer 2026-12-30)
- Date: 2026-12-30

## Context

[ARCHITECTURE.md](../ARCHITECTURE.md) leaves supported Python versions, packaging, CLI tooling and dependency constraints open. The v0.1 developer preview is a Python Core SDK, CLI and documentation, and must be installable reproducibly without mandatory cloud services or external AI. Concrete code must not start before the implementation plan is approved.

## Decision

- **Runtime:** CPython 3.12 or newer; supported and tested on 3.12, 3.13 and 3.14. Python 3.11 and earlier are not supported.
- **Packaging:** `pyproject.toml` (PEP 621 metadata), `hatchling` build backend, `src/` layout, distribution and import package name `sonicfacet`, console script `sonicfacet`.
- **Environment and locks:** `uv` for local environments and lockfile (`uv.lock`); the package remains installable with standard PEP 517 tooling.
- **CLI baseline:** standard-library `argparse`, as a thin adapter over Core interfaces with no extra runtime dependency. Revisit only if UX needs justify a framework.
- **Developer tooling:** `ruff` for lint and format, `pytest` for tests, `mypy` for static typing. Tool configuration lives in `pyproject.toml`; dev dependencies are optional groups, not runtime requirements.
- **Dependency policy:** minimal runtime dependencies; stdlib-first. Any added runtime dependency must be justified, actively maintained, license-reviewed and compatible with Apache-2.0. Network access stays opt-in through explicit adapters.
- **Versioning:** SemVer for package releases; serialized schema versions are versioned independently (see [ADR 0002](0002-event-schema.md)).

## Alternatives

- Support Python 3.10/3.11: broader reach, but older typing features and more matrix maintenance for limited benefit.
- Flat package layout: simpler, but `src/` layout prevents accidental imports of the working tree and is the ecosystem default.
- `setuptools`: universal, but more configuration; `hatchling` covers PEP 621 with less overhead.
- `poetry`/`pdm` instead of `uv`: viable, but `uv` is already available in the maintainer environment and gives deterministic locks.
- `click`/`typer` for CLI: better ergonomics, but adds a runtime dependency before the CLI surface is proven.

## Consequences

The first implementation slice gets a reproducible install, typed code and one test runner. The concrete package name on PyPI and CLI command surface remain provisional until publishable and validated. CI configuration, release workflow and documentation site are out of scope for this ADR. Schema validation, storage, migrations and error contracts are addressed in [ADR 0004](0004-validation-storage-errors.md).
