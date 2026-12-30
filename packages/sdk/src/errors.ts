/**
 * Error raised when the SonicFacet API responds with a non-success status.
 *
 * Messages are value-free: only the server-provided error type/message (when
 * present) or a safe fallback is exposed, never raw request payloads.
 */
export class SonicFacetApiError extends Error {
  readonly status: number;
  readonly type: string;
  readonly body: unknown;

  constructor(status: number, type: string, message: string, body: unknown) {
    super(message);
    this.name = "SonicFacetApiError";
    this.status = status;
    this.type = type;
    this.body = body;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Build an API error from a parsed response body and HTTP status.
 * Expects the API shape `{ error: { type, message } }` when available.
 */
export function apiErrorFromBody(
  status: number,
  statusText: string,
  body: unknown,
): SonicFacetApiError {
  let type = "unknown";
  let message = `HTTP ${status}${statusText ? ` ${statusText}` : ""}`;

  if (isRecord(body) && isRecord(body.error)) {
    const error = body.error;
    if (typeof error.type === "string" && error.type.trim() !== "") {
      type = error.type;
    }
    if (typeof error.message === "string" && error.message.trim() !== "") {
      message = error.message;
    }
  }

  return new SonicFacetApiError(status, type, message, body);
}
