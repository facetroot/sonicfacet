/** Pure formatting and error-normalization helpers for the reference app. */

import { SonicFacetApiError } from "sonicfacet-sdk";

export interface UiError {
  type: string;
  message: string;
  status: number | null;
}

const MAX_ERROR_LENGTH = 300;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Remove control characters, collapse whitespace, trim and bound length. */
export function sanitizeText(raw: string, maxLength = MAX_ERROR_LENGTH): string {
  return raw
    .replace(/[\u0000-\u001f\u007f]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, maxLength);
}

/** Format a 0..1 ratio as a percentage; missing or non-finite values render as a dash. */
export function formatPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  return `${(value * 100).toFixed(digits)}%`;
}

/** Format a finite number without trailing zeros; missing values render as a dash. */
export function formatNumber(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  const fixed = value.toFixed(digits);
  if (!fixed.includes(".")) {
    return fixed;
  }
  return fixed.replace(/0+$/, "").replace(/\.$/, "");
}

/** Format a byte count using binary units (B, KB, MB, GB). */
export function formatBytes(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value) || value < 0) {
    return "—";
  }
  if (value < 1024) {
    return `${Math.round(value)} B`;
  }
  const units = ["KB", "MB", "GB", "TB"];
  let scaled = value / 1024;
  let unitIndex = 0;
  while (scaled >= 1024 && unitIndex < units.length - 1) {
    scaled /= 1024;
    unitIndex += 1;
  }
  return `${scaled.toFixed(1)} ${units[unitIndex]}`;
}

/** Split comma-separated tags, trimming blanks and de-duplicating case-insensitively. */
export function splitTags(raw: string): string[] {
  const seen = new Set<string>();
  const tags: string[] = [];
  for (const part of raw.split(",")) {
    const tag = part.trim();
    if (!tag) {
      continue;
    }
    const key = tag.toLocaleLowerCase();
    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    tags.push(tag);
  }
  return tags;
}

/** Render an ISO timestamp as-is, or a dash when absent. */
export function formatTimestamp(value: string | null | undefined): string {
  if (!value) {
    return "—";
  }
  const trimmed = value.trim();
  return trimmed === "" ? "—" : trimmed;
}

/** Normalize an SDK/API/network failure into a safe, displayable shape. */
export function toUiError(error: unknown): UiError {
  if (error instanceof SonicFacetApiError) {
    const status = Number.isFinite(error.status) ? error.status : null;
    return {
      type: sanitizeText(error.type) || "api_error",
      message: sanitizeText(error.message) || (status !== null ? `HTTP ${status}` : "Request failed"),
      status,
    };
  }

  if (
    isRecord(error) &&
    typeof error.type === "string" &&
    typeof error.message === "string" &&
    typeof error.status === "number"
  ) {
    const status = Number.isFinite(error.status) ? error.status : null;
    return {
      type: sanitizeText(error.type) || "api_error",
      message: sanitizeText(error.message) || (status !== null ? `HTTP ${status}` : "Request failed"),
      status,
    };
  }

  if (error instanceof Error) {
    const raw = sanitizeText(error.message);
    const looksLikeNetworkFailure =
      error.name === "TypeError" && /fetch|network|load failed/i.test(error.message);
    if (looksLikeNetworkFailure) {
      return {
        type: "network",
        message: "Could not reach the local service. Check that it is running and try again.",
        status: null,
      };
    }
    return { type: "error", message: raw || "Unexpected error.", status: null };
  }

  if (typeof error === "string") {
    return { type: "error", message: sanitizeText(error) || "Unexpected error.", status: null };
  }

  return { type: "unknown", message: "Unexpected error.", status: null };
}
