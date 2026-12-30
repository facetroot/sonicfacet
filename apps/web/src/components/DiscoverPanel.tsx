import { useEffect, useState, type FormEvent } from "react";

import type {
  DiscoveryMode,
  DiscoveryResponse,
  EvaluationReport,
  ProspectiveFeedback,
  ProspectiveFeedbackKind,
  ProspectiveReport,
  RankingMetrics,
  UserContext,
} from "sonicfacet-sdk";

import { api } from "../client";
import { fetchDemoFile } from "../demo";
import { formatNumber, formatPercent, formatTimestamp, toUiError, type UiError } from "../helpers";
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

interface DiscoverPanelProps {
  contexts: UserContext[];
}

const METRIC_ROWS: Array<{ key: keyof RankingMetrics; label: string; percent: boolean }> = [
  { key: "precision_at_k", label: "Precision@k", percent: true },
  { key: "recall_at_k", label: "Recall@k", percent: true },
  { key: "ndcg_at_k", label: "NDCG@k", percent: true },
  { key: "distinct_artists_at_k", label: "Distinct artists@k", percent: false },
  { key: "distinct_genres_at_k", label: "Distinct genres@k", percent: false },
  { key: "novel_share_at_k", label: "Novel share@k", percent: true },
];

function formatMetric(value: number, percent: boolean): string {
  return percent ? formatPercent(value) : formatNumber(value);
}

export default function DiscoverPanel({ contexts }: DiscoverPanelProps) {
  const [busy, setBusy] = useState<string | null>(null);

  // Catalog and discovery
  const [catalog, setCatalog] = useState<File | null>(null);
  const [catalogNotice, setCatalogNotice] = useState("");
  const [mode, setMode] = useState<DiscoveryMode>("discover");
  const [limitInput, setLimitInput] = useState("10");
  const [context, setContext] = useState("");
  const [seedArtist, setSeedArtist] = useState("");
  const [seedTrack, setSeedTrack] = useState("");
  const [recordExposure, setRecordExposure] = useState(false);
  const [discovery, setDiscovery] = useState<DiscoveryResponse | null>(null);
  const [discoveryError, setDiscoveryError] = useState<UiError | null>(null);
  const [discoveryStatus, setDiscoveryStatus] = useState("");

  // Prospective feedback
  const [exposureId, setExposureId] = useState("");
  const [prospectiveKind, setProspectiveKind] = useState<ProspectiveFeedbackKind>("relevant");
  const [prospectiveNote, setProspectiveNote] = useState("");
  const [prospectiveContext, setProspectiveContext] = useState("");
  const [prospectiveFeedback, setProspectiveFeedback] = useState<ProspectiveFeedback[]>([]);
  const [showAllProspective, setShowAllProspective] = useState(false);
  const [prospectiveLoading, setProspectiveLoading] = useState(true);
  const [prospectiveVersion, setProspectiveVersion] = useState(0);
  const [prospectiveReport, setProspectiveReport] = useState<ProspectiveReport | null>(null);
  const [reportLoading, setReportLoading] = useState(true);
  const [reportVersion, setReportVersion] = useState(0);
  const [prospectiveError, setProspectiveError] = useState<UiError | null>(null);
  const [prospectiveStatus, setProspectiveStatus] = useState("");

  // Evaluation
  const [labels, setLabels] = useState<File | null>(null);
  const [labelsNotice, setLabelsNotice] = useState("");
  const [kInput, setKInput] = useState("10");
  const [evalContext, setEvalContext] = useState("");
  const [evaluation, setEvaluation] = useState<EvaluationReport | null>(null);
  const [evaluationError, setEvaluationError] = useState<UiError | null>(null);
  const [evaluationStatus, setEvaluationStatus] = useState("");

  useEffect(() => {
    let cancelled = false;
    setProspectiveLoading(true);
    api
      .listProspectiveFeedback(showAllProspective)
      .then((result) => {
        if (!cancelled) {
          setProspectiveFeedback(result);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setProspectiveError(toUiError(caught));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setProspectiveLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [showAllProspective, prospectiveVersion]);

  useEffect(() => {
    let cancelled = false;
    setReportLoading(true);
    api
      .getProspectiveReport()
      .then((result) => {
        if (!cancelled) {
          setProspectiveReport(result);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setProspectiveError(toUiError(caught));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setReportLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [reportVersion]);

  async function loadDemoCatalog() {
    setDiscoveryError(null);
    setDiscoveryStatus("");
    setBusy("catalog-demo");
    try {
      const file = await fetchDemoFile("/demo/synthetic_catalog.json", "synthetic_catalog.json");
      setCatalog(file);
      setCatalogNotice("Loaded bundled synthetic_catalog.json");
      setDiscoveryStatus("Demo catalog selected. Run discovery when ready.");
    } catch (caught) {
      setDiscoveryError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  async function runDiscovery(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setDiscoveryError(null);
    setDiscoveryStatus("");
    if (!catalog) {
      setDiscoveryError({
        type: "validation",
        status: null,
        message: "Select a catalog JSON file or use the bundled demo catalog first.",
      });
      return;
    }
    const limit = Number(limitInput);
    if (!Number.isInteger(limit) || limit < 1 || limit > 100) {
      setDiscoveryError({
        type: "validation",
        status: null,
        message: "Limit must be a whole number between 1 and 100.",
      });
      return;
    }
    const artist = seedArtist.trim();
    const track = seedTrack.trim();
    if (mode === "similar" && (!artist || !track)) {
      setDiscoveryError({
        type: "validation",
        status: null,
        message: "Seed artist and seed track are both required for similar mode.",
      });
      return;
    }
    setBusy("discover");
    try {
      const response =
        mode === "discover"
          ? await api.discover(catalog, {
              limit,
              context: context || undefined,
              recordExposure,
            })
          : await api.similar(catalog, {
              artist,
              track,
              limit,
              context: context || undefined,
              recordExposure,
            });
      setDiscovery(response);
      if (response.exposure_ids.length > 0) {
        setExposureId(String(response.exposure_ids[0]));
      }
      const exposureMessage =
        response.exposure_ids.length > 0
          ? ` Recorded ${response.exposure_ids.length} local exposure(s).`
          : recordExposure
            ? " No exposures were recorded."
            : " Exposure recording was off (local opt-in).";
      setDiscoveryStatus(
        `${response.result.recommendations.length} recommendation(s) returned in ${response.result.mode} mode.${exposureMessage}`,
      );
      if (recordExposure) {
        setReportVersion((value) => value + 1);
      }
    } catch (caught) {
      setDiscoveryError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  async function submitProspectiveFeedback(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setProspectiveError(null);
    setProspectiveStatus("");
    const parsedExposureId = Number(exposureId);
    if (!Number.isInteger(parsedExposureId) || parsedExposureId < 1) {
      setProspectiveError({
        type: "validation",
        status: null,
        message: "Enter a valid exposure id (a positive whole number).",
      });
      return;
    }
    const note = prospectiveNote.trim();
    setBusy("prospective-create");
    try {
      const created = await api.createProspectiveFeedback({
        exposure_id: parsedExposureId,
        kind: prospectiveKind,
        ...(note ? { note } : {}),
        ...(prospectiveContext ? { context: prospectiveContext } : {}),
      });
      setProspectiveNote("");
      setProspectiveStatus(
        `Recorded explicit "${created.kind}" feedback #${created.feedback_id} for exposure #${created.exposure_id}.`,
      );
      setProspectiveVersion((value) => value + 1);
      setReportVersion((value) => value + 1);
    } catch (caught) {
      setProspectiveError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  async function retractProspectiveFeedback(feedback: ProspectiveFeedback) {
    setProspectiveError(null);
    setProspectiveStatus("");
    setBusy(`prospective-retract-${feedback.feedback_id}`);
    try {
      await api.retractProspectiveFeedback(feedback.feedback_id);
      setProspectiveStatus(`Retracted prospective feedback #${feedback.feedback_id}.`);
      setProspectiveVersion((value) => value + 1);
      setReportVersion((value) => value + 1);
    } catch (caught) {
      setProspectiveError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  async function loadDemoEvaluationInputs() {
    setEvaluationError(null);
    setEvaluationStatus("");
    setBusy("evaluation-demo");
    try {
      const demoCatalog = await fetchDemoFile("/demo/synthetic_catalog.json", "synthetic_catalog.json");
      const demoLabels = await fetchDemoFile(
        "/demo/synthetic_evaluation_labels.json",
        "synthetic_evaluation_labels.json",
      );
      setCatalog(demoCatalog);
      setCatalogNotice("Loaded bundled synthetic_catalog.json");
      setLabels(demoLabels);
      setLabelsNotice("Loaded bundled synthetic_evaluation_labels.json");
      setEvaluationStatus("Demo catalog and labels selected. Run evaluation when ready.");
    } catch (caught) {
      setEvaluationError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  async function runEvaluation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setEvaluationError(null);
    setEvaluationStatus("");
    if (!catalog || !labels) {
      setEvaluationError({
        type: "validation",
        status: null,
        message: "Evaluation needs both a catalog JSON file and a labels JSON file.",
      });
      return;
    }
    const k = Number(kInput);
    if (!Number.isInteger(k) || k < 1 || k > 100) {
      setEvaluationError({
        type: "validation",
        status: null,
        message: "k must be a whole number between 1 and 100.",
      });
      return;
    }
    setBusy("evaluate");
    try {
      const result = await api.evaluate(catalog, labels, {
        k,
        context: evalContext || undefined,
      });
      setEvaluation(result);
      setEvaluationStatus(`Evaluation completed at k=${result.k} over ${result.catalog_size} candidates.`);
    } catch (caught) {
      setEvaluationError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  const exposureIdOptions = discovery?.exposure_ids ?? [];

  return (
    <section className="panel" aria-labelledby="discover-heading">
      <div className="panel-header">
        <div>
          <p className="eyebrow">Explore</p>
          <h2 id="discover-heading">Discover &amp; Prospective</h2>
          <p className="lede">
            Run deterministic discovery against a local catalog, inspect explanations and caveats,
            and opt in to recording exposures for explicit prospective feedback.
          </p>
        </div>
      </div>

      <div className="card">
        <h3>Catalog &amp; discovery</h3>
        <div className="form-grid">
          <div className="field">
            <label htmlFor="discover-catalog">Catalog JSON file</label>
            <input
              id="discover-catalog"
              type="file"
              accept=".json,application/json"
              onChange={(event) => {
                const file = event.target.files?.[0] ?? null;
                setCatalog(file);
                setCatalogNotice(file ? `Selected ${file.name}` : "");
              }}
              disabled={busy !== null}
            />
            <p className="field-hint">{catalog ? catalogNotice || catalog.name : "No catalog selected."}</p>
          </div>
          <div className="actions">
            <button
              type="button"
              className="button button-secondary"
              onClick={loadDemoCatalog}
              disabled={busy !== null}
            >
              {busy === "catalog-demo" ? "Loading demo…" : "Use demo catalog"}
            </button>
          </div>
        </div>

        <form onSubmit={runDiscovery}>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="discover-mode">Mode</label>
              <select
                id="discover-mode"
                value={mode}
                onChange={(event) => setMode(event.target.value as DiscoveryMode)}
                disabled={busy !== null}
              >
                <option value="discover">discover</option>
                <option value="similar">similar</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="discover-limit">Limit</label>
              <input
                id="discover-limit"
                type="number"
                min={1}
                max={100}
                step={1}
                value={limitInput}
                onChange={(event) => setLimitInput(event.target.value)}
                disabled={busy !== null}
              />
            </div>
            <ContextSelect
              id="discover-context"
              label="Context (optional)"
              contexts={contexts}
              value={context}
              onChange={setContext}
              emptyLabel="Global (no context)"
              disabled={busy !== null}
            />
            {mode === "similar" ? (
              <>
                <div className="field">
                  <label htmlFor="seed-artist">Seed artist</label>
                  <input
                    id="seed-artist"
                    type="text"
                    value={seedArtist}
                    onChange={(event) => setSeedArtist(event.target.value)}
                    disabled={busy !== null}
                  />
                </div>
                <div className="field">
                  <label htmlFor="seed-track">Seed track</label>
                  <input
                    id="seed-track"
                    type="text"
                    value={seedTrack}
                    onChange={(event) => setSeedTrack(event.target.value)}
                    disabled={busy !== null}
                  />
                </div>
              </>
            ) : null}
          </div>

          <label className="checkbox field-wide">
            <input
              type="checkbox"
              checked={recordExposure}
              onChange={(event) => setRecordExposure(event.target.checked)}
              disabled={busy !== null}
            />
            Record exposure (local opt-in)
          </label>
          <p className="field-hint">
            Off by default. When enabled, the recommendations shown by this run are stored locally
            as exposure records so you can add prospective feedback. Nothing is sent off this machine.
          </p>

          <div className="actions">
            <button type="submit" className="button button-primary" disabled={busy !== null}>
              {busy === "discover"
                ? "Running…"
                : mode === "discover"
                  ? "Run discover"
                  : "Run similar"}
            </button>
          </div>
        </form>

        <ErrorBanner error={discoveryError} />
        <StatusMessage message={discoveryStatus} />
        {busy === "discover" ? <LoadingState label="Ranking catalog candidates…" /> : null}

        {discovery ? (
          <div className="report">
            <h4>Discovery result</h4>
            <dl className="stats-grid compact">
              <div>
                <dt>Mode</dt>
                <dd>{discovery.result.mode}</dd>
              </div>
              <div>
                <dt>Schema version</dt>
                <dd>{discovery.result.schema_version}</dd>
              </div>
              <div>
                <dt>Algorithm version</dt>
                <dd>{discovery.result.algorithm_version}</dd>
              </div>
              <div>
                <dt>Profile algorithm</dt>
                <dd>{discovery.result.profile_algorithm_version}</dd>
              </div>
              <div>
                <dt>Catalog source</dt>
                <dd>{discovery.result.catalog_source}</dd>
              </div>
              <div>
                <dt>Catalog license</dt>
                <dd>{discovery.result.catalog_license}</dd>
              </div>
              <div>
                <dt>Catalog size</dt>
                <dd>{discovery.result.catalog_size}</dd>
              </div>
              <div>
                <dt>Excluded candidates</dt>
                <dd>{discovery.result.excluded_candidates}</dd>
              </div>
            </dl>
            <p>
              <strong>Caveats:</strong>{" "}
              <TagList items={discovery.result.caveats} emptyText="None" />
            </p>
            <p>
              <strong>Exposure ids:</strong>{" "}
              {discovery.exposure_ids.length === 0 ? (
                <span className="muted">
                  None recorded. Enable &quot;record exposure (local opt-in)&quot; before running to
                  create exposures for feedback.
                </span>
              ) : (
                <TagList items={discovery.exposure_ids.map(String)} />
              )}
            </p>

            <h4>Recommendations</h4>
            {discovery.result.recommendations.length === 0 ? (
              <EmptyState>No recommendations matched this catalog and profile.</EmptyState>
            ) : (
              <ol className="recommendation-list">
                {discovery.result.recommendations.map((recommendation) => (
                  <li key={`${recommendation.rank}-${recommendation.candidate.candidate_id}`}>
                    <article className="card recommendation-card">
                      <div className="card-heading">
                        <h5>
                          <span className="rank-badge">#{recommendation.rank}</span>{" "}
                          {recommendation.candidate.artist} — {recommendation.candidate.track}
                        </h5>
                        <span className="pill">
                          Score {formatNumber(recommendation.evidence.ranking_score, 4)}
                        </span>
                      </div>
                      <p className="muted small">
                        Candidate {recommendation.candidate.candidate_id}
                        {recommendation.candidate.album
                          ? ` · Album: ${recommendation.candidate.album}`
                          : ""}
                        {recommendation.candidate.release_year !== null
                          ? ` · Year: ${recommendation.candidate.release_year}`
                          : ""}
                        {recommendation.candidate.popularity !== null
                          ? ` · Popularity: ${formatNumber(recommendation.candidate.popularity)}`
                          : " · Popularity: unknown"}
                      </p>
                      <p>{recommendation.explanation}</p>
                      <dl className="detail-list">
                        <div>
                          <dt>Genres</dt>
                          <dd>
                            <TagList items={recommendation.candidate.genres} emptyText="None" />
                          </dd>
                        </div>
                        <div>
                          <dt>Styles</dt>
                          <dd>
                            <TagList items={recommendation.candidate.styles} emptyText="None" />
                          </dd>
                        </div>
                        <div>
                          <dt>Shared genres</dt>
                          <dd>
                            <TagList items={recommendation.evidence.shared_genres} emptyText="None" />
                          </dd>
                        </div>
                        <div>
                          <dt>Shared styles</dt>
                          <dd>
                            <TagList items={recommendation.evidence.shared_styles} emptyText="None" />
                          </dd>
                        </div>
                        <div>
                          <dt>Already heard</dt>
                          <dd>
                            Artist: {recommendation.evidence.already_heard_artist ? "Yes" : "No"} ·
                            Track: {recommendation.evidence.already_heard_track ? "Yes" : "No"}
                          </dd>
                        </div>
                        <div>
                          <dt>Evidence counts</dt>
                          <dd>
                            Artist plays: {recommendation.evidence.artist_plays} · Track plays:{" "}
                            {recommendation.evidence.track_plays} · Genre overlap plays:{" "}
                            {recommendation.evidence.genre_overlap_plays} · Same artist:{" "}
                            {recommendation.evidence.same_artist ? "Yes" : "No"}
                          </dd>
                        </div>
                        <div>
                          <dt>Evidence refs</dt>
                          <dd>
                            <TagList items={recommendation.evidence_refs} emptyText="None" />
                          </dd>
                        </div>
                        <div>
                          <dt>Caveats</dt>
                          <dd>
                            <TagList items={recommendation.caveats} emptyText="None" />
                          </dd>
                        </div>
                      </dl>
                    </article>
                  </li>
                ))}
              </ol>
            )}
          </div>
        ) : (
          <p className="empty-state">No discovery result yet.</p>
        )}
      </div>

      <div className="card">
        <h3>Prospective feedback</h3>
        <InfoNote>
          Exposures and prospective feedback are explicit local declarations. They are only recorded
          when you opt in and submit them, and they are never inferred from listens. Small samples
          are not statistical proof.
        </InfoNote>
        <ErrorBanner error={prospectiveError} />
        <StatusMessage message={prospectiveStatus} />

        <form onSubmit={submitProspectiveFeedback}>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="prospective-exposure-id">Exposure ID</label>
              <input
                id="prospective-exposure-id"
                type="number"
                min={1}
                step={1}
                list="prospective-exposure-options"
                value={exposureId}
                onChange={(event) => setExposureId(event.target.value)}
                disabled={busy !== null}
              />
              <datalist id="prospective-exposure-options">
                {exposureIdOptions.map((id) => (
                  <option key={id} value={id} />
                ))}
              </datalist>
              <p className="field-hint">
                Use an exposure id from a discovery run with exposure recording enabled.
              </p>
            </div>
            <div className="field">
              <label htmlFor="prospective-kind">Kind</label>
              <select
                id="prospective-kind"
                value={prospectiveKind}
                onChange={(event) =>
                  setProspectiveKind(event.target.value as ProspectiveFeedbackKind)
                }
                disabled={busy !== null}
              >
                <option value="relevant">relevant</option>
                <option value="not_relevant">not_relevant</option>
                <option value="later">later</option>
                <option value="note">note</option>
              </select>
            </div>
            <ContextSelect
              id="prospective-context"
              label="Context (optional)"
              contexts={contexts}
              value={prospectiveContext}
              onChange={setProspectiveContext}
              emptyLabel="No context"
              disabled={busy !== null}
            />
            <div className="field field-wide">
              <label htmlFor="prospective-note">Note (optional, local-only)</label>
              <textarea
                id="prospective-note"
                rows={3}
                maxLength={500}
                value={prospectiveNote}
                onChange={(event) => setProspectiveNote(event.target.value)}
                disabled={busy !== null}
              />
              <p className="field-hint">{prospectiveNote.length}/500 characters</p>
            </div>
          </div>
          <div className="actions">
            <button type="submit" className="button button-primary" disabled={busy !== null}>
              {busy === "prospective-create" ? "Saving…" : "Add prospective feedback"}
            </button>
          </div>
        </form>

        <div className="list-toolbar">
          <h4>Stored prospective feedback</h4>
          <label className="checkbox">
            <input
              type="checkbox"
              checked={showAllProspective}
              onChange={(event) => setShowAllProspective(event.target.checked)}
              disabled={busy !== null}
            />
            Show retracted
          </label>
          <button
            type="button"
            className="button button-secondary button-small"
            onClick={() => setProspectiveVersion((value) => value + 1)}
            disabled={busy !== null || prospectiveLoading}
          >
            Refresh
          </button>
        </div>
        {prospectiveLoading ? (
          <LoadingState label="Loading prospective feedback…" />
        ) : prospectiveFeedback.length === 0 ? (
          <EmptyState>No prospective feedback recorded.</EmptyState>
        ) : (
          <div className="table-wrap">
            <table>
              <caption className="sr-only">Prospective feedback</caption>
              <thead>
                <tr>
                  <th scope="col">ID</th>
                  <th scope="col">Exposure</th>
                  <th scope="col">Kind</th>
                  <th scope="col">Note</th>
                  <th scope="col">Context</th>
                  <th scope="col">Created</th>
                  <th scope="col">Status</th>
                  <th scope="col">Action</th>
                </tr>
              </thead>
              <tbody>
                {prospectiveFeedback.map((feedback) => (
                  <tr key={feedback.feedback_id}>
                    <td>{feedback.feedback_id}</td>
                    <td>#{feedback.exposure_id}</td>
                    <td>{feedback.kind}</td>
                    <td className="note-cell">{feedback.note ?? "—"}</td>
                    <td>{feedback.context_id === null ? "Global" : `#${feedback.context_id}`}</td>
                    <td className="small">{formatTimestamp(feedback.created_at_utc)}</td>
                    <td>
                      {feedback.retracted_at_utc ? (
                        <span className="muted">
                          Retracted {formatTimestamp(feedback.retracted_at_utc)}
                        </span>
                      ) : (
                        "Active"
                      )}
                    </td>
                    <td>
                      {feedback.retracted_at_utc ? (
                        <span className="muted">—</span>
                      ) : (
                        <button
                          type="button"
                          className="button button-danger button-small"
                          onClick={() => retractProspectiveFeedback(feedback)}
                          disabled={busy !== null}
                        >
                          {busy === `prospective-retract-${feedback.feedback_id}`
                            ? "Retracting…"
                            : "Retract"}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="list-toolbar">
          <h4>Prospective report</h4>
          <button
            type="button"
            className="button button-secondary button-small"
            onClick={() => setReportVersion((value) => value + 1)}
            disabled={busy !== null || reportLoading}
          >
            Refresh report
          </button>
        </div>
        {reportLoading ? (
          <LoadingState label="Loading prospective report…" />
        ) : prospectiveReport ? (
          <div className="report">
            <dl className="stats-grid">
              <div>
                <dt>Schema version</dt>
                <dd>{prospectiveReport.schema_version}</dd>
              </div>
              <div>
                <dt>Algorithm version</dt>
                <dd>{prospectiveReport.algorithm_version}</dd>
              </div>
              <div>
                <dt>Exposures total</dt>
                <dd>{prospectiveReport.exposures_total}</dd>
              </div>
              <div>
                <dt>Responded exposures</dt>
                <dd>{prospectiveReport.responded_exposures}</dd>
              </div>
              <div>
                <dt>Response rate</dt>
                <dd>{formatPercent(prospectiveReport.response_rate)}</dd>
              </div>
              <div>
                <dt>Feedback total</dt>
                <dd>{prospectiveReport.feedback_total}</dd>
              </div>
              <div>
                <dt>Active feedback</dt>
                <dd>{prospectiveReport.active_feedback_total}</dd>
              </div>
              <div>
                <dt>Relevant share</dt>
                <dd>{formatPercent(prospectiveReport.relevant_share)}</dd>
              </div>
            </dl>
            <h5>Kind counts</h5>
            <CountList counts={prospectiveReport.kind_counts} emptyText="No feedback recorded." />
            <h5>Limitations</h5>
            {prospectiveReport.limitations.length === 0 ? (
              <p className="muted">No limitations reported.</p>
            ) : (
              <ul className="plain-list">
                {prospectiveReport.limitations.map((limitation, index) => (
                  <li key={`${limitation}-${index}`}>{limitation}</li>
                ))}
              </ul>
            )}
          </div>
        ) : (
          <EmptyState>No prospective report available.</EmptyState>
        )}
      </div>

      <div className="card">
        <h3>Evaluation (optional)</h3>
        <p className="muted">
          Compare the proposed deterministic ranking against the popularity baseline using explicit
          relevance labels at k. Uses the catalog selected above or the bundled demo pair.
        </p>
        <ErrorBanner error={evaluationError} />
        <StatusMessage message={evaluationStatus} />
        <div className="form-grid">
          <div className="field">
            <label htmlFor="evaluation-labels">Evaluation labels JSON file</label>
            <input
              id="evaluation-labels"
              type="file"
              accept=".json,application/json"
              onChange={(event) => {
                const file = event.target.files?.[0] ?? null;
                setLabels(file);
                setLabelsNotice(file ? `Selected ${file.name}` : "");
              }}
              disabled={busy !== null}
            />
            <p className="field-hint">{labels ? labelsNotice || labels.name : "No labels selected."}</p>
          </div>
          <div className="actions">
            <button
              type="button"
              className="button button-secondary"
              onClick={loadDemoEvaluationInputs}
              disabled={busy !== null}
            >
              {busy === "evaluation-demo" ? "Loading demo…" : "Use demo catalog & labels"}
            </button>
          </div>
        </div>
        <form onSubmit={runEvaluation}>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="evaluation-k">k</label>
              <input
                id="evaluation-k"
                type="number"
                min={1}
                max={100}
                step={1}
                value={kInput}
                onChange={(event) => setKInput(event.target.value)}
                disabled={busy !== null}
              />
            </div>
            <ContextSelect
              id="evaluation-context"
              label="Context (optional)"
              contexts={contexts}
              value={evalContext}
              onChange={setEvalContext}
              emptyLabel="Global (no context)"
              disabled={busy !== null}
            />
          </div>
          <div className="actions">
            <button type="submit" className="button button-primary" disabled={busy !== null}>
              {busy === "evaluate" ? "Evaluating…" : "Run evaluation"}
            </button>
          </div>
        </form>
        {busy === "evaluate" ? <LoadingState label="Evaluating rankings…" /> : null}
        {evaluation ? (
          <div className="report">
            <h4>Evaluation report</h4>
            <dl className="stats-grid compact">
              <div>
                <dt>Schema version</dt>
                <dd>{evaluation.schema_version}</dd>
              </div>
              <div>
                <dt>Algorithm version</dt>
                <dd>{evaluation.algorithm_version}</dd>
              </div>
              <div>
                <dt>k</dt>
                <dd>{evaluation.k}</dd>
              </div>
              <div>
                <dt>Catalog size</dt>
                <dd>{evaluation.catalog_size}</dd>
              </div>
              <div>
                <dt>Relevant count</dt>
                <dd>{evaluation.relevant_count}</dd>
              </div>
              <div>
                <dt>Proposed algorithm version</dt>
                <dd>{evaluation.proposed_algorithm_version}</dd>
              </div>
              <div>
                <dt>Baseline algorithm version</dt>
                <dd>{evaluation.baseline_algorithm_version}</dd>
              </div>
            </dl>
            <div className="table-wrap">
              <table>
                <caption className="sr-only">Proposed versus popularity baseline metrics</caption>
                <thead>
                  <tr>
                    <th scope="col">Metric</th>
                    <th scope="col">Proposed</th>
                    <th scope="col">Popularity baseline</th>
                  </tr>
                </thead>
                <tbody>
                  {METRIC_ROWS.map((metric) => (
                    <tr key={metric.key}>
                      <td>{metric.label}</td>
                      <td>{formatMetric(evaluation.proposed[metric.key], metric.percent)}</td>
                      <td>{formatMetric(evaluation.popularity_baseline[metric.key], metric.percent)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <h5>Limitations</h5>
            {evaluation.limitations.length === 0 ? (
              <p className="muted">No limitations reported.</p>
            ) : (
              <ul className="plain-list">
                {evaluation.limitations.map((limitation, index) => (
                  <li key={`${limitation}-${index}`}>{limitation}</li>
                ))}
              </ul>
            )}
          </div>
        ) : (
          <p className="empty-state">No evaluation result yet.</p>
        )}
      </div>
    </section>
  );
}
