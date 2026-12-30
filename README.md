# SonicFacet

> Your music taste. Your data. Your discovery.

An open-source, platform-independent engine for understanding, representing, and evolving musical taste.

Music taste is more than a list of favorite genres and artists. SonicFacet aims to transform listening history, explicit preferences, and feedback into a portable, inspectable, and evolving taste profile that applications can use to create meaningful musical experiences.

## What SonicFacet is

- **Understand:** build a multidimensional taste profile and derive understandable insights.
- **Discover:** explore relevant new music through explainable, adjustable recommendations.
- **Evolve:** distinguish enduring preferences from temporary phases, and learn from corrections over time.

SonicFacet is not a streaming service, an audio player, or a personality test. It aims to work locally, without mandatory cloud services or generative AI.

## Project status

**Foundation / design stage.** This repository documentation describes intended behavior, not implemented features. There is no published SDK, installation command, API, or supported integration yet.

The first developer preview will focus on **Music DNA (taste profile) + Music Insights**, delivered as a Python Core SDK, CLI, and documentation. Recommendation and similarity features follow after data and evaluation gates.

The long-term architecture is a Python Core, Python API, and TypeScript reference application.

## Principles

- Users own and control their profiles and listening data.
- Observations, inferences, and explicit user corrections remain distinguishable.
- Evidence and uncertainty are surfaced rather than hidden.
- Missing information is unknown, not a negative preference.
- Streaming providers and AI models are optional dependencies, not the foundation.
- Code, data, APIs, and model licenses are evaluated separately.
- Personal data stays private by default.

## Documentation

- [Product discovery](docs/PRODUCT_DISCOVERY.md)
- [Taste profile specification](docs/TASTE_PROFILE.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Data sources and permissions](docs/DATA_SOURCES.md)
- [Discovery and recommendation strategy](docs/RECOMMENDATION_ENGINE.md)
- [Evaluation](docs/EVALUATION.md)
- [Roadmap and release gates](ROADMAP.md)
- [Architecture decisions](docs/adr/0001-foundation.md)

## Participation

SonicFacet is intended to be developed in public from its foundation. Read [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), and [SECURITY.md](SECURITY.md) before contributing. No personal listening histories, credentials, or copyrighted recordings should be attached to public issues or commits.

## License

The project code is planned for distribution under the [Apache License 2.0](LICENSE). Third-party content, data, model weights, and services remain governed by their own terms and licenses. Do not assume that an openly licensed adapter grants permission to reuse its data.
