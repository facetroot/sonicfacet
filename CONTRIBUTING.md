# Contributing

SonicFacet is in the foundation stage. Contributions to documentation, architecture, data licensing analysis, reproducible evaluation and design feedback are welcome once the repository is published.

1. Start a focused issue or discussion for a material proposal; explain the problem, alternatives, scope, and implications.
2. Keep pull requests small, linked to relevant decisions, and clear about implemented versus planned behavior.
3. Proposed public interfaces, privacy-sensitive changes, dependency choices and data sources need review and an ADR or RFC when appropriate.
4. Use synthetic fixtures or explicitly authorized non-personal material. Never submit private histories, keys, tokens, proprietary catalog dumps, protected recordings, or personal feedback texts.
5. Document third-party license, attribution and permitted purpose; do not add data or model weights without review.
6. Follow the code of conduct. Do not report vulnerabilities publicly.

The v0.1 tooling is recorded in [ADR 0003](docs/adr/0003-runtime-packaging-tooling.md): Python 3.12+, `uv`, `ruff`, `mypy` (strict) and `pytest`. Use synthetic fixtures only. Run the checks from the repository root:

```sh
uv sync --frozen
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
```

The local API dependencies are an optional extra (`uv sync --frozen --extra api`); development installs include them by default. The TypeScript SDK checks are run from `packages/sdk` with npm:

```sh
cd packages/sdk
npm install
npm run typecheck
npm run build
npm test
```

The reference app checks are run from `apps/web`:

```sh
cd apps/web
npm install
npm run typecheck
npm run build
npm test
```

For a local walkthrough, start the API (`uv run sonicfacet serve --host 127.0.0.1 --port 8000 --db .local/demo.db`) and run `npm run dev` in `apps/web` (Vite proxies `/api` to the local API).

See [docs/USAGE.md](docs/USAGE.md) for behavior and limitations and [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md) for release verification. CI configuration is not yet defined. Contributions are intended to use the repository's Apache-2.0 license; confirm any third-party rights and contribution terms before submitting. No CLA or DCO is assumed at this stage.

Maintainer-led review is the initial proposed governance model. Do not treat a roadmap issue as an implementation commitment.
