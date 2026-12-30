import { describe, expect, it } from "vitest";

import { SonicFacetApiError } from "sonicfacet-sdk";

import {
  formatBytes,
  formatNumber,
  formatPercent,
  formatTimestamp,
  sanitizeText,
  splitTags,
  toUiError,
} from "./helpers";

describe("formatPercent", () => {
  it("formats ratios as bounded percentages", () => {
    expect(formatPercent(0)).toBe("0.0%");
    expect(formatPercent(0.1234)).toBe("12.3%");
    expect(formatPercent(1)).toBe("100.0%");
    expect(formatPercent(0.5, 0)).toBe("50%");
  });

  it("renders missing and non-finite values as a dash", () => {
    expect(formatPercent(null)).toBe("—");
    expect(formatPercent(undefined)).toBe("—");
    expect(formatPercent(Number.NaN)).toBe("—");
    expect(formatPercent(Number.POSITIVE_INFINITY)).toBe("—");
  });
});

describe("formatNumber", () => {
  it("drops trailing zeros but keeps meaningful digits", () => {
    expect(formatNumber(12)).toBe("12");
    expect(formatNumber(12.5)).toBe("12.5");
    expect(formatNumber(12.3456, 2)).toBe("12.35");
    expect(formatNumber(0)).toBe("0");
  });

  it("handles missing and non-finite values", () => {
    expect(formatNumber(null)).toBe("—");
    expect(formatNumber(Number.NaN)).toBe("—");
  });
});

describe("formatBytes", () => {
  it("uses binary units with one decimal above bytes", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(1024)).toBe("1.0 KB");
    expect(formatBytes(1536)).toBe("1.5 KB");
    expect(formatBytes(1024 * 1024 * 3)).toBe("3.0 MB");
  });

  it("rejects invalid sizes", () => {
    expect(formatBytes(-1)).toBe("—");
    expect(formatBytes(undefined)).toBe("—");
  });
});

describe("splitTags", () => {
  it("splits, trims and removes blanks", () => {
    expect(splitTags(" ambient, , synthpop ,")).toEqual(["ambient", "synthpop"]);
  });

  it("de-duplicates case-insensitively while keeping the first spelling", () => {
    expect(splitTags("Dream Pop, dream pop, Indie, INDIE")).toEqual(["Dream Pop", "Indie"]);
  });

  it("returns an empty list for blank input", () => {
    expect(splitTags("")).toEqual([]);
    expect(splitTags(" , ")).toEqual([]);
  });
});

describe("formatTimestamp", () => {
  it("returns the timestamp or a dash", () => {
    expect(formatTimestamp("2026-07-01T12:00:00Z")).toBe("2026-07-01T12:00:00Z");
    expect(formatTimestamp(null)).toBe("—");
    expect(formatTimestamp("   ")).toBe("—");
  });
});

describe("sanitizeText", () => {
  it("strips control characters, collapses whitespace and bounds length", () => {
    expect(sanitizeText("  bad\n\tmessage\u0007  here ")).toBe("bad message here");
    expect(sanitizeText("a".repeat(500))).toHaveLength(300);
  });
});

describe("toUiError", () => {
  it("preserves SDK API error type, status and sanitized message", () => {
    expect(
      toUiError(
        new SonicFacetApiError(422, "validation_error", "artist must not be blank\n", undefined),
      ),
    ).toEqual({ type: "validation_error", status: 422, message: "artist must not be blank" });
  });

  it("preserves plain API-shaped error objects", () => {
    expect(
      toUiError({
        name: "SonicFacetApiError",
        type: "validation_error",
        status: 422,
        message: "artist must not be blank\n",
      }),
    ).toEqual({ type: "validation_error", status: 422, message: "artist must not be blank" });
  });

  it("falls back to HTTP status when an API message is blank", () => {
    expect(toUiError({ type: "not_found", status: 404, message: "   " })).toEqual({
      type: "not_found",
      status: 404,
      message: "HTTP 404",
    });
  });

  it("normalizes network-like TypeError failures", () => {
    expect(toUiError(new TypeError("Failed to fetch"))).toEqual({
      type: "network",
      status: null,
      message: "Could not reach the local service. Check that it is running and try again.",
    });
  });

  it("keeps messages from ordinary errors", () => {
    expect(toUiError(new Error("Could not load bundled demo file (HTTP 404)."))).toEqual({
      type: "error",
      status: null,
      message: "Could not load bundled demo file (HTTP 404).",
    });
  });

  it("handles strings and unknown values", () => {
    expect(toUiError("  bad\tinput ")).toEqual({ type: "error", status: null, message: "bad input" });
    expect(toUiError(42)).toEqual({ type: "unknown", status: null, message: "Unexpected error." });
  });
});
