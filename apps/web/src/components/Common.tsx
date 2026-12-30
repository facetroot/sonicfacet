import type { ReactNode } from "react";

import type { UserContext } from "sonicfacet-sdk";

import type { UiError } from "../helpers";

export function ErrorBanner({
  error,
  onRetry,
}: {
  error: UiError | null;
  onRetry?: () => void;
}) {
  if (!error) {
    return null;
  }
  return (
    <div className="banner banner-error" role="alert">
      <div>
        <strong>
          Error{error.status !== null ? ` · HTTP ${error.status}` : ""} · {error.type}
        </strong>
        <p>{error.message}</p>
      </div>
      {onRetry ? (
        <button type="button" className="button button-secondary" onClick={onRetry}>
          Retry
        </button>
      ) : null}
    </div>
  );
}

export function StatusMessage({ message }: { message: string }) {
  if (!message) {
    return null;
  }
  return (
    <p className="banner banner-status" role="status">
      {message}
    </p>
  );
}

export function InfoNote({
  children,
  tone = "info",
}: {
  children: ReactNode;
  tone?: "info" | "warning";
}) {
  return <div className={`banner banner-${tone}`}>{children}</div>;
}

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return (
    <p className="loading" role="status">
      {label}
    </p>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return <p className="empty-state">{children}</p>;
}

export function CountList({
  counts,
  emptyText = "None recorded.",
}: {
  counts: Record<string, number>;
  emptyText?: string;
}) {
  const entries = Object.entries(counts);
  if (entries.length === 0) {
    return <p className="muted">{emptyText}</p>;
  }
  return (
    <ul className="kv-list">
      {entries.map(([key, value]) => (
        <li key={key}>
          <span>{key}</span>
          <strong>{value}</strong>
        </li>
      ))}
    </ul>
  );
}

export function TagList({
  items,
  emptyText = "None",
}: {
  items: readonly string[];
  emptyText?: string;
}) {
  if (items.length === 0) {
    return <span className="muted">{emptyText}</span>;
  }
  return (
    <ul className="tag-list">
      {items.map((item, index) => (
        <li key={`${item}-${index}`} className="tag">
          {item}
        </li>
      ))}
    </ul>
  );
}

export function ContextSelect({
  id,
  label,
  contexts,
  value,
  onChange,
  emptyLabel,
  disabled = false,
  hint,
}: {
  id: string;
  label: string;
  contexts: UserContext[];
  value: string;
  onChange: (value: string) => void;
  emptyLabel: string;
  disabled?: boolean;
  hint?: string;
}) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        disabled={disabled}
      >
        <option value="">{emptyLabel}</option>
        {contexts.map((context) => (
          <option key={context.context_id} value={context.name}>
            {context.name}
          </option>
        ))}
      </select>
      {hint ? <p className="field-hint">{hint}</p> : null}
    </div>
  );
}
