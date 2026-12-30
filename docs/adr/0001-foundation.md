# ADR 0001 — Foundation decisions

- Status: accepted direction (individual technology candidates still proposed)
- Date: 2026-12-29

## Context

A platform-independent engine is intended to make musical taste portable, inspectable, and evolvable. A consumer-facing application alone would make reuse harder; an API-only service could impose hosting and privacy dependencies.

## Decision

Use Python Core + Python API + TypeScript reference application, shipped in phases. Start with a local Core SDK and CLI for taste profile and insights, not a public recommendation engine or web UI. Use Apache-2.0 for project code and develop publicly from the foundation. Model observed, inferred, and user-declared preferences separately. Validate privately with one consenting listener first, then a diverse group. No mandatory LLM or cloud dependency. Use SonicFacet as the project name; domain registration is deferred and trademark clearance remains incomplete.

## Alternatives

Application-first: quicker consumer feedback, but may entangle domain logic with UI. API-first: convenient integration but adds operational dependency. Core-only long term: reusable but insufficient to demonstrate end-user experiences. Static genre/favorites profile: simple but does not satisfy multidimensional and evolving representation hypotheses.

## Consequences

A smaller first release can validate the representation independently; user-facing and ranking outcomes remain unproven. The modular architecture should avoid premature abstractions until actual source data and contracts are validated. Technologies such as FastAPI, SQLite and React are candidates, not finalized dependencies.

Keep private pilot details outside the public repository. Package names and interfaces remain provisional until publishable and validated.
