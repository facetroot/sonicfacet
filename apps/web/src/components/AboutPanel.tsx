import type { HealthResponse, VersionInfo } from "sonicfacet-sdk";

import { API_BASE_URL } from "../client";
import type { UiError } from "../helpers";
import { EmptyState, ErrorBanner, InfoNote, LoadingState } from "./Common";

interface AboutPanelProps {
  health: HealthResponse | null;
  version: VersionInfo | null;
  healthLoading: boolean;
  healthError: UiError | null;
  onRetryHealth: () => void;
}

export default function AboutPanel({
  health,
  version,
  healthLoading,
  healthError,
  onRetryHealth,
}: AboutPanelProps) {
  return (
    <section className="panel" aria-labelledby="about-heading">
      <div className="panel-header">
        <div>
          <p className="eyebrow">Reference app</p>
          <h2 id="about-heading">About &amp; Privacy</h2>
          <p className="lede">
            SonicFacet Experience is a local-first reference app over the v0.4 local REST API and
            TypeScript SDK. It is a development preview, not a hosted service.
          </p>
        </div>
      </div>

      <InfoNote>
        <strong>No telemetry, no external requests.</strong> The app does not load external fonts,
        scripts, analytics, or CDN assets. It only calls the configured local API under
        <code> /api/v1</code> and reads bundled synthetic fixtures from <code>/demo</code> on the
        same origin. Nothing is sent to a third party.
      </InfoNote>

      <div className="card">
        <h3>Local connection</h3>
        <ErrorBanner error={healthError} onRetry={onRetryHealth} />
        <dl className="detail-list">
          <div>
            <dt>Local API base URL</dt>
            <dd>
              <code>{API_BASE_URL}</code>
            </dd>
          </div>
          <div>
            <dt>Development proxy</dt>
            <dd>
              <code>/api</code> → <code>http://127.0.0.1:8000</code> (same-origin, no token compiled
              into this app)
            </dd>
          </div>
        </dl>
        {healthLoading ? (
          <LoadingState label="Checking API health and version…" />
        ) : health && version ? (
          <dl className="stats-grid compact">
            <div>
              <dt>Health status</dt>
              <dd>{health.status}</dd>
            </div>
            <div>
              <dt>API version</dt>
              <dd>{health.version}</dd>
            </div>
            <div>
              <dt>Profile schema version</dt>
              <dd>{version.profile_schema_version}</dd>
            </div>
            <div>
              <dt>Profile algorithm version</dt>
              <dd>{version.profile_algorithm_version}</dd>
            </div>
            <div>
              <dt>Insights algorithm version</dt>
              <dd>{version.insights_algorithm_version}</dd>
            </div>
            <div>
              <dt>Export schema version</dt>
              <dd>{version.export_schema_version}</dd>
            </div>
          </dl>
        ) : (
          <EmptyState>
            API health and version are unavailable. Start the local API and use Retry in the
            connection banner above.
          </EmptyState>
        )}
      </div>

      <div className="card">
        <h3>Storage &amp; privacy</h3>
        <ul className="plain-list">
          <li>
            Listening history, metadata, contexts, overrides, feedback, notes, discovery exposures,
            and prospective feedback are stored by the local SonicFacet API in its local SQLite
            database.
          </li>
          <li>
            This web app does not use cookies, browser local storage, remote logging, or telemetry.
          </li>
          <li>
            Free-text notes are local-only and are never interpreted automatically. Notes and
            declarations are included in export bundles, so handle exports as personal data.
          </li>
          <li>
            Exposure recording in Discover is an explicit local opt-in, off by default. Explicit
            feedback is separate from inferred listening evidence.
          </li>
          <li>
            Uploaded files are sent only to the local API on the configured base URL. Demo fixtures
            are synthetic and bundled with this app.
          </li>
          <li>
            If a bearer token protects your local API, configure the client outside this bundle; no
            token is compiled into the app.
          </li>
        </ul>
      </div>

      <div className="card">
        <h3>Scope &amp; limitations</h3>
        <ul className="plain-list">
          <li>
            This is a reference experience for development preview. It is not a streaming service,
            audio player, or hosted product, and there is no multi-user authentication.
          </li>
          <li>
            Profiles, insights, timelines, discovery, and evaluation use deterministic, explainable
            baselines. They do not use LLMs, embeddings, collaborative filtering, or external AI.
          </li>
          <li>
            Metadata, genres, styles, and discovery catalogs come only from files you provide.
            Unknown values are not inferred, and a listen is not an endorsement.
          </li>
          <li>
            Small samples can be noisy. Insight, timeline, discovery, prospective, and evaluation
            outputs surface caveats and limitations; review them before drawing conclusions.
          </li>
          <li>
            Synthetic fixtures are for exploration and tests only. Real listening data should stay
            in local, ignored storage and never be committed to the repository.
          </li>
        </ul>
      </div>
    </section>
  );
}
