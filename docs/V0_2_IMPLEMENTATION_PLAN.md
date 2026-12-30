# v0.2 Implementation Plan — Discover and richer understanding

- Status: **scope approved by maintainer 2026-12-30; S10–S17 implementation completed in the working tree, awaiting maintainer review and commit approval.** Implementation took the safe local/manual-provider fallback for Workstream B and synthetic/local catalog + evaluation harness for Workstream C; live providers remain gated on terms/license review.
- Date: 2026-12-30
- Scope: v0.2 Discover, organized as three workstreams: **A. richer evidence-only profile/insights**, **B. authorized metadata enrichment**, **C. candidate retrieval, similarity, ranking and evaluation**.
- Related: [ROADMAP.md](../ROADMAP.md), [v0.1 implementation plan](IMPLEMENTATION_PLAN.md), [ARCHITECTURE.md](ARCHITECTURE.md), [TASTE_PROFILE.md](TASTE_PROFILE.md), [DATA_SOURCES.md](DATA_SOURCES.md), [EVALUATION.md](EVALUATION.md), [ADR 0001](adr/0001-foundation.md), [ADR 0002](adr/0002-event-schema.md), [ADR 0003](adr/0003-runtime-packaging-tooling.md), [ADR 0004](adr/0004-validation-storage-errors.md).

## Goal

Move from the v0.1 evidence-count baseline to a richer, still traceable understanding of musical taste and to explainable discovery results, without silently inventing dimensions, ingesting unlicensed data, or making unreproducible recommendation claims.

The three workstreams are complementary and have separate gates:

| Workstream | Main question | New external dependency |
|---|---|---|
| A — richer evidence-only profile/insights | What more can we honestly say from listening events we already have? | None |
| B — authorized metadata enrichment | What can we say about genre/style/year when a permitted source supplies it? | Explicit opt-in metadata source and license review |
| C — discovery | Which candidates should be shown, and why, with measurable quality? | Licensed candidate catalog plus evaluation |

## Non-goals for v0.2

- Streaming service, audio player, playback, lyrics, social feed, mobile app, telemetry.
- Audio analysis, acoustic feature extraction, embeddings, LLMs or cloud processing as required components; any future AI must remain optional and consent-gated.
- Inferring emotions, personality, genre, style, vocals or acoustic traits from artist/track names or missing data.
- Treating missing information, no exposure or absence of events as dislike.
- Claiming official Last.fm, Spotify, Apple Music, ListenBrainz or catalog integrations before terms/schema/licensing review.
- A REST API, TypeScript SDK, reference application or public hosted service.
- Numeric affinity/confidence scales without calibration evidence and maintainer approval.

## Workstream A — richer evidence-only profile and insights

### Intent

Extract more useful, transparent patterns from the existing normalized events, without adding a metadata provider. Every statement remains tied to evidence and versioned rules.

### Candidate capabilities

- Period comparisons anchored to the newest event: all-time, 1 year, 90 days and deterministic calendar/UTC periods (for example last 12 months, previous 90 days, latest complete year), with periods spanning from the anchor instead of wall-clock time where possible.
- Recurrence versus temporary phases: artists or tracks present across multiple periods, first/last appearance, active-period count, and entrants/leavers between recent windows.
- Repetition behavior: plays, distinct UTC days, plays per active day and longest gap or streak, clearly described as observations rather than satisfaction.
- Concentration and breadth: top-artist/track share, number of distinct artists/tracks per period, and simple diversity summaries. Definitions must be documented and avoid opaque weighted scores.
- Recent-shift insights: changes in top signals between the recent window and the preceding comparable window, with explicit truncation and sparsity caveats.
- Richer evidence references and caveats for every insight; no claim when evidence is insufficient.
- Performance and bounded output on large private histories; deterministic snapshots and reproducible `--json` output.

### Constraints

- Input remains only stored events, identity status and explicit overrides.
- Missing metadata dimensions stay explicitly unknown; no name-based inference.
- Overrides continue to filter exclusions and remain explicit declarations; affinity declarations are never turned into fabricated evidence.
- New profile/insight schemas and algorithm versions are introduced explicitly, keeping older snapshots readable or clearly migration-handled.
- UTC day boundaries and anchor-to-latest-event behavior remain documented limitations unless separately changed by an approved ADR.

### Exit checks

- Deterministic unit and integration tests with synthetic fixtures covering window boundaries, leap/day edges, sparse data, duplicates and overrides.
- Every new insight cites evidence references, windows, algorithm version and caveats.
- Private smoke on an authorized large sample reports bounded runtime and no personal data in logs/tests.
- Documentation explains the new metrics in plain language and does not overstate them.

## Workstream B — authorized metadata enrichment

### Intent

Allow genre/style/release-year or similar attributes to enter the profile only when an authorized source supplies them with provenance, and keep unknown where coverage is missing or ambiguous.

### Source and permission gate

Before any adapter is implemented, record the following in [DATA_SOURCES.md](DATA_SOURCES.md) for each field: source, allowed purpose, access basis, license, attribution, retention, cache/redistribution status, review date and evidence link.

Candidates for investigation, not commitments:

- **User-provided metadata/tags:** explicit manual declarations or a user-supplied file; useful as the first low-risk provider and offline fallback.
- **MusicBrainz:** identity and metadata candidate; core and supplemental data have different conditions and coverage; exact fields must be verified before use.
- **Last.fm tags/similar artists:** terms review remains pending; not implemented or advertised before review.
- **Other catalogs:** only after license and redistribution review.

Network enrichment is opt-in, explicit and bounded. Core import, profile and insights must work with no network access, using only cached or user-provided metadata.

### Candidate capabilities

- Metadata provider port separate from listening-source adapters; synthetic/local provider first, live adapter only after review.
- Lookup keyed by resolved identifiers (MBID-first) with ambiguity handled fail-closed; no name-only guessing of genre/style.
- Local metadata cache with source, license/terms reference, retrieved time, mapping confidence/status and field provenance; cache usable offline and included in private export/restore with provenance.
- Coverage reporting: resolved/enriched/unknown counts per field and source, plus conflict/ambiguity caveats.
- Profile integration: metadata-derived signals remain separate from observation counts and explicitly versioned; unsupported or uncovered dimensions stay unknown.
- CLI/SDK: explicit opt-in enrichment operation (for example `enrich ... --provider ... --allow-network`) and a way to inspect provenance/coverage; `profile` and `insights` never trigger network by default.
- No credentials, personal identifiers or private feedback in logs, errors, exports or test fixtures.

### Exit checks

- Source review recorded before enabling a live adapter; synthetic tests never hit the network.
- Network-disabled default verified; enrichment only runs on explicit opt-in and respects bounded inputs/rate limits.
- Cache and export/restore preserve provenance, license/terms reference and unknown/conflict states.
- Coverage and ambiguity reported; no silent fallback to name-derived genre or emotion.
- Documentation clearly labels experimental or unverified sources and their limitations.

## Workstream C — discovery: retrieval, similarity, ranking and evaluation

### Intent

Deliver a small, explainable discovery baseline over a permitted candidate catalog, evaluated against simple baselines before any quality claim. Discovery is downstream of a trustworthy profile and authorized candidate data; it must not invent eligibility or relevance.

### Preconditions and gates

1. Candidate catalog has a documented license/permission for the intended use and a provenance record; a local synthetic/fixture catalog is acceptable for contract and evaluation-harness development.
2. Profile features used for scoring are actually available and traceable from Workstream A/B; unavailable dimensions are excluded rather than guessed.
3. An evaluation protocol and baseline comparison are defined before enabling ranking claims; temporal splits must prevent leakage.
4. Hard exclusions are always enforced; unexposed or unknown candidates are never treated as negative feedback.

### Candidate capabilities

- Candidate catalog port and normalized candidate record (identity, metadata, source/license, optional playable metadata only if permitted); no fetching protected recordings or audio.
- Deterministic baseline retrieval over a local candidate set; synthetic fixture catalog for tests and evaluation.
- Explainable scoring from available evidence (for example observed artist/track evidence, metadata when available), with explicit filtering of exclusions and ambiguous identities.
- “Similar to This” based only on available dimensions, with explanations that cite actual contributing fields and report missing dimensions.
- Diversity/novelty re-ranking as transparent rules, not opaque learned weights; make trade-offs adjustable and documented.
- Explanations and coverage/caveats for each result; no invented reasons.
- Reproducible evaluation harness comparing B0 popularity and simple top-signal/candidate baselines against the proposed ranking; report relevance/coverage, novelty, diversity, uncertainty and explanation fidelity only where labels/evidence exist.
- Offline evaluation on synthetic or consented aggregate data; any prospective human evaluation is a separate, consent-based pilot. No arbitrary target metrics or public benchmark claims without evidence.
- CLI/SDK names provisional until contract review (for example candidate import and discover/similar operations).

### Exit checks

- Contract tests for candidate schema/provenance and deterministic ranking given fixed profile + catalog.
- Hard exclusions and identity ambiguity are tested as filters; no leakage in evaluation splits.
- Baseline comparison is documented with honest limitations; no recommendation quality claim without evaluation evidence.
- Explanations cite real profile fields/evidence and mark unavailable dimensions.
- Candidate catalog and metadata permissions are documented before use; private data never enters public fixtures/reports.

## Proposed slice sequence

Names and boundaries are provisional until approval. Each slice ends with maintainer review and explicit commit approval; implementation starts only after explicit go-ahead per slice.

| Slice | Workstream | Deliverable | Exit check |
|---|---|---|---|
| S10 | Contracts | v0.2 ADR(s): schema/algorithm evolution, metadata provenance, candidate catalog/permissions, evaluation gates | Maintainer approval; open questions resolved or explicitly deferred |
| S11 | A | Richer profile period/window models and evidence-only metrics | Deterministic synthetic tests; profile schema/algorithm version bump documented |
| S12 | A | Richer insights (recurrence, diversity, recent shift) with caveats and docs | Insights cite evidence/coverage; private smoke and docs updated |
| S13 | B | Metadata model, cache, provider port, manual/synthetic provider, export/restore support | Offline-only tests; no network by default; provenance preserved |
| S14 | B | First live metadata provider only after source/terms review; explicit opt-in UX and coverage report | Permission record in DATA_SOURCES; network-disabled tests; reviewed adapter |
| S15 | C | Candidate catalog port, synthetic catalog fixture and evaluation harness | Contract tests and baseline report scaffolding; no unverified claims |
| S16 | C | Deterministic retrieval/similarity/ranking baseline with exclusions and explanations | Ranking tests; baseline comparison; explanation fidelity |
| S17 | C | Diversity/novelty re-ranking, evaluation report, documentation and v0.2 release checks | All checks pass; limitations and permissions documented |

S10 should also decide whether v0.2 is delivered as `0.2.0a1`/`0.2.0` and how v0.1 exports/snapshots are handled. Workstreams A and B can ship incrementally; C stays gated on a permitted candidate catalog and evaluation evidence. If the live metadata or candidate source review blocks, the fallback is manual/synthetic providers and fixture-only discovery development, not invented metadata.

## Proposed schema and compatibility changes

- Bump profile and insights schema/algorithm versions when semantics change; keep v0.1 snapshots readable or state an explicit migration path.
- Add forward-only SQLite migrations for metadata cache and any candidate storage; migrate from v0.1 databases safely in a transaction.
- Version private export separately; restore must validate versions and preserve new provenance/corrections, with a clear error (exit `3`) for unsupported files. Backward compatibility for v0.1 export is desirable and must be decided in S10.
- Keep CLI thin over Core SDK; any new CLI operation maps to an SDK operation and is listed in the usage guide.
- Update [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) and test fixtures for every new state type.

## Open questions for maintainer decision (before or during S10)

1. Which metadata source should be evaluated first for Workstream B: manual/user-supplied metadata, MusicBrainz, or another candidate? (Last.fm terms remain pending.)
2. Is a synthetic/local candidate catalog plus evaluation harness acceptable as the first Workstream C deliverable, with live catalog integration deferred until a licensed source is selected?
3. Should v0.2 capture any explicit discovery feedback, or is feedback/exposure deferred to v0.3 Evolve? If captured, consent, retention and export rules need an ADR.
4. Which richer insight definitions matter most for the first S11/S12 iteration (periods, recurrence, diversity, shifts)?
5. Release versioning for v0.2 (`0.2.0a1`? `0.2.0`?) and whether publication channels mirror v0.1.
6. Performance/network UX expectations for opt-in enrichment (cache location/retention and offline behavior).

## Acceptance criteria for v0.2

- Richer insights are deterministic, evidence-backed and limited to available data; unsupported dimensions remain unknown.
- Any metadata enrichment is opt-in, permission-documented, provenance-preserving and offline-safe by default.
- Discovery operates on a permitted candidate catalog, honors exclusions and ambiguous identities, and explains results from actual signals.
- Evaluation compares against documented baselines with temporal splits and reports limitations; no invented metrics or quality claims.
- Export/restore and migrations preserve events, overrides, snapshots, metadata provenance and any discovery state.
- Tests and docs use synthetic or consented aggregate data only; no personal histories, secrets or unverified source claims in tracked files.
- All v0.2 slices pass lint, type checks and tests, and the release checklist is completed on the release revision.
