"use strict";
const $ = (id) => document.getElementById(id);
let testCases = [];       // current generated/loaded cases
let lastReport = null;    // last run report (for export)
let lastRunCases = [];    // cases behind lastReport (for Explain)

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}
const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function showError(msg) {
  const el = $("genError");
  el.textContent = msg; el.hidden = !msg;
}

/* ---------- header badges ---------- */
async function refreshBadges() {
  try {
    const h = await api("/api/health");
    $("healthBadge").textContent = "● server ok";
    $("healthBadge").classList.add("ok");
    $("geminiBadge").textContent = h.gemini_configured
      ? "Gemini: configured" : "Gemini: not set (built-in generator)";
    const s = await api("/api/stats");
    $("statsBadge").textContent =
      `${s.total_runs} runs · ${s.total_tests} tests · ${s.pass_rate}% pass`;
  } catch { $("healthBadge").textContent = "● server unreachable"; }
}

/* ---------- generate ---------- */
function renderCases() {
  $("casesWrap").hidden = testCases.length === 0;
  $("casesCount").textContent = `(${testCases.length})`;
  $("casesJson").value = JSON.stringify(testCases, null, 2);
  $("casesList").innerHTML = testCases.map((c, i) => `
    <li><input type="checkbox" class="caseCheck" data-i="${i}" checked>
      <span class="method">${esc(c.method)}</span> <code>${esc(c.endpoint)}</code>
      <span>${esc(c.test_name)}</span>
      <span class="muted">→ ${esc(c.expected_result?.status_code)}</span></li>`).join("");
}

$("generateBtn").onclick = async () => {
  showError(""); $("generateBtn").disabled = true;
  $("sourceNotice").textContent = "Generating…";
  try {
    const data = await api("/api/generate-tests", {
      method: "POST",
      body: JSON.stringify({ api_specification: $("spec").value }),
    });
    testCases = data.test_cases;
    $("sourceNotice").textContent =
      `Source: ${data.source === "gemini" ? "Gemini AI" : "built-in generator"}` +
      (data.notice ? ` — ${data.notice}` : "");
    renderCases();
  } catch (e) { showError(e.message); $("sourceNotice").textContent = ""; }
  finally { $("generateBtn").disabled = false; }
};

$("applyJsonBtn").onclick = () => {
  try {
    const parsed = JSON.parse($("casesJson").value);
    if (!Array.isArray(parsed)) throw new Error("JSON must be a list of test cases");
    testCases = parsed; renderCases(); showError("");
  } catch (e) { showError("Invalid test-case JSON: " + e.message); }
};

/* ---------- OpenAPI / Swagger import ---------- */
const SAMPLE_OPENAPI = {
  openapi: "3.0.0",
  info: { title: "Demo API", version: "1.0.0" },
  servers: [{ url: window.location.origin + "/demo" }],
  paths: {
    "/login": { post: {
      summary: "Login with valid credentials",
      requestBody: { required: true, content: { "application/json": {
        schema: { $ref: "#/components/schemas/LoginRequest" } } } },
      responses: { "200": { description: "OK" }, "400": { description: "Bad request" },
                   "401": { description: "Unauthorized" } } } },
    "/users": { get: { summary: "List users",
      responses: { "200": { description: "OK" } } } },
    "/health": { get: { summary: "Health check",
      responses: { "200": { description: "OK" } } } },
  },
  components: { schemas: { LoginRequest: {
    type: "object", required: ["email", "password"],
    properties: {
      email: { type: "string", format: "email", example: "user@example.com" },
      password: { type: "string", format: "password", example: "ValidPassword123" },
    } } } },
};

$("sampleOpenapiBtn").onclick = () => {
  $("openapiText").value = JSON.stringify(SAMPLE_OPENAPI, null, 2);
  $("openapiUrl").value = "";
  $("importNotice").textContent = "Sample loaded — now click Import OpenAPI.";
};

/* Shared by OpenAPI + Postman import: fill base URL, spec and cases. */
function applyImport(data, sourceLabel) {
  if (data.base_url_suggestion && /^https?:\/\//.test(data.base_url_suggestion))
    $("baseUrl").value = data.base_url_suggestion;
  if (data.spec_text) $("spec").value = data.spec_text;
  testCases = data.test_cases;
  renderCases();
  $("sourceNotice").textContent = `Source: ${sourceLabel}`;
}

$("importOpenapiBtn").onclick = async () => {
  showError(""); $("importOpenapiBtn").disabled = true;
  $("importNotice").textContent = "Importing…";
  try {
    const url = $("openapiUrl").value.trim();
    const payload = url ? { url } : { text: $("openapiText").value };
    if (!url && !$("openapiText").value.trim())
      throw new Error("Paste OpenAPI JSON or enter its URL first (or try the sample).");
    const data = await api("/api/import-openapi", {
      method: "POST", body: JSON.stringify(payload) });
    applyImport(data, "OpenAPI import");
    $("importNotice").textContent =
      `Imported “${data.title}” — ${data.endpoint_count} endpoints, ` +
      `${data.test_cases.length} test cases ready below.`;
  } catch (e) { showError(e.message); $("importNotice").textContent = ""; }
  finally { $("importOpenapiBtn").disabled = false; }
};

/* ---------- Postman Collection import ---------- */
const SAMPLE_POSTMAN = {
  info: { name: "Demo API (Postman sample)",
          schema: "https://schema.getpostman.com/json/collection/v2.1.0/collection.json" },
  variable: [{ key: "baseUrl", value: window.location.origin + "/demo" }],
  item: [
    { name: "Auth", item: [
      { name: "Login",
        request: { method: "POST",
          header: [{ key: "Content-Type", value: "application/json" }],
          body: { mode: "raw", raw: JSON.stringify(
            { email: "user@example.com", password: "ValidPassword123" }) },
          url: { raw: "{{baseUrl}}/login" } },
        response: [{ name: "OK", code: 200 }] },
    ] },
    { name: "List users",
      request: { method: "GET",
        auth: { type: "bearer",
                bearer: [{ key: "token", value: "{{token}}" }] },
        url: { raw: "{{baseUrl}}/users" } },
      response: [{ name: "OK", code: 200 }] },
    { name: "Health check",
      request: { method: "GET", url: { raw: "{{baseUrl}}/health" } } },
  ],
};

$("samplePostmanBtn").onclick = () => {
  $("postmanText").value = JSON.stringify(SAMPLE_POSTMAN, null, 2);
  $("postmanNotice").textContent = "Sample loaded — now click Import Postman.";
};

$("importPostmanBtn").onclick = async () => {
  showError(""); $("importPostmanBtn").disabled = true;
  $("postmanNotice").textContent = "Importing…";
  try {
    if (!$("postmanText").value.trim())
      throw new Error("Paste a Postman Collection JSON first (or try the sample).");
    const data = await api("/api/import-postman", {
      method: "POST", body: JSON.stringify({ text: $("postmanText").value }) });
    applyImport(data, "Postman import");
    $("postmanNotice").textContent =
      `Imported “${data.title}” — ${data.request_count} requests, ` +
      `${data.test_cases.length} test cases ready below.`;
  } catch (e) { showError(e.message); $("postmanNotice").textContent = ""; }
  finally { $("importPostmanBtn").disabled = false; }
};

/* ---------- export selected cases as a pytest file ---------- */
async function exportPytest() {
  const checked = [...document.querySelectorAll(".caseCheck:checked")]
    .map((cb) => testCases[Number(cb.dataset.i)]);
  const selected = checked.length ? checked : testCases;
  if (!selected.length) return showError("Generate or import test cases first.");
  showError("");
  try {
    const res = await fetch("/api/export-pytest", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ base_url: $("baseUrl").value.trim(), test_cases: selected }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.error || `Export failed (${res.status})`);
    }
    download("test_api_generated.py", await res.text(), "text/x-python");
  } catch (e) { showError(e.message); }
}
document.querySelectorAll(".exportPytestBtn").forEach((b) => b.onclick = exportPytest);

/* ---------- run ---------- */
function renderReport(report) {
  lastReport = report;
  $("resultsCard").hidden = false;
  $("stTotal").textContent = report.total;
  $("stPassed").textContent = report.passed;
  $("stFailed").textContent = report.failed;
  $("stErrors").textContent = report.errors;
  $("stLatency").textContent =
    report.avg_latency_ms == null ? "–" : `${report.avg_latency_ms} ms`;
  $("passBar").style.width = `${report.pass_rate}%`;
  $("passRateText").textContent =
    `Pass rate ${report.pass_rate}%` + (report.run_id ? ` · saved as run #${report.run_id}` : "");
  $("resultsList").innerHTML = report.results.map((r, i) => `
    <div class="result">
      <span class="pill ${esc(r.result)}">${esc(r.result.toUpperCase())}</span>
      <span class="method">${esc(r.method)}</span> ${esc(r.test_name)}
      ${r.result !== "passed"
        ? `<button class="explainBtn" data-explain="${i}">Explain</button>` : ""}
      <div class="muted">${esc(r.url)} · expected ${esc(r.expected_status)},
        got ${esc(r.actual_status ?? "—")} · ${esc(r.latency_ms ?? "—")} ms</div>
      ${r.unresolved_variables?.length
        ? `<div class="error">Unresolved variables: ${
            r.unresolved_variables.map((v) => `{{${esc(v)}}}`).join(", ")}</div>` : ""}
      ${r.extracted?.length
        ? `<div class="muted">Extracted for later cases: ${
            r.extracted.map((v) => `{{${esc(v)}}}`).join(", ")}</div>` : ""}
      ${r.error ? `<div class="error">${esc(r.error)}</div>` : ""}
      <div class="explanation" id="explanation-${i}" hidden></div>
      ${r.response_preview ? `<details><summary>Response</summary>
        <pre>${esc(r.response_preview)}</pre></details>` : ""}
    </div>`).join("");
  document.querySelectorAll("[data-explain]").forEach((btn) => {
    btn.onclick = async () => {
      const i = Number(btn.dataset.explain);
      const box = $(`explanation-${i}`);
      const result = report.results[i];
      const testCase = lastRunCases[i] || {
        test_name: result.test_name, method: result.method,
        endpoint: result.url,
        expected_result: { status_code: result.expected_status } };
      btn.disabled = true; box.hidden = false;
      box.textContent = "Explaining…";
      try {
        const data = await api("/api/explain-failure", {
          method: "POST",
          body: JSON.stringify({ test_case: testCase, result }) });
        box.innerHTML = `<strong>${
          data.source === "gemini" ? "Gemini" : "Built-in"} explanation:</strong> ` +
          esc(data.explanation);
      } catch (e) {
        box.innerHTML = `<span class="error">Could not explain: ${esc(e.message)}</span>`;
      } finally { btn.disabled = false; }
    };
  });
  $("resultsCard").scrollIntoView({ behavior: "smooth" });
}

$("runBtn").onclick = async () => {
  const selected = [...document.querySelectorAll(".caseCheck:checked")]
    .map((cb) => testCases[Number(cb.dataset.i)]);
  if (!selected.length) return showError("Select at least one test case to run.");
  let variables = {};
  const variablesText = $("runVariables").value.trim();
  if (variablesText) {
    try {
      variables = JSON.parse(variablesText);
      if (!variables || typeof variables !== "object" || Array.isArray(variables))
        throw new Error("must be a JSON object");
    } catch (e) { return showError("Invalid variables JSON: " + e.message); }
  }
  showError(""); $("runBtn").disabled = true;
  try {
    const report = await api("/api/run-tests", {
      method: "POST",
      body: JSON.stringify({ base_url: $("baseUrl").value.trim(),
                             test_cases: selected, variables }),
    });
    lastRunCases = selected;
    renderReport(report);
    refreshHistory(); refreshBadges();
  } catch (e) { showError(e.message); }
  finally { $("runBtn").disabled = false; }
};

/* ---------- export current report (client-side) ---------- */
function download(name, text, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name; a.click(); URL.revokeObjectURL(a.href);
}
$("exportJsonBtn").onclick = () => lastReport &&
  download("test-report.json", JSON.stringify(lastReport, null, 2), "application/json");
$("exportCsvBtn").onclick = () => {
  if (!lastReport) return;
  const rows = [["test_name", "method", "url", "expected_status", "actual_status", "result", "latency_ms"]];
  for (const r of lastReport.results)
    rows.push([r.test_name, r.method, r.url, r.expected_status, r.actual_status, r.result, r.latency_ms]);
  download("test-report.csv",
    rows.map((r) => r.map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(",")).join("\n"),
    "text/csv");
};

/* ---------- suites ---------- */
async function refreshSuites() {
  try {
    const { suites } = await api("/api/suites");
    $("suiteSelect").innerHTML = `<option value="">— choose —</option>` +
      suites.map((s) => `<option value="${s.id}">${esc(s.name)} (${s.test_cases.length} cases)</option>`).join("");
  } catch { /* non-fatal */ }
}
$("saveSuiteBtn").onclick = async () => {
  const name = $("suiteName").value.trim();
  if (!name) return showError("Give the suite a name first.");
  try {
    await api("/api/suites", { method: "POST", body: JSON.stringify({
      name, base_url: $("baseUrl").value.trim(), test_cases: testCases }) });
    $("sourceNotice").textContent = `Suite “${name}” saved.`;
    refreshSuites();
  } catch (e) { showError(e.message); }
};
$("loadSuiteBtn").onclick = async () => {
  const id = $("suiteSelect").value;
  if (!id) return showError("Choose a suite to load.");
  try {
    const suite = await api(`/api/suites/${id}`);
    testCases = suite.test_cases;
    if (suite.base_url) $("baseUrl").value = suite.base_url;
    renderCases();
  } catch (e) { showError(e.message); }
};
$("deleteSuiteBtn").onclick = async () => {
  const id = $("suiteSelect").value;
  if (!id) return showError("Choose a suite to delete.");
  try { await api(`/api/suites/${id}`, { method: "DELETE" }); refreshSuites(); }
  catch (e) { showError(e.message); }
};

/* ---------- manual request ---------- */
$("sendBtn").onclick = async () => {
  $("sendBtn").disabled = true; $("manualMeta").textContent = "Sending…";
  try {
    const headers = JSON.parse($("mHeaders").value || "{}");
    const bodyText = $("mBody").value.trim();
    const body = bodyText ? JSON.parse(bodyText) : null;
    const data = await api("/api/request", { method: "POST", body: JSON.stringify({
      method: $("mMethod").value, url: $("mUrl").value.trim(), headers, body }) });
    $("manualMeta").textContent =
      `Status ${data.status} · ${data.latency_ms} ms` + (data.truncated ? " · body truncated" : "");
    $("manualOut").hidden = false;
    $("manualOut").textContent = data.json
      ? JSON.stringify(data.json, null, 2) : data.body;
  } catch (e) {
    $("manualMeta").textContent = "";
    $("manualOut").hidden = false;
    $("manualOut").textContent = "Error: " + e.message;
  } finally { $("sendBtn").disabled = false; }
};

/* ---------- history ---------- */
function renderTrend(runs) {
  const recent = runs.slice(0, 10).reverse();  // oldest -> newest
  $("trendChart").hidden = recent.length === 0;
  if (!recent.length) return;
  $("trendCount").textContent = recent.length;
  $("trendBars").innerHTML = recent.map((r) => {
    const pct = Math.max(0, Math.min(100, Number(r.pass_rate) || 0));
    const cls = pct >= 80 ? "good" : pct >= 50 ? "mid" : "bad";
    return `<div class="trend-col" title="Run #${r.id} · ${esc(r.created_at)} · ` +
      `${r.passed}/${r.total} passed (${pct}%)">
      <span class="trend-pct">${pct}%</span>
      <div class="trend-bar ${cls}" style="height:${Math.max(4, pct)}%"></div>
      <span class="trend-id">#${r.id}</span></div>`;
  }).join("");
}

async function refreshHistory() {
  try {
    const { runs } = await api("/api/history?limit=20");
    renderTrend(runs);
    $("historyList").innerHTML = runs.length ? runs.map((r) => `
      <div class="run">
        <span class="grow"><strong>#${r.id}</strong> ${esc(r.created_at)} ·
          ${esc(r.base_url)} · ${r.passed}/${r.total} passed (${r.pass_rate}%)</span>
        <button data-view="${r.id}">View</button>
        <a href="/api/history/${r.id}/export?format=json"><button>JSON</button></a>
        <a href="/api/history/${r.id}/export?format=csv"><button>CSV</button></a>
        <button class="danger" data-del="${r.id}">Delete</button>
      </div>`).join("") : `<p class="muted">No runs yet.</p>`;
    document.querySelectorAll("[data-view]").forEach((b) => b.onclick = async () => {
      const run = await api(`/api/history/${b.dataset.view}`);
      lastRunCases = [];  // original cases unknown; Explain builds from result
      renderReport({ ...run.report, run_id: run.id });
    });
    document.querySelectorAll("[data-del]").forEach((b) => b.onclick = async () => {
      await api(`/api/history/${b.dataset.del}`, { method: "DELETE" });
      refreshHistory(); refreshBadges();
    });
  } catch (e) {
    $("trendChart").hidden = true;
    $("historyList").innerHTML = `<p class="error">${esc(e.message)}</p>`;
  }
}
$("refreshHistoryBtn").onclick = refreshHistory;

/* Default target = this server's own demo API, so it works both locally
   (127.0.0.1:5000) and on the live deployment (your-app.onrender.com). */
$("baseUrl").value = window.location.origin + "/demo";
$("mUrl").value = window.location.origin + "/demo/login";

refreshBadges(); refreshHistory(); refreshSuites();
