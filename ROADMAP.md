# Roadmap

Milestones are proposals, not dates or guaranteed release contents. The first public release focuses on profile and insights, not the full product MVP.

| Milestone | Intended scope | Release gate |
|---|---|---|
| Foundation / v0.0 | Data viability, permissions, naming, profile contract | Authorized samples verified; synthetic fixtures; documented field uses, quality and decisions |
| v0.1 Understand | Python Core + CLI, CSV/JSON, candidate ListenBrainz integration, permitted enrichment, profile, insights, corrections and export | Reproducible install, idempotent imports, traceable profile and insights, override preservation and private round-trip; tests and docs |
| v0.2 Discover | Basic candidate retrieval, ranking, similarity, explanations and exploration | Licensed candidate catalog; baseline comparison and traceable explanations |
| v0.3 Evolve | Temporary and enduring signals, timeline, structured qualitative feedback, contextual modes | Prospective feedback, regression monitoring, correction preservation |
| v0.4 Connect | REST API, self-hosting, TypeScript SDK and more adapters | Tested interface contracts, security boundaries and documented deployment |
| v0.5 Experience | TypeScript reference application | Complete and comprehensible flows tested with diverse users |
| v1.0 Stable | Stable public contracts, contributor ecosystem and portable profile | Evidence of usefulness, compatibility, governance and documentation |

Taste Match is a later experiment, subject to profile maturity, consent and minimal disclosure. Last.fm, Apple Music and Spotify remain investigation priorities, not guaranteed releases.

## Foundation backlog

- [ ] Confirm repository identifiers and remaining trademark checks before broad brand investment.
- [ ] Establish library CLI and schema requirements, not implementation.
- [ ] Obtain authorized export samples and document source restrictions privately.
- [ ] Survey coverage, identity resolution and normalization failure modes.
- [ ] Specify minimum event / profile schema, evidence and confidence semantics.
- [ ] Define synthetic examples and acceptance/contract test plan.
- [ ] Compare baseline profile summaries with a richer representation.
- [ ] Decide packaging, runtime and persistence through ADR review.
- [ ] Review contribution workflows and private vulnerability reporting.
- [ ] Approve an implementation plan before starting actual code.
