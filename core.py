"""Shared logic for the Automated API Testing app.

Used by app.py (web UI + JSON APIs), demo_api.py (standalone demo API)
and run_ai_tests.py (CLI) so behaviour stays identical everywhere.

No third-party dependencies here: HTTP calls use urllib from the stdlib.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

VERSION = "2.0.0"

# ---------------------------------------------------------------------------
# Environment (.env loaded manually - no python-dotenv dependency)
# ---------------------------------------------------------------------------

def load_env(path: str | Path = ".env") -> None:
    """Load KEY=VALUE lines from a .env file into os.environ (if present).

    Existing environment variables win, so real deployment config is never
    overridden by a checked-in file.
    """
    env_path = Path(path)
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


# ---------------------------------------------------------------------------
# Demo API logic (shared by app.py /demo/* and demo_api.py)
# ---------------------------------------------------------------------------

DEMO_EMAIL = "user@example.com"
DEMO_PASSWORD = "ValidPassword123"
DEMO_TOKEN = "demo-token-12345"

_SAMPLE_USERS = [
    {"id": 1, "name": "Demo User", "email": DEMO_EMAIL, "role": "admin"},
    {"id": 2, "name": "Priya Bharti", "email": "priya@example.com", "role": "tester"},
    {"id": 3, "name": "Alex Kumar", "email": "alex@example.com", "role": "viewer"},
]
# In-memory registrations: email -> {"name":..., "password":...}
_registered: dict[str, dict[str, str]] = {}


def demo_login(payload: Any) -> tuple[int, dict[str, Any]]:
    """POST /login behaviour, identical to the original demo_api.py."""
    if not isinstance(payload, dict):
        return 400, {"error": "Request body must be a JSON object with email and password"}
    email, password = payload.get("email"), payload.get("password")
    if not email or not password:
        return 400, {"error": "email and password are required"}
    if email == DEMO_EMAIL and password == DEMO_PASSWORD:
        return 200, {"token": DEMO_TOKEN, "message": "Login successful"}
    reg = _registered.get(str(email))
    if reg and reg["password"] == password:
        return 200, {"token": DEMO_TOKEN, "message": "Login successful"}
    return 401, {"error": "Invalid email or password"}


def demo_register(payload: Any) -> tuple[int, dict[str, Any]]:
    if not isinstance(payload, dict):
        return 400, {"error": "Request body must be a JSON object"}
    name, email, password = payload.get("name"), payload.get("email"), payload.get("password")
    if not name or not email or not password:
        return 400, {"error": "name, email and password are required"}
    if not isinstance(email, str) or "@" not in email or "." not in email.split("@")[-1]:
        return 400, {"error": "email must be a valid email address"}
    if not isinstance(password, str) or len(password) < 8:
        return 400, {"error": "password must be at least 8 characters"}
    if email == DEMO_EMAIL or email in _registered:
        return 409, {"error": "email is already registered"}
    _registered[email] = {"name": str(name), "password": password}
    user = {"id": len(_SAMPLE_USERS) + len(_registered), "name": name,
            "email": email, "role": "user"}
    return 201, {"message": "Registered successfully", "user": user}


def demo_users() -> list[dict[str, Any]]:
    extra = [{"id": len(_SAMPLE_USERS) + i + 1, "name": v["name"],
              "email": k, "role": "user"}
             for i, (k, v) in enumerate(_registered.items())]
    return _SAMPLE_USERS + extra


# ---------------------------------------------------------------------------
# Test-case generation: built-in fallback (no API key needed)
# ---------------------------------------------------------------------------

def _case(name: str, method: str, endpoint: str, data: Any,
          status: int, json_contains: dict | None = None) -> dict[str, Any]:
    expected: dict[str, Any] = {"status_code": status, "max_response_ms": 5000}
    if json_contains:
        expected["json_contains"] = json_contains
    return {"test_name": name, "method": method, "endpoint": endpoint,
            "test_data": data, "expected_result": expected}


def _login_cases(endpoint: str) -> list[dict[str, Any]]:
    """The classic 10 login cases (positive, negative, validation)."""
    good = {"email": DEMO_EMAIL, "password": DEMO_PASSWORD}
    return [
        _case("Valid login succeeds", "POST", endpoint, good, 200, {"token": DEMO_TOKEN}),
        _case("Wrong password is rejected", "POST", endpoint,
              {"email": DEMO_EMAIL, "password": "WrongPassword123"}, 401),
        _case("Unknown email is rejected", "POST", endpoint,
              {"email": "nobody@example.com", "password": DEMO_PASSWORD}, 401),
        _case("Missing password returns 400", "POST", endpoint,
              {"email": DEMO_EMAIL}, 400),
        _case("Missing email returns 400", "POST", endpoint,
              {"password": DEMO_PASSWORD}, 400),
        _case("Empty body returns 400", "POST", endpoint, {}, 400),
        _case("Empty email returns 400", "POST", endpoint,
              {"email": "", "password": DEMO_PASSWORD}, 400),
        _case("Empty password returns 400", "POST", endpoint,
              {"email": DEMO_EMAIL, "password": ""}, 400),
        _case("SQL-injection style email is rejected", "POST", endpoint,
              {"email": "' OR '1'='1", "password": DEMO_PASSWORD}, 401),
        _case("Very long password is rejected", "POST", endpoint,
              {"email": DEMO_EMAIL, "password": "x" * 500}, 401),
    ]


def _parse_endpoints(spec: str) -> list[tuple[str, str]]:
    """Extract (METHOD, /path) pairs mentioned in a spec, de-duplicated."""
    found: list[tuple[str, str]] = []
    for method, path in re.findall(
            r"\b(GET|POST|PUT|PATCH|DELETE)\b\s+(/[A-Za-z0-9_\-./{}:]*)", spec, re.I):
        pair = (method.upper(), path.rstrip(".,)"))
        if pair not in found:
            found.append(pair)
    if not found:  # bare paths with no method mentioned
        for path in re.findall(r"(?<![\w.])(/[A-Za-z][A-Za-z0-9_\-./]*)", spec):
            pair = ("GET", path.rstrip(".,)"))
            if pair not in found:
                found.append(pair)
    return found


def _parse_fields(spec: str) -> list[str]:
    fields = []
    for f in re.findall(r'"([a-zA-Z_][a-zA-Z0-9_]*)"\s*:', spec):
        if f not in fields and f not in ("status_code", "token", "error", "message"):
            fields.append(f)
    return fields[:8]


def _sample_value(field: str) -> Any:
    f = field.lower()
    if "email" in f:
        return DEMO_EMAIL
    if "password" in f:
        return DEMO_PASSWORD
    if "name" in f:
        return "Test User"
    if f in ("id", "age", "count", "quantity", "price", "amount"):
        return 1
    if "url" in f:
        return "https://example.com"
    if "date" in f:
        return "2026-01-01"
    return "test-value"


def fallback_generate(spec: str, count: int | None = None) -> list[dict[str, Any]]:
    """Generate sensible test cases from spec text without any AI key."""
    spec = spec or ""
    endpoints = _parse_endpoints(spec)
    is_login = "login" in spec.lower() and ("password" in spec.lower())
    cases: list[dict[str, Any]] = []

    if is_login:
        login_ep = next((p for m, p in endpoints if "login" in p), "/login")
        # Keep endpoint relative to base_url (default .../demo): /demo/login -> /login
        if login_ep.startswith("/demo/"):
            login_ep = login_ep[len("/demo"):]
        cases.extend(_login_cases(login_ep))

    fields = _parse_fields(spec)
    for method, path in endpoints:
        if is_login and "login" in path:
            continue
        ep = path[len("/demo"):] if path.startswith("/demo/") else path
        if method == "GET":
            cases.append(_case(f"GET {ep} succeeds", "GET", ep, None, 200))
        elif method in ("POST", "PUT", "PATCH"):
            body = {f: _sample_value(f) for f in fields} or {"name": "Test User"}
            # Registration needs a fresh email each run to expect 201 reliably.
            if "register" in ep and "email" in body:
                body["email"] = f"user{int(time.time())}@example.com"
                body.setdefault("name", "Test User")
                body.setdefault("password", DEMO_PASSWORD)
            expected = 201 if ("register" in ep or method == "POST") else 200
            if "register" not in ep and method == "POST" and fields == []:
                expected = 200  # unknown POST: don't assume creation semantics
            cases.append(_case(f"{method} {ep} with valid data", method, ep, body, expected))
            cases.append(_case(f"{method} {ep} with empty body is rejected",
                               method, ep, {}, 400))
            if fields:
                missing = dict(body)
                missing.pop(fields[0], None)
                cases.append(_case(f"{method} {ep} missing '{fields[0]}' is rejected",
                                   method, ep, missing, 400))
        elif method == "DELETE":
            cases.append(_case(f"DELETE {ep} succeeds", "DELETE", ep, None, 200))

    if not cases:  # spec gave us nothing parseable: still return something useful
        cases = [
            _case("Health check succeeds", "GET", "/health", None, 200),
            _case("Unknown route returns 404", "GET", "/this-route-does-not-exist", None, 404),
        ]
    if count:
        cases = cases[:max(1, min(int(count), 100))]
    return cases


# ---------------------------------------------------------------------------
# Test-case generation: Gemini (optional, only when GEMINI_API_KEY is set)
# ---------------------------------------------------------------------------

# Current Flash models first (older 2.5/2.0/1.5 IDs now return 404 for new
# keys). "gemini-flash-latest" alias tracks Google's current Flash model.
GEMINI_MODELS = ["gemini-flash-latest", "gemini-3.8-flash",
                 "gemini-3-flash-preview", "gemini-3.5-flash-lite",
                 "gemini-3.5-flash"]


def gemini_generate(spec: str, count: int | None = None) -> list[dict[str, Any]]:
    """Ask Gemini for test cases. Raises RuntimeError on any failure so the
    caller can fall back to the built-in generator instead of hard-failing."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    n = count or 10
    prompt = (
        "You are an API testing expert. Given this API specification, generate "
        f"{n} test cases covering positive, negative and validation scenarios.\n"
        "Reply with ONLY a JSON object of the form:\n"
        '{"test_cases": [{"test_name": "...", "method": "POST", "endpoint": "/login", '
        '"test_data": {...}, "expected_result": {"status_code": 200}}]}\n'
        "Endpoints must be paths relative to the API base URL.\n\n"
        f"API specification:\n{spec}"
    )
    models = [os.environ["GEMINI_MODEL"]] if os.environ.get("GEMINI_MODEL") else GEMINI_MODELS
    last_error: Exception | None = None
    for model in models:
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{urllib.parse.quote(model)}:generateContent")
        body = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2,
                                 "responseMimeType": "application/json"},
        }).encode()
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "Content-Type": "application/json", "x-goog-api-key": api_key})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
            parsed = json.loads(text)
            cases = parsed["test_cases"] if isinstance(parsed, dict) else parsed
            if not isinstance(cases, list) or not cases:
                raise ValueError("Gemini returned no test cases")
            return [normalise_case(c) for c in cases[:100]]
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            last_error = RuntimeError(f"{model}: HTTP {exc.code} {detail}")
            continue
        except Exception as exc:  # quota, bad JSON... try next model
            last_error = RuntimeError(f"{model}: {exc}")
            continue
    raise RuntimeError(f"Gemini generation failed: {last_error}")


def generate_tests(spec: str, count: int | None = None) -> dict[str, Any]:
    """Gemini when a key is configured, built-in generator otherwise/on error."""
    if os.environ.get("GEMINI_API_KEY", "").strip():
        try:
            return {"source": "gemini", "test_cases": gemini_generate(spec, count)}
        except Exception as exc:
            return {"source": "built-in", "test_cases": fallback_generate(spec, count),
                    "notice": f"Gemini unavailable ({exc}); used the built-in generator."}
    return {"source": "built-in", "test_cases": fallback_generate(spec, count)}


def normalise_case(case: Any) -> dict[str, Any]:
    if not isinstance(case, dict):
        raise ValueError("each test case must be a JSON object")
    expected = case.get("expected_result") or {}
    if not isinstance(expected, dict):
        expected = {"status_code": expected}
    out: dict[str, Any] = {
        "test_name": str(case.get("test_name") or "Untitled test"),
        "method": str(case.get("method") or "GET").upper(),
        "endpoint": str(case.get("endpoint") or "/"),
        "test_data": case.get("test_data"),
        "expected_result": {"status_code": int(expected.get("status_code") or 200)},
    }
    if expected.get("json_contains") is not None:
        out["expected_result"]["json_contains"] = expected["json_contains"]
    if expected.get("max_response_ms") is not None:
        out["expected_result"]["max_response_ms"] = expected["max_response_ms"]
    if isinstance(case.get("headers"), dict):
        out["headers"] = case["headers"]
    return out


# ---------------------------------------------------------------------------
# Test execution
# ---------------------------------------------------------------------------

BLOCKED_HOSTS = {"169.254.169.254", "metadata.google.internal", "metadata.google"}
ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


def check_url_allowed(url: str) -> None:
    """SSRF guard. Cloud-metadata endpoints are always blocked. Localhost /
    private targets stay allowed for local use (testing the built-in demo
    API is a core use case), but a public deployment should set
    ALLOW_PRIVATE_TARGETS=false (render.yaml does) so visitors cannot make
    the server call internal addresses."""
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host in BLOCKED_HOSTS:
        raise ValueError(f"Requests to {host} are blocked")
    if os.environ.get("ALLOW_PRIVATE_TARGETS", "true").lower() in ("false", "0", "no"):
        if host in ("localhost",) or host.endswith(".local"):
            raise ValueError("Requests to local/private addresses are blocked on this deployment")
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            ip = None
        if ip is not None and (ip.is_private or ip.is_loopback or ip.is_link_local
                               or ip.is_reserved or ip.is_unspecified):
            raise ValueError("Requests to local/private addresses are blocked on this deployment")


def resolve_url(base_url: str, endpoint: str) -> str:
    endpoint = (endpoint or "/").replace("{{base_url}}", base_url.rstrip("/"))
    if endpoint.startswith(("http://", "https://")):
        return endpoint
    base = urllib.parse.urlparse(base_url)
    if endpoint.startswith("/"):
        base_path = base.path.rstrip("/")
        if base_path and (endpoint == base_path or endpoint.startswith(base_path + "/")):
            return f"{base.scheme}://{base.netloc}{endpoint}"
        return base_url.rstrip("/") + endpoint
    return base_url.rstrip("/") + "/" + endpoint


def _json_subset(expected: Any, actual: Any) -> bool:
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            k in actual and _json_subset(v, actual[k]) for k, v in expected.items())
    if isinstance(expected, list):
        return isinstance(actual, list) and len(actual) >= len(expected) and all(
            _json_subset(e, a) for e, a in zip(expected, actual))
    return expected == actual


def http_request(method: str, url: str, headers: dict | None = None,
                 body: Any = None, timeout: float = 10) -> dict[str, Any]:
    """One HTTP request via urllib. Returns status/latency/headers/body text."""
    check_url_allowed(url)
    hdrs = {"Accept": "application/json", **(headers or {})}
    data = None
    if body is not None and method not in ("GET", "DELETE"):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status, resp_headers, raw = resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:  # 4xx/5xx are still real responses
        status, resp_headers, raw = exc.code, dict(exc.headers or {}), exc.read()
    latency = round((time.perf_counter() - start) * 1000, 1)
    return {"status": status, "latency_ms": latency, "headers": resp_headers,
            "body": raw.decode("utf-8", "replace")}


def execute_case(base_url: str, case: dict[str, Any],
                 default_headers: dict | None = None,
                 timeout: float = 10) -> dict[str, Any]:
    case = normalise_case(case)
    url = resolve_url(base_url, case["endpoint"])
    expected = case["expected_result"]
    result: dict[str, Any] = {
        "test_name": case["test_name"], "method": case["method"], "url": url,
        "expected_status": expected["status_code"], "actual_status": None,
        "result": "error", "latency_ms": None, "response_preview": "",
    }
    if case["method"] not in ALLOWED_METHODS:
        result["error"] = f"Unsupported method: {case['method']}"
        return result
    headers = {**(default_headers or {}), **case.get("headers", {})}
    try:
        resp = http_request(case["method"], url, headers, case["test_data"], timeout)
    except Exception as exc:
        result["error"] = str(exc)
        return result
    result["actual_status"] = resp["status"]
    result["latency_ms"] = resp["latency_ms"]
    result["response_preview"] = resp["body"][:2000]
    ok = resp["status"] == expected["status_code"]
    if ok and expected.get("json_contains") is not None:
        try:
            ok = _json_subset(expected["json_contains"], json.loads(resp["body"]))
        except (ValueError, TypeError):
            ok = False
    if ok and expected.get("max_response_ms") is not None:
        ok = resp["latency_ms"] <= float(expected["max_response_ms"])
    result["result"] = "passed" if ok else "failed"
    return result


def run_tests(base_url: str, test_cases: list[dict[str, Any]],
              headers: dict | None = None, timeout: float = 10) -> dict[str, Any]:
    results = [execute_case(base_url, c, headers, timeout) for c in test_cases]
    passed = sum(r["result"] == "passed" for r in results)
    failed = sum(r["result"] == "failed" for r in results)
    errors = sum(r["result"] == "error" for r in results)
    latencies = [r["latency_ms"] for r in results if r["latency_ms"] is not None]
    total = len(results)
    return {
        "total": total, "passed": passed, "failed": failed, "errors": errors,
        "pass_rate": round(passed / total * 100, 1) if total else 0.0,
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
        "results": results,
    }
