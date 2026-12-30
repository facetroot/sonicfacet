#!/usr/bin/env bash
# Run the v0.2 profile, metadata, discovery, similarity and evaluation flows.
# Uses synthetic fixtures only and temporary local storage.
# Usage (from the repository root): bash examples/v0_2_quickstart.sh

set -euo pipefail

if [[ -f pyproject.toml ]]; then
  SONICFACET=(uv run sonicfacet)
else
  SONICFACET=(sonicfacet)
fi

PROFILE="examples/fixtures/synthetic_profile.json"
METADATA="examples/fixtures/synthetic_metadata.json"
CATALOG="examples/fixtures/synthetic_catalog.json"
LABELS="examples/fixtures/synthetic_evaluation_labels.json"
WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT
DB="$WORKDIR/demo.db"

"${SONICFACET[@]}" import "$PROFILE" --source canonical_json --db "$DB"
"${SONICFACET[@]}" enrich "$METADATA" --source manual_json --db "$DB"
"${SONICFACET[@]}" profile --db "$DB"
"${SONICFACET[@]}" insights --db "$DB"
"${SONICFACET[@]}" discover "$CATALOG" --limit 3 --db "$DB"
"${SONICFACET[@]}" similar "$CATALOG" --artist Alpha --track "Recent Song" --db "$DB"
"${SONICFACET[@]}" evaluate "$CATALOG" --labels "$LABELS" --k 3 --db "$DB"
