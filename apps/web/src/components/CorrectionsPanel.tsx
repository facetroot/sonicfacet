import { useEffect, useState, type FormEvent } from "react";

import type {
  ContextCreateRequest,
  FeedbackCreateRequest,
  FeedbackKind,
  OverrideCreateRequest,
  OverrideDirection,
  OverrideTarget,
  UserContext,
  UserFeedback,
  UserOverride,
} from "sonicfacet-sdk";

import { api } from "../client";
import { formatTimestamp, splitTags, toUiError, type UiError } from "../helpers";
import {
  ContextSelect,
  EmptyState,
  ErrorBanner,
  InfoNote,
  LoadingState,
  StatusMessage,
} from "./Common";

interface CorrectionsPanelProps {
  contexts: UserContext[];
  onContextsChanged: () => Promise<void>;
}

function targetLabel(targetType: OverrideTarget, artist: string, track: string | null): string {
  return targetType === "track" && track ? `${artist} — ${track}` : artist;
}

export default function CorrectionsPanel({ contexts, onContextsChanged }: CorrectionsPanelProps) {
  const [error, setError] = useState<UiError | null>(null);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState<string | null>(null);

  // Contexts
  const [contextName, setContextName] = useState("");
  const [contextDescription, setContextDescription] = useState("");
  const [showAllContexts, setShowAllContexts] = useState(false);
  const [contextList, setContextList] = useState<UserContext[]>([]);
  const [contextsLoading, setContextsLoading] = useState(true);
  const [contextsVersion, setContextsVersion] = useState(0);

  // Overrides
  const [overrideTargetType, setOverrideTargetType] = useState<OverrideTarget>("artist");
  const [overrideDirection, setOverrideDirection] = useState<OverrideDirection>("affinity");
  const [overrideArtist, setOverrideArtist] = useState("");
  const [overrideTrack, setOverrideTrack] = useState("");
  const [overrideStart, setOverrideStart] = useState("");
  const [overrideEnd, setOverrideEnd] = useState("");
  const [overrideContext, setOverrideContext] = useState("");
  const [overrides, setOverrides] = useState<UserOverride[]>([]);
  const [showAllOverrides, setShowAllOverrides] = useState(false);
  const [overridesLoading, setOverridesLoading] = useState(true);
  const [overridesVersion, setOverridesVersion] = useState(0);

  // Feedback
  const [feedbackTargetType, setFeedbackTargetType] = useState<OverrideTarget>("artist");
  const [feedbackKind, setFeedbackKind] = useState<FeedbackKind>("preference_shift");
  const [feedbackArtist, setFeedbackArtist] = useState("");
  const [feedbackTrack, setFeedbackTrack] = useState("");
  const [feedbackTags, setFeedbackTags] = useState("");
  const [feedbackNote, setFeedbackNote] = useState("");
  const [feedbackContext, setFeedbackContext] = useState("");
  const [feedbackList, setFeedbackList] = useState<UserFeedback[]>([]);
  const [showAllFeedback, setShowAllFeedback] = useState(false);
  const [feedbackLoading, setFeedbackLoading] = useState(true);
  const [feedbackVersion, setFeedbackVersion] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setContextsLoading(true);
    api
      .listContexts(showAllContexts)
      .then((result) => {
        if (!cancelled) {
          setContextList(result);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(toUiError(caught));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setContextsLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [showAllContexts, contextsVersion]);

  useEffect(() => {
    let cancelled = false;
    setOverridesLoading(true);
    api
      .listOverrides(showAllOverrides)
      .then((result) => {
        if (!cancelled) {
          setOverrides(result);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(toUiError(caught));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setOverridesLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [showAllOverrides, overridesVersion]);

  useEffect(() => {
    let cancelled = false;
    setFeedbackLoading(true);
    api
      .listFeedback(showAllFeedback)
      .then((result) => {
        if (!cancelled) {
          setFeedbackList(result);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(toUiError(caught));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setFeedbackLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [showAllFeedback, feedbackVersion]);

  async function createContext(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setStatus("");
    const name = contextName.trim();
    if (!name) {
      setError({ type: "validation", status: null, message: "Context name is required." });
      return;
    }
    const description = contextDescription.trim();
    setBusy("context-create");
    try {
      const body: ContextCreateRequest = { name, ...(description ? { description } : {}) };
      const created = await api.createContext(body);
      setContextName("");
      setContextDescription("");
      setStatus(`Created context "${created.name}" (#${created.context_id}).`);
      setContextsVersion((value) => value + 1);
      await onContextsChanged();
    } catch (caught) {
      setError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  async function retractContext(context: UserContext) {
    setError(null);
    setStatus("");
    setBusy(`context-retract-${context.context_id}`);
    try {
      await api.retractContext(context.context_id);
      setStatus(`Retracted context "${context.name}" (#${context.context_id}).`);
      setContextsVersion((value) => value + 1);
      await onContextsChanged();
    } catch (caught) {
      setError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  async function createOverride(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setStatus("");
    const artist = overrideArtist.trim();
    if (!artist) {
      setError({ type: "validation", status: null, message: "Artist is required for an override." });
      return;
    }
    const track = overrideTrack.trim();
    if (overrideTargetType === "track" && !track) {
      setError({
        type: "validation",
        status: null,
        message: "Track is required when the override target is a track.",
      });
      return;
    }
    const start = overrideStart.trim();
    const end = overrideEnd.trim();
    const body: OverrideCreateRequest = {
      target_type: overrideTargetType,
      direction: overrideDirection,
      artist,
      ...(overrideTargetType === "track" ? { track } : {}),
      ...(start ? { scope_start_utc: start } : {}),
      ...(end ? { scope_end_utc: end } : {}),
      ...(overrideContext ? { context: overrideContext } : {}),
    };
    setBusy("override-create");
    try {
      const created = await api.createOverride(body);
      setOverrideArtist("");
      setOverrideTrack("");
      setOverrideStart("");
      setOverrideEnd("");
      setStatus(`Created ${created.direction} override #${created.override_id}.`);
      setOverridesVersion((value) => value + 1);
    } catch (caught) {
      setError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  async function retractOverride(override: UserOverride) {
    setError(null);
    setStatus("");
    setBusy(`override-retract-${override.override_id}`);
    try {
      await api.retractOverride(override.override_id);
      setStatus(`Retracted override #${override.override_id}.`);
      setOverridesVersion((value) => value + 1);
    } catch (caught) {
      setError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  async function createFeedback(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setStatus("");
    const artist = feedbackArtist.trim();
    if (!artist) {
      setError({ type: "validation", status: null, message: "Artist is required for feedback." });
      return;
    }
    const track = feedbackTrack.trim();
    if (feedbackTargetType === "track" && !track) {
      setError({
        type: "validation",
        status: null,
        message: "Track is required when the feedback target is a track.",
      });
      return;
    }
    const tags = splitTags(feedbackTags);
    const note = feedbackNote.trim();
    if (feedbackKind === "note_tag" && tags.length === 0 && !note) {
      setError({
        type: "validation",
        status: null,
        message: "note_tag feedback requires at least one tag or a note.",
      });
      return;
    }
    const body: FeedbackCreateRequest = {
      target_type: feedbackTargetType,
      kind: feedbackKind,
      artist,
      tags,
      ...(feedbackTargetType === "track" ? { track } : {}),
      ...(note ? { note } : {}),
      ...(feedbackContext ? { context: feedbackContext } : {}),
    };
    setBusy("feedback-create");
    try {
      const created = await api.createFeedback(body);
      setFeedbackArtist("");
      setFeedbackTrack("");
      setFeedbackTags("");
      setFeedbackNote("");
      setStatus(`Created ${created.kind} feedback #${created.feedback_id}.`);
      setFeedbackVersion((value) => value + 1);
    } catch (caught) {
      setError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  async function retractFeedback(feedback: UserFeedback) {
    setError(null);
    setStatus("");
    setBusy(`feedback-retract-${feedback.feedback_id}`);
    try {
      await api.retractFeedback(feedback.feedback_id);
      setStatus(`Retracted feedback #${feedback.feedback_id}.`);
      setFeedbackVersion((value) => value + 1);
    } catch (caught) {
      setError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="panel" aria-labelledby="corrections-heading">
      <div className="panel-header">
        <div>
          <p className="eyebrow">Correct &amp; declare</p>
          <h2 id="corrections-heading">Corrections</h2>
          <p className="lede">
            Contexts, overrides, and structured feedback are explicit declarations. They are stored
            separately from inferred evidence and never overwrite history silently.
          </p>
        </div>
      </div>

      <InfoNote>
        Declarations are separate from inferred evidence. Unknown is not dislike, and a listen is not
        endorsement. Retracted declarations stay recorded but are excluded from active use.
      </InfoNote>
      <ErrorBanner error={error} />
      <StatusMessage message={status} />

      <div className="card">
        <h3>Contexts</h3>
        <p className="muted">
          Contexts are optional user-defined labels (for example, a listening setting) that can scope
          profile, insights, timeline, overrides, and feedback.
        </p>
        <form className="form-grid" onSubmit={createContext}>
          <div className="field">
            <label htmlFor="context-name">Name</label>
            <input
              id="context-name"
              type="text"
              value={contextName}
              maxLength={100}
              onChange={(event) => setContextName(event.target.value)}
              disabled={busy !== null}
            />
          </div>
          <div className="field">
            <label htmlFor="context-description">Description (optional)</label>
            <input
              id="context-description"
              type="text"
              value={contextDescription}
              maxLength={300}
              onChange={(event) => setContextDescription(event.target.value)}
              disabled={busy !== null}
            />
          </div>
          <div className="actions">
            <button type="submit" className="button button-primary" disabled={busy !== null}>
              {busy === "context-create" ? "Creating…" : "Create context"}
            </button>
          </div>
        </form>

        <div className="list-toolbar">
          <h4>Stored contexts</h4>
          <label className="checkbox">
            <input
              type="checkbox"
              checked={showAllContexts}
              onChange={(event) => setShowAllContexts(event.target.checked)}
              disabled={busy !== null}
            />
            Show retracted
          </label>
          <button
            type="button"
            className="button button-secondary button-small"
            onClick={() => setContextsVersion((value) => value + 1)}
            disabled={busy !== null || contextsLoading}
          >
            Refresh
          </button>
        </div>
        {contextsLoading ? (
          <LoadingState label="Loading contexts…" />
        ) : contextList.length === 0 ? (
          <EmptyState>No contexts yet. Create one above to scope your profile.</EmptyState>
        ) : (
          <div className="table-wrap">
            <table>
              <caption className="sr-only">User contexts</caption>
              <thead>
                <tr>
                  <th scope="col">ID</th>
                  <th scope="col">Name</th>
                  <th scope="col">Description</th>
                  <th scope="col">Normalized</th>
                  <th scope="col">Created</th>
                  <th scope="col">Status</th>
                  <th scope="col">Action</th>
                </tr>
              </thead>
              <tbody>
                {contextList.map((context) => (
                  <tr key={context.context_id}>
                    <td>{context.context_id}</td>
                    <td>{context.name}</td>
                    <td>{context.description ?? "—"}</td>
                    <td className="small">{context.normalized_name}</td>
                    <td className="small">{formatTimestamp(context.created_at_utc)}</td>
                    <td>
                      {context.retracted_at_utc ? (
                        <span className="muted">
                          Retracted {formatTimestamp(context.retracted_at_utc)}
                        </span>
                      ) : (
                        "Active"
                      )}
                    </td>
                    <td>
                      {context.retracted_at_utc ? (
                        <span className="muted">—</span>
                      ) : (
                        <button
                          type="button"
                          className="button button-danger button-small"
                          onClick={() => retractContext(context)}
                          disabled={busy !== null}
                        >
                          {busy === `context-retract-${context.context_id}` ? "Retracting…" : "Retract"}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="card">
        <h3>Overrides</h3>
        <p className="muted">
          Overrides declare an affinity or exclusion for an artist or track, optionally scoped to a
          time range and/or context. Exclusions remove matching events from profile evidence.
        </p>
        <form className="form-grid" onSubmit={createOverride}>
          <div className="field">
            <label htmlFor="override-target-type">Target</label>
            <select
              id="override-target-type"
              value={overrideTargetType}
              onChange={(event) => setOverrideTargetType(event.target.value as OverrideTarget)}
              disabled={busy !== null}
            >
              <option value="artist">artist</option>
              <option value="track">track</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="override-direction">Direction</label>
            <select
              id="override-direction"
              value={overrideDirection}
              onChange={(event) => setOverrideDirection(event.target.value as OverrideDirection)}
              disabled={busy !== null}
            >
              <option value="affinity">affinity</option>
              <option value="exclusion">exclusion</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="override-artist">Artist</label>
            <input
              id="override-artist"
              type="text"
              value={overrideArtist}
              onChange={(event) => setOverrideArtist(event.target.value)}
              disabled={busy !== null}
            />
          </div>
          {overrideTargetType === "track" ? (
            <div className="field">
              <label htmlFor="override-track">Track</label>
              <input
                id="override-track"
                type="text"
                value={overrideTrack}
                onChange={(event) => setOverrideTrack(event.target.value)}
                disabled={busy !== null}
              />
            </div>
          ) : null}
          <div className="field">
            <label htmlFor="override-start">Scope start (UTC ISO, optional)</label>
            <input
              id="override-start"
              type="text"
              placeholder="2025-01-01T00:00:00Z"
              value={overrideStart}
              onChange={(event) => setOverrideStart(event.target.value)}
              disabled={busy !== null}
            />
          </div>
          <div className="field">
            <label htmlFor="override-end">Scope end (UTC ISO, optional)</label>
            <input
              id="override-end"
              type="text"
              placeholder="2026-01-01T00:00:00Z"
              value={overrideEnd}
              onChange={(event) => setOverrideEnd(event.target.value)}
              disabled={busy !== null}
            />
          </div>
          <ContextSelect
            id="override-context"
            label="Context (optional)"
            contexts={contexts}
            value={overrideContext}
            onChange={setOverrideContext}
            emptyLabel="No context"
            disabled={busy !== null}
          />
          <div className="actions">
            <button type="submit" className="button button-primary" disabled={busy !== null}>
              {busy === "override-create" ? "Creating…" : "Create override"}
            </button>
          </div>
        </form>

        <div className="list-toolbar">
          <h4>Stored overrides</h4>
          <label className="checkbox">
            <input
              type="checkbox"
              checked={showAllOverrides}
              onChange={(event) => setShowAllOverrides(event.target.checked)}
              disabled={busy !== null}
            />
            Show retracted
          </label>
          <button
            type="button"
            className="button button-secondary button-small"
            onClick={() => setOverridesVersion((value) => value + 1)}
            disabled={busy !== null || overridesLoading}
          >
            Refresh
          </button>
        </div>
        {overridesLoading ? (
          <LoadingState label="Loading overrides…" />
        ) : overrides.length === 0 ? (
          <EmptyState>No overrides recorded.</EmptyState>
        ) : (
          <div className="table-wrap">
            <table>
              <caption className="sr-only">User overrides</caption>
              <thead>
                <tr>
                  <th scope="col">ID</th>
                  <th scope="col">Direction</th>
                  <th scope="col">Target</th>
                  <th scope="col">Scope</th>
                  <th scope="col">Context</th>
                  <th scope="col">Created</th>
                  <th scope="col">Status</th>
                  <th scope="col">Action</th>
                </tr>
              </thead>
              <tbody>
                {overrides.map((override) => (
                  <tr key={override.override_id}>
                    <td>{override.override_id}</td>
                    <td>{override.direction}</td>
                    <td>
                      {targetLabel(override.target_type, override.artist, override.track)}
                      <br />
                      <span className="muted small">
                        {override.target_type} · normalized: {override.normalized_artist}
                        {override.normalized_track ? ` / ${override.normalized_track}` : ""}
                      </span>
                    </td>
                    <td className="small">
                      {override.scope_start_utc || override.scope_end_utc
                        ? `${formatTimestamp(override.scope_start_utc)} → ${formatTimestamp(override.scope_end_utc)}`
                        : "All time"}
                    </td>
                    <td>{override.context_id === null ? "Global" : `#${override.context_id}`}</td>
                    <td className="small">{formatTimestamp(override.created_at_utc)}</td>
                    <td>
                      {override.retracted_at_utc ? (
                        <span className="muted">
                          Retracted {formatTimestamp(override.retracted_at_utc)}
                        </span>
                      ) : (
                        "Active"
                      )}
                    </td>
                    <td>
                      {override.retracted_at_utc ? (
                        <span className="muted">—</span>
                      ) : (
                        <button
                          type="button"
                          className="button button-danger button-small"
                          onClick={() => retractOverride(override)}
                          disabled={busy !== null}
                        >
                          {busy === `override-retract-${override.override_id}`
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
      </div>

      <div className="card">
        <h3>Feedback</h3>
        <InfoNote>
          Notes are stored locally and are never interpreted automatically. Explicit feedback is a
          declaration, separate from inferred evidence. Avoid writing sensitive personal details in
          notes; exports include them.
        </InfoNote>
        <p className="muted">
          Record a preference shift, revisit, avoid signal, or note/tag for an artist or track,
          optionally attached to a context.
        </p>
        <form className="form-grid" onSubmit={createFeedback}>
          <div className="field">
            <label htmlFor="feedback-kind">Kind</label>
            <select
              id="feedback-kind"
              value={feedbackKind}
              onChange={(event) => setFeedbackKind(event.target.value as FeedbackKind)}
              disabled={busy !== null}
            >
              <option value="preference_shift">preference_shift</option>
              <option value="revisit">revisit</option>
              <option value="avoid">avoid</option>
              <option value="note_tag">note_tag</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="feedback-target-type">Target</label>
            <select
              id="feedback-target-type"
              value={feedbackTargetType}
              onChange={(event) => setFeedbackTargetType(event.target.value as OverrideTarget)}
              disabled={busy !== null}
            >
              <option value="artist">artist</option>
              <option value="track">track</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="feedback-artist">Artist</label>
            <input
              id="feedback-artist"
              type="text"
              value={feedbackArtist}
              onChange={(event) => setFeedbackArtist(event.target.value)}
              disabled={busy !== null}
            />
          </div>
          {feedbackTargetType === "track" ? (
            <div className="field">
              <label htmlFor="feedback-track">Track</label>
              <input
                id="feedback-track"
                type="text"
                value={feedbackTrack}
                onChange={(event) => setFeedbackTrack(event.target.value)}
                disabled={busy !== null}
              />
            </div>
          ) : null}
          <div className="field">
            <label htmlFor="feedback-tags">Tags (comma-separated)</label>
            <input
              id="feedback-tags"
              type="text"
              placeholder="late-night, focus"
              value={feedbackTags}
              onChange={(event) => setFeedbackTags(event.target.value)}
              disabled={busy !== null}
            />
          </div>
          <ContextSelect
            id="feedback-context"
            label="Context (optional)"
            contexts={contexts}
            value={feedbackContext}
            onChange={setFeedbackContext}
            emptyLabel="No context"
            disabled={busy !== null}
          />
          <div className="field field-wide">
            <label htmlFor="feedback-note">Note (optional, local-only, not interpreted)</label>
            <textarea
              id="feedback-note"
              value={feedbackNote}
              maxLength={500}
              rows={3}
              onChange={(event) => setFeedbackNote(event.target.value)}
              disabled={busy !== null}
            />
            <p className="field-hint">{feedbackNote.length}/500 characters</p>
          </div>
          <div className="actions">
            <button type="submit" className="button button-primary" disabled={busy !== null}>
              {busy === "feedback-create" ? "Creating…" : "Create feedback"}
            </button>
          </div>
        </form>

        <div className="list-toolbar">
          <h4>Stored feedback</h4>
          <label className="checkbox">
            <input
              type="checkbox"
              checked={showAllFeedback}
              onChange={(event) => setShowAllFeedback(event.target.checked)}
              disabled={busy !== null}
            />
            Show retracted
          </label>
          <button
            type="button"
            className="button button-secondary button-small"
            onClick={() => setFeedbackVersion((value) => value + 1)}
            disabled={busy !== null || feedbackLoading}
          >
            Refresh
          </button>
        </div>
        {feedbackLoading ? (
          <LoadingState label="Loading feedback…" />
        ) : feedbackList.length === 0 ? (
          <EmptyState>No feedback recorded.</EmptyState>
        ) : (
          <div className="table-wrap">
            <table>
              <caption className="sr-only">User feedback</caption>
              <thead>
                <tr>
                  <th scope="col">ID</th>
                  <th scope="col">Kind</th>
                  <th scope="col">Target</th>
                  <th scope="col">Tags</th>
                  <th scope="col">Note</th>
                  <th scope="col">Context</th>
                  <th scope="col">Created</th>
                  <th scope="col">Status</th>
                  <th scope="col">Action</th>
                </tr>
              </thead>
              <tbody>
                {feedbackList.map((feedback) => (
                  <tr key={feedback.feedback_id}>
                    <td>{feedback.feedback_id}</td>
                    <td>{feedback.kind}</td>
                    <td>
                      {targetLabel(feedback.target_type, feedback.artist, feedback.track)}
                      <br />
                      <span className="muted small">{feedback.target_type}</span>
                    </td>
                    <td>
                      {feedback.tags.length === 0 ? (
                        <span className="muted">—</span>
                      ) : (
                        <ul className="tag-list">
                          {feedback.tags.map((tag, index) => (
                            <li key={`${tag}-${index}`} className="tag">
                              {tag}
                            </li>
                          ))}
                        </ul>
                      )}
                    </td>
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
                          onClick={() => retractFeedback(feedback)}
                          disabled={busy !== null}
                        >
                          {busy === `feedback-retract-${feedback.feedback_id}`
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
      </div>
    </section>
  );
}
