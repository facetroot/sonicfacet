# v0.3 Implementation Plan — Evolve: timeline, structured feedback and contexts (draft for discussion)

- Status: **scope approved by maintainer 2026-12-30 with the decisions recorded below; S18–S24 implementation completed in the working tree, awaiting maintainer review and commit approval.**
- Date: 2026-12-30
- Scope: v0.3 Evolve, organized as three workstreams: **A. timeline and temporary/enduring signals**, **B. structured qualitative feedback and explicit contexts**, **C. prospective/local feedback loop, regression monitoring and release checks**.
- Related: [ROADMAP.md](../ROADMAP.md), [v0.2 plan](V0_2_IMPLEMENTATION_PLAN.md), [USAGE.md](USAGE.md), [TASTE_PROFILE.md](TASTE_PROFILE.md), [ARCHITECTURE.md](ARCHITECTURE.md), [EVALUATION.md](EVALUATION.md), [DATA_SOURCES.md](DATA_SOURCES.md), ADRs [0001](adr/0001-foundation.md)–[0007](adr/0007-discovery-evaluation.md).

## Goal

Move from a static snapshot and one-off corrections to an inspectable evolution of taste: show how evidence changes over time, distinguish observable recurring signals from short-lived patterns, let users attach structured feedback and explicit contexts, and keep all of that private, reversible and reproducible.

## Non-goals for v0.3

- No streaming/player, social feed, mobile app, telemetry, cloud service or mandatory network/AI.
- No clinical, personality or emotion inference from listening data or free text; no automatic interpretation of notes without explicit opt-in and confirmation.
- No claiming temporary/enduring signals are psychological states; they are observable patterns with explicit evidence rules.
- No silent mutation of observations or overrides; all user input remains a declaration with provenance/retraction.
- No live provider or catalog integration without the existing source/license gates.
- No opaque learned model, embedding or collaborative ranking; v0.3 stays deterministic and explainable.

## Workstream A — Timeline and temporary/enduring signals

### Intent

Represent how evidence evolves across anchored periods and summarize observable recurrence vs temporary patterns without inventing causes.

### Candidate capabilities

- Deterministic timeline of profile slices anchored to the newest event and/or UTC calendar periods (for example anchored 90-day/1-year slides and UTC months/years), with bounded periods and explicit coverage.
- Per-period evidence summaries for artists/tracks (plays, active days, share, new/returning/absent, top signals) and timeline deltas between adjacent periods.
- Observable lifecycle labels derived from explicit rules and evidence: for example `recurring` (present across multiple comparable windows), `emerging` (only in recent window), `dormant` (historical but absent recently), `temporary`/`long-running` when the configured evidence rule is met. Labels must include rule version, evidence references and caveats, never claim inner emotional states.
- Deterministic timeline insights: changes in top artists/tracks, new entrants, fading artists, concentration shift, with sparse/truncation/identity caveats.
- CLI/SDK timeline output (`timeline` command / SDK timeline builder) with `--json` and bounded text summaries.
- Profile/export schema evolution if timeline state is persisted or derived; derived output should avoid storing redundant personal data unless needed.

### Open design questions

1. Period model: anchored sliding periods anchored to latest event (reproducible offline) vs UTC calendar periods vs both. Recommendation: anchored periods first, optional calendar periods in the same version.
2. Exact rules for temporary vs enduring labels and how many windows/plays are required. Proposal: pure presence/count rules over the existing windows plus explicit thresholds documented in the algorithm; no weighted score.
3. Whether timeline results are persisted as snapshots or always derived from events/feedback. Recommendation: derive by default; persist only if export/inspection needs it.

## Workstream B — Structured qualitative feedback and explicit contexts

### Intent

Let users add structured, inspectable corrections/annotations beyond binary affinity/exclusion, and apply explicit context scopes without mutating raw observations or guessing context.

### Candidate capabilities

- New structured feedback model separate from inferred signals and existing overrides: target entity (artist/track/album/other explicit entity), structured kind (for example `preference_shift`, `revisit`, `avoid`, `note_tag` — exact taxonomy to approve), optional short free-text note kept local/private, optional context, optional time scope, created/retracted timestamps and provenance.
- Feedback is additive to existing overrides; `affinity`/`exclusion` semantics remain intact. Feedback can inform profile/insights/timeline as explicit declarations, never as fabricated play evidence or numeric affinity weights.
- Explicit contexts: user-created named contexts with an optional description; contexts attach to feedback and optionally to scoped overrides/declarations. Context does not automatically reclassify historical listening events; applying a context creates an explicit contextual view or mode.
- Contextual modes/views: profile/insights can be generated for a selected explicit context (only declarations/overrides tagged with that context; observations remain available; no hidden filtering of raw data without explanation). Context views cite the context and included declarations.
- User lifecycle: create, list, inspect, retract feedback/contexts softly (timestamps preserved); corrections never silently overwritten; deletion of personal notes still not implicitly destructive.
- Private export/restore schema bump (likely `3`) preserving feedback/contexts/provenance and backward restore for supported older exports; forward-only migration(s).
- CLI/SDK: `feedback add/list/remove` (or equivalent), `context add/list/remove`, context filters on profile/insights/timeline where applicable. Keep commands thin over Core.

### Open design questions

4. Exact structured feedback taxonomy. Recommendation: start with explicit `preference_shift` (direction context optional), `revisit`, `avoid`, `note_tag` (structured tags), and optional local-only note; approve or simplify before implementation.
5. Free-text notes: store locally as optional plain text with no automatic interpretation, never sent externally; or disallow free text in v0.3? Recommendation: allow optional local-only notes behind explicit flag, never infer semantics.
6. Context scope: explicit declarations only (recommended) vs allowing context tags on individual listening events (changes observation semantics and requires richer event schema). Recommendation: contexts attach to declarations/overrides/feedback only for v0.3.
7. Are contexts required to filter the profile (context view) or only summarize declarations? Recommendation: both a declaration view and a context view, clearly labeled as explicit declarations.

## Workstream C — Prospective/local feedback loop, regression monitoring and release

### Intent

Close the loop locally and reproducibly: capture explicit feedback on discovery recommendations only with consent, evaluate changes prospectively in a local protocol, and monitor profile/insight regressions across algorithm/schema versions.

### Candidate capabilities

- Optional local recommendation feedback records tied to an explicit discovery/similarity result and candidate ID/run context (no network, no telemetry). Requires explicit opt-in; no background collection.
- Capture exposure only when the user invokes a local command/flow; records include algorithm/catalog version, timestamp, explicit feedback kind (for example relevant/not-relevant/later/note), and context when supplied. No inference from listens or silence.
- Prospective evaluation protocol using local explicit feedback: report response counts, relevance as judged by user, exclusion violations, explanation fidelity checks, and limitations. No statistical significance or quality claim from tiny samples; synthetic tests are contract-only.
- Regression monitoring: reproducible checks comparing timeline/profile/insights/discovery outputs across fixture revisions and algorithm versions; snapshot comparison CLI/SDK with explicit diffs, including correction preservation across recomputation and export/restore.
- Structured export/restore round-trip for all new declaration/context/prospective feedback state; tests for retraction, migration, determinism, backward restore.
- Docs/examples with synthetic fixtures, ADR(s), updated privacy/consent notes, release checklist and versioning decision (proposed development version `0.3.0.dev0` after v0.2 review).

### Exit checks

- Timeline and lifecycle labels are deterministic, evidence-backed, versioned and caveated.
- Feedback/contexts are explicit declarations only; retraction and preservation across recomputation, export and restore are tested.
- No automatic note interpretation, no external processing, no telemetry; free-text/notes stay local and privacy-reviewed.
- Prospective feedback capture is opt-in/local; evaluation reports honest small-sample limitations and no invented metrics.
- Regression comparison detects expected profile/insight/discovery changes on synthetic fixtures while preserving corrections.
- All checks pass: `uv sync --frozen`, `ruff format/check`, `mypy`, `pytest`; docs and examples use synthetic data only.

## Proposed slice sequence

| Slice | Workstream | Deliverable | Exit check |
|---|---|---|---|
| S18 | Contracts | ADR(s): timeline/lifecycle rules, feedback/context schema, prospective evaluation/privacy, schema/export/migration plan | Maintainer approval of open questions; contracts documented |
| S19 | A | Timeline models and deterministic period slices | Synthetic tests for anchoring, sparse windows, deterministic output |
| S20 | A | Lifecycle labels and timeline insights/CLI/SDK | Evidence/caveats verified; docs updated |
| S21 | B | Feedback and context models, storage migration, retraction | Declarations separate from evidence; override behavior preserved |
| S22 | B | Profile/insights/timeline integration with explicit context views; export/restore updates | Round-trip/migration/retraction tests; context views cite declarations |
| S23 | C | Opt-in local prospective feedback capture on discovery results | No background/network capture; provenance and privacy tests |
| S24 | C | Prospective evaluation + regression comparison + v0.3 checks/docs | Evaluation/report limitations documented; all checks pass |

Names and boundaries are provisional until approval. Each slice ends with maintainer review and explicit commit approval. Workstreams A/B can proceed incrementally; C depends on explicit feedback/context contracts from B for coherent evaluation.

## Decisions recorded (2026-12-30)

1. **Timeline periods:** anchored sliding periods derived from the newest event; no UTC calendar periods in v0.3. Timeline is derived by default (not stored as redundant personal data).
2. **Temporary/enduring labels:** explicit presence/count rules over anchored windows; no numeric recency weights.
3. **Feedback taxonomy:** structured types `preference_shift`, `revisit`, `avoid`, `note_tag`, plus an optional short free-text note kept local-only with no automatic interpretation.
4. **Contexts:** contexts attach only to declarations/overrides/feedback; raw listening events are never reclassified.
5. **Discovery feedback:** include local, opt-in, explicit feedback/exposure capture for discover/similar results; no telemetry or background capture.
6. **Versioning:** v0.3 development version `0.3.0.dev0`; v0.1/v0.2 publication gates remain independent.

## Open questions (remaining, resolve during S18 if needed)

- Exact context view semantics when an override/feedback is scoped to a context (confirmation of display/filter labels; no hidden filtering).
- Retention/retraction details for optional local notes and prospective feedback; default is soft retraction and export inclusion, no silent deletion.

## Acceptance criteria for v0.3

- Timeline and temporary/enduring labels are deterministic, versioned, traceable and never overstate psychological meaning.
- Structured feedback and contexts are explicit user declarations with provenance, retraction and preservation across recomputation/export/restore; no silent mutation of observations.
- Context views are clearly labeled and derived only from explicit declarations.
- Prospective/local feedback capture is opt-in, local-only and honest about small-sample limitations; no telemetry or automatic text interpretation.
- Regression comparison detects meaningful changes on synthetic fixtures and preserves user corrections.
- All tests and docs use synthetic data only; no secrets or personal histories in tracked files; release checklist completed on release revision.
