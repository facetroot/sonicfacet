import { useEffect, useState, type FormEvent } from "react";

import type {
  InsightReport,
  TimelinePeriod,
  TimelineReport,
  UserContext,
} from "sonicfacet-sdk";

import { api } from "../client";
import { formatPercent, formatTimestamp, toUiError, type UiError } from "../helpers";
import {
  ContextSelect,
  CountList,
  EmptyState,
  ErrorBanner,
  InfoNote,
  LoadingState,
  StatusMessage,
  TagList,
} from "./Common";

interface InsightsTimelinePanelProps {
  contexts: UserContext[];
  selectedContext: string;
  onSelectContext: (value: string) => void;
}

interface TimelineParams {
  days: number;
  periods: number;
}

function PeriodCard({ period }: { period: TimelinePeriod }) {
  return (
    <article className="card period-card">
      <div className="card-heading">
        <h4>
          {period.name} <span className="muted small">(index {period.index})</span>
        </h4>
        <p className="muted small">
          {formatTimestamp(period.start_utc)} → {formatTimestamp(period.end_utc)}
          {period.end_exclusive ? " (end exclusive)" : ""}
        </p>
      </div>
      <dl className="stats-grid compact">
        <div>
          <dt>Events</dt>
          <dd>{period.event_count}</dd>
        </div>
        <div>
          <dt>Active days</dt>
          <dd>{period.active_days}</dd>
        </div>
        <div>
          <dt>Unique artists</dt>
          <dd>
            {period.total_unique_artists}
            {period.artists_truncated ? " (truncated)" : ""}
          </dd>
        </div>
        <div>
          <dt>Unique tracks</dt>
          <dd>
            {period.total_unique_tracks}
            {period.tracks_truncated ? " (truncated)" : ""}
          </dd>
        </div>
      </dl>
      {period.artists_truncated || period.tracks_truncated ? (
        <InfoNote tone="warning">
          Period signal lists are truncated; totals still count all unique entities in this period.
        </InfoNote>
      ) : null}
      <div className="split">
        <div>
          <h5>Top artists</h5>
          {period.artist_signals.length === 0 ? (
            <p className="muted">No artist signals in this period.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <caption className="sr-only">Top artists for {period.name}</caption>
                <thead>
                  <tr>
                    <th scope="col">Artist</th>
                    <th scope="col">Plays</th>
                    <th scope="col">Days</th>
                    <th scope="col">Share</th>
                  </tr>
                </thead>
                <tbody>
                  {period.artist_signals.map((signal, index) => (
                    <tr key={`${signal.normalized_artist}-${index}`}>
                      <td>{signal.artist}</td>
                      <td>{signal.plays}</td>
                      <td>{signal.distinct_days}</td>
                      <td>{formatPercent(signal.share)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        <div>
          <h5>Top tracks</h5>
          {period.track_signals.length === 0 ? (
            <p className="muted">No track signals in this period.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <caption className="sr-only">Top tracks for {period.name}</caption>
                <thead>
                  <tr>
                    <th scope="col">Track</th>
                    <th scope="col">Plays</th>
                    <th scope="col">Days</th>
                    <th scope="col">Share</th>
                  </tr>
                </thead>
                <tbody>
                  {period.track_signals.map((signal, index) => (
                    <tr key={`${signal.normalized_artist}-${signal.normalized_track}-${index}`}>
                      <td>
                        {signal.artist} — {signal.track ?? "Unknown track"}
                      </td>
                      <td>{signal.plays}</td>
                      <td>{signal.distinct_days}</td>
                      <td>{formatPercent(signal.share)}</td>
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

export default function InsightsTimelinePanel({
  contexts,
  selectedContext,
  onSelectContext,
}: InsightsTimelinePanelProps) {
  const [insights, setInsights] = useState<InsightReport | null>(null);
  const [insightsLoading, setInsightsLoading] = useState(true);
  const [insightsError, setInsightsError] = useState<UiError | null>(null);
  const [insightsToken, setInsightsToken] = useState(0);

  const [daysInput, setDaysInput] = useState("90");
  const [periodsInput, setPeriodsInput] = useState("8");
  const [timelineParams, setTimelineParams] = useState<TimelineParams>({ days: 90, periods: 8 });
  const [timeline, setTimeline] = useState<TimelineReport | null>(null);
  const [timelineLoading, setTimelineLoading] = useState(true);
  const [timelineError, setTimelineError] = useState<UiError | null>(null);
  const [timelineFormError, setTimelineFormError] = useState<UiError | null>(null);
  const [timelineToken, setTimelineToken] = useState(0);
  const [status, setStatus] = useState("");

  useEffect(() => {
    let cancelled = false;
    setInsightsLoading(true);
    setInsightsError(null);
    setInsights(null);
    api
      .getInsights(selectedContext || undefined)
      .then((result) => {
        if (!cancelled) {
          setInsights(result);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setInsightsError(toUiError(caught));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setInsightsLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [selectedContext, insightsToken]);

  useEffect(() => {
    let cancelled = false;
    setTimelineLoading(true);
    setTimelineError(null);
    setTimeline(null);
    api
      .getTimeline({
        days: timelineParams.days,
        periods: timelineParams.periods,
        context: selectedContext || undefined,
      })
      .then((result) => {
        if (!cancelled) {
          setTimeline(result);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setTimelineError(toUiError(caught));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setTimelineLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [selectedContext, timelineParams, timelineToken]);

  function refreshAll() {
    setStatus("");
    setInsightsToken((value) => value + 1);
    setTimelineToken((value) => value + 1);
  }

  function loadTimeline(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setStatus("");
    const days = Number(daysInput);
    const periods = Number(periodsInput);
    if (!Number.isInteger(days) || days < 1 || days > 3650) {
      setTimelineFormError({
        type: "validation",
        status: null,
        message: "Days must be a whole number between 1 and 3650.",
      });
      return;
    }
    if (!Number.isInteger(periods) || periods < 1 || periods > 52) {
      setTimelineFormError({
        type: "validation",
        status: null,
        message: "Periods must be a whole number between 1 and 52.",
      });
      return;
    }
    setTimelineFormError(null);
    setTimelineParams({ days, periods });
    setTimelineToken((value) => value + 1);
    setStatus(`Requested timeline with ${periods} periods of ${days} days.`);
  }

  return (
    <section className="panel" aria-labelledby="insights-heading">
      <div className="panel-header">
        <div>
          <p className="eyebrow">Understand</p>
          <h2 id="insights-heading">Insights &amp; Timeline</h2>
          <p className="lede">
            Deterministic observations with evidence references, caveats, anchored periods, and
            lifecycle labels. Nothing here is an inferred emotion or acoustic fact.
          </p>
        </div>
      </div>

      <div className="toolbar card">
        <ContextSelect
          id="insights-context"
          label="Context"
          contexts={contexts}
          value={selectedContext}
          onChange={onSelectContext}
          emptyLabel="Global (all events)"
          disabled={insightsLoading || timelineLoading}
          hint="The same context applies to insights and timeline."
        />
        <button
          type="button"
          className="button button-secondary"
          onClick={refreshAll}
          disabled={insightsLoading || timelineLoading}
        >
          {insightsLoading || timelineLoading ? "Refreshing…" : "Refresh both"}
        </button>
      </div>

      <StatusMessage message={status} />
      <ErrorBanner error={insightsError} onRetry={refreshAll} />

      <div className="card">
        <div className="section-heading">
          <h3>Insights</h3>
          {insights ? (
            <p className="muted small">
              Schema {insights.schema_version} · algorithm {insights.algorithm_version} · profile
              algorithm {insights.profile_algorithm_version} · anchor {formatTimestamp(insights.anchor_utc)}
            </p>
          ) : null}
        </div>
        {insightsLoading ? (
          <LoadingState label="Loading insights…" />
        ) : insights ? (
          <>
            <dl className="stats-grid compact">
              <div>
                <dt>Events included</dt>
                <dd>{insights.coverage.events_included}</dd>
              </div>
              <div>
                <dt>Excluded by override</dt>
                <dd>{insights.coverage.excluded_by_override}</dd>
              </div>
              <div>
                <dt>Identity statuses</dt>
                <dd>
                  <CountList counts={insights.coverage.identity_status_counts} />
                </dd>
              </div>
            </dl>
            {insights.insights.length === 0 ? (
              <EmptyState>No insights available yet. Import listening history and refresh.</EmptyState>
            ) : (
              <div className="stack">
                {insights.insights.map((insight, index) => (
                  <article className="insight-card" key={`${insight.kind}-${index}`}>
                    <div className="card-heading">
                      <h4>{insight.title}</h4>
                      <span className="pill">{insight.kind}</span>
                    </div>
                    <p>{insight.description}</p>
                    <dl className="detail-list">
                      <div>
                        <dt>Windows</dt>
                        <dd>
                          <TagList items={insight.windows} emptyText="—" />
                        </dd>
                      </div>
                      <div>
                        <dt>Evidence refs</dt>
                        <dd>
                          <TagList items={insight.evidence_refs} emptyText="None" />
                        </dd>
                      </div>
                      <div>
                        <dt>Caveats</dt>
                        <dd>
                          <TagList items={insight.caveats} emptyText="None" />
                        </dd>
                      </div>
                    </dl>
                  </article>
                ))}
              </div>
            )}
          </>
        ) : !insightsError ? (
          <EmptyState>No insights returned.</EmptyState>
        ) : null}
      </div>

      <div className="card">
        <div className="section-heading">
          <h3>Timeline</h3>
          <p className="muted small">Anchored to the latest included event; periods run backward from the anchor.</p>
        </div>
        <form className="inline-form" onSubmit={loadTimeline}>
          <div className="field">
            <label htmlFor="timeline-days">Period length (days)</label>
            <input
              id="timeline-days"
              type="number"
              min={1}
              max={3650}
              step={1}
              value={daysInput}
              onChange={(event) => setDaysInput(event.target.value)}
              disabled={timelineLoading}
            />
          </div>
          <div className="field">
            <label htmlFor="timeline-periods">Number of periods</label>
            <input
              id="timeline-periods"
              type="number"
              min={1}
              max={52}
              step={1}
              value={periodsInput}
              onChange={(event) => setPeriodsInput(event.target.value)}
              disabled={timelineLoading}
            />
          </div>
          <button type="submit" className="button button-primary" disabled={timelineLoading}>
            {timelineLoading ? "Loading…" : "Load timeline"}
          </button>
        </form>
        <ErrorBanner error={timelineFormError} />
        <ErrorBanner error={timelineError} onRetry={refreshAll} />
        {timelineLoading ? (
          <LoadingState label="Loading timeline…" />
        ) : timeline ? (
          <>
            <dl className="stats-grid">
              <div>
                <dt>Schema version</dt>
                <dd>{timeline.schema_version}</dd>
              </div>
              <div>
                <dt>Algorithm version</dt>
                <dd>{timeline.algorithm_version}</dd>
              </div>
              <div>
                <dt>Lifecycle rule version</dt>
                <dd>{timeline.lifecycle_rule_version}</dd>
              </div>
              <div>
                <dt>Anchor (UTC)</dt>
                <dd className="small">{formatTimestamp(timeline.anchor_utc)}</dd>
              </div>
              <div>
                <dt>Period days</dt>
                <dd>{timeline.period_days}</dd>
              </div>
              <div>
                <dt>Period count</dt>
                <dd>{timeline.period_count}</dd>
              </div>
              <div>
                <dt>Context</dt>
                <dd>{timeline.context_id === null ? "Global" : `Context #${timeline.context_id}`}</dd>
              </div>
            </dl>
            <dl className="stats-grid compact">
              <div>
                <dt>Events included</dt>
                <dd>{timeline.coverage.events_included}</dd>
              </div>
              <div>
                <dt>Excluded by override</dt>
                <dd>{timeline.coverage.excluded_by_override}</dd>
              </div>
              <div>
                <dt>Events outside periods</dt>
                <dd>{timeline.coverage.events_outside_periods}</dd>
              </div>
              <div>
                <dt>Identity statuses</dt>
                <dd>
                  <CountList counts={timeline.coverage.identity_status_counts} />
                </dd>
              </div>
            </dl>
            <h4>Timeline caveats</h4>
            <TagList items={timeline.caveats} emptyText="None" />
            {timeline.lifecycle_truncated ? (
              <InfoNote tone="warning">
                The lifecycle list is truncated; additional lifecycle signals may exist.
              </InfoNote>
            ) : null}

            <h4>Timeline insights</h4>
            {timeline.insights.length === 0 ? (
              <p className="muted">No timeline insights reported.</p>
            ) : (
              <div className="stack">
                {timeline.insights.map((insight, index) => (
                  <article className="insight-card" key={`${insight.kind}-${index}`}>
                    <div className="card-heading">
                      <h5>{insight.title}</h5>
                      <span className="pill">{insight.kind}</span>
                    </div>
                    <p>{insight.description}</p>
                    <dl className="detail-list">
                      <div>
                        <dt>Evidence refs</dt>
                        <dd>
                          <TagList items={insight.evidence_refs} emptyText="None" />
                        </dd>
                      </div>
                      <div>
                        <dt>Caveats</dt>
                        <dd>
                          <TagList items={insight.caveats} emptyText="None" />
                        </dd>
                      </div>
                    </dl>
                  </article>
                ))}
              </div>
            )}

            <h4>Periods</h4>
            {timeline.periods.length === 0 ? (
              <EmptyState>No timeline periods were returned for this range.</EmptyState>
            ) : (
              <div className="stack">
                {timeline.periods.map((period) => (
                  <PeriodCard key={`${period.index}-${period.name}`} period={period} />
                ))}
              </div>
            )}

            <h4>Lifecycle signals</h4>
            {timeline.lifecycle.length === 0 ? (
              <EmptyState>No lifecycle signals available for this timeline.</EmptyState>
            ) : (
              <div className="table-wrap">
                <table>
                  <caption className="sr-only">Lifecycle signals</caption>
                  <thead>
                    <tr>
                      <th scope="col">Entity</th>
                      <th scope="col">Label</th>
                      <th scope="col">Periods present</th>
                      <th scope="col">Latest period plays</th>
                      <th scope="col">Total plays</th>
                      <th scope="col">First / last period</th>
                      <th scope="col">Method / rule</th>
                    </tr>
                  </thead>
                  <tbody>
                    {timeline.lifecycle.map((signal, index) => (
                      <tr
                        key={`${signal.entity_type}-${signal.normalized_artist}-${signal.normalized_track ?? ""}-${index}`}
                      >
                        <td>
                          {signal.entity_type === "track" && signal.track
                            ? `${signal.artist} — ${signal.track}`
                            : signal.artist}
                          <br />
                          <span className="muted small">{signal.entity_type}</span>
                        </td>
                        <td>
                          <span className={`pill lifecycle-${signal.label}`}>{signal.label}</span>
                        </td>
                        <td>{signal.periods_present}</td>
                        <td>{signal.latest_period_plays}</td>
                        <td>{signal.total_plays}</td>
                        <td>
                          {signal.first_period_index} → {signal.last_period_index}
                        </td>
                        <td className="small">
                          {signal.method}
                          <br />
                          <span className="muted">{signal.rule_version}</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        ) : !timelineError ? (
          <EmptyState>No timeline returned.</EmptyState>
        ) : null}
      </div>
    </section>
  );
}
