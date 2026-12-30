#!/usr/bin/env bash
# Run the v0.1 CLI flow with synthetic fixture data only.
# Usage (from the repository root): bash examples/cli_quickstart.sh

set -euo pipefail

if [[ -f pyproject.toml ]]; then
  SONICFACET=(uv run sonicfacet)
else
  SONICFACET=(sonicfacet)
fi

FIXTURE="examples/fixtures/synthetic_demo.json"
WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT
DB="$WORKDIR/demo.db"

"${SONICFACET[@]}" import "$FIXTURE" --source canonical_json --db "$DB"
"${SONICFACET[@]}" override add \
  --target artist --direction exclusion --artist "Second Demo Artist" --db "$DB"
"${SONICFACET[@]}" profile --db "$DB"
"${SONICFACET[@]}" insights --db "$DB"
"${SONICFACET[@]}" export "$WORKDIR/private-export.json" --db "$DB"
"${SONICFACET[@]}" restore "$WORKDIR/private-export.json" --db "$DB"
