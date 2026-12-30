import { apiErrorFromBody } from "./errors.js";
import type {
  ContextCreateRequest,
  DiscoverOptions,
  DiscoveryResponse,
  EnrichResponse,
  EvaluateOptions,
  EvaluationReport,
  ExportBundle,
  FeedbackCreateRequest,
  FileInput,
  HealthResponse,
  ImportResponse,
  ImportSource,
  InsightReport,
  ProfileRegressionReport,
  ProspectiveFeedback,
  ProspectiveFeedbackCreateRequest,
  ProspectiveReport,
  RestoreReport,
  SimilarOptions,
  SonicFacetClientOptions,
  TasteProfile,
  TimelineOptions,
  TimelineReport,
  UserContext,
  UserFeedback,
  UserOverride,
  OverrideCreateRequest,
  VersionInfo,
} from "./types.js";

type QueryValue = string | number | boolean | null | undefined;
type FormFieldValue = string | number | boolean | null | undefined;

export interface RegressionFilenames {
  before?: string;
  after?: string;
}

function buildQuery(params: Record<string, QueryValue>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null) {
      continue;
    }
    search.append(key, String(value));
  }
  const query = search.toString();
  return query ? `?${query}` : "";
}

function toBlob(file: FileInput): Blob {
  if (typeof Blob !== "undefined" && file instanceof Blob) {
    return file;
  }
  if (typeof file === "string") {
    return new Blob([file], { type: "application/octet-stream" });
  }
  return new Blob([file as unknown as BlobPart], { type: "application/octet-stream" });
}

function appendFile(form: FormData, field: string, file: FileInput, filename: string): void {
  form.append(field, toBlob(file), filename);
}

function appendField(form: FormData, field: string, value: FormFieldValue): void {
  if (value === undefined || value === null) {
    return;
  }
  if (typeof value === "boolean") {
    form.append(field, value ? "true" : "false");
    return;
  }
  form.append(field, String(value));
}

/**
 * Typed client for the local SonicFacet REST API (`/api/v1`).
 *
 * Uses the global `fetch` unless a custom implementation is injected. The
 * client performs no retries and emits no telemetry.
 */
export class SonicFacetClient {
  private readonly baseUrl: string;
  private readonly token: string | undefined;
  private readonly fetchImpl: typeof fetch;

  constructor(options: SonicFacetClientOptions) {
    if (!options || typeof options.baseUrl !== "string" || options.baseUrl.trim() === "") {
      throw new TypeError("SonicFacetClient requires a non-empty baseUrl");
    }
    this.baseUrl = options.baseUrl.trim().replace(/\/+$/, "");
    this.token = options.token;
    this.fetchImpl = options.fetch ?? globalThis.fetch;
  }

  // -------------------------------------------------------------------------
  // Request helpers
  // -------------------------------------------------------------------------

  private url(path: string, params?: Record<string, QueryValue>): string {
    const query = params ? buildQuery(params) : "";
    return `${this.baseUrl}/api/v1${path}${query}`;
  }

  private headers(extra?: Record<string, string>): Record<string, string> {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (this.token !== undefined && this.token !== "") {
      headers.Authorization = `Bearer ${this.token}`;
    }
    if (extra) {
      Object.assign(headers, extra);
    }
    return headers;
  }

  private async parseResponse<T>(response: Response): Promise<T> {
    const text = await response.text();
    let body: unknown = undefined;
    if (text.length > 0) {
      try {
        body = JSON.parse(text);
      } catch {
        body = text;
      }
    }
    if (!response.ok) {
      throw apiErrorFromBody(response.status, response.statusText ?? "", body);
    }
    return body as T;
  }

  private async requestJson<T>(
    method: "GET" | "POST" | "DELETE",
    path: string,
    options: { params?: Record<string, QueryValue>; body?: unknown } = {},
  ): Promise<T> {
    const init: RequestInit = {
      method,
      headers: this.headers(),
    };
    if (options.body !== undefined) {
      init.headers = this.headers({ "Content-Type": "application/json" });
      init.body = JSON.stringify(options.body);
    }
    const response = await this.fetchImpl(this.url(path, options.params), init);
    return this.parseResponse<T>(response);
  }

  private async requestMultipart<T>(path: string, form: FormData): Promise<T> {
    const response = await this.fetchImpl(this.url(path), {
      method: "POST",
      headers: this.headers(),
      body: form,
    });
    return this.parseResponse<T>(response);
  }

  // -------------------------------------------------------------------------
  // Health and version
  // -------------------------------------------------------------------------

  health(): Promise<HealthResponse> {
    return this.requestJson<HealthResponse>("GET", "/health");
  }

  version(): Promise<VersionInfo> {
    return this.requestJson<VersionInfo>("GET", "/version");
  }

  // -------------------------------------------------------------------------
  // Imports and metadata enrichment
  // -------------------------------------------------------------------------

  importFile(
    source: ImportSource,
    file: FileInput,
    filename = "upload",
  ): Promise<ImportResponse> {
    const form = new FormData();
    form.append("source", source);
    appendFile(form, "file", file, filename);
    return this.requestMultipart<ImportResponse>("/imports", form);
  }

  enrichMetadata(
    file: FileInput,
    source = "manual_json",
    filename = "upload",
  ): Promise<EnrichResponse> {
    const form = new FormData();
    form.append("source", source);
    appendFile(form, "file", file, filename);
    return this.requestMultipart<EnrichResponse>("/metadata/enrich", form);
  }

  // -------------------------------------------------------------------------
  // Profile, insights, timeline
  // -------------------------------------------------------------------------

  getProfile(context?: string): Promise<TasteProfile> {
    return this.requestJson<TasteProfile>("GET", "/profile", {
      params: { context },
    });
  }

  getInsights(context?: string): Promise<InsightReport> {
    return this.requestJson<InsightReport>("GET", "/insights", {
      params: { context },
    });
  }

  getTimeline(options: TimelineOptions = {}): Promise<TimelineReport> {
    return this.requestJson<TimelineReport>("GET", "/timeline", {
      params: {
        days: options.days,
        periods: options.periods,
        context: options.context,
      },
    });
  }

  // -------------------------------------------------------------------------
  // Overrides
  // -------------------------------------------------------------------------

  listOverrides(all?: boolean): Promise<UserOverride[]> {
    return this.requestJson<UserOverride[]>("GET", "/overrides", {
      params: { all },
    });
  }

  createOverride(body: OverrideCreateRequest): Promise<UserOverride> {
    return this.requestJson<UserOverride>("POST", "/overrides", { body });
  }

  retractOverride(id: number): Promise<UserOverride> {
    return this.requestJson<UserOverride>("DELETE", `/overrides/${encodeURIComponent(String(id))}`);
  }

  // -------------------------------------------------------------------------
  // Contexts
  // -------------------------------------------------------------------------

  listContexts(all?: boolean): Promise<UserContext[]> {
    return this.requestJson<UserContext[]>("GET", "/contexts", {
      params: { all },
    });
  }

  createContext(body: ContextCreateRequest): Promise<UserContext> {
    return this.requestJson<UserContext>("POST", "/contexts", { body });
  }

  retractContext(id: number): Promise<UserContext> {
    return this.requestJson<UserContext>("DELETE", `/contexts/${encodeURIComponent(String(id))}`);
  }

  // -------------------------------------------------------------------------
  // Feedback
  // -------------------------------------------------------------------------

  listFeedback(all?: boolean): Promise<UserFeedback[]> {
    return this.requestJson<UserFeedback[]>("GET", "/feedback", {
      params: { all },
    });
  }

  createFeedback(body: FeedbackCreateRequest): Promise<UserFeedback> {
    return this.requestJson<UserFeedback>("POST", "/feedback", { body });
  }

  retractFeedback(id: number): Promise<UserFeedback> {
    return this.requestJson<UserFeedback>("DELETE", `/feedback/${encodeURIComponent(String(id))}`);
  }

  // -------------------------------------------------------------------------
  // Discovery and evaluation
  // -------------------------------------------------------------------------

  discover(catalogFile: FileInput, options: DiscoverOptions = {}): Promise<DiscoveryResponse> {
    const form = new FormData();
    appendFile(form, "catalog", catalogFile, "upload");
    appendField(form, "limit", options.limit);
    appendField(form, "context", options.context);
    appendField(form, "record_exposure", options.recordExposure);
    return this.requestMultipart<DiscoveryResponse>("/discovery/discover", form);
  }

  similar(catalogFile: FileInput, options: SimilarOptions): Promise<DiscoveryResponse> {
    const form = new FormData();
    appendFile(form, "catalog", catalogFile, "upload");
    form.append("artist", options.artist);
    form.append("track", options.track);
    appendField(form, "limit", options.limit);
    appendField(form, "context", options.context);
    appendField(form, "record_exposure", options.recordExposure);
    return this.requestMultipart<DiscoveryResponse>("/discovery/similar", form);
  }

  evaluate(
    catalogFile: FileInput,
    labelsFile: FileInput,
    options: EvaluateOptions = {},
  ): Promise<EvaluationReport> {
    const form = new FormData();
    appendFile(form, "catalog", catalogFile, "upload");
    appendFile(form, "labels", labelsFile, "upload");
    appendField(form, "k", options.k);
    appendField(form, "context", options.context);
    return this.requestMultipart<EvaluationReport>("/discovery/evaluate", form);
  }

  // -------------------------------------------------------------------------
  // Prospective feedback
  // -------------------------------------------------------------------------

  listProspectiveFeedback(all?: boolean): Promise<ProspectiveFeedback[]> {
    return this.requestJson<ProspectiveFeedback[]>("GET", "/prospective/feedback", {
      params: { all },
    });
  }

  createProspectiveFeedback(
    body: ProspectiveFeedbackCreateRequest,
  ): Promise<ProspectiveFeedback> {
    return this.requestJson<ProspectiveFeedback>("POST", "/prospective/feedback", { body });
  }

  retractProspectiveFeedback(id: number): Promise<ProspectiveFeedback> {
    return this.requestJson<ProspectiveFeedback>(
      "DELETE",
      `/prospective/feedback/${encodeURIComponent(String(id))}`,
    );
  }

  getProspectiveReport(): Promise<ProspectiveReport> {
    return this.requestJson<ProspectiveReport>("GET", "/prospective/report");
  }

  // -------------------------------------------------------------------------
  // Export, restore, regression
  // -------------------------------------------------------------------------

  exportBundle(): Promise<ExportBundle> {
    return this.requestJson<ExportBundle>("GET", "/export");
  }

  restore(exportFile: FileInput, filename = "upload"): Promise<RestoreReport> {
    const form = new FormData();
    appendFile(form, "file", exportFile, filename);
    return this.requestMultipart<RestoreReport>("/restore", form);
  }

  regress(
    beforeFile: FileInput,
    afterFile: FileInput,
    filenames?: RegressionFilenames | [string?, string?],
  ): Promise<ProfileRegressionReport> {
    const beforeName = Array.isArray(filenames) ? filenames[0] : filenames?.before;
    const afterName = Array.isArray(filenames) ? filenames[1] : filenames?.after;
    const form = new FormData();
    appendFile(form, "before", beforeFile, beforeName ?? "upload");
    appendFile(form, "after", afterFile, afterName ?? "upload");
    return this.requestMultipart<ProfileRegressionReport>("/regress", form);
  }
}
