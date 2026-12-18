"""Automated API Testing - one-command full-stack app.

    pip install -r requirements.txt
    python app.py            # http://127.0.0.1:5000  (PORT env to change)

Serves the dashboard (templates/index.html), a built-in demo API under
/demo/*, test generation (Gemini if GEMINI_API_KEY is set, otherwise a
built-in generator), a test runner, a mini-Postman, SQLite run history
and saved suites. See README.md for the full endpoint table.
"""
from __future__ import annotations

import csv
import io
import json
import os
import time
from collections import defaultdict, deque

from flask import Flask, Response, jsonify, render_template, request

import core
import db

core.load_env()
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # 2 MB request cap
db.init_db()


@app.after_request
def cache_and_security_headers(response):
    # Dashboard assets are versioned by deploy, not by URL, so a short
    # shared cache is safe and makes repeat visits on slow networks fast.
    if request.path.startswith("/static/"):
        response.headers.setdefault(
            "Cache-Control", "public, max-age=3600")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


def error(message: str, status: int = 400):
    return jsonify({"error": message}), status


def json_body() -> dict | None:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


# --- Frontend + health -----------------------------------------------------

@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "gemini_configured": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
        "version": core.VERSION,
    })


# --- Built-in demo API (so generated tests always have something to hit) ---

@app.get("/demo/health")
def demo_health():
    return jsonify({"status": "ok", "service": "demo-api"})


@app.post("/demo/login")
def demo_login():
    status, body = core.demo_login(request.get_json(silent=True))
    return jsonify(body), status


@app.get("/demo/users")
def demo_users():
    return jsonify({"users": core.demo_users()})


@app.post("/demo/register")
def demo_register():
    status, body = core.demo_register(request.get_json(silent=True))
    return jsonify(body), status


# --- Test generation --------------------------------------------------------

# Simple per-IP rate limit so a public deployment's Gemini quota cannot be
# drained by one visitor (in-memory; resets on restart).
_generate_hits: dict[str, deque] = defaultdict(deque)


def _generate_rate_limited() -> bool:
    limit = int(os.environ.get("GENERATE_RATE_LIMIT_PER_HOUR", "30"))
    if limit <= 0:
        return False
    ip = (request.headers.get("X-Forwarded-For", request.remote_addr or "?")
          .split(",")[0].strip())
    now = time.time()
    hits = _generate_hits[ip]
    while hits and hits[0] < now - 3600:
        hits.popleft()
    if len(hits) >= limit:
        return True
    hits.append(now)
    return False


@app.post("/api/generate-tests")
def generate_tests():
    if _generate_rate_limited():
        return error("Too many generation requests from your IP this hour; "
                     "please try again later", 429)
    data = json_body()
    if data is None or not str(data.get("api_specification") or "").strip():
        return error("api_specification (non-empty string) is required")
    count = data.get("count")
    if count is not None:
        try:
            count = max(1, min(int(count), 100))
        except (TypeError, ValueError):
            return error("count must be a number")
    result = core.generate_tests(str(data["api_specification"]), count)
    return jsonify(result)


@app.post("/api/explain-failure")
def explain_failure():
    # Shares the generate limiter: explanations can spend Gemini quota too.
    if _generate_rate_limited():
        return error("Too many generation requests from your IP this hour; "
                     "please try again later", 429)
    data = json_body()
    if data is None or not isinstance(data.get("test_case"), dict) \
            or not isinstance(data.get("result"), dict):
        return error("Send {test_case: {...}, result: {...}}")
    try:
        return jsonify(core.explain_failure(data["test_case"], data["result"]))
    except ValueError as exc:
        return error(str(exc))


# --- OpenAPI / Swagger import + pytest export -------------------------------

@app.post("/api/import-openapi")
def import_openapi():
    data = json_body()
    if data is None:
        return error("JSON body is required: send {openapi}, {text} or {url}")
    try:
        if isinstance(data.get("openapi"), dict):
            result = core.parse_openapi(data["openapi"])
        elif isinstance(data.get("text"), str) and data["text"].strip():
            try:
                doc = json.loads(data["text"])
            except ValueError:
                return error("text is not valid JSON (YAML specs are not "
                             "supported; paste the JSON instead)")
            result = core.parse_openapi(doc)
        elif isinstance(data.get("url"), str) and data["url"].strip():
            result = core.fetch_openapi_url(data["url"])
        else:
            return error("Send one of: {openapi: <object>}, {text: <JSON string>} "
                         "or {url: <https://.../openapi.json>}")
    except ValueError as exc:
        return error(str(exc))
    return jsonify(result)


@app.post("/api/import-postman")
def import_postman():
    data = json_body()
    if data is None:
        return error("JSON body is required: send {collection} or {text}")
    try:
        if isinstance(data.get("collection"), dict):
            result = core.parse_postman(data["collection"])
        elif isinstance(data.get("text"), str) and data["text"].strip():
            try:
                doc = json.loads(data["text"])
            except ValueError:
                return error("text is not valid JSON (export the collection "
                             "as Collection v2.1 JSON)")
            result = core.parse_postman(doc)
        else:
            return error("Send one of: {collection: <object>} or "
                         "{text: <JSON string>}")
    except ValueError as exc:
        return error(str(exc))
    return jsonify(result)


@app.post("/api/export-pytest")
def export_pytest():
    data = json_body()
    if data is None:
        return error("JSON body is required")
    base_url = str(data.get("base_url") or "").strip()
    if not base_url.startswith(("http://", "https://")):
        return error("base_url must start with http:// or https://")
    cases = data.get("test_cases")
    if not isinstance(cases, list) or not cases:
        return error("test_cases must be a non-empty list")
    if len(cases) > 100:
        return error("At most 100 test cases per export")
    headers = data.get("headers") or {}
    if not isinstance(headers, dict):
        return error("headers must be a JSON object")
    try:
        normalised = [core.normalise_case(c) for c in cases]
    except ValueError as exc:
        return error(str(exc))
    code = core.generate_pytest(base_url, normalised, headers)
    return Response(code, mimetype="text/x-python", headers={
        "Content-Disposition": "attachment; filename=test_api_generated.py"})


# --- Test runner ------------------------------------------------------------

@app.post("/api/run-tests")
def run_tests():
    data = json_body()
    if data is None:
        return error("JSON body is required")
    base_url = str(data.get("base_url") or "").strip()
    if not base_url.startswith(("http://", "https://")):
        return error("base_url must start with http:// or https://")
    cases = data.get("test_cases")
    if not isinstance(cases, list) or not cases:
        return error("test_cases must be a non-empty list")
    if len(cases) > 100:
        return error("At most 100 test cases per run")
    headers = data.get("headers") or {}
    if not isinstance(headers, dict):
        return error("headers must be a JSON object")
    variables = data.get("variables") or {}
    if not isinstance(variables, dict):
        return error("variables must be a JSON object")
    try:
        timeout = float(data.get("timeout_seconds") or 10)
    except (TypeError, ValueError):
        return error("timeout_seconds must be a number")
    timeout = max(0.5, min(timeout, 30))
    try:
        core.check_url_allowed(base_url)
        normalised = [core.normalise_case(c) for c in cases]
    except ValueError as exc:
        return error(str(exc))
    report = core.run_tests(base_url, normalised, headers, timeout, variables)
    report["base_url"] = base_url
    report["run_id"] = db.save_run(base_url, report)
    return jsonify(report)


# --- Manual request (mini-Postman) ------------------------------------------

@app.post("/api/request")
def manual_request():
    data = json_body()
    if data is None:
        return error("JSON body is required")
    method = str(data.get("method") or "GET").upper()
    url = str(data.get("url") or "").strip()
    if method not in core.ALLOWED_METHODS:
        return error(f"method must be one of {sorted(core.ALLOWED_METHODS)}")
    if not url.startswith(("http://", "https://")):
        return error("url must start with http:// or https://")
    headers = data.get("headers") or {}
    if not isinstance(headers, dict):
        return error("headers must be a JSON object")
    try:
        timeout = max(0.5, min(float(data.get("timeout_seconds") or 15), 30))
    except (TypeError, ValueError):
        return error("timeout_seconds must be a number")
    try:
        resp = core.http_request(method, url, headers, data.get("body"), timeout)
    except ValueError as exc:  # blocked host
        return error(str(exc), 403)
    except Exception as exc:
        return error(f"Request failed: {exc}", 502)
    body = resp["body"]
    try:
        parsed: object = json.loads(body)
    except ValueError:
        parsed = None
    return jsonify({
        "status": resp["status"], "latency_ms": resp["latency_ms"],
        "headers": resp["headers"], "body": body[:8000],
        "json": parsed,
        "truncated": bool(resp.get("truncated")) or len(body) > 8000,
    })


# --- History + stats --------------------------------------------------------

@app.get("/api/history")
def history_list():
    try:
        limit = int(request.args.get("limit", 50))
    except ValueError:
        return error("limit must be a number")
    return jsonify({"runs": db.list_runs(limit)})


@app.get("/api/history/<int:run_id>")
def history_get(run_id: int):
    run = db.get_run(run_id)
    return jsonify(run) if run else error("Run not found", 404)


@app.delete("/api/history/<int:run_id>")
def history_delete(run_id: int):
    if not db.delete_run(run_id):
        return error("Run not found", 404)
    return jsonify({"deleted": run_id})


@app.get("/api/history/<int:run_id>/export")
def history_export(run_id: int):
    run = db.get_run(run_id)
    if not run:
        return error("Run not found", 404)
    fmt = request.args.get("format", "json").lower()
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["test_name", "method", "url", "expected_status",
                         "actual_status", "result", "latency_ms"])
        for r in run["report"].get("results", []):
            writer.writerow([r.get("test_name"), r.get("method"), r.get("url"),
                             r.get("expected_status"), r.get("actual_status"),
                             r.get("result"), r.get("latency_ms")])
        return Response(buf.getvalue(), mimetype="text/csv", headers={
            "Content-Disposition": f"attachment; filename=run-{run_id}.csv"})
    if fmt != "json":
        return error("format must be json or csv")
    return Response(json.dumps(run, indent=2), mimetype="application/json", headers={
        "Content-Disposition": f"attachment; filename=run-{run_id}.json"})


@app.get("/api/stats")
def stats():
    return jsonify(db.stats())


# --- Saved suites -----------------------------------------------------------

@app.post("/api/suites")
def suites_create():
    data = json_body()
    if data is None or not str(data.get("name") or "").strip():
        return error("name is required")
    if not isinstance(data.get("test_cases"), list) or not data["test_cases"]:
        return error("test_cases must be a non-empty list")
    base_url = str(data.get("base_url") or "")
    suite_id = db.save_suite(str(data["name"]).strip(), base_url, data["test_cases"])
    return jsonify(db.get_suite(suite_id)), 201


@app.get("/api/suites")
def suites_list():
    return jsonify({"suites": db.list_suites()})


@app.get("/api/suites/<int:suite_id>")
def suites_get(suite_id: int):
    suite = db.get_suite(suite_id)
    return jsonify(suite) if suite else error("Suite not found", 404)


@app.delete("/api/suites/<int:suite_id>")
def suites_delete(suite_id: int):
    if not db.delete_suite(suite_id):
        return error("Suite not found", 404)
    return jsonify({"deleted": suite_id})


# --- Errors: always JSON, never stack traces --------------------------------

@app.errorhandler(404)
def not_found(_):
    if request.path.startswith(("/api/", "/demo/")):
        return error("Not found", 404)
    return render_template("index.html"), 404


@app.errorhandler(413)
def payload_too_large(_):
    return error("Request body too large (max 2 MB)", 413)


@app.errorhandler(405)
def method_not_allowed(_):
    return error("Method not allowed", 405)


@app.errorhandler(500)
def server_error(_):
    return error("Internal server error", 500)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    print(f"Automated API Testing running at http://127.0.0.1:{port}")
    app.run(host="127.0.0.1", port=port)
