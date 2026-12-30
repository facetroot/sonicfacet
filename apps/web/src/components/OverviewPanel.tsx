import { useEffect, useState } from "react";

import type { TasteProfile, UserContext, WindowProfile } from "sonicfacet-sdk";

import { api } from "../client";
import { formatNumber, formatPercent, formatTimestamp, toUiError, type UiError } from "../helpers";
import {
  ContextSelect,
  CountList,
  EmptyState,
  ErrorBanner,
  InfoNote,
  LoadingState,
  TagList,
} from "./Common";

interface OverviewPanelProps {
  contexts: UserContext[];
  selectedContext: string;
  onSelectContext: (value: string) => void;
  onRefreshContexts: () => Promise<void>;
}

function WindowCard({ window, profile }: { window: WindowProfile; profile: TasteProfile }) {
  return (
    <article className="card window-card">
      <div className="card-heading">
        <h3>{window.name}</h3>
        <p className="muted small">
          {formatTimestamp(window.start_utc)} → {formatTimestamp(window.end_utc)}
          {window.end_exclusive ? " (end exclusive)" : ""}
        </p>
      </div>

      <dl className="stats-grid compact">
        <div>
          <dt>Events</dt>
          <dd>{window.event_count}</dd>
        </div>
        <div>
          <dt>Unique artists</dt>
          <dd>
            {window.total_unique_artists}
            {window.artists_truncated ? " (truncated)" : ""}
          </dd>
        </div>
        <div>
          <dt>Unique tracks</dt>
          <dd>
            {window.total_unique_tracks}
            {window.tracks_truncated ? " (truncated)" : ""}
          </dd>
        </div>
        <div>
          <dt>Active days</dt>
          <dd>{window.active_days}</dd>
        </div>
        <div>
          <dt>Plays per active day</dt>
          <dd>{formatNumber(window.plays_per_active_day)}</dd>
        </div>
        <div>
          <dt>Top artist share</dt>
          <dd>{formatPercent(window.diversity.top_artist_share)}</dd>
        </div>
        <div>
          <dt>Top 5 artists share</dt>
          <dd>{formatPercent(window.diversity.top_5_artists_share)}</dd>
        </div>
        <div>
          <dt>Top track share</dt>
          <dd>{formatPercent(window.diversity.top_track_share)}</dd>
        </div>
      </dl>

      {window.artists_truncated || window.tracks_truncated ? (
        <InfoNote tone="warning">
          Some signal lists are truncated (artist limit {profile.artist_limit}, track limit{" "}
          {profile.track_limit}). Totals above still count all unique entities.
        </InfoNote>
      ) : null}

      <div className="split">
        <div>
          <h4>Top artists</h4>
          {window.artist_signals.length === 0 ? (
            <p className="muted">No artist signals in this window.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <caption className="sr-only">Top artists for {window.name}</caption>
                <thead>
                  <tr>
                    <th scope="col">#</th>
                    <th scope="col">Artist</th>
                    <th scope="col">Plays</th>
                    <th scope="col">Days</th>
                    <th scope="col">Evidence window</th>
                  </tr>
                </thead>
                <tbody>
                  {window.artist_signals.map((signal, index) => (
                    <tr key={`${signal.entity_type}-${signal.normalized_artist}-${index}`}>
                      <td>{index + 1}</td>
                      <td>{signal.artist}</td>
                      <td>{signal.evidence.plays}</td>
                      <td>{signal.evidence.distinct_days}</td>
                      <td className="small">
                        {formatTimestamp(signal.evidence.first_played_utc)} →{" "}
                        {formatTimestamp(signal.evidence.last_played_utc)}
                        <br />
                        <span className="muted">
                          {signal.method} · {signal.algorithm_version}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div>
          <h4>Top tracks</h4>
          {window.track_signals.length === 0 ? (
            <p className="muted">No track signals in this window.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <caption className="sr-only">Top tracks for {window.name}</caption>
                <thead>
                  <tr>
                    <th scope="col">#</th>
                    <th scope="col">Track</th>
                    <th scope="col">Plays</th>
                    <th scope="col">Days</th>
                    <th scope="col">Evidence window</th>
                  </tr>
                </thead>
                <tbody>
                  {window.track_signals.map((signal, index) => (
                    <tr key={`${signal.entity_type}-${signal.normalized_artist}-${signal.normalized_track}-${index}`}>
                      <td>{index + 1}</td>
                      <td>
                        {signal.artist} — {signal.track ?? "Unknown track"}
                      </td>
                      <td>{signal.evidence.plays}</td>
                      <td>{signal.evidence.distinct_days}</td>
                      <td className="small">
                        {formatTimestamp(signal.evidence.first_played_utc)} →{" "}
                        {formatTimestamp(signal.evidence.last_played_utc)}
                        <br />
                        <span className="muted">
                          {signal.method} · {signal.algorithm_version}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </article>
  );
}

export default function OverviewPanel({
  contexts,
  selectedContext,
  onSelectContext,
  onRefreshContexts,
}: OverviewPanelProps) {
  const [profile, setProfile] = useState<TasteProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<UiError | null>(null);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    setProfile(null);
    api
      .getProfile(selectedContext || undefined)
      .then((result) => {
        if (!cancelled) {
          setProfile(result);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(toUiError(caught));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [selectedContext, reloadToken]);

  function refresh() {
    void onRefreshContexts();
    setReloadToken((value) => value + 1);
  }

  return (
    <section className="panel" aria-labelledby="overview-heading">
      <div className="panel-header">
        <div>
          <p className="eyebrow">Understand</p>
          <h2 id="overview-heading">Overview &amp; Profile</h2>
          <p className="lede">
            Deterministic profile windows, coverage, metadata signals, and declared limitations for
            the selected context.
          </p>
        </div>
      </div>

      <div className="toolbar card">
        <ContextSelect
          id="overview-context"
          label="Context"
          contexts={contexts}
          value={selectedContext}
          onChange={onSelectContext}
          emptyLabel="Global (all events)"
          disabled={loading}
          hint="Contexts filter the profile using explicit declarations only."
        />
        <button
          type="button"
          className="button button-secondary"
          onClick={refresh}
          disabled={loading}
        >
          {loading ? "Refreshing…" : "Refresh profile"}
        </button>
      </div>

      <ErrorBanner error={error} onRetry={refresh} />

      {loading ? (
        <LoadingState label="Loading profile…" />
      ) : profile ? (
        <>
          <div className="card">
            <h3>Profile</h3>
            <dl className="stats-grid">
              <div>
                <dt>Schema version</dt>
                <dd>{profile.schema_version}</dd>
              </div>
              <div>
                <dt>Algorithm version</dt>
                <dd>{profile.algorithm_version}</dd>
              </div>
              <div>
                <dt>Anchor (UTC)</dt>
                <dd className="small">{formatTimestamp(profile.anchor_utc)}</dd>
              </div>
              <div>
                <dt>Context</dt>
                <dd>{profile.context_id === null ? "Global" : `Context #${profile.context_id}`}</dd>
              </div>
              <div>
                <dt>Artist limit</dt>
                <dd>{profile.artist_limit}</dd>
              </div>
              <div>
                <dt>Track limit</dt>
                <dd>{profile.track_limit}</dd>
              </div>
            </dl>
            <h4>Window lengths (days)</h4>
            <CountList counts={profile.window_days} />
          </div>

          <div className="card">
            <h3>Coverage</h3>
            <dl className="stats-grid compact">
              <div>
                <dt>Events included</dt>
                <dd>{profile.coverage.events_included}</dd>
              </div>
              <div>
                <dt>Excluded by override</dt>
                <dd>{profile.coverage.excluded_by_override}</dd>
              </div>
            </dl>
            <div className="split three">
              <div>
                <h4>Identity status</h4>
                <CountList counts={profile.coverage.identity_status_counts} />
              </div>
              <div>
                <h4>MBID coverage</h4>
                <CountList counts={profile.coverage.mbid_coverage} />
              </div>
              <div>
                <h4>Sources</h4>
                <CountList counts={profile.coverage.source_counts} />
              </div>
            </div>
            <h4>Unsupported dimensions</h4>
            <TagList
              items={profile.coverage.unsupported_dimensions}
              emptyText="No unsupported dimensions reported."
            />
            <h4>Limitations</h4>
            {profile.coverage.limitations.length === 0 ? (
              <p className="muted">No coverage limitations reported.</p>
            ) : (
              <ul className="plain-list">
                {profile.coverage.limitations.map((limitation, index) => (
                  <li key={`${limitation}-${index}`}>{limitation}</li>
                ))}
              </ul>
            )}
          </div>

          <div className="card">
            <h3>Metadata coverage &amp; signals</h3>
            <dl className="stats-grid compact">
              <div>
                <dt>Metadata records</dt>
                <dd>{profile.metadata_coverage.records_total}</dd>
              </div>
              <div>
                <dt>Events with metadata</dt>
                <dd>{profile.metadata_coverage.events_with_metadata}</dd>
              </div>
              <div>
                <dt>Events without metadata</dt>
                <dd>{profile.metadata_coverage.events_without_metadata}</dd>
              </div>
              <div>
                <dt>Skipped (ambiguous)</dt>
                <dd>{profile.metadata_coverage.events_skipped_ambiguous}</dd>
              </div>
            </dl>
            <h4>Metadata sources</h4>
            <CountList
              counts={profile.metadata_coverage.source_counts}
              emptyText="No metadata sources recorded."
            />
            <h4>Metadata signals</h4>
            {profile.metadata_signals.length === 0 ? (
              <EmptyState>
                No metadata signals yet. Upload manual metadata in Import &amp; Metadata to enrich the
                profile.
              </EmptyState>
            ) : (
              <div className="table-wrap">
                <table>
                  <caption className="sr-only">Metadata signals</caption>
                  <thead>
                    <tr>
                      <th scope="col">Dimension</th>
                      <th scope="col">Value</th>
                      <th scope="col">Plays</th>
                      <th scope="col">Artists</th>
                      <th scope="col">Sources</th>
                      <th scope="col">Method / algorithm</th>
                    </tr>
                  </thead>
                  <tbody>
                    {profile.metadata_signals.map((signal, index) => (
                      <tr key={`${signal.dimension}-${signal.value}-${index}`}>
                        <td>{signal.dimension}</td>
                        <td>{signal.value}</td>
                        <td>{signal.play_count}</td>
                        <td>{signal.artist_count}</td>
                        <td>
                          <TagList items={signal.sources} />
                        </td>
                        <td className="small">
                          {signal.method}
                          <br />
                          <span className="muted">{signal.algorithm_version}</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="section-heading">
            <h3>Profile windows</h3>
            <p className="muted">Signals are nested under each deterministic time window.</p>
          </div>
          {profile.windows.length === 0 ? (
            <EmptyState>No profile windows are available yet. Import listening history first.</EmptyState>
          ) : (
            <div className="stack">
              {profile.windows.map((window) => (
                <WindowCard
                  key={`${window.name}-${window.start_utc ?? "start"}-${window.end_utc ?? "end"}`}
                  window={window}
                  profile={profile}
                />
              ))}
            </div>
          )}

          <div className="card">
            <h3>Recurring artists</h3>
            <p className="muted small">
              Recurrence limit: {profile.recurrence_limit}
              {profile.recurrence_truncated ? " (list truncated)" : ""}
            </p>
            {profile.recurrence_truncated ? (
              <InfoNote tone="warning">
                The recurring-artist list is truncated; additional recurring artists may exist.
              </InfoNote>
            ) : null}
            {profile.recurrence_artists.length === 0 ? (
              <EmptyState>No recurring artists detected across the profile windows.</EmptyState>
            ) : (
              <div className="table-wrap">
                <table>
                  <caption className="sr-only">Recurring artists</caption>
                  <thead>
                    <tr>
                      <th scope="col">Artist</th>
                      <th scope="col">Recurring</th>
                      <th scope="col">Periods</th>
                      <th scope="col">Plays</th>
                      <th scope="col">Days</th>
                      <th scope="col">First / last played</th>
                      <th scope="col">Method / algorithm</th>
                    </tr>
                  </thead>
                  <tbody>
                    {profile.recurrence_artists.map((artist, index) => (
                      <tr key={`${artist.normalized_artist}-${index}`}>
                        <td>{artist.artist}</td>
                        <td>{artist.is_recurring ? "Yes" : "No"}</td>
                        <td>
                          <TagList items={artist.periods} emptyText="—" />
                        </td>
                        <td>{artist.plays}</td>
                        <td>{artist.distinct_days}</td>
                        <td className="small">
                          {formatTimestamp(artist.first_played_utc)} →{" "}
                          {formatTimestamp(artist.last_played_utc)}
                        </td>
                        <td className="small">
                          {artist.method}
                          <br />
                          <span className="muted">{artist.algorithm_version}</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      ) : !error ? (
        <EmptyState>No profile data returned.</EmptyState>
      ) : null}
    </section>
  );
}
