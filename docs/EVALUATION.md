# Evaluation framework

Status: proposed metrics; no real-world benchmarks have been run. The v0.2 code includes an offline discovery evaluation harness comparing the transparent proposed ranking against a popularity baseline using explicit labels (precision@k, recall@k, nDCG@k, artist/genre diversity, novel share) and documenting its limitations. v0.3 adds opt-in local prospective feedback reports (response rate, relevant share, explicit limitations) and deterministic profile regression comparison; no statistical significance or quality claims are made from small local samples. Labels must never be inferred from listens; synthetic fixture metrics are contract tests, not quality proof.

Validate the profile and insights before the recommendation engine. The pilot starts with one consenting listener; later recruit 10–20 diverse listeners as an exploratory proposal, then community beta. Avoid generalizing personal pilot outcomes.

## Profile

Compare against top artists/genres as a simple baseline. Use an explicit recognition scale, correction frequency, coverage of dimensions, consistency of evidence, export/import fidelity and stability under new data. A proposed Profile Recognition Score must be calibrated and reported together with disagreement and coverage rather than hiding them in an aggregate.

## Discovery

A proposed Meaningful Discovery Rate is the fraction of evaluated new recommendations identified as meaningful by listeners. Report the same count over all exposed recommendations and the feedback response rate. Document denominator and missing feedback.

Track explicit ratings, acceptance, voluntary replay (7/30/90 days where measurable), novelty, perceived diversity, surprise, exclusion violations and explanation fidelity. Repeated plays are not necessarily satisfaction; context and changing preferences matter.

Compare B0 popularity, B1 similar artists, B2 content metadata, B3 profile rules, B4 hybrid collaborative (if licensed), B5 context/feedback. Use global temporal splits to prevent future-data leakage. Offline Recall@K/NDCG@K require suitable relevance labels; do not assume unexposed tracks are negatives. Pair offline outcomes with prospective human evaluation; blind comparisons when feasible.

## Reliability

Report data coverage, matching confidence, import errors, latency, memory and cost. Separate algorithm regressions from source changes and seasonal/temporary listening patterns. Evaluate reproducibility across snapshots and document limitations. No arbitrary target accuracy until baselines and variance are established.

Reference: [Kotkov et al., A survey of serendipity in recommender systems](https://doi.org/10.1016/j.knosys.2016.08.014).

Only synthetic or consented aggregate evidence belongs in public reports; private individual histories, prose feedback and identifying details must not be committed.
