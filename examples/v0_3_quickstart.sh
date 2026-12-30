#!/usr/bin/env bash
# Run the v0.3 timeline, contexts, structured feedback, opt-in prospective and regression flows.
# Uses synthetic fixtures only and temporary local storage.
# Usage (from the repository root): bash examples/v0_3_quickstart.sh

set -euo pipefail

if [[ -f pyproject.toml ]]; then
  SONICFACET=(uv run sonicfacet)
else
  SONICFACET=(sonicfacet)
fi

PROFILE="examples/fixtures/synthetic_profile.json"
METADATA="examples/fixtures/synthetic_metadata.json"
CATALOG="examples/fixtures/synthetic_catalog.json"
WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT
DB="$WORKDIR/demo.db"

"${SONICFACET[@]}" import "$PROFILE" --source canonical_json --db "$DB"
"${SONICFACET[@]}" enrich "$METADATA" --source manual_json --db "$DB"
"${SONICFACET[@]}" context add --name Work --description "Focus context" --db "$DB"
"${SONICFACET[@]}" feedback add --target artist --kind note_tag \
  --artist Alpha --tag focus --note "Local private note" --context Work --db "$DB"
"${SONICFACET[@]}" override add --target artist --direction exclusion \
  --artist Alpha --context Work --db "$DB"
"${SONICFACET[@]}" profile --context Work --db "$DB"
"${SONICFACET[@]}" insights --context Work --db "$DB"
"${SONICFACET[@]}" timeline --periods 4 --days 90 --context Work --db "$DB"
"${SONICFACET[@]}" discover "$CATALOG" --limit 2 --record-exposure --db "$DB" --json > "$WORKDIR/discover.json"
EXPOSURE_ID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["exposure_ids"][0])' "$WORKDIR/discover.json")"
"${SONICFACET[@]}" prospective feedback add --exposure-id "$EXPOSURE_ID" \
  --kind relevant --context Work --db "$DB"
"${SONICFACET[@]}" prospective report --db "$DB"
"${SONICFACET[@]}" export "$WORKDIR/private-export.json" --db "$DB"
"${SONICFACET[@]}" restore "$WORKDIR/private-export.json" --db "$WORKDIR/restored.db"
"${SONICFACET[@]}" regress --before "$DB" --after "$WORKDIR/restored.db"
