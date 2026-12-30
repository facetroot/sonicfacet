import { useState } from "react";

import type { EnrichResponse, ImportReport, ImportResponse, ImportSource } from "sonicfacet-sdk";

import { api } from "../client";
import { fetchDemoFile } from "../demo";
import { toUiError, type UiError } from "../helpers";
import { CountList, ErrorBanner, InfoNote, LoadingState, StatusMessage } from "./Common";

function ImportReportView({ report }: { report: ImportReport }) {
  return (
    <div className="report">
      <h4>Import report</h4>
      <dl className="stats-grid">
        <div>
          <dt>Source</dt>
          <dd>{report.source}</dd>
        </div>
        <div>
          <dt>Adapter version</dt>
          <dd>{report.adapter_version}</dd>
        </div>
        <div>
          <dt>Total rows</dt>
          <dd>{report.total_rows}</dd>
        </div>
        <div>
          <dt>Accepted</dt>
          <dd>{report.accepted}</dd>
        </div>
        <div>
          <dt>Rejected</dt>
          <dd>{report.rejected}</dd>
        </div>
        <div>
          <dt>Duplicates</dt>
          <dd>{report.duplicates}</dd>
        </div>
      </dl>
      <div className="split">
        <div>
          <h5>Identity status counts</h5>
          <CountList counts={report.identity_status_counts} />
        </div>
        <div>
          <h5>MBID coverage</h5>
          <CountList counts={report.mbid_coverage} />
        </div>
      </div>
      <h5>Issues</h5>
      {report.issues.length === 0 ? (
        <p className="muted">No rejected or duplicate rows reported.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <caption className="sr-only">Import issues</caption>
            <thead>
              <tr>
                <th scope="col">Kind</th>
                <th scope="col">Row</th>
                <th scope="col">Code</th>
                <th scope="col">Message</th>
              </tr>
            </thead>
            <tbody>
              {report.issues.map((issue, index) => (
                <tr key={`${issue.kind}-${issue.row_number}-${issue.code}-${index}`}>
                  <td>{issue.kind}</td>
                  <td>{issue.row_number}</td>
                  <td>
                    <code>{issue.code}</code>
                  </td>
                  <td>{issue.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function EnrichReportView({ report }: { report: EnrichResponse }) {
  return (
    <div className="report">
      <h4>Metadata enrichment report</h4>
      <dl className="stats-grid">
        <div>
          <dt>Source</dt>
          <dd>{report.source}</dd>
        </div>
        <div>
          <dt>Total records</dt>
          <dd>{report.total_records}</dd>
        </div>
        <div>
          <dt>Accepted</dt>
          <dd>{report.accepted}</dd>
        </div>
        <div>
          <dt>Rejected</dt>
          <dd>{report.rejected}</dd>
        </div>
        <div>
          <dt>Duplicates</dt>
          <dd>{report.duplicates}</dd>
        </div>
      </dl>
      <h5>Issues</h5>
      {report.issues.length === 0 ? (
        <p className="muted">No rejected or duplicate metadata records reported.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <caption className="sr-only">Metadata enrichment issues</caption>
            <thead>
              <tr>
                <th scope="col">Row</th>
                <th scope="col">Code</th>
                <th scope="col">Message</th>
              </tr>
            </thead>
            <tbody>
              {report.issues.map((issue, index) => (
                <tr key={`${issue.row_number}-${issue.code}-${index}`}>
                  <td>{issue.row_number}</td>
                  <td>
                    <code>{issue.code}</code>
                  </td>
                  <td>{issue.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

const SOURCE_LABELS: Record<ImportSource, string> = {
  canonical_json: "canonical_json (JSON)",
  generic_csv: "generic_csv (CSV)",
  lastfm_csv: "lastfm_csv (CSV)",
};

export default function ImportPanel() {
  const [source, setSource] = useState<ImportSource>("canonical_json");
  const [importFile, setImportFile] = useState<File | null>(null);
  const [metadataFile, setMetadataFile] = useState<File | null>(null);
  const [importResult, setImportResult] = useState<ImportResponse | null>(null);
  const [metadataResult, setMetadataResult] = useState<EnrichResponse | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<UiError | null>(null);
  const [status, setStatus] = useState("");

  async function uploadImport() {
    setError(null);
    setStatus("");
    if (!importFile) {
      setError({ type: "validation", status: null, message: "Choose a listening-history file first." });
      return;
    }
    setBusy("import");
    try {
      const response = await api.importFile(source, importFile, importFile.name);
      setImportResult(response);
      setStatus(`Imported ${importFile.name} as batch #${response.batch_id}.`);
    } catch (caught) {
      setError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  async function uploadMetadata() {
    setError(null);
    setStatus("");
    if (!metadataFile) {
      setError({ type: "validation", status: null, message: "Choose a manual metadata JSON file first." });
      return;
    }
    setBusy("metadata");
    try {
      const response = await api.enrichMetadata(metadataFile, "manual_json", metadataFile.name);
      setMetadataResult(response);
      setStatus(`Processed metadata file ${metadataFile.name}.`);
    } catch (caught) {
      setError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  async function loadSyntheticDemo() {
    setError(null);
    setStatus("");
    setBusy("demo");
    try {
      const profileFile = await fetchDemoFile("/demo/synthetic_profile.json", "synthetic_profile.json");
      const metadataFileForDemo = await fetchDemoFile(
        "/demo/synthetic_metadata.json",
        "synthetic_metadata.json",
      );
      const importResponse = await api.importFile("canonical_json", profileFile, profileFile.name);
      setImportResult(importResponse);
      const metadataResponse = await api.enrichMetadata(
        metadataFileForDemo,
        "manual_json",
        metadataFileForDemo.name,
      );
      setMetadataResult(metadataResponse);
      setStatus("Loaded the synthetic demo profile and metadata fixtures into the local store.");
    } catch (caught) {
      setError(toUiError(caught));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="panel" aria-labelledby="import-heading">
      <div className="panel-header">
        <div>
          <p className="eyebrow">Get started</p>
          <h2 id="import-heading">Import &amp; Metadata</h2>
          <p className="lede">
            Load local listening history and optional manual metadata into the local SonicFacet API.
            Uploads stay on this machine.
          </p>
        </div>
      </div>

      <ErrorBanner error={error} />
      <StatusMessage message={status} />

      <div className="card">
        <h3>Synthetic demo</h3>
        <p>
          Upload the bundled synthetic profile and metadata fixtures to explore every view quickly.
          These files contain synthetic data only and are served from this app&apos;s local
          <code> /demo </code> path.
        </p>
        <button
          type="button"
          className="button button-primary"
          onClick={loadSyntheticDemo}
          disabled={busy !== null}
        >
          {busy === "demo" ? "Loading demo…" : "Load synthetic demo"}
        </button>
        {busy === "demo" ? <LoadingState label="Uploading synthetic profile and metadata…" /> : null}
      </div>

      <div className="card">
        <h3>Listening history</h3>
        <p className="muted">
          Choose the adapter that matches your local file. Imports are idempotent; duplicates and
          rejected rows are reported below.
        </p>
        <div className="form-grid">
          <div className="field">
            <label htmlFor="import-source">Source adapter</label>
            <select
              id="import-source"
              value={source}
              onChange={(event) => setSource(event.target.value as ImportSource)}
              disabled={busy !== null}
            >
              {(Object.keys(SOURCE_LABELS) as ImportSource[]).map((value) => (
                <option key={value} value={value}>
                  {SOURCE_LABELS[value]}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="import-file">Listening history file</label>
            <input
              id="import-file"
              type="file"
              accept=".json,.csv,application/json,text/csv"
              onChange={(event) => setImportFile(event.target.files?.[0] ?? null)}
              disabled={busy !== null}
            />
            <p className="field-hint">
              {importFile ? `Selected: ${importFile.name} (${importFile.size} bytes)` : "No file selected."}
            </p>
          </div>
        </div>
        <div className="actions">
          <button
            type="button"
            className="button button-primary"
            onClick={uploadImport}
            disabled={busy !== null || !importFile}
          >
            {busy === "import" ? "Uploading…" : "Upload listening history"}
          </button>
        </div>
        {busy === "import" ? <LoadingState label="Importing and validating rows…" /> : null}
        {importResult ? (
          <>
            <p className="muted">Batch ID: {importResult.batch_id}</p>
            <ImportReportView report={importResult.report} />
          </>
        ) : (
          <p className="empty-state">No import report yet.</p>
        )}
      </div>

      <div className="card">
        <h3>Manual metadata</h3>
        <p className="muted">
          Upload a <code>manual_json</code> metadata file to enrich the profile with declared genres,
          styles, and release years. Provenance, license, and match status stay attached.
        </p>
        <div className="field">
          <label htmlFor="metadata-file">Metadata JSON file</label>
          <input
            id="metadata-file"
            type="file"
            accept=".json,application/json"
            onChange={(event) => setMetadataFile(event.target.files?.[0] ?? null)}
            disabled={busy !== null}
          />
          <p className="field-hint">
            {metadataFile
              ? `Selected: ${metadataFile.name} (${metadataFile.size} bytes)`
              : "No file selected."}
          </p>
        </div>
        <div className="actions">
          <button
            type="button"
            className="button button-primary"
            onClick={uploadMetadata}
            disabled={busy !== null || !metadataFile}
          >
            {busy === "metadata" ? "Uploading…" : "Upload manual metadata"}
          </button>
        </div>
        {busy === "metadata" ? <LoadingState label="Validating and storing metadata records…" /> : null}
        {metadataResult ? (
          <EnrichReportView report={metadataResult} />
        ) : (
          <p className="empty-state">No metadata enrichment report yet.</p>
        )}
      </div>

      <InfoNote>
        <strong>Local-first note:</strong> listening data, metadata, notes, and feedback are stored by
        the local API. This app makes no external requests and collects no telemetry.
      </InfoNote>
    </section>
  );
}
