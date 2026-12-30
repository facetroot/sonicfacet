import assert from "node:assert/strict";
import { test } from "node:test";

import { SonicFacetApiError, SonicFacetClient } from "../dist/index.js";

function createMock(responder) {
  const calls = [];
  const fetch = async (url, init = {}) => {
    const call = { url: String(url), init };
    calls.push(call);
    return responder(call);
  };
  return { fetch, calls };
}

function jsonResponse(body, status = 200, statusText = "") {
  return new Response(JSON.stringify(body), {
    status,
    statusText,
    headers: { "content-type": "application/json" },
  });
}

test("GET encodes query parameters, trims baseUrl slash, and sends token", async () => {
  const mock = createMock(() => jsonResponse({ schema_version: "4" }));
  const client = new SonicFacetClient({
    baseUrl: "http://127.0.0.1:8000///",
    token: "secret-token",
    fetch: mock.fetch,
  });

  await client.getProfile("Focus & Calm");

  assert.equal(mock.calls.length, 1);
  const call = mock.calls[0];
  const url = new URL(call.url);
  assert.equal(url.origin, "http://127.0.0.1:8000");
  assert.equal(url.pathname, "/api/v1/profile");
  assert.equal(url.searchParams.get("context"), "Focus & Calm");
  assert.equal(call.init.method, "GET");
  assert.equal(call.init.headers.Authorization, "Bearer secret-token");
  assert.equal(call.init.headers.Accept, "application/json");
  assert.equal(call.init.body, undefined);
});

test("GET without token omits Authorization header and timeline encodes options", async () => {
  const mock = createMock(() => jsonResponse({ periods: [] }));
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    fetch: mock.fetch,
  });

  await client.getTimeline({ days: 30, periods: 4, context: "work out" });

  const call = mock.calls[0];
  const url = new URL(call.url);
  assert.equal(url.pathname, "/api/v1/timeline");
  assert.equal(url.searchParams.get("days"), "30");
  assert.equal(url.searchParams.get("periods"), "4");
  assert.equal(url.searchParams.get("context"), "work out");
  assert.equal(call.init.headers.Authorization, undefined);
});

test("GET helpers omit undefined query parameters", async () => {
  const mock = createMock(() => jsonResponse({}));
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    fetch: mock.fetch,
  });

  await client.getProfile();
  await client.getInsights();
  await client.getTimeline();

  assert.equal(mock.calls[0].url, "http://localhost:8000/api/v1/profile");
  assert.equal(mock.calls[1].url, "http://localhost:8000/api/v1/insights");
  assert.equal(mock.calls[2].url, "http://localhost:8000/api/v1/timeline");
});

test("health and version call expected endpoints", async () => {
  const mock = createMock((call) => {
    if (call.url.endsWith("/health")) {
      return jsonResponse({ status: "ok", version: "0.4.0.dev0" });
    }
    return jsonResponse({
      version: "0.4.0.dev0",
      profile_schema_version: "4",
      profile_algorithm_version: "profile-baseline-v4",
      insights_algorithm_version: "insights-baseline-v3",
      export_schema_version: "3",
    });
  });
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    fetch: mock.fetch,
  });

  const health = await client.health();
  const version = await client.version();

  assert.equal(health.status, "ok");
  assert.equal(version.export_schema_version, "3");
  assert.equal(mock.calls[0].url, "http://localhost:8000/api/v1/health");
  assert.equal(mock.calls[1].url, "http://localhost:8000/api/v1/version");
});

test("parses structured API error JSON into SonicFacetApiError", async () => {
  const mock = createMock(() =>
    jsonResponse(
      { error: { type: "not_found", message: "profile not found" } },
      404,
      "Not Found",
    ),
  );
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    fetch: mock.fetch,
  });

  await assert.rejects(
    () => client.getProfile(),
    (error) => {
      assert.ok(error instanceof SonicFacetApiError);
      assert.ok(error instanceof Error);
      assert.equal(error.name, "SonicFacetApiError");
      assert.equal(error.status, 404);
      assert.equal(error.type, "not_found");
      assert.equal(error.message, "profile not found");
      assert.deepEqual(error.body, {
        error: { type: "not_found", message: "profile not found" },
      });
      return true;
    },
  );
});

test("falls back to a safe error message when body is not structured JSON", async () => {
  const mock = createMock(
    () =>
      new Response("private raw payload that must not leak", {
        status: 500,
        statusText: "Internal Server Error",
      }),
  );
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    fetch: mock.fetch,
  });

  await assert.rejects(
    () => client.health(),
    (error) => {
      assert.ok(error instanceof SonicFacetApiError);
      assert.equal(error.status, 500);
      assert.equal(error.type, "unknown");
      assert.equal(error.message, "HTTP 500 Internal Server Error");
      assert.ok(!error.message.includes("private raw payload"));
      return true;
    },
  );
});

test("importFile posts multipart source and file with filename", async () => {
  const mock = createMock(() =>
    jsonResponse({
      batch_id: 1,
      report: {
        source: "canonical_json",
        adapter_version: "canonical-json-v1",
        total_rows: 1,
        accepted: 1,
        rejected: 0,
        duplicates: 0,
        identity_status_counts: {},
        mbid_coverage: {},
        issues: [],
      },
    }),
  );
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    fetch: mock.fetch,
  });

  const response = await client.importFile("canonical_json", '{"events":[]}', "history.json");

  assert.equal(response.batch_id, 1);
  const call = mock.calls[0];
  assert.equal(call.url, "http://localhost:8000/api/v1/imports");
  assert.equal(call.init.method, "POST");
  assert.ok(call.init.body instanceof FormData);
  assert.equal(call.init.headers["Content-Type"], undefined);
  assert.equal(call.init.body.get("source"), "canonical_json");
  const file = call.init.body.get("file");
  assert.ok(file instanceof File);
  assert.equal(file.name, "history.json");
  assert.equal(await file.text(), '{"events":[]}');
});

test("importFile and enrichMetadata accept Uint8Array and default filename", async () => {
  const mock = createMock(() => jsonResponse({}));
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    fetch: mock.fetch,
  });

  await client.importFile("lastfm_csv", new Uint8Array([97, 98, 99]));
  await client.enrichMetadata(new Uint8Array([123, 125]));

  const importForm = mock.calls[0].init.body;
  const importFile = importForm.get("file");
  assert.equal(importFile.name, "upload");
  assert.equal(await importFile.text(), "abc");

  const enrichForm = mock.calls[1].init.body;
  assert.equal(mock.calls[1].url, "http://localhost:8000/api/v1/metadata/enrich");
  assert.equal(enrichForm.get("source"), "manual_json");
  const enrichFile = enrichForm.get("file");
  assert.equal(enrichFile.name, "upload");
  assert.equal(await enrichFile.text(), "{}");
});

test("discover sends catalog, limit, context and record_exposure as multipart fields", async () => {
  const mock = createMock(() =>
    jsonResponse({ result: { recommendations: [] }, exposure_ids: [4, 5] }),
  );
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    fetch: mock.fetch,
  });

  const response = await client.discover(new Blob(['{"candidates":[]}']), {
    limit: 5,
    context: "focus",
    recordExposure: true,
  });

  assert.deepEqual(response.exposure_ids, [4, 5]);
  const call = mock.calls[0];
  assert.equal(call.url, "http://localhost:8000/api/v1/discovery/discover");
  const form = call.init.body;
  assert.ok(form instanceof FormData);
  assert.ok(form.get("catalog") instanceof File);
  assert.equal(form.get("limit"), "5");
  assert.equal(form.get("context"), "focus");
  assert.equal(form.get("record_exposure"), "true");
});

test("discover encodes recordExposure false and omits undefined options", async () => {
  const mock = createMock(() => jsonResponse({ result: {}, exposure_ids: [] }));
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    fetch: mock.fetch,
  });

  await client.discover("{}", { recordExposure: false });

  const form = mock.calls[0].init.body;
  assert.equal(form.get("record_exposure"), "false");
  assert.equal(form.get("limit"), null);
  assert.equal(form.get("context"), null);
});

test("similar, evaluate and restore send expected multipart fields", async () => {
  const mock = createMock(() => jsonResponse({}));
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    fetch: mock.fetch,
  });

  await client.similar("catalog", {
    artist: "Artist",
    track: "Track",
    limit: 3,
    context: "gym",
    recordExposure: false,
  });
  await client.evaluate("catalog", "labels", { k: 10, context: "focus" });
  await client.restore("bundle", "export.json");

  const similarForm = mock.calls[0].init.body;
  assert.equal(mock.calls[0].url, "http://localhost:8000/api/v1/discovery/similar");
  assert.ok(similarForm.get("catalog") instanceof File);
  assert.equal(similarForm.get("artist"), "Artist");
  assert.equal(similarForm.get("track"), "Track");
  assert.equal(similarForm.get("limit"), "3");
  assert.equal(similarForm.get("context"), "gym");
  assert.equal(similarForm.get("record_exposure"), "false");

  const evaluateForm = mock.calls[1].init.body;
  assert.equal(mock.calls[1].url, "http://localhost:8000/api/v1/discovery/evaluate");
  assert.ok(evaluateForm.get("catalog") instanceof File);
  assert.ok(evaluateForm.get("labels") instanceof File);
  assert.equal(evaluateForm.get("k"), "10");
  assert.equal(evaluateForm.get("context"), "focus");

  const restoreForm = mock.calls[2].init.body;
  assert.equal(mock.calls[2].url, "http://localhost:8000/api/v1/restore");
  const restored = restoreForm.get("file");
  assert.ok(restored instanceof File);
  assert.equal(restored.name, "export.json");
  assert.equal(await restored.text(), "bundle");
});

test("JSON body methods send Content-Type and serialized bodies", async () => {
  const mock = createMock(() => jsonResponse({}));
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    token: "t",
    fetch: mock.fetch,
  });

  const overrideBody = {
    target_type: "artist",
    direction: "exclusion",
    artist: "Artist",
  };
  await client.createOverride(overrideBody);
  await client.createContext({ name: "Focus", description: "Deep work" });
  await client.createFeedback({
    target_type: "track",
    kind: "note_tag",
    artist: "Artist",
    track: "Track",
    tags: ["calm"],
    note: "good",
  });
  await client.createProspectiveFeedback({
    exposure_id: 2,
    kind: "relevant",
    note: "liked",
  });

  assert.equal(mock.calls[0].url, "http://localhost:8000/api/v1/overrides");
  assert.equal(mock.calls[0].init.method, "POST");
  assert.equal(mock.calls[0].init.headers["Content-Type"], "application/json");
  assert.equal(mock.calls[0].init.headers.Authorization, "Bearer t");
  assert.deepEqual(JSON.parse(mock.calls[0].init.body), overrideBody);

  assert.equal(mock.calls[1].url, "http://localhost:8000/api/v1/contexts");
  assert.deepEqual(JSON.parse(mock.calls[1].init.body), {
    name: "Focus",
    description: "Deep work",
  });

  assert.equal(mock.calls[2].url, "http://localhost:8000/api/v1/feedback");
  assert.deepEqual(JSON.parse(mock.calls[2].init.body), {
    target_type: "track",
    kind: "note_tag",
    artist: "Artist",
    track: "Track",
    tags: ["calm"],
    note: "good",
  });

  assert.equal(mock.calls[3].url, "http://localhost:8000/api/v1/prospective/feedback");
  assert.deepEqual(JSON.parse(mock.calls[3].init.body), {
    exposure_id: 2,
    kind: "relevant",
    note: "liked",
  });
});

test("list and retract helpers use all query and DELETE paths", async () => {
  const mock = createMock(() => jsonResponse([]));
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    fetch: mock.fetch,
  });

  await client.listOverrides(true);
  await client.listContexts(false);
  await client.listFeedback();
  await client.listProspectiveFeedback(true);
  await client.retractOverride(7);
  await client.retractContext(8);
  await client.retractFeedback(9);
  await client.retractProspectiveFeedback(10);

  assert.equal(mock.calls[0].url, "http://localhost:8000/api/v1/overrides?all=true");
  assert.equal(mock.calls[1].url, "http://localhost:8000/api/v1/contexts?all=false");
  assert.equal(mock.calls[2].url, "http://localhost:8000/api/v1/feedback");
  assert.equal(mock.calls[3].url, "http://localhost:8000/api/v1/prospective/feedback?all=true");
  assert.equal(mock.calls[4].url, "http://localhost:8000/api/v1/overrides/7");
  assert.equal(mock.calls[4].init.method, "DELETE");
  assert.equal(mock.calls[5].url, "http://localhost:8000/api/v1/contexts/8");
  assert.equal(mock.calls[6].url, "http://localhost:8000/api/v1/feedback/9");
  assert.equal(mock.calls[7].url, "http://localhost:8000/api/v1/prospective/feedback/10");
});

test("getInsights, getProspectiveReport and exportBundle use expected GET paths", async () => {
  const mock = createMock(() => jsonResponse({}));
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    fetch: mock.fetch,
  });

  await client.getInsights("focus");
  await client.getProspectiveReport();
  await client.exportBundle();

  const insightsUrl = new URL(mock.calls[0].url);
  assert.equal(insightsUrl.pathname, "/api/v1/insights");
  assert.equal(insightsUrl.searchParams.get("context"), "focus");
  assert.equal(mock.calls[1].url, "http://localhost:8000/api/v1/prospective/report");
  assert.equal(mock.calls[2].url, "http://localhost:8000/api/v1/export");
  assert.equal(mock.calls[2].init.method, "GET");
});

test("regress posts multipart before and after files with custom filenames", async () => {
  const mock = createMock(() =>
    jsonResponse({
      schema_version: "1",
      algorithm_version: "regression-check-v1",
      changed: true,
      schema_changed: false,
      algorithm_changed: false,
      events_delta: 2,
      excluded_by_override_delta: 0,
      windows: [],
      metadata_signals_changed: false,
      overrides_preserved: true,
      explanations: ["events changed by +2"],
    }),
  );
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    fetch: mock.fetch,
  });

  const report = await client.regress("before-content", "after-content", {
    before: "before.json",
    after: "after.json",
  });

  assert.equal(report.changed, true);
  const call = mock.calls[0];
  assert.equal(call.url, "http://localhost:8000/api/v1/regress");
  const form = call.init.body;
  const before = form.get("before");
  const after = form.get("after");
  assert.ok(before instanceof File);
  assert.ok(after instanceof File);
  assert.equal(before.name, "before.json");
  assert.equal(after.name, "after.json");
  assert.equal(await before.text(), "before-content");
  assert.equal(await after.text(), "after-content");
});

test("regress uses default filenames when omitted", async () => {
  const mock = createMock(() => jsonResponse({}));
  const client = new SonicFacetClient({
    baseUrl: "http://localhost:8000",
    fetch: mock.fetch,
  });

  await client.regress(new Uint8Array([1]), new Uint8Array([2]));

  const form = mock.calls[0].init.body;
  assert.equal(form.get("before").name, "upload");
  assert.equal(form.get("after").name, "upload");
});
