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
- [x] Establish library CLI and schema requirements, not implementation. (ADRs 0002–0004 and the v0.1 plan; stable public contracts remain open.)
- [x] Obtain authorized export samples and document source restrictions privately. (Private Last.fm sample surveyed; Last.fm terms review pending before public release.)
- [x] Survey coverage, identity resolution and normalization failure modes. (On the private Last.fm sample; other sources remain open.)
- [x] Specify minimum event / profile schema, evidence and confidence semantics. (Baseline profile schema `2`, `profile-baseline-v2`; numeric affinity scales remain unapproved.)
- [x] Define synthetic examples and acceptance/contract test plan. (Synthetic fixtures, examples and tests in the repository.)
- [ ] Compare baseline profile summaries with a richer representation.
- [x] Decide packaging, runtime and persistence through ADR review. (ADRs 0003 and 0004.)
- [ ] Review contribution workflows and private vulnerability reporting.
- [x] Approve an implementation plan before starting actual code. ([v0.1 implementation plan](docs/IMPLEMENTATION_PLAN.md).)
