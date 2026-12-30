# Security policy

SonicFacet is not yet released or supported in production.

## Reporting a vulnerability

Use the project's GitHub private vulnerability reporting feature once enabled. If no private channel is available, request a private maintainer contact without posting exploit details or personal data in a public issue. Do not include credentials, listening histories, or other private material in a report. Include minimal synthetic reproduction, affected version if applicable, impact, and remediation suggestions.

Maintainers will triage reports in good faith; response timelines and supported version policy will be defined before a stable release.

For the optional local API (`sonicfacet serve`), loopback binding is the default. Non-loopback exposure requires explicit `--allow-non-local` and an environment bearer token (`SONICFACET_API_TOKEN`); never put tokens in URLs, logs, exports or issues. The API is a single-user local adapter, not a hardened multi-tenant internet service.

## Design commitments

Local-first data processing, explicit external access, least privilege, no telemetry by default, source-specific retention, safe input validation, bounded ingestion, separation of credentials from profiles/logs, and consent-based sharing. Optional AI providers must not receive private feedback by default.
