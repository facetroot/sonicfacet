import { SonicFacetClient } from "sonicfacet-sdk";

/**
 * Base URL for the local SonicFacet API.
 *
 * The SDK rejects an empty baseUrl, so an unset VITE_API_BASE_URL falls back to
 * the current origin. In development Vite proxies `/api` to 127.0.0.1:8000; a
 * production build served by the local API (or behind the same proxy) works the
 * same way. No token is compiled into the bundle.
 */
const configuredBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").trim();

export const API_BASE_URL =
  configuredBaseUrl || (typeof window !== "undefined" ? window.location.origin : "http://127.0.0.1:8000");

export const api = new SonicFacetClient({ baseUrl: API_BASE_URL });
