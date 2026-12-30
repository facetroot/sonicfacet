# v0.5 Implementation Plan — Experience: TypeScript reference application (draft for discussion)

- Status: **scope approved by maintainer 2026-12-30 with recommended defaults: React + Vite + TypeScript app in `apps/web`, npm package manager, bundled synthetic demo loader, version `0.5.0.dev0`; S32–S37 implemented in working tree, awaiting review/commit.**
- Date: 2026-12-30
- Scope: v0.5 Experience, a local-first TypeScript reference application over the v0.4 API/SDK.
- Related: [ROADMAP.md](../ROADMAP.md), [v0.4 plan](V0_4_IMPLEMENTATION_PLAN.md), [ARCHITECTURE.md](ARCHITECTURE.md), [USAGE.md](USAGE.md), [TASTE_PROFILE.md](TASTE_PROFILE.md).

## Goal

Give the maintainer and early testers a complete, comprehensible local web experience for the implemented Core capabilities: import, enrich, understand profile/insights/timeline, correct with overrides/feedback/contexts, explore discovery, inspect prospective feedback, and export/restore/regress — with explicit privacy/consent and no telemetry.

## Non-goals for v0.5

- No streaming/player/audio playback, social network, cloud sync, mobile app, production multi-user auth, payments or hosted service.
- No automatic note interpretation, LLM/embeddings, telemetry or external AI.
- No unreviewed live catalog/provider claims; synthetic/manual local inputs remain the default.
- No claim of diverse-user usability validation until a separate evaluation is actually run.

## Proposed application

- **Stack:** React + TypeScript + Vite in `apps/web` (or approved path), using the v0.4 TypeScript SDK; API served locally by `uvicorn`/CLI, Vite dev proxy in development, static build served as documented local artifact.
- **Local-first defaults:** app talks only to the local API origin; no external fonts/scripts/network calls; no analytics; notes/feedback/export warnings surfaced clearly.
- **Views/flows (proposed):**
  1. **Get started / Import:** choose source, upload local file, see accepted/rejected/duplicate/identity/MBID report; optional synthetic demo fixture path/loader.
  2. **Overview:** events coverage, windows, top artists/tracks, profile limitations and metadata coverage.
  3. **Insights & Timeline:** deterministic insights with evidence/caveats; anchored timeline periods and lifecycle labels; context selector.
  4. **Corrections:** contexts, overrides (affinity/exclusion, scope/context, retract), structured feedback (kind/tags/note/context, retract); clearly separated from inferred evidence.
  5. **Discover:** load local catalog file, choose context/limit, run discover or similar, see ranking/score/evidence/caveats; explicit opt-in exposure recording and explicit relevance feedback.
  6. **Prospective & Export:** prospective report with limitations; export download/restore upload; regression comparison summary.
  7. **Privacy/About:** local storage location, no telemetry, limitations, version/algorithm versions.
- **Accessibility/responsiveness:** semantic headings/labels, keyboard operation, clear empty/error/loading states, no color-only meaning; target desktop + mobile-friendly layout.

## Proposed slices

| Slice | Deliverable | Exit check |
|---|---|---|
| S32 | App scaffold (Vite/React/TS), SDK wiring, layout/query state, local API config | `npm` build/typecheck/lint pass; health/version screen |
| S33 | Import + overview/profile UI | Upload/report and profile views tested with synthetic fixture |
| S34 | Insights + timeline + context selector | Evidence/caveats/lifecycle rendered honestly; API errors handled |
| S35 | Corrections: overrides/contexts/feedback flows | Create/list/retract work; declaration separation and privacy visible |
| S36 | Discover + prospective + export/restore/regress flows | Opt-in exposure/feedback works; export/restore and regression visible |
| S37 | Accessibility/responsive polish, docs/examples, build/checks, v0.5 release notes | Build/checks pass; manual usability notes and limitations documented |

## Testing and acceptance

- TypeScript typecheck, lint, unit tests for helpers/components where practical, production build, and browser smoke check with synthetic fixtures against local API.
- Privacy checks: no telemetry/external requests; no secrets/personal data committed; notes/export warnings clear.
- Honest UX copy: fingerprint algorithm/schema versions, unknown dimensions, small-sample limitations, no overclaims.
- Manual walkthrough documented; diverse-user testing remains a later gate, not claimed as done.

## Open questions for maintainer decision

1. App path/tooling: `apps/web` with React + Vite (recommended) vs minimal vanilla TS or another layout.
2. Package manager: npm only (available; pnpm unavailable) vs another choice.
3. Flow priority if time is limited: import/overview/insights/timeline/corrections first, discovery/export secondary.
4. Should the app load synthetic demo data via a bundled button (recommended for quick preview) in addition to file upload?
5. Versioning: `0.5.0.dev0`.
