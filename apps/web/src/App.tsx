import { useCallback, useEffect, useState, type ReactNode } from "react";

import type { HealthResponse, UserContext, VersionInfo } from "sonicfacet-sdk";

import AboutPanel from "./components/AboutPanel";
import { ErrorBanner } from "./components/Common";
import CorrectionsPanel from "./components/CorrectionsPanel";
import DiscoverPanel from "./components/DiscoverPanel";
import ExportPanel from "./components/ExportPanel";
import ImportPanel from "./components/ImportPanel";
import InsightsTimelinePanel from "./components/InsightsTimelinePanel";
import OverviewPanel from "./components/OverviewPanel";
import { api } from "./client";
import { toUiError, type UiError } from "./helpers";

type TabId = "import" | "overview" | "insights" | "corrections" | "discover" | "export" | "about";

const NAV_ITEMS: Array<{ id: TabId; label: string; hint: string }> = [
  { id: "import", label: "Import & Metadata", hint: "Files and synthetic demo" },
  { id: "overview", label: "Overview & Profile", hint: "Coverage, windows, metadata" },
  { id: "insights", label: "Insights & Timeline", hint: "Observations and periods" },
  { id: "corrections", label: "Corrections", hint: "Contexts, overrides, feedback" },
  { id: "discover", label: "Discover & Prospective", hint: "Rankings, exposures, evaluation" },
  { id: "export", label: "Export & Restore", hint: "Bundle, restore, regress" },
  { id: "about", label: "About & Privacy", hint: "Connection and limitations" },
];

export default function App() {
  const [tab, setTab] = useState<TabId>("import");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [version, setVersion] = useState<VersionInfo | null>(null);
  const [healthLoading, setHealthLoading] = useState(true);
  const [healthError, setHealthError] = useState<UiError | null>(null);
  const [contexts, setContexts] = useState<UserContext[]>([]);
  const [selectedContext, setSelectedContext] = useState("");

  const refreshHealth = useCallback(async () => {
    setHealthLoading(true);
    setHealthError(null);
    try {
      const [healthResult, versionResult] = await Promise.all([api.health(), api.version()]);
      setHealth(healthResult);
      setVersion(versionResult);
    } catch (caught) {
      setHealth(null);
      setVersion(null);
      setHealthError(toUiError(caught));
    } finally {
      setHealthLoading(false);
    }
  }, []);

  const refreshContexts = useCallback(async () => {
    try {
      const list = await api.listContexts(false);
      setContexts(list);
    } catch {
      // Panels that render context lists surface their own load errors.
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
    void refreshContexts();
  }, [refreshHealth, refreshContexts]);

  useEffect(() => {
    if (selectedContext && !contexts.some((context) => context.name === selectedContext)) {
      setSelectedContext("");
    }
  }, [contexts, selectedContext]);

  const activeNav = NAV_ITEMS.find((item) => item.id === tab);
  const connectionLabel = healthLoading
    ? "Checking API…"
    : health
      ? `API ${health.status} · v${health.version}`
      : "API unreachable";
  const connectionClass = healthLoading ? "pending" : health ? "ok" : "off";

  let panel: ReactNode;
  switch (tab) {
    case "import":
      panel = <ImportPanel />;
      break;
    case "overview":
      panel = (
        <OverviewPanel
          contexts={contexts}
          selectedContext={selectedContext}
          onSelectContext={setSelectedContext}
          onRefreshContexts={refreshContexts}
        />
      );
      break;
    case "insights":
      panel = (
        <InsightsTimelinePanel
          contexts={contexts}
          selectedContext={selectedContext}
          onSelectContext={setSelectedContext}
        />
      );
      break;
    case "corrections":
      panel = <CorrectionsPanel contexts={contexts} onContextsChanged={refreshContexts} />;
      break;
    case "discover":
      panel = <DiscoverPanel contexts={contexts} />;
      break;
    case "export":
      panel = <ExportPanel onContextsChanged={refreshContexts} />;
      break;
    case "about":
      panel = (
        <AboutPanel
          health={health}
          version={version}
          healthLoading={healthLoading}
          healthError={healthError}
          onRetryHealth={() => {
            void refreshHealth();
          }}
        />
      );
      break;
  }

  return (
    <>
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>
      <div className="app-shell">
        <aside className="sidebar">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">
              SF
            </span>
            <div>
              <strong>SonicFacet</strong>
              <span className="muted small">Experience · v0.5 dev</span>
            </div>
          </div>
          <nav className="nav" aria-label="Primary">
            {NAV_ITEMS.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`nav-button${tab === item.id ? " active" : ""}`}
                aria-current={tab === item.id ? "page" : undefined}
                onClick={() => setTab(item.id)}
              >
                <span className="nav-label">{item.label}</span>
                <span className="nav-hint">{item.hint}</span>
              </button>
            ))}
          </nav>
          <div className="sidebar-footer">
            <p className="small muted">No telemetry. Local API and bundled fixtures only.</p>
            {version ? (
              <p className="small muted">
                Profile schema {version.profile_schema_version} · algorithm{" "}
                {version.profile_algorithm_version}
              </p>
            ) : null}
          </div>
        </aside>

        <div className="content-column">
          <header className="topbar">
            <div>
              <p className="eyebrow">Local-first taste engine</p>
              <h1>SonicFacet Experience</h1>
              <p className="muted small current-view">
                Current view: {activeNav?.label ?? "SonicFacet"}
              </p>
            </div>
            <div className="topbar-meta">
              <span className={`status-pill ${connectionClass}`} role="status">
                {connectionLabel}
              </span>
              <button
                type="button"
                className="button button-secondary button-small"
                onClick={() => {
                  void refreshHealth();
                }}
                disabled={healthLoading}
              >
                Recheck connection
              </button>
            </div>
          </header>

          <main id="main-content" className="main" tabIndex={-1}>
            {healthError && tab !== "about" ? (
              <ErrorBanner
                error={healthError}
                onRetry={() => {
                  void refreshHealth();
                }}
              />
            ) : null}
            {panel}
            <footer className="app-footer muted small">
              SonicFacet Experience · local-first reference app · no telemetry · data stays on this
              machine
            </footer>
          </main>
        </div>
      </div>
    </>
  );
}
