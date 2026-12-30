# Taste profile specification — conceptual draft

Status: conceptual specification; the v0.3 deterministic baseline is implemented as profile schema `4` / `profile-baseline-v4` with evidence-only windows, diversity, recurrence, optional provenance-carrying metadata signals and explicit declaration/context views (see [USAGE.md](USAGE.md)). Timeline/lifecycle labels are derived separately and declare observable patterns only. Stable public contracts and richer learned dimensions remain open. The profile is sometimes called Music DNA descriptively; SonicFacet is the project name.

## Domain semantics

| Layer | Meaning |
|---|---|
| Observation | Fact from an authorized source, e.g. a listen or a saved item |
| Inference | Hypothesis about preference derived from available evidence |
| Declaration | Explicit preference, exclusion, correction, or confirmation from the user |
| Context | Time window, short-term phase, or explicit session intent |

A listen is not necessarily endorsement. Treat non-exposure, missing information, and explicit rejection as distinct. A negative explicit declaration must not silently disappear during recalculation. Users should be able to refine, retract, and scope corrections to time or context.

## Candidate entities

ListeningEvent, Recording, Artist, Release, SourceReference, FeedbackEvent, PreferenceSignal, TasteProfile, ProfileSnapshot, Insight, UserOverride.

These names describe responsibilities only. The Foundation phase must define the schema and types in an ADR/RFC before implementation.

## Candidate dimensions

Style, sound, vocal traits, musical structure, subjective emotional expression, temporal patterns, and exploration preference. Availability and usefulness vary; unsupported dimensions must be marked unknown. Do not infer acoustic properties from artist names or infer personal emotions without evidence.

A preference signal should distinguish direction and strength of affinity from confidence. Record the source or evidence reference, observation window, algorithm and version, confidence rationale, and any user override. Numeric scales and weights are not yet approved.

An insight should identify the relevant evidence and coverage, explain the interpretation without overstating it, and identify when the conclusion may be weak or outdated.

## Profile composition

Build from longer-term historical evidence, recent-phase signals, and explicit current intent. Avoid using a single global recency weight that erases longstanding preferences. Record the time window and method used. Start with transparent, deterministic rules; assess more complex methods only if the baseline is insufficient.

## Portability and privacy

- Version the serialized schema separately from profile algorithm and application releases.
- Preserve source IDs and uncertainty without treating proprietary identifiers as universal truth.
- Export a complete private profile; allow optional, limited sharing separately.
- Exclude secrets and unnecessary identifiers from exports and logs.
- Never include sensitive narrative context in shareable profiles by default.
- Support deletion, re-import and migration, preserving user corrections.

## Open specification questions

Minimum input schema, time windows, resolution of conflicting declarations, confidence and evidence formats, identity matching thresholds, profile cold-start behavior, and how to communicate missing coverage. Public stable contracts require explicit acceptance tests.
