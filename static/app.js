"use strict";
const $ = (id) => document.getElementById(id);
let testCases = [];       // current generated/loaded cases
let lastReport = null;    // last run report (for export)
let lastRunCases = [];    // cases behind lastReport (for Explain)

/* ---------- language (EN / हिंदी) ---------- */
const I18N = {
  en: {
    tagline: "Describe your API in plain words, generate tests, run them, and see pass/fail.",
    howTitle: "How it works", howHide: "Hide", howShow: "Show",
    step1Title: "Tell us about your API",
    step1Text: "Enter your API's address (Base URL) and describe what it does in simple words — or import an OpenAPI / Postman file if you have one. No file? No problem, plain words work.",
    step2Title: "Click “Generate Tests”",
    step2Text: "The AI reads your description and creates test cases for you — correct inputs, wrong inputs, and missing fields.",
    step3Title: "Click “Run” and see the result",
    step3Text: "Every test is sent to your API. Green = passed, red = failed. If something fails, click “Explain” and we tell you why, in simple words.",
    demoBtn: "▶ Try the demo in 10 seconds",
    demoNote: "New here? The demo uses a ready-made sample API built into this site — nothing to install, nothing to type.",
    demoGenerating: "Generating tests with AI…", demoRunning: "Running the tests…",
    demoDone: "Done! Results are below 👇",
    genTitle: "1 · Generate & run tests",
    examplesLabel: "Start from an example:",
    exDemo: "Demo API (built-in)", exPosts: "Posts API (public, real)",
    exOpenapi: "OpenAPI sample", exPostman: "Postman sample",
    baseUrlLabel: "Base URL",
    baseUrlHelp: "Base URL = your API's main address, e.g. https://api.myapp.com — the tests are sent to this address.",
    specLabel: "API specification",
    specHelp: "Describe each endpoint in plain words: what goes in, and what should come back. Tip: press Ctrl+Enter here to generate.",
    generateBtn: "Generate Tests", generating: "Generating…",
    openapiTitle: "Import OpenAPI / Swagger",
    openapiText: "Already have an OpenAPI file? Paste it here (or give its URL) and test cases are built straight from it — no AI needed.",
    openapiJsonLabel: "OpenAPI JSON", importOpenapiBtn: "Import OpenAPI",
    sampleOpenapiBtn: "Try sample OpenAPI",
    postmanTitle: "Import Postman Collection",
    postmanText: "Use Postman? Paste your exported Collection (v2.1) JSON — folders, headers, bodies and auth become test cases. Auth tokens are imported as {{token}} placeholders, never as real secrets.",
    postmanJsonLabel: "Postman collection JSON", importPostmanBtn: "Import Postman",
    samplePostmanBtn: "Try sample Postman", importing: "Importing…",
    casesEmpty: "No tests yet — click “Generate Tests” above, import a file, or try the demo. Your test cases will appear here.",
    casesTitle: "Test cases",
    casesHelp: "Untick any test you don't want to run. The number on the right is the status code each test expects back.",
    editJson: "Edit as JSON (advanced)", applyJsonBtn: "Apply JSON edits",
    variablesLabel: "Variables (JSON, optional)",
    variablesHelp: "For {{token}}-style placeholders. A test can also \"extract\" a value (like a login token) from its response for later tests — most people can leave this empty.",
    runBtn: "▶ Run Selected Tests", running: "Running…",
    exportPytestBtn: "Export as pytest", suiteNamePh: "Suite name (to save)",
    saveSuiteBtn: "Save suite", loadSuiteLabel: "Load suite", loadBtn: "Load",
    deleteSuiteBtn: "Delete suite",
    resultsTitle: "2 · Results",
    resultsEmpty: "Nothing run yet. When you run tests, pass/fail results will show up here.",
    stTotal: "Total", stPassed: "Passed", stFailed: "Failed", stErrors: "Errors",
    stLatency: "Avg latency",
    exportJsonBtn: "Export report JSON", exportCsvBtn: "Export report CSV",
    manualTitle: "3 · Manual request",
    manualSub: "(mini-Postman — send one request by hand)",
    sendBtn: "Send", sending: "Sending…",
    headersLabel: "Headers (JSON)", bodyLabel: "Body (JSON)",
    historyTitle: "4 · Run history",
    historyHelp: "Every run is saved here, so you can see whether your API is getting better or worse over time.",
    refreshBtn: "Refresh", trendLabel: "Pass rate — last", trendRuns: "runs",
    historyEmpty: "No runs yet — your past runs will appear here.",
    footerDemo: "Demo login:", footerBuilt: "Built with Flask + Gemini",
    footerLive: "Live site",
    errBaseUrlEmpty: "Please enter your API's address (Base URL) first — for example https://api.myapp.com, or use the demo example above.",
    errBaseUrlFormat: "That doesn't look like a web address. It should start with https:// (or http://), like https://api.myapp.com.",
    errSpecEmpty: "Please describe your API first — even 2–3 lines are enough. Or pick an example above.",
    toastGenerated: "Test cases ready — now click “Run Selected Tests”.",
    toastImported: "Import done — test cases are ready below. Click “Run Selected Tests”.",
    toastRunSaved: "Run finished and saved to history.",
    toastExported: "File downloaded.",
    toastSuiteSaved: "Suite saved.",
    toastExampleDemo: "Demo example filled in. Now click “Generate Tests” — or use the 10-second demo button at the top.",
    toastExamplePosts: "Public Posts API filled in (jsonplaceholder.typicode.com — a free practice API). Now click “Generate Tests”.",
    toastExampleOpenapi: "OpenAPI sample loaded below — now click “Import OpenAPI”.",
    toastExamplePostman: "Postman sample loaded below — now click “Import Postman”.",
    allPassed: "All {n} tests passed 🎉 Your API behaved exactly as described.",
    someFailed: "{f} of {n} tests failed — click “Explain” on a failed test to see why, in simple words.",
    explainBtn: "Explain", explaining: "Explaining…",
    passRate: "Pass rate", savedAsRun: "saved as run",
    expected: "expected", got: "got", response: "Response",
    chooseSuite: "— choose —",
  },
  hi: {
    tagline: "अपनी API को आसान शब्दों में बताइए, tests बनाइए, चलाइए, और pass/fail देखिए।",
    howTitle: "यह कैसे काम करता है", howHide: "छिपाएँ", howShow: "दिखाएँ",
    step1Title: "अपनी API के बारे में बताइए",
    step1Text: "अपनी API का पता (Base URL) डालिए और आसान शब्दों में बताइए कि वह क्या करती है — या OpenAPI / Postman file है तो वह import कर लीजिए। File नहीं है? कोई बात नहीं, आसान शब्द ही काफी हैं।",
    step2Title: "“Generate Tests” दबाइए",
    step2Text: "AI आपका description पढ़कर test cases बना देगा — सही inputs, गलत inputs, और missing fields, सबके लिए।",
    step3Title: "“Run” दबाइए और result देखिए",
    step3Text: "हर test आपकी API को भेजा जाता है। हरा = pass, लाल = fail। कुछ fail हो तो “Explain” दबाइए, हम आसान शब्दों में बताएँगे कि क्यों हुआ।",
    demoBtn: "▶ 10 second में demo चलाकर देखिए",
    demoNote: "नए हैं? Demo में इस site के अंदर बनी हुई तैयार sample API चलती है — कुछ install नहीं करना, कुछ type नहीं करना।",
    demoGenerating: "AI से tests बन रहे हैं…", demoRunning: "Tests चल रहे हैं…",
    demoDone: "हो गया! Results नीचे हैं 👇",
    genTitle: "1 · Tests बनाएँ और चलाएँ",
    examplesLabel: "Example से शुरू कीजिए:",
    exDemo: "Demo API (site के अंदर)", exPosts: "Posts API (public, असली)",
    exOpenapi: "OpenAPI sample", exPostman: "Postman sample",
    baseUrlLabel: "Base URL",
    baseUrlHelp: "Base URL = आपकी API का मुख्य पता, जैसे https://api.myapp.com — tests इसी पते पर भेजे जाते हैं।",
    specLabel: "API का description",
    specHelp: "हर endpoint को आसान शब्दों में बताइए: क्या भेजना है, और जवाब में क्या आना चाहिए। Tip: यहाँ Ctrl+Enter दबाने से tests बन जाएँगे।",
    generateBtn: "Generate Tests", generating: "Tests बन रहे हैं…",
    openapiTitle: "OpenAPI / Swagger import कीजिए",
    openapiText: "OpenAPI file पहले से है? यहाँ paste कीजिए (या उसका URL दीजिए), test cases सीधे उसी से बन जाएँगे — AI की ज़रूरत नहीं।",
    openapiJsonLabel: "OpenAPI JSON", importOpenapiBtn: "Import OpenAPI",
    sampleOpenapiBtn: "Sample OpenAPI आज़माएँ",
    postmanTitle: "Postman Collection import कीजिए",
    postmanText: "Postman इस्तेमाल करते हैं? अपनी export की हुई Collection (v2.1) JSON paste कीजिए — folders, headers, bodies और auth, सब test cases बन जाएँगे। Auth tokens {{token}} placeholder बनकर आते हैं, असली secret कभी नहीं।",
    postmanJsonLabel: "Postman collection JSON", importPostmanBtn: "Import Postman",
    samplePostmanBtn: "Sample Postman आज़माएँ", importing: "Import हो रहा है…",
    casesEmpty: "अभी कोई test नहीं है — ऊपर “Generate Tests” दबाइए, file import कीजिए, या demo चलाइए। Test cases यहाँ दिखेंगे।",
    casesTitle: "Test cases",
    casesHelp: "जो test नहीं चलाना, उसका tick हटा दीजिए। दाईं ओर का number वह status code है जो हर test जवाब में expect करता है।",
    editJson: "JSON में edit कीजिए (advanced)", applyJsonBtn: "JSON edits लागू कीजिए",
    variablesLabel: "Variables (JSON, optional)",
    variablesHelp: "{{token}} जैसे placeholders के लिए। कोई test अपने response से value (जैसे login token) \"extract\" करके बाद वाले tests को भी दे सकता है — ज़्यादातर लोगों को यह खाली ही छोड़ना है।",
    runBtn: "▶ चुने हुए tests चलाइए", running: "Tests चल रहे हैं…",
    exportPytestBtn: "Pytest file download कीजिए", suiteNamePh: "Suite का नाम (save करने के लिए)",
    saveSuiteBtn: "Suite save कीजिए", loadSuiteLabel: "Suite load कीजिए", loadBtn: "Load",
    deleteSuiteBtn: "Suite delete कीजिए",
    resultsTitle: "2 · Results",
    resultsEmpty: "अभी कुछ नहीं चला। जब आप tests चलाएँगे, pass/fail results यहाँ दिखेंगे।",
    stTotal: "कुल", stPassed: "Pass", stFailed: "Fail", stErrors: "Errors",
    stLatency: "औसत समय",
    exportJsonBtn: "Report JSON download", exportCsvBtn: "Report CSV download",
    manualTitle: "3 · Manual request",
    manualSub: "(mini-Postman — एक request हाथ से भेजिए)",
    sendBtn: "भेजिए", sending: "भेजा जा रहा है…",
    headersLabel: "Headers (JSON)", bodyLabel: "Body (JSON)",
    historyTitle: "4 · पुराने runs",
    historyHelp: "हर run यहाँ save होता है, ताकि आप देख सकें कि आपकी API समय के साथ बेहतर हो रही है या खराब।",
    refreshBtn: "Refresh", trendLabel: "Pass rate — पिछले", trendRuns: "runs",
    historyEmpty: "अभी कोई run नहीं — आपके पुराने runs यहाँ दिखेंगे।",
    footerDemo: "Demo login:", footerBuilt: "Flask + Gemini से बनाया गया",
    footerLive: "Live site",
    errBaseUrlEmpty: "पहले अपनी API का पता (Base URL) डालिए — जैसे https://api.myapp.com, या ऊपर वाला demo example इस्तेमाल कीजिए।",
    errBaseUrlFormat: "यह web address जैसा नहीं लग रहा। यह https:// (या http://) से शुरू होना चाहिए, जैसे https://api.myapp.com।",
    errSpecEmpty: "पहले अपनी API के बारे में बताइए — 2–3 lines भी काफी हैं। या ऊपर से कोई example चुन लीजिए।",
    toastGenerated: "Test cases तैयार हैं — अब “चुने हुए tests चलाइए” दबाइए।",
    toastImported: "Import हो गया — test cases नीचे तैयार हैं। “चुने हुए tests चलाइए” दबाइए।",
    toastRunSaved: "Run पूरा हुआ और history में save हो गया।",
    toastExported: "File download हो गई।",
    toastSuiteSaved: "Suite save हो गया।",
    toastExampleDemo: "Demo example भर दिया गया है। अब “Generate Tests” दबाइए — या ऊपर वाला 10-second demo button इस्तेमाल कीजिए।",
    toastExamplePosts: "Public Posts API भर दी गई है (jsonplaceholder.typicode.com — एक free practice API)। अब “Generate Tests” दबाइए।",
    toastExampleOpenapi: "OpenAPI sample नीचे load हो गया है — अब “Import OpenAPI” दबाइए।",
    toastExamplePostman: "Postman sample नीचे load हो गया है — अब “Import Postman” दबाइए।",
    allPassed: "सारे {n} tests pass हो गए 🎉 आपकी API बिल्कुल वैसा ही behave कर रही है जैसा बताया गया था।",
    someFailed: "{n} में से {f} tests fail हुए — fail हुए test पर “Explain” दबाइए, आसान शब्दों में वजह बताएँगे।",
    explainBtn: "Explain", explaining: "समझा रहे हैं…",
    passRate: "Pass rate", savedAsRun: "run के रूप में save हुआ",
    expected: "expected", got: "मिला", response: "Response",
    chooseSuite: "— चुनिए —",
  },
};
let lang = localStorage.getItem("aat-lang") || "en";
if (!I18N[lang]) lang = "en";
const t = (key, vars = {}) => {
  let s = (I18N[lang] && I18N[lang][key]) || I18N.en[key] || key;
  for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, v);
  return s;
};
function applyLang() {
  document.documentElement.lang = lang === "hi" ? "hi" : "en";
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = t(el.dataset.i18n);
  });
  document.querySelectorAll("[data-i18n-ph]").forEach((el) => {
    el.placeholder = t(el.dataset.i18nPh);
  });
  $("langEnBtn").setAttribute("aria-pressed", String(lang === "en"));
  $("langHiBtn").setAttribute("aria-pressed", String(lang === "hi"));
  $("langEnBtn").classList.toggle("active", lang === "en");
  $("langHiBtn").classList.toggle("active", lang === "hi");
  updateHowToggleLabel();
  if (lastReport) renderSummary(lastReport);
}
function setLang(next) {
  lang = next;
  localStorage.setItem("aat-lang", lang);
  applyLang();
}
$("langEnBtn").onclick = () => setLang("en");
$("langHiBtn").onclick = () => setLang("hi");

/* ---------- helpers: api, toast, busy, errors ---------- */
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

function toast(msg, kind = "ok") {
  const box = $("toasts");
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = msg;
  box.appendChild(el);
  setTimeout(() => el.classList.add("show"), 10);
  setTimeout(() => { el.classList.remove("show"); setTimeout(() => el.remove(), 300); }, 4200);
}

function showError(msg) {
  const el = $("genError");
  el.textContent = msg; el.hidden = !msg;
  if (msg) toast(msg, "error");
}

/* Disable a button + show spinner text while work runs; restore after. */
function setBusy(btn, busy, busyKey) {
  if (!btn) return;
  if (busy) {
    btn.dataset.label = btn.textContent;
    btn.disabled = true;
    btn.classList.add("busy");
    btn.textContent = t(busyKey);
  } else {
    btn.disabled = false;
    btn.classList.remove("busy");
    if (btn.dataset.label) btn.textContent = btn.dataset.label;
    delete btn.dataset.label;
  }
}

function fieldError(inputId, errorId, msg) {
  const input = $(inputId), err = $(errorId);
  if (msg) {
    err.textContent = msg; err.hidden = false;
    input.classList.add("invalid"); input.setAttribute("aria-invalid", "true");
    input.focus();
  } else {
    err.textContent = ""; err.hidden = true;
    input.classList.remove("invalid"); input.removeAttribute("aria-invalid");
  }
  return !msg;
}
function validateBaseUrl() {
  const v = $("baseUrl").value.trim();
  if (!v) return fieldError("baseUrl", "baseUrlError", t("errBaseUrlEmpty"));
  if (!/^https?:\/\/[^\s]+$/i.test(v) && !v.startsWith("/"))
    return fieldError("baseUrl", "baseUrlError", t("errBaseUrlFormat"));
  return fieldError("baseUrl", "baseUrlError", "");
}
function validateSpec() {
  if (!$("spec").value.trim())
    return fieldError("spec", "specError", t("errSpecEmpty"));
  return fieldError("spec", "specError", "");
}
$("baseUrl").addEventListener("input", () => fieldError("baseUrl", "baseUrlError", ""));
$("spec").addEventListener("input", () => fieldError("spec", "specError", ""));

/* ---------- how it works (remember dismissal) ---------- */
function updateHowToggleLabel() {
  const open = !$("howBody").hidden;
  $("howToggleBtn").textContent = open ? t("howHide") : t("howShow");
  $("howToggleBtn").setAttribute("aria-expanded", String(open));
}
function setHowOpen(open, remember = true) {
  $("howBody").hidden = !open;
  if (remember) localStorage.setItem("aat-how-dismissed", open ? "" : "1");
  updateHowToggleLabel();
}
$("howToggleBtn").onclick = () => setHowOpen($("howBody").hidden);
if (localStorage.getItem("aat-how-dismissed") === "1") setHowOpen(false, false);

/* ---------- examples ---------- */
const DEMO_SPEC = `Demo API (base URL ends with /demo)

POST /login
  Body: {"email": "user@example.com", "password": "ValidPassword123"}
  200 {"token": "demo-token-12345"} for valid credentials
  401 for wrong email/password, 400 for missing fields

GET /users
  200 {"users": [...]}

POST /register
  Body: {"name": "Test User", "email": "new@example.com", "password": "ValidPassword123"}
  201 on success, 400 for invalid/missing fields, 409 if email already registered

GET /health
  200 {"status": "ok"}`;

const POSTS_SPEC = `Posts API (public practice API at jsonplaceholder.typicode.com)

GET /posts
  200 with a list of posts, each post has id, userId, title and body

GET /posts/1
  200 with a single post (id 1)

POST /posts
  Body: {"title": "Hello", "body": "My first post", "userId": 1}
  201 with the created post including its new id`;

function fillExample(baseUrl, spec, toastKey) {
  $("baseUrl").value = baseUrl;
  $("spec").value = spec;
  fieldError("baseUrl", "baseUrlError", "");
  fieldError("spec", "specError", "");
  toast(t(toastKey));
  $("generateBtn").scrollIntoView({ behavior: "smooth", block: "center" });
}
$("exDemoBtn").onclick = () =>
  fillExample(window.location.origin + "/demo", DEMO_SPEC, "toastExampleDemo");
$("exPostsBtn").onclick = () =>
  fillExample("https://jsonplaceholder.typicode.com", POSTS_SPEC, "toastExamplePosts");
$("exOpenapiBtn").onclick = () => {
  $("sampleOpenapiBtn").click();
  toast(t("toastExampleOpenapi"));
  $("importOpenapiBtn").scrollIntoView({ behavior: "smooth", block: "center" });
};
$("exPostmanBtn").onclick = () => {
  $("samplePostmanBtn").click();
  toast(t("toastExamplePostman"));
  $("importPostmanBtn").scrollIntoView({ behavior: "smooth", block: "center" });
};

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
  const has = testCases.length > 0;
  $("casesWrap").hidden = !has;
  $("casesEmpty").hidden = has;
  $("casesCount").textContent = `(${testCases.length})`;
  $("casesJson").value = JSON.stringify(testCases, null, 2);
  $("casesList").innerHTML = testCases.map((c, i) => `
    <li><input type="checkbox" class="caseCheck" data-i="${i}" checked
          aria-label="${esc(c.test_name)}">
      <span class="method">${esc(c.method)}</span> <code>${esc(c.endpoint)}</code>
      <span>${esc(c.test_name)}</span>
      <span class="muted">→ ${esc(c.expected_result?.status_code)}</span></li>`).join("");
}

async function generateTests() {
  if (!validateBaseUrl() || !validateSpec()) return false;
  showError("");
  setBusy($("generateBtn"), true, "generating");
  $("sourceNotice").textContent = t("generating");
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
    toast(t("toastGenerated"));
    return true;
  } catch (e) {
    showError(e.message); $("sourceNotice").textContent = "";
    return false;
  } finally { setBusy($("generateBtn"), false); }
}
$("generateBtn").onclick = generateTests;
$("spec").addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    generateTests();
  }
});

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
  showError("");
  setBusy($("importOpenapiBtn"), true, "importing");
  $("importNotice").textContent = t("importing");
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
    toast(t("toastImported"));
  } catch (e) { showError(e.message); $("importNotice").textContent = ""; }
  finally { setBusy($("importOpenapiBtn"), false); }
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
  showError("");
  setBusy($("importPostmanBtn"), true, "importing");
  $("postmanNotice").textContent = t("importing");
  try {
    if (!$("postmanText").value.trim())
      throw new Error("Paste a Postman Collection JSON first (or try the sample).");
    const data = await api("/api/import-postman", {
      method: "POST", body: JSON.stringify({ text: $("postmanText").value }) });
    applyImport(data, "Postman import");
    $("postmanNotice").textContent =
      `Imported “${data.title}” — ${data.request_count} requests, ` +
      `${data.test_cases.length} test cases ready below.`;
    toast(t("toastImported"));
  } catch (e) { showError(e.message); $("postmanNotice").textContent = ""; }
  finally { setBusy($("importPostmanBtn"), false); }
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
    toast(t("toastExported"));
  } catch (e) { showError(e.message); }
}
document.querySelectorAll(".exportPytestBtn").forEach((b) => b.onclick = exportPytest);

/* ---------- run ---------- */
function renderSummary(report) {
  const failedTotal = (report.failed || 0) + (report.errors || 0);
  $("plainSummary").textContent = failedTotal === 0
    ? t("allPassed", { n: report.total })
    : t("someFailed", { f: failedTotal, n: report.total });
  $("plainSummary").className =
    "plain-summary " + (failedTotal === 0 ? "good" : "bad");
  $("passRateText").textContent =
    `${t("passRate")} ${report.pass_rate}%` +
    (report.run_id ? ` · ${t("savedAsRun")} #${report.run_id}` : "");
}

function renderReport(report) {
  lastReport = report;
  $("resultsEmpty").hidden = true;
  $("resultsBody").hidden = false;
  $("stTotal").textContent = report.total;
  $("stPassed").textContent = report.passed;
  $("stFailed").textContent = report.failed;
  $("stErrors").textContent = report.errors;
  $("stLatency").textContent =
    report.avg_latency_ms == null ? "–" : `${report.avg_latency_ms} ms` +
      (report.p95_latency_ms != null ? ` (p95 ${report.p95_latency_ms} ms)` : "");
  $("passBar").style.width = `${report.pass_rate}%`;
  renderSummary(report);
  $("resultsList").innerHTML = report.results.map((r, i) => `
    <div class="result">
      <span class="pill ${esc(r.result)}">${esc(r.result.toUpperCase())}</span>
      <span class="method">${esc(r.method)}</span> ${esc(r.test_name)}
      ${r.result !== "passed"
        ? `<button class="explainBtn" data-explain="${i}">${esc(t("explainBtn"))}</button>` : ""}
      <div class="muted">${esc(r.url)} · ${esc(t("expected"))} ${esc(r.expected_status)},
        ${esc(t("got"))} ${esc(r.actual_status ?? "—")} · ${esc(r.latency_ms ?? "—")} ms</div>
      ${r.unresolved_variables?.length
        ? `<div class="error">Unresolved variables: ${
            r.unresolved_variables.map((v) => `{{${esc(v)}}}`).join(", ")}</div>` : ""}
      ${r.extracted?.length
        ? `<div class="muted">Extracted for later cases: ${
            r.extracted.map((v) => `{{${esc(v)}}}`).join(", ")}</div>` : ""}
      ${r.error ? `<div class="error">${esc(r.error)}</div>` : ""}
      <div class="explanation" id="explanation-${i}" hidden></div>
      ${r.response_preview ? `<details><summary>${esc(t("response"))}</summary>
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
      box.textContent = t("explaining");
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

async function runTests() {
  if (!validateBaseUrl()) return false;
  const selected = [...document.querySelectorAll(".caseCheck:checked")]
    .map((cb) => testCases[Number(cb.dataset.i)]);
  if (!selected.length) { showError("Select at least one test case to run."); return false; }
  let variables = {};
  const variablesText = $("runVariables").value.trim();
  if (variablesText) {
    try {
      variables = JSON.parse(variablesText);
      if (!variables || typeof variables !== "object" || Array.isArray(variables))
        throw new Error("must be a JSON object");
    } catch (e) { showError("Invalid variables JSON: " + e.message); return false; }
  }
  showError("");
  setBusy($("runBtn"), true, "running");
  try {
    const report = await api("/api/run-tests", {
      method: "POST",
      body: JSON.stringify({ base_url: $("baseUrl").value.trim(),
                             test_cases: selected, variables }),
    });
    lastRunCases = selected;
    renderReport(report);
    toast(t("toastRunSaved"));
    refreshHistory(); refreshBadges();
    return true;
  } catch (e) { showError(e.message); return false; }
  finally { setBusy($("runBtn"), false); }
}
$("runBtn").onclick = runTests;

/* ---------- one-click demo ---------- */
$("demoBtn").onclick = async () => {
  const btn = $("demoBtn"), status = $("demoStatus");
  btn.disabled = true;
  try {
    $("baseUrl").value = window.location.origin + "/demo";
    $("spec").value = DEMO_SPEC;
    fieldError("baseUrl", "baseUrlError", "");
    fieldError("spec", "specError", "");
    status.textContent = t("demoGenerating");
    if (!await generateTests()) { status.textContent = ""; return; }
    status.textContent = t("demoRunning");
    if (!await runTests()) { status.textContent = ""; return; }
    status.textContent = t("demoDone");
  } catch (e) {
    status.textContent = "";
    showError(e.message);
  } finally { btn.disabled = false; }
};

/* ---------- export current report (client-side) ---------- */
function download(name, text, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name; a.click(); URL.revokeObjectURL(a.href);
}
$("exportJsonBtn").onclick = () => {
  if (!lastReport) return;
  download("test-report.json", JSON.stringify(lastReport, null, 2), "application/json");
  toast(t("toastExported"));
};
$("exportCsvBtn").onclick = () => {
  if (!lastReport) return;
  const rows = [["test_name", "method", "url", "expected_status", "actual_status", "result", "latency_ms"]];
  for (const r of lastReport.results)
    rows.push([r.test_name, r.method, r.url, r.expected_status, r.actual_status, r.result, r.latency_ms]);
  download("test-report.csv",
    rows.map((r) => r.map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(",")).join("\n"),
    "text/csv");
  toast(t("toastExported"));
};

/* ---------- suites ---------- */
async function refreshSuites() {
  try {
    const { suites } = await api("/api/suites");
    $("suiteSelect").innerHTML = `<option value="">${esc(t("chooseSuite"))}</option>` +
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
    toast(t("toastSuiteSaved"));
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
  setBusy($("sendBtn"), true, "sending");
  $("manualMeta").textContent = t("sending");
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
  } finally { setBusy($("sendBtn"), false); }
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
      </div>`).join("") : `<p class="muted">${esc(t("historyEmpty"))}</p>`;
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

applyLang();
refreshBadges(); refreshHistory(); refreshSuites();
