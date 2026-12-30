# Recommendation engine strategy

Status: design exploration; not part of the first public developer preview.

## Capabilities

Automatic personalization, adjustable exploration, contextual discovery, corrections, reusable curation modes. Modes may include Affinity, Expansion and Serendipity. Weights and definitions require evaluation.

## Proposed pipeline

1. Retrieve eligible candidate recordings from a permitted catalog.
2. Filter hard exclusions and unavailable or uncertain identities.
3. Score relevant evidence: longer-term affinity, recent preference, context, available content similarity, novelty.
4. Re-rank for diversity and exploration while respecting eligibility.
5. Explain actual contributing signals; avoid post-hoc invented reasons.
6. Record exposure and requested feedback, then update the profile transparently.

Separate missing data, negative feedback, and unexposed items. Respect user exclusions. Use revisions and reversible overrides. Similarity can differ by dimension; do not assume a single distance captures every kind of similarity.

## Algorithm progression

Begin with deterministic content/rule baselines. Investigate hybrid methods, collaborative signals, LightFM, Implicit, embeddings and vector search only when authorized data, reproducible benchmarks and measurable user benefit exist. Review maintenance and licensing independently. A model's license never grants rights to training data.

Free-text feedback may be converted to suggested structured signals with optional dictionaries or language models; let users confirm or reject interpretations. LLM use is never mandatory and external processing requires explicit opt-in. Do not reconstruct or fetch protected music.
