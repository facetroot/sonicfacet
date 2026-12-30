import { useState } from "react";

import type { ExportBundle, ProfileRegressionReport, RestoreReport } from "sonicfacet-sdk";

import { api } from "../client";
import { formatTimestamp, toUiError, type UiError } from "../helpers";
import {
  EmptyState,
  ErrorBanner,
  InfoNote,
  LoadingState,
  StatusMessage,
} from "./Common";

interface ExportPanelProps {
  onContextsChanged: () => Promise<void>;
}

const RESTORE_ROWS: Array<[keyof RestoreReport, string]> = [
  ["import_batches_restored", "Import batches restored"],
  ["import_batches_skipped", "Import batches skipped"],
  ["events_restored", "Events restored"],
  ["events_skipped", "Events skipped"],
  ["overrides_restored", "Overrides restored"],
  ["overrides_skipped", "Overrides skipped"],
  ["profile_snapshots_restored", "Profile snapshots restored"],
  ["profile_snapshots_skipped", "Profile snapshots skipped"],
  ["metadata_records_restored", "Metadata records restored"],
  ["metadata_records_skipped", "Metadata records skipped"],
  ["contexts_restored", "Contexts restored"],
  ["contexts_skipped", "Contexts skipped"],
  ["feedback_restored", "Feedback restored"],
  ["feedback_skipped", "Feedback skipped"],
  ["discovery_exposures_restored", "Discovery exposures restored"],
  ["discovery_exposures_skipped", "Discovery exposures skipped"],
  ["prospective_feedback_restored", "Prospective feedback restored"],
  ["prospective_feedback_skipped", "Prospective feedback skipped"],
];

interface ExportInfo {
  filename: string;
  applicationVersion: string;
  schemaVersion: string;
  exportedAt: string;
  counts: Array<{ label: string; value: number }>;
}

function downloadJson(filename: string, bundle: ExportBundle): void {
  const blob = new Blob([JSON.stringify(bundle, null, 2)], {
    type: "application/json",
  });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}

export default function ExportPanel({ onContextsChanged }: ExportPanelProps) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<UiError | null>(null);
  const [status, setStatus] = useState("");

  const [exportInfo, setExportInfo] = useState<ExportInfo | null>(null);

  const [restoreFile, setRestoreFile] = useState<File | null>(null);
  const [restoreReport, setRestoreReport] = useState<RestoreReport | null>(null);

  const [beforeFile, setBeforeFile] = useState<File | null>(null);
  const [afterFile, setAfterFile] = useState<File | null>(null);
  const [regression, setRegression] = useState<ProfileRegressionReport | null>(null);

  async function exportBundle() {
    setError(null);
    setStatus("");
    setBusy("export");
    try {
      const bundle = await api.exportBundle();
      const safeTimestamp = bundle.exported_at_utc.replace(/[:.]/g, "-");
      const filename = `sonicfacet-export-${safeTimestamp}.json`;
      downloadJson(filename, bundle);
      setExportInfo({
        filename,
        applicationVersion: bundle.application_version,
        schemaVersion: bundle.schema_version,
        exportedAt: bundle.exported_at_utc,
        counts: [
          { label: "Import batches", value: bundle.import_batches.length },
          { label: "Events", value: bundle.events.length },
          { label: "Overrides", value: bundle.overrides.length },
          { label: "Profile snapshots", value: bundle.profile_snapshots.length },
          { label: "Metadata records", value: bundle.metadata_records.length },
          { label: "Contexts", value: bundle.contexts.length },
          { label: "User feedback", value: bundle.user_feedback.length },
          { label: "Discovery exposures", value: bundle.discovery_exposures.length },
          { label: "Prospective feedback", value: bundle.prospective_feedback.length },
        ],
      });
      setStatus(`Exported the local bundle as ${filename}.`);
    } catch (caught) {
      setError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  async function restoreBundle() {
    setError(null);
    setStatus("");
    if (!restoreFile) {
      setError({
        type: "validation",
        status: null,
        message: "Choose an export JSON file to restore first.",
      });
      return;
    }
    setBusy("restore");
    try {
      const report = await api.restore(restoreFile, restoreFile.name);
      setRestoreReport(report);
      setStatus(
        `Restore finished: ${report.events_restored} event(s) restored, ${report.events_skipped} skipped.`,
      );
      await onContextsChanged();
    } catch (caught) {
      setError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  async function runRegression() {
    setError(null);
    setStatus("");
    if (!beforeFile || !afterFile) {
      setError({
        type: "validation",
        status: null,
        message: "Choose both a before export file and an after export file.",
      });
      return;
    }
    setBusy("regress");
    try {
      const report = await api.regress(beforeFile, afterFile, {
        before: beforeFile.name,
        after: afterFile.name,
      });
      setRegression(report);
      setStatus(
        `Compared profiles: ${report.changed ? "profile changed" : "no profile change detected"}.`,
      );
    } catch (caught) {
      setError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="panel" aria-labelledby="export-heading">
      <div className="panel-header">
        <div>
          <p className="eyebrow">Own your data</p>
          <h2 id="export-heading">Export, Restore &amp; Regress</h2>
          <p className="lede">
            Download a local JSON bundle, restore one into the local store, or compare two exported
            profiles for regressions.
          </p>
        </div>
      </div>

      <InfoNote tone="warning">
        <strong>Personal data warning:</strong> an export bundle contains your local listening
        history, metadata, contexts, overrides, discovery exposures, feedback, and free-text notes.
        Store it privately; do not commit or share it publicly. Restore merges records into the
        local store and leaves existing records in place.
      </InfoNote>
      <ErrorBanner error={error} />
      <StatusMessage message={status} />

      <div className="card">
        <h3>Export local bundle</h3>
        <p className="muted">
          Fetches the bundle from the local API and downloads it as a JSON file in this browser. No
          data leaves this machine.
        </p>
        <div className="actions">
          <button
            type="button"
            className="button button-primary"
            onClick={exportBundle}
            disabled={busy !== null}
          >
            {busy === "export" ? "Exporting…" : "Export bundle"}
          </button>
        </div>
        {busy === "export" ? <LoadingState label="Building local export bundle…" /> : null}
        {exportInfo ? (
          <div className="report">
            <h4>Export summary</h4>
            <p className="muted small">
              Downloaded <code>{exportInfo.filename}</code>
            </p>
            <dl className="stats-grid compact">
              <div>
                <dt>Application version</dt>
                <dd>{exportInfo.applicationVersion}</dd>
              </div>
              <div>
                <dt>Schema version</dt>
                <dd>{exportInfo.schemaVersion}</dd>
              </div>
              <div>
                <dt>Exported at (UTC)</dt>
                <dd className="small">{formatTimestamp(exportInfo.exportedAt)}</dd>
              </div>
            </dl>
            <dl className="stats-grid compact">
              {exportInfo.counts.map((entry) => (
                <div key={entry.label}>
                  <dt>{entry.label}</dt>
                  <dd>{entry.value}</dd>
                </div>
              ))}
            </dl>
          </div>
        ) : (
          <p className="empty-state">No export downloaded in this session yet.</p>
        )}
      </div>

      <div className="card">
        <h3>Restore bundle</h3>
        <p className="muted">
          Upload a previously exported JSON bundle. Duplicate records are skipped and reported; the
          local store is not cleared.
        </p>
        <div className="field">
          <label htmlFor="restore-file">Export JSON file</label>
          <input
            id="restore-file"
            type="file"
            accept=".json,application/json"
            onChange={(event) => setRestoreFile(event.target.files?.[0] ?? null)}
            disabled={busy !== null}
          />
          <p className="field-hint">
            {restoreFile ? `Selected: ${restoreFile.name}` : "No file selected."}
          </p>
        </div>
        <div className="actions">
          <button
            type="button"
            className="button button-primary"
            onClick={restoreBundle}
            disabled={busy !== null || !restoreFile}
          >
            {busy === "restore" ? "Restoring…" : "Restore bundle"}
          </button>
        </div>
        {busy === "restore" ? <LoadingState label="Restoring bundle into local store…" /> : null}
        {restoreReport ? (
          <div className="report">
            <h4>Restore report</h4>
            <div className="table-wrap">
              <table>
                <caption className="sr-only">Restore report counts</caption>
                <thead>
                  <tr>
                    <th scope="col">Category</th>
                    <th scope="col">Count</th>
                  </tr>
                </thead>
                <tbody>
                  {RESTORE_ROWS.map(([key, label]) => (
                    <tr key={key}>
                      <td>{label}</td>
                      <td>{restoreReport[key]}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          <p className="empty-state">No restore report yet.</p>
        )}
      </div>

      <div className="card">
        <h3>Profile regression check</h3>
        <p className="muted">
          Compare two exported bundles (for example, before and after a code or data change). The
          report explains event deltas, window changes, metadata changes, and whether overrides were
          preserved.
        </p>
        <div className="form-grid">
          <div className="field">
            <label htmlFor="regress-before">Before export JSON</label>
            <input
              id="regress-before"
              type="file"
              accept=".json,application/json"
              onChange={(event) => setBeforeFile(event.target.files?.[0] ?? null)}
              disabled={busy !== null}
            />
            <p className="field-hint">{beforeFile ? `Selected: ${beforeFile.name}` : "No file selected."}</p>
          </div>
          <div className="field">
            <label htmlFor="regress-after">After export JSON</label>
            <input
              id="regress-after"
              type="file"
              accept=".json,application/json"
              onChange={(event) => setAfterFile(event.target.files?.[0] ?? null)}
              disabled={busy !== null}
            />
            <p className="field-hint">{afterFile ? `Selected: ${afterFile.name}` : "No file selected."}</p>
          </div>
        </div>
        <div className="actions">
          <button
            type="button"
            className="button button-primary"
            onClick={runRegression}
            disabled={busy !== null || !beforeFile || !afterFile}
          >
            {busy === "regress" ? "Comparing…" : "Compare profiles"}
          </button>
        </div>
        {busy === "regress" ? <LoadingState label="Comparing before and after profiles…" /> : null}
        {regression ? (
          <div className="report">
            <h4>Regression report</h4>
            <dl className="stats-grid compact">
              <div>
                <dt>Schema version</dt>
                <dd>{regression.schema_version}</dd>
              </div>
              <div>
                <dt>Algorithm version</dt>
                <dd>{regression.algorithm_version}</dd>
              </div>
              <div>
                <dt>Changed</dt>
                <dd>{regression.changed ? "Yes" : "No"}</dd>
              </div>
              <div>
                <dt>Schema changed</dt>
                <dd>{regression.schema_changed ? "Yes" : "No"}</dd>
              </div>
              <div>
                <dt>Algorithm changed</dt>
                <dd>{regression.algorithm_changed ? "Yes" : "No"}</dd>
              </div>
              <div>
                <dt>Events delta</dt>
                <dd>{regression.events_delta}</dd>
              </div>
              <div>
                <dt>Excluded by override delta</dt>
                <dd>{regression.excluded_by_override_delta}</dd>
              </div>
              <div>
                <dt>Metadata signals changed</dt>
                <dd>{regression.metadata_signals_changed ? "Yes" : "No"}</dd>
              </div>
              <div>
                <dt>Overrides preserved</dt>
                <dd>{regression.overrides_preserved ? "Yes" : "No"}</dd>
              </div>
            </dl>
            <h5>Explanations</h5>
            {regression.explanations.length === 0 ? (
              <p className="muted">No explanations reported.</p>
            ) : (
              <ul className="plain-list">
                {regression.explanations.map((explanation, index) => (
                  <li key={`${explanation}-${index}`}>{explanation}</li>
                ))}
              </ul>
            )}
            <h5>Window comparison</h5>
            {regression.windows.length === 0 ? (
              <EmptyState>No window comparison data returned.</EmptyState>
            ) : (
              <div className="table-wrap">
                <table>
                  <caption className="sr-only">Regression window comparison</caption>
                  <thead>
                    <tr>
                      <th scope="col">Window</th>
                      <th scope="col">Before events</th>
                      <th scope="col">After events</th>
                      <th scope="col">Before top artist</th>
                      <th scope="col">After top artist</th>
                      <th scope="col">Changed</th>
                    </tr>
                  </thead>
                  <tbody>
                    {regression.windows.map((window) => (
                      <tr key={window.window}>
                        <td>{window.window}</td>
                        <td>{window.before_events}</td>
                        <td>{window.after_events}</td>
                        <td>{window.before_top_artist ?? "—"}</td>
                        <td>{window.after_top_artist ?? "—"}</td>
                        <td>{window.changed ? "Yes" : "No"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        ) : (
          <p className="empty-state">No regression report yet.</p>
        )}
      </div>
    </section>
  );
}
