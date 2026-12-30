# ADR 0007 — Discovery catalog, transparent ranking and evaluation

- Status: accepted (approved as part of the v0.2 implementation plan, 2026-12-30)
- Date: 2026-12-30

## Context

Workstream C introduces candidate retrieval, similarity, ranking and evaluation. Discovery requires a permitted candidate catalog and honest evaluation; no live catalog license has been selected yet. The project must avoid opaque learned weights, invented relevance labels and leakage.

## Decision

- Start with a versioned, local candidate catalog file (schema `1`) carrying catalog-level `source` and `license` and candidate identity, metadata, optional popularity and release year. Synthetic/local catalogs are used for contract tests and offline evaluation; live catalog integration remains a separate license/permission gate.
- Discovery does not persist candidate state or capture feedback in v0.2; catalog files are explicit inputs. Profile exclusions are hard filters regardless of override time scope, and ambiguous identities remain visible as evidence caveats.
- Use a transparent deterministic baseline (`discovery-baseline-v1`): candidate evidence combines all-time artist/track evidence and optional genre signal overlap with documented integer rules; ties break by popularity then candidate ID. Explanations cite actual evidence, missing metadata remains caveated, and no calibrated affinity or confidence score is claimed.
- Similarity (`similarity-baseline-v1`) compares available genres/styles and same-artist evidence against an explicit seed; candidates without a shared available dimension are not returned. Missing seed dimensions produce an explicit caveat rather than guessed similarity.
- Evaluation harness (`evaluation-baseline-v1`) compares the proposed ranking against a popularity baseline (`popularity-baseline-v1`) using explicit, user-supplied relevance labels. Report precision@k, recall@k, nDCG@k, artist/genre diversity and novelty share, and state limitations. No relevance labels are invented from listens; synthetic/consented labels are test fixtures only, and prospective human evaluation remains a separate consent-based step.

## Alternatives

- Learned embeddings or collaborative filtering: rejected for v0.2 without licensed data, benchmarks or privacy review.
- Treat plays as positive relevance labels: rejected because a listen is not endorsement and exposure is unknown.
- Fetch candidate audio or protected recordings: rejected; discovery uses permitted metadata only.
- Live streaming catalog integration now: deferred until a license and field provenance review exist.

## Consequences

The discovery pipeline and evaluation contract can be tested and reviewed offline, with clear replacement points for licensed catalogs and richer metadata later. Any public quality claim requires evaluation evidence beyond synthetic fixtures.
