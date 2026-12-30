# Product discovery

Status: hypotheses and approved product direction; no implementation or market validation.

## Problem

Listening data is fragmented across music services. Play counts are imperfect preference signals, and genre or artist rankings do not explain why a listener likes specific music. People may also experience temporary musical phases, ambivalent preferences, and changes driven by personal context.

The project aims to make a listener's musical taste portable and inspectable, rather than tied to one provider's opaque recommendation system.

## Audiences and hypotheses

Developer-first distribution is a decision, not a claim that developers are the only users. Candidate end users include curious listeners, music enthusiasts, independent curators, and personal-data tool builders. Demand and the primary long-term audience remain open.

Test whether:
1. a multidimensional profile is recognizable and useful beyond top-artist summaries;
2. user correction and ongoing feedback improve quality without erasing enduring preferences;
3. profile-driven recommendations outperform simple discovery baselines;
4. profiles can be used independently of the original provider.

Begin with a consenting personal pilot, then a small diverse exploratory group, and later a community beta. Avoid generalizing from one listener. Ask how participants discover music, explain favorites, reject recommendations, handle privacy, and express change over time.

## Experiences

| Experience | Intent |
|---|---|
| Music DNA (taste profile) | Automatically generated, user-refinable, versioned profile |
| Music Insights | Evidence-based and understandable taste patterns |
| Discover | Personalized and explainable discovery |
| Similar to This | Track-level similarity based on available dimensions |
| Music Timeline | Long-term preferences and shorter musical phases |
| Taste Match | Consent-based comparison of profiles, later and optional |

Emotional context, feedback, and affective memories are cross-cutting capabilities. They are not mandatory data and do not imply mental-health or personality inference.

## Landscape

Last.fm offers listening histories and discovery; ListenBrainz and MusicBrainz offer an open music-data ecosystem; Apple Music and Spotify offer catalog and recommendation experiences. Products such as Orphea and Music DNA also describe taste analysis. LightFM and Implicit are candidates for existing algorithmic building blocks.

Potential differentiation: an independently reusable profile, honest provenance and uncertainty, reversible corrections, local operation, optional AI, and a developer-facing engine. This combination is a hypothesis, not a claim of uniqueness or superiority.

## Initial scope

The initial developer preview is profile + insights, not music ranking. Provide an authorized input, normalize it, show a traceable taste profile and practical insights, correct it and export the result. The full product MVP later tests the discovery loop.

No streaming/player, mobile application, social network, proprietary model training, mandatory cloud dependency, or large-scale audio processing in the first release.
