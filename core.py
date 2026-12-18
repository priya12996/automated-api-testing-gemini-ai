"""Shared logic for the Automated API Testing app.

Used by app.py (web UI + JSON APIs), demo_api.py (standalone demo API)
and run_ai_tests.py (CLI) so behaviour stays identical everywhere.

No third-party dependencies here: HTTP calls use urllib from the stdlib.
"""
from __future__ import annotations

import ipaddress
import json
import math
from concurrent.futures import ThreadPoolExecutor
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


def _gemini_call(prompt: str, json_mode: bool = False) -> str:
    """One Gemini generateContent call with model fallback. Returns text.

    Raises RuntimeError on any failure so callers can fall back gracefully.
    """
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    models = [os.environ["GEMINI_MODEL"]] if os.environ.get("GEMINI_MODEL") else GEMINI_MODELS
    # Generous output cap: long test-case lists must not truncate mid-JSON.
    generation_config: dict[str, Any] = {"temperature": 0.2,
                                         "maxOutputTokens": 8192}
    if json_mode:
        generation_config["responseMimeType"] = "application/json"
    last_error: Exception | None = None
    for model in models:
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{urllib.parse.quote(model)}:generateContent")
        body = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": generation_config,
        }).encode()
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "Content-Type": "application/json", "x-goog-api-key": api_key})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            last_error = RuntimeError(f"{model}: HTTP {exc.code} {detail}")
            continue
        except Exception as exc:  # quota, bad JSON... try next model
            last_error = RuntimeError(f"{model}: {exc}")
            continue
    raise RuntimeError(f"Gemini request failed: {last_error}")


# ---------------------------------------------------------------------------
# Robust parsing of Gemini's JSON reply
#
# Even in JSON mode the model occasionally returns fenced/prose-wrapped JSON,
# trailing commas, single-quoted strings, Python literals, raw newlines in
# strings, a missing comma, or output truncated mid-array. The helpers below
# repair those defects with string-aware scanners (never blind regex over the
# whole text, so string contents are not corrupted), retrying json.loads
# after each stage. If everything fails, complete case objects are salvaged
# from a truncated array; gemini_generate then tries one repair-prompt retry
# before the caller falls back to the built-in generator.
# ---------------------------------------------------------------------------

def _extract_json_span(text: str) -> str:
    """Strip code fences/prose: return the outermost {...} or [...] span.

    Bracket balancing is string-aware. Truncated output (never balanced)
    returns everything from the first bracket to the end for salvaging.
    """
    t = re.sub(r"^\s*```(?:json)?\s*$", "", text.strip(), flags=re.M)
    starts = [i for i in (t.find("{"), t.find("[")) if i != -1]
    if not starts:
        return t.strip()
    start = min(starts)
    stack: list[str] = []
    in_double = in_single = escaped = False
    prev_sig = ""
    for i in range(start, len(t)):
        ch = t[i]
        if in_double:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
                prev_sig = '"'
            continue
        if in_single:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == "'":
                nxt = t[i + 1:].lstrip()[:1]
                if nxt in ",:}]'" or not nxt:  # else apostrophe, keep going
                    in_single = False
                    prev_sig = '"'
            continue
        if ch == '"':
            in_double = True
        elif ch == "'" and prev_sig in "{[,:":  # a string, not an apostrophe
            in_single = True
        elif ch in "{[":
            stack.append(ch)
            prev_sig = ch
        elif ch in "}]":
            if stack and ((stack[-1] == "{" and ch == "}")
                          or (stack[-1] == "[" and ch == "]")):
                stack.pop()
                if not stack:
                    return t[start:i + 1]
            prev_sig = ch
        elif not ch.isspace():
            prev_sig = ch
    return t[start:]  # truncated: unbalanced, salvage later


def _repair_control_chars(text: str) -> str:
    """Escape raw control chars / invalid escapes inside double-quoted
    strings (e.g. a literal newline in a test name)."""
    out: list[str] = []
    in_double = False
    i = 0
    escapes = {'"': '\\"', "\\": "\\\\", "/": "\\/", "b": "\\b",
               "f": "\\f", "n": "\\n", "r": "\\r", "t": "\\t"}
    while i < len(text):
        ch = text[i]
        if in_double and ch == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            if nxt in escapes:
                out.append("\\" + nxt)
                i += 2
            elif nxt == "u" and re.match(r"[0-9a-fA-F]{4}", text[i + 2:i + 6]):
                out.append(text[i:i + 6])
                i += 6
            else:  # invalid escape like \' or \d: keep the char, escaped safely
                out.append("\\\\" + nxt)
                i += 2
            continue
        if ch == '"':
            in_double = not in_double
            out.append(ch)
        elif in_double and ord(ch) < 0x20:
            out.append({"\n": "\\n", "\r": "\\r", "\t": "\\t"}.get(
                ch, f"\\u{ord(ch):04x}"))
        elif not in_double and ord(ch) < 0x20 and ch not in "\n\r\t":
            out.append(" ")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _repair_single_quotes_and_literals(text: str) -> str:
    """Convert single-quoted strings to JSON strings (only where a string
    can start, so apostrophes inside double-quoted strings are untouched),
    Python True/False/None to true/false/null, and quote bare keys."""
    out: list[str] = []
    in_double = escaped = False
    prev_sig = ""
    i = 0
    while i < len(text):
        ch = text[i]
        if in_double:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
                prev_sig = '"'
            i += 1
            continue
        if ch == '"':
            in_double = True
            out.append(ch)
            i += 1
            continue
        if ch == "'" and prev_sig in "{[,:":  # single-quoted string starts
            content: list[str] = []
            i += 1
            while i < len(text):
                c = text[i]
                if c == "\\" and i + 1 < len(text):
                    nxt = text[i + 1]
                    content.append({"n": "\n", "t": "\t", "r": "\r"}.get(nxt, nxt))
                    i += 2
                elif c == "'":
                    nxt = text[i + 1:].lstrip()[:1]
                    if nxt in ",:}]'" or not nxt:
                        i += 1
                        break
                    content.append(c)  # apostrophe inside, e.g. 'don't'
                    i += 1
                else:
                    content.append(c)
                    i += 1
            out.append(json.dumps("".join(content)))
            prev_sig = '"'
            continue
        m = re.match(r"[A-Za-z_][A-Za-z0-9_]*", text[i:])
        if m:  # bare word outside any string
            word = m.group(0)
            rest = text[i + len(word):]
            if word in ("True", "False", "None"):
                out.append({"True": "true", "False": "false",
                            "None": "null"}[word])
            elif rest.lstrip().startswith(":"):  # unquoted key
                out.append(json.dumps(word))
            else:
                out.append(word)
            prev_sig = "v"
            i += len(word)
            continue
        out.append(ch)
        if not ch.isspace():
            prev_sig = ch
        i += 1
    return "".join(out)


def _repair_commas(text: str) -> str:
    """Drop trailing commas before ]/} and insert missing commas between
    adjacent values (} {, ] [, value "key", ...). String-aware."""
    out: list[str] = []
    in_double = escaped = False
    prev_sig = ""  # last significant char; '"' = string, 'v' = number/word
    i = 0
    while i < len(text):
        ch = text[i]
        if in_double:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
                prev_sig = '"'
            i += 1
            continue
        if ch.isspace():
            out.append(ch)
            i += 1
            continue
        if ch == ",":
            nxt = text[i + 1:].lstrip()[:1]
            if nxt in "}]":  # trailing comma: drop it
                i += 1
                continue
            out.append(ch)
            prev_sig = ","
            i += 1
            continue
        # Start of a value right after a value -> a comma is missing.
        token = None
        if ch in '{["':
            token = ch
        else:
            m = re.match(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?"
                         r"|[A-Za-z_][A-Za-z0-9_]*", text[i:])
            if m:
                token = m.group(0)
        if token is not None:
            if prev_sig in '}]"v':
                out.append(",")
            out.append(token)
            if token == '"':
                in_double = True
                prev_sig = '"'  # reset properly when the string closes
            elif token in "{[":
                prev_sig = token
            else:
                prev_sig = "v"
            i += len(token)
            continue
        out.append(ch)
        prev_sig = ch
        i += 1
    return "".join(out)


def _cases_from_parsed(parsed: Any) -> list[dict[str, Any]]:
    """Accept {"test_cases": [...]}, {"cases": [...]}, a bare [...], or a
    single case dict; return the raw case dicts (possibly empty)."""
    if isinstance(parsed, dict):
        for key in ("test_cases", "cases", "tests"):
            if isinstance(parsed.get(key), list):
                return [c for c in parsed[key] if isinstance(c, dict)]
        if any(k in parsed for k in ("method", "endpoint", "test_name")):
            return [parsed]
        return []
    if isinstance(parsed, list):
        return [c for c in parsed if isinstance(c, dict)]
    return []


def _salvage_cases(text: str) -> list[dict[str, Any]]:
    """Truncated output: parse complete case objects one by one from the
    test_cases array, keeping every complete one."""
    m = re.search(r'"(?:test_cases|cases|tests)"\s*:\s*\[', text)
    if m:
        i = m.end()
    elif "[" in text:
        i = text.index("[") + 1
    else:
        return []
    decoder = json.JSONDecoder()
    cases: list[dict[str, Any]] = []
    while i < len(text):
        while i < len(text) and text[i] in " \t\r\n,":
            i += 1
        if i >= len(text) or text[i] == "]":
            break
        if text[i] != "{":
            i += 1
            continue
        try:
            obj, end = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            nxt = text.find("{", i + 1)  # skip the broken/truncated object
            if nxt == -1:
                break
            i = nxt
            continue
        # Only accept case-shaped dicts (not a nested expected_result etc.
        # reached while skipping a truncated case).
        if isinstance(obj, dict) and any(
                k in obj for k in ("method", "endpoint", "test_name")):
            cases.append(obj)
        i = end
    return cases


def _parse_gemini_cases(text: str) -> list[dict[str, Any]]:
    """Parse Gemini's reply into raw case dicts, repairing common defects.

    Raises ValueError if nothing usable can be recovered.
    """
    if not text or not text.strip():
        raise ValueError("Gemini returned empty text")
    span = _extract_json_span(text)
    stages = [span]
    stages.append(_repair_control_chars(stages[-1]))
    stages.append(_repair_single_quotes_and_literals(stages[-1]))
    stages.append(_repair_commas(stages[-1]))
    last_error: Exception | None = None
    for candidate in stages:
        try:
            cases = _cases_from_parsed(json.loads(candidate))
        except json.JSONDecodeError as exc:
            last_error = exc
            continue
        if cases:
            return cases
        last_error = ValueError("no test cases in Gemini reply")
    salvaged = _salvage_cases(stages[-1])
    if salvaged:
        return salvaged
    raise ValueError(f"could not parse Gemini JSON ({last_error})")


def gemini_generate(spec: str, count: int | None = None) -> list[dict[str, Any]]:
    """Ask Gemini for test cases. Raises RuntimeError on any failure so the
    caller can fall back to the built-in generator instead of hard-failing."""
    n = count or 10
    prompt = (
        "You are an API testing expert. Given this API specification, generate "
        f"{n} test cases covering positive, negative and validation scenarios.\n"
        "Return ONLY valid JSON, no markdown, no commentary. Escape quotes "
        "inside strings and keep test_data values simple (short strings, "
        "numbers, booleans).\n"
        "Reply with ONLY a JSON object of the form:\n"
        '{"test_cases": [{"test_name": "...", "method": "POST", "endpoint": "/login", '
        '"test_data": {...}, "expected_result": {"status_code": 200}}]}\n'
        "Endpoints must be paths relative to the API base URL.\n\n"
        f"API specification:\n{spec}"
    )
    text = _gemini_call(prompt, json_mode=True)
    try:
        cases = _parse_gemini_cases(text)
    except ValueError:
        # One repair retry (no loop): ask Gemini to fix its own output.
        repair_prompt = (
            "The following text was supposed to be a single valid JSON object "
            'of the form {"test_cases": [...]} but it does not parse. '
            "Return ONLY the corrected valid JSON with exactly the same "
            "content: no markdown, no commentary, escape quotes inside "
            "strings.\n\n" + text[:8000]
        )
        repaired = _gemini_call(repair_prompt, json_mode=True)
        cases = _parse_gemini_cases(repaired)  # raises -> built-in fallback
    if not cases:
        raise ValueError("Gemini returned no test cases")
    return [normalise_case(c) for c in cases[:100]]


def generate_tests(spec: str, count: int | None = None) -> dict[str, Any]:
    """Gemini when a key is configured, built-in generator otherwise/on error."""
    if os.environ.get("GEMINI_API_KEY", "").strip():
        try:
            return {"source": "gemini", "test_cases": gemini_generate(spec, count)}
        except Exception as exc:
            return {"source": "built-in", "test_cases": fallback_generate(spec, count),
                    "notice": f"Gemini unavailable ({exc}); used the built-in generator."}
    return {"source": "built-in", "test_cases": fallback_generate(spec, count)}


def _heuristic_explanation(test_case: dict, result: dict) -> str:
    """Plain-language likely cause + fix, based on expected vs actual."""
    expected = (test_case.get("expected_result") or {}).get("status_code")
    if expected is None:
        expected = result.get("expected_status")
    actual = result.get("actual_status")
    error = str(result.get("error") or "")
    latency = result.get("latency_ms")
    max_ms = (test_case.get("expected_result") or {}).get("max_response_ms")
    preview = str(result.get("response_preview") or "").strip()

    if error or actual is None:
        low = error.lower()
        if "timed out" in low or "timeout" in low:
            return ("The request timed out, so the API was too slow or never "
                    "responded. Check the server is running and not overloaded, "
                    "verify the base URL is reachable, and try the request "
                    "manually to see how long it takes.")
        if "refused" in low or "name or service" in low or "getaddrinfo" in low \
                or "nodename" in low:
            return ("The API could not be reached at all (connection/DNS "
                    "error). Check the base URL is correct, the server is "
                    "running, and the host/port are reachable from here.")
        return (f"The request errored before a response arrived"
                f"{': ' + error if error else ''}. Check the base URL, that "
                "the server is up, and try the same request in the manual "
                "request section to reproduce it.")
    if actual in (401, 403):
        return (f"Expected {expected} but got {actual}: the API rejected the "
                "request as unauthenticated or forbidden. Check the "
                "credentials/token — log in first and pass the token (e.g. "
                "an Authorization: Bearer {{token}} header, using variable "
                "chaining), and confirm the user has permission for this "
                "endpoint.")
    if actual == 404:
        return (f"Expected {expected} but got 404: the endpoint path was not "
                "found. Check the base URL (including any /api or version "
                "prefix) and the endpoint spelling, and confirm the route "
                "exists for this HTTP method.")
    if actual in (400, 422):
        return (f"Expected {expected} but got {actual}: the API rejected the "
                "request data as invalid. Compare the test data with the "
                "API's required fields, types and formats — the response "
                "body usually names the offending field.")
    if actual == 409:
        return (f"Expected {expected} but got 409: the request conflicts with "
                "existing data, usually a duplicate (e.g. email already "
                "registered). Use unique test data, or expect 409 if the "
                "duplicate is intentional.")
    if actual == 429:
        return ("Expected "
                f"{expected} but got 429: the API is rate-limiting requests. "
                "Wait and retry, slow the run down, or check the API's quota "
                "and any API key limits.")
    if 500 <= actual < 600:
        return (f"Expected {expected} but got {actual}: the server itself "
                "errored while handling a request it should accept. Check "
                "the server logs for the exception, and reproduce with the "
                "same body manually; the test data may trigger an unhandled "
                "case in the API code.")
    if 300 <= actual < 400:
        return (f"Expected {expected} but got {actual}: the API redirected "
                "instead of answering directly. Check for a trailing-slash "
                "or http/https mismatch in the URL, or an auth redirect to "
                "a login page.")
    if actual == expected:
        if max_ms is not None and latency is not None and latency > float(max_ms):
            return (f"The status was correct ({actual}) but the response took "
                    f"{latency} ms, over the {max_ms} ms budget. Profile the "
                    "endpoint (slow query, cold start, downstream call) or "
                    "raise max_response_ms if this latency is acceptable.")
        return (f"The status matched ({actual}), so the failure is in the "
                "response content check (json_contains). Compare the actual "
                "response body with the expected fields/values — a field "
                "may be renamed, nested differently, or have another value."
                + (f" Response started: {preview[:200]}" if preview else ""))
    return (f"Expected status {expected} but got {actual}. The API behaved "
            "differently from the specification for this input — check the "
            "request data and endpoint against the spec, read the response "
            "body for clues, and update either the API or the expected "
            "status, whichever is wrong.")


def explain_failure(test_case: Any, result: Any) -> dict[str, Any]:
    """Explain a failed/errored test: Gemini if configured, else heuristic."""
    if not isinstance(test_case, dict) or not isinstance(result, dict):
        raise ValueError("test_case and result must be JSON objects")
    if os.environ.get("GEMINI_API_KEY", "").strip():
        # Never send credentials to the model: redact auth-ish headers.
        safe_case = json.loads(json.dumps(test_case, default=str))
        if isinstance(safe_case.get("headers"), dict):
            safe_case["headers"] = {
                k: ("<redacted>" if k.lower() in
                    ("authorization", "x-api-key", "cookie") else v)
                for k, v in safe_case["headers"].items()}
        safe_result = {k: result.get(k) for k in
                       ("test_name", "method", "url", "expected_status",
                        "actual_status", "result", "latency_ms", "error")}
        safe_result["response_preview"] = \
            str(result.get("response_preview") or "")[:1000]
        prompt = (
            "You are an API testing expert. A test just failed. In plain "
            "language, in at most 120 words, explain the most likely cause "
            "and what to check or fix. No preamble, no markdown headings.\n\n"
            f"Test case:\n{json.dumps(safe_case, indent=2)[:3000]}\n\n"
            f"Result:\n{json.dumps(safe_result, indent=2)}"
        )
        try:
            text = _gemini_call(prompt).strip()
            if text:
                words = text.split()
                if len(words) > 160:  # keep it short even if the model rambles
                    text = " ".join(words[:160]).rstrip(",;:") + "…"
                return {"source": "gemini", "explanation": text}
        except Exception:
            pass  # fall through to the heuristic
    return {"source": "built-in",
            "explanation": _heuristic_explanation(test_case, result)}


def normalise_case(case: Any) -> dict[str, Any]:
    if not isinstance(case, dict):
        raise ValueError("each test case must be a JSON object")
    expected = case.get("expected_result") or {}
    if not isinstance(expected, dict):
        expected = {"status_code": expected}
    try:
        status_code = int(expected.get("status_code") or 200)
    except (TypeError, ValueError):
        raise ValueError("expected_result.status_code must be a number") from None
    if not 100 <= status_code <= 599:
        raise ValueError("expected_result.status_code must be between 100 and 599")
    out: dict[str, Any] = {
        "test_name": str(case.get("test_name") or "Untitled test"),
        "method": str(case.get("method") or "GET").upper(),
        "endpoint": str(case.get("endpoint") or "/"),
        "test_data": case.get("test_data"),
        "expected_result": {"status_code": status_code},
    }
    if expected.get("json_contains") is not None:
        out["expected_result"]["json_contains"] = expected["json_contains"]
    if expected.get("max_response_ms") is not None:
        try:
            max_ms = float(expected["max_response_ms"])
        except (TypeError, ValueError):
            raise ValueError(
                "expected_result.max_response_ms must be a number") from None
        if max_ms < 0:
            raise ValueError("expected_result.max_response_ms cannot be negative")
        out["expected_result"]["max_response_ms"] = max_ms
    if isinstance(case.get("headers"), dict):
        out["headers"] = case["headers"]
    if isinstance(case.get("extract"), dict):
        # Variable chaining: {"token": "token", "user_id": "data.id"} —
        # pull values out of this case's JSON response for later cases.
        extract = {str(k): str(v) for k, v in case["extract"].items()
                   if str(k).strip() and str(v).strip()}
        if extract:
            out["extract"] = extract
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


MAX_RESPONSE_BYTES = 1024 * 1024  # 1 MiB: previews/exports never need more


def http_request(method: str, url: str, headers: dict | None = None,
                 body: Any = None, timeout: float = 10) -> dict[str, Any]:
    """One HTTP request via urllib. Returns status/latency/headers/body text.

    The body read is capped at MAX_RESPONSE_BYTES so a huge (or endless)
    response from a target API cannot exhaust memory or stall a run;
    ``truncated`` in the result says whether the cap was hit.
    """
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
            status, resp_headers = resp.status, dict(resp.headers)
            raw = resp.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:  # 4xx/5xx are still real responses
        status, resp_headers = exc.code, dict(exc.headers or {})
        raw = exc.read(MAX_RESPONSE_BYTES + 1)
    truncated = len(raw) > MAX_RESPONSE_BYTES
    latency = round((time.perf_counter() - start) * 1000, 1)
    return {"status": status, "latency_ms": latency, "headers": resp_headers,
            "body": raw[:MAX_RESPONSE_BYTES].decode("utf-8", "replace"),
            "truncated": truncated}


_PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z_][\w.\-]*)\s*\}\}")


def substitute_variables(value: Any, variables: dict | None) -> Any:
    """Replace {{name}} placeholders in strings (recursing into dicts/lists).

    Known variables only: unknown placeholders are left as-is. A string that
    is exactly one placeholder keeps the variable's raw type (so a numeric
    id stays numeric in a JSON body).
    """
    variables = variables or {}
    if isinstance(value, str):
        exact = _PLACEHOLDER_RE.fullmatch(value.strip())
        if exact and exact.group(1) in variables:
            return variables[exact.group(1)]
        return _PLACEHOLDER_RE.sub(
            lambda m: str(variables[m.group(1)])
            if m.group(1) in variables else m.group(0), value)
    if isinstance(value, dict):
        return {k: substitute_variables(v, variables) for k, v in value.items()}
    if isinstance(value, list):
        return [substitute_variables(v, variables) for v in value]
    return value


def _unresolved_placeholders(value: Any, variables: dict) -> list[str]:
    found: list[str] = []
    if isinstance(value, str):
        for name in _PLACEHOLDER_RE.findall(value):
            if name not in variables and name != "base_url" and name not in found:
                found.append(name)
    elif isinstance(value, dict):
        for v in value.values():
            found += [n for n in _unresolved_placeholders(v, variables)
                      if n not in found]
    elif isinstance(value, list):
        for v in value:
            found += [n for n in _unresolved_placeholders(v, variables)
                      if n not in found]
    return found


def extract_variables(extract: dict | None, body_text: str) -> dict[str, Any]:
    """Pull {"var_name": "dotted.path"} values out of a JSON response body."""
    if not extract:
        return {}
    try:
        data = json.loads(body_text)
    except (ValueError, TypeError):
        return {}
    found: dict[str, Any] = {}
    for var_name, path in extract.items():
        node: Any = data
        for part in str(path).split("."):
            if isinstance(node, dict) and part in node:
                node = node[part]
            elif isinstance(node, list) and part.isdigit() \
                    and int(part) < len(node):
                node = node[int(part)]
            else:
                node = None
                break
        else:
            found[var_name] = node
    return found


def execute_case(base_url: str, case: dict[str, Any],
                 default_headers: dict | None = None,
                 timeout: float = 10,
                 variables: dict | None = None) -> dict[str, Any]:
    case = normalise_case(case)
    variables = variables or {}
    endpoint = substitute_variables(case["endpoint"], variables)
    url = resolve_url(base_url, endpoint)
    expected = case["expected_result"]
    result: dict[str, Any] = {
        "test_name": case["test_name"], "method": case["method"], "url": url,
        "expected_status": expected["status_code"], "actual_status": None,
        "result": "error", "latency_ms": None, "response_preview": "",
    }
    unresolved = _unresolved_placeholders(
        [case["endpoint"], case.get("headers") or {}, case["test_data"]],
        variables)
    if unresolved:
        result["unresolved_variables"] = unresolved
    if case["method"] not in ALLOWED_METHODS:
        result["error"] = f"Unsupported method: {case['method']}"
        return result
    headers = substitute_variables(
        {**(default_headers or {}), **case.get("headers", {})}, variables)
    test_data = substitute_variables(case["test_data"], variables)
    try:
        resp = http_request(case["method"], url, headers, test_data, timeout)
    except Exception as exc:
        result["error"] = str(exc)
        return result
    result["actual_status"] = resp["status"]
    result["latency_ms"] = resp["latency_ms"]
    result["response_preview"] = resp["body"][:2000]
    if resp.get("truncated"):
        result["response_truncated"] = True
    extracted = extract_variables(case.get("extract"), resp["body"])
    if extracted:
        # Names only in the saved report (values may be tokens); the values
        # ride along under an internal key that run_tests strips out.
        result["extracted"] = sorted(extracted)
        result["_extracted_values"] = extracted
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


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return round(ordered[rank - 1], 1)


def _case_placeholders(case: dict[str, Any]) -> set[str]:
    found: set[str] = set()
    stack: Any = [case.get("endpoint"), case.get("headers") or {},
                  case.get("test_data")]
    while stack:
        value = stack.pop()
        if isinstance(value, str):
            found.update(_PLACEHOLDER_RE.findall(value))
        elif isinstance(value, dict):
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
    return found


def run_tests(base_url: str, test_cases: list[dict[str, Any]],
              headers: dict | None = None, timeout: float = 10,
              variables: dict | None = None,
              max_workers: int = 8) -> dict[str, Any]:
    """Run cases, chaining extracted variables into later cases.

    Independent cases run in parallel (up to ``max_workers`` at once), so a
    50-case suite against a slow API no longer takes 50x one request. A case
    that extracts variables, or uses a ``{{var}}`` an earlier case extracts,
    is a barrier: it runs in order, after everything before it, so variable
    chaining behaves exactly as it did sequentially. Result order always
    matches input order.
    """
    run_variables: dict[str, Any] = dict(variables or {})
    normalised = [normalise_case(c) for c in test_cases]
    results: list[dict[str, Any] | None] = [None] * len(normalised)
    extracted_names: set[str] = set()  # vars some earlier case will extract
    started = time.perf_counter()

    def run_one(index: int, snapshot: dict[str, Any]) -> None:
        results[index] = execute_case(
            base_url, normalised[index], headers, timeout, snapshot)

    index = 0
    while index < len(normalised):
        case = normalised[index]
        depends = bool(case.get("extract")) or bool(
            _case_placeholders(case) & extracted_names)
        if depends:
            run_one(index, dict(run_variables))
            result = results[index]
            assert result is not None
            run_variables.update(result.pop("_extracted_values", {}))
            extracted_names.update(case.get("extract") or {})
            index += 1
            continue
        # Batch of consecutive independent cases -> run them in parallel.
        batch = []
        while index < len(normalised):
            nxt = normalised[index]
            if nxt.get("extract") or (_case_placeholders(nxt) & extracted_names):
                break
            batch.append(index)
            index += 1
        snapshot = dict(run_variables)
        if len(batch) == 1 or max_workers <= 1:
            for i in batch:
                run_one(i, snapshot)
        else:
            with ThreadPoolExecutor(
                    max_workers=min(max_workers, len(batch))) as pool:
                list(pool.map(lambda i: run_one(i, snapshot), batch))
        for i in batch:
            result = results[i]
            assert result is not None
            result.pop("_extracted_values", None)

    final = [r for r in results if r is not None]
    passed = sum(r["result"] == "passed" for r in final)
    failed = sum(r["result"] == "failed" for r in final)
    errors = sum(r["result"] == "error" for r in final)
    latencies = [r["latency_ms"] for r in final if r["latency_ms"] is not None]
    total = len(final)
    return {
        "total": total, "passed": passed, "failed": failed, "errors": errors,
        "pass_rate": round(passed / total * 100, 1) if total else 0.0,
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
        "p50_latency_ms": _percentile(latencies, 50),
        "p95_latency_ms": _percentile(latencies, 95),
        "max_latency_ms": round(max(latencies), 1) if latencies else None,
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        "variables": sorted(run_variables),  # names only, never values
        "results": final,
    }


# ---------------------------------------------------------------------------
# OpenAPI / Swagger import
# ---------------------------------------------------------------------------

def _resolve_ref(spec: dict, node: Any, _seen: tuple = ()) -> Any:
    """Resolve a local JSON $ref (e.g. #/components/schemas/User)."""
    while isinstance(node, dict) and isinstance(node.get("$ref"), str):
        ref = node["$ref"]
        if not ref.startswith("#/") or ref in _seen:
            return {}
        _seen = _seen + (ref,)
        target: Any = spec
        for part in ref[2:].split("/"):
            part = part.replace("~1", "/").replace("~0", "~")
            if not isinstance(target, dict) or part not in target:
                return {}
            target = target[part]
        # Sibling keys (description etc.) override the referenced object.
        if isinstance(target, dict):
            node = {**target, **{k: v for k, v in node.items() if k != "$ref"}}
        else:
            return target
    return node


def _example_from_schema(spec: dict, schema: Any, name_hint: str = "",
                         depth: int = 0) -> Any:
    """Build a deterministic example value from a JSON schema."""
    if depth > 6:
        return None
    schema = _resolve_ref(spec, schema)
    if not isinstance(schema, dict):
        return _sample_value(name_hint) if name_hint else "test-value"
    for key in ("example", "default"):
        if key in schema:
            return schema[key]
    if isinstance(schema.get("examples"), list) and schema["examples"]:
        return schema["examples"][0]
    if isinstance(schema.get("enum"), list) and schema["enum"]:
        return schema["enum"][0]
    if isinstance(schema.get("allOf"), list) and schema["allOf"]:
        merged: dict[str, Any] = {}
        for part in schema["allOf"]:
            value = _example_from_schema(spec, part, name_hint, depth + 1)
            if isinstance(value, dict):
                merged.update(value)
            elif value is not None:
                return value
        return merged
    for combiner in ("oneOf", "anyOf"):
        if isinstance(schema.get(combiner), list) and schema[combiner]:
            return _example_from_schema(spec, schema[combiner][0], name_hint, depth + 1)

    stype = schema.get("type")
    if isinstance(stype, list):  # OpenAPI 3.1: ["string", "null"]
        stype = next((t for t in stype if t != "null"), "string")
    props = schema.get("properties")
    if stype == "object" or isinstance(props, dict):
        if not isinstance(props, dict):
            return {}
        return {name: _example_from_schema(spec, sub, name, depth + 1)
                for name, sub in list(props.items())[:30]}
    if stype == "array":
        return [_example_from_schema(spec, schema.get("items") or {}, name_hint, depth + 1)]
    if stype == "integer":
        return int(schema.get("minimum") or 1) or 1
    if stype == "number":
        return float(schema.get("minimum") or 1)
    if stype == "boolean":
        return True
    # string (or unknown): use format, then the field-name hint.
    fmt = str(schema.get("format") or "").lower()
    if fmt == "email" or "email" in name_hint.lower():
        return DEMO_EMAIL
    if fmt == "date-time":
        return "2026-01-01T00:00:00Z"
    if fmt == "date" or "date" in name_hint.lower():
        return "2026-01-01"
    if fmt == "uuid":
        return "00000000-0000-4000-8000-000000000001"
    if fmt in ("uri", "url") or "url" in name_hint.lower():
        return "https://example.com"
    if fmt == "password" or "password" in name_hint.lower():
        return DEMO_PASSWORD
    if name_hint:
        value = _sample_value(name_hint)
        return value if isinstance(value, str) else str(value)
    return "test-value"


def _param_example(spec: dict, param: dict) -> Any:
    param = _resolve_ref(spec, param)
    if "example" in param:
        return param["example"]
    examples = param.get("examples")
    if isinstance(examples, dict) and examples:
        first = next(iter(examples.values()))
        if isinstance(first, dict) and "value" in first:
            return first["value"]
    schema = param.get("schema") or {k: param[k] for k in
                                     ("type", "format", "enum", "default", "items")
                                     if k in param}  # Swagger 2.0 inline schema
    return _example_from_schema(spec, schema, str(param.get("name") or ""))


def _success_status(responses: dict) -> int:
    codes = sorted(int(c) for c in responses if str(c).isdigit() and 200 <= int(c) < 300)
    if codes:
        return codes[0]
    if any(str(c).upper() == "2XX" for c in responses):
        return 200
    return 200


def parse_openapi(spec: Any) -> dict[str, Any]:
    """Turn an OpenAPI 3.x / Swagger 2.0 document into runnable test cases.

    Deterministic and offline: one happy-path case per operation, plus a
    missing-required-field case (400/422) and, where a documented 404 and a
    path parameter exist, a not-found case. Raises ValueError on bad input.
    """
    if not isinstance(spec, dict):
        raise ValueError("OpenAPI document must be a JSON object")
    if not (spec.get("openapi") or spec.get("swagger")):
        raise ValueError("Not an OpenAPI/Swagger document: missing 'openapi' or 'swagger' field")
    paths = spec.get("paths")
    if not isinstance(paths, dict) or not paths:
        raise ValueError("OpenAPI document has no 'paths'")

    info = spec.get("info") if isinstance(spec.get("info"), dict) else {}
    title = str(info.get("title") or "Imported API")
    version = str(info.get("version") or spec.get("openapi") or spec.get("swagger") or "")

    base_url = ""
    servers = spec.get("servers")
    if isinstance(servers, list) and servers and isinstance(servers[0], dict):
        base_url = str(servers[0].get("url") or "")
        for var, cfg in (servers[0].get("variables") or {}).items():
            if isinstance(cfg, dict) and cfg.get("default") is not None:
                base_url = base_url.replace("{" + var + "}", str(cfg["default"]))
    elif spec.get("host"):  # Swagger 2.0
        scheme = (spec.get("schemes") or ["https"])[0]
        base_url = f"{scheme}://{spec['host']}{spec.get('basePath') or ''}"
    elif spec.get("basePath"):
        base_url = str(spec["basePath"])

    cases: list[dict[str, Any]] = []
    spec_lines = [f"{title}" + (f" (version {version})" if version else "")]
    if base_url:
        spec_lines.append(f"Base URL: {base_url}")
    spec_lines.append("")
    endpoint_count = 0

    for path, path_item in paths.items():
        path_item = _resolve_ref(spec, path_item)
        if not isinstance(path_item, dict):
            continue
        shared_params = path_item.get("parameters") or []
        for method in ("get", "post", "put", "patch", "delete"):
            op = path_item.get(method)
            if not isinstance(op, dict):
                continue
            endpoint_count += 1
            op = _resolve_ref(spec, op)
            summary = str(op.get("summary") or "").strip()
            if not summary and op.get("operationId"):
                summary = re.sub(r"[_-]+", " ", str(op["operationId"])).strip()
                summary = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", summary)
            name = summary or f"{method.upper()} {path}"

            # Merge path-level + operation parameters (operation wins).
            params: dict[tuple, dict] = {}
            for raw in list(shared_params) + list(op.get("parameters") or []):
                p = _resolve_ref(spec, raw)
                if isinstance(p, dict) and p.get("name") and p.get("in"):
                    params[(p["name"], p["in"])] = p
            params = list(params.values())

            endpoint = str(path)
            headers: dict[str, str] = {}
            query: dict[str, Any] = {}
            body: Any = None
            required_fields: list[str] = []
            path_param_names: list[str] = []
            for p in params:
                where, pname = p["in"], str(p["name"])
                value = _param_example(spec, p)
                if where == "path":
                    path_param_names.append(pname)
                    endpoint = endpoint.replace(
                        "{" + pname + "}",
                        urllib.parse.quote(str(value), safe=""))
                elif where == "query":
                    if p.get("required") or "example" in p or \
                            (isinstance(p.get("schema"), dict)
                             and ("example" in p["schema"] or "default" in p["schema"])):
                        query[pname] = value
                elif where == "header":
                    if p.get("required"):
                        headers[pname] = str(value)
                elif where == "body":  # Swagger 2.0
                    schema = _resolve_ref(spec, p.get("schema") or {})
                    body = _example_from_schema(spec, schema)
                    if isinstance(schema, dict):
                        required_fields = list(schema.get("required") or [])
                elif where == "formData":  # Swagger 2.0
                    if not isinstance(body, dict):
                        body = {}
                    body[pname] = value
                    if p.get("required"):
                        required_fields.append(pname)

            # OpenAPI 3 requestBody
            request_body = _resolve_ref(spec, op.get("requestBody") or {})
            if isinstance(request_body, dict) and request_body:
                content = request_body.get("content") or {}
                media = None
                for ctype in ("application/json", "*/*"):
                    if isinstance(content.get(ctype), dict):
                        media = content[ctype]
                        break
                if media is None:
                    media = next((v for v in content.values()
                                  if isinstance(v, dict) and "schema" in v), {})
                media = _resolve_ref(spec, media or {})
                schema = _resolve_ref(spec, media.get("schema") or {})
                if "example" in media:
                    body = media["example"]
                elif isinstance(media.get("examples"), dict) and media["examples"]:
                    first = next(iter(media["examples"].values()))
                    body = first.get("value") if isinstance(first, dict) else first
                elif schema:
                    body = _example_from_schema(spec, schema)
                if isinstance(schema, dict):
                    required_fields = list(schema.get("required") or [])

            if query:
                endpoint += "?" + urllib.parse.urlencode(query)
            responses = op.get("responses") if isinstance(op.get("responses"), dict) else {}
            expected = _success_status(responses)

            case = _case(name, method.upper(), endpoint,
                         body if method in ("post", "put", "patch") else None,
                         expected)
            if headers:
                case["headers"] = headers
            cases.append(case)

            # Validation case: omit a required body field.
            if isinstance(body, dict) and required_fields and len(cases) < 100:
                omit = next((f for f in required_fields if f in body), None)
                if omit:
                    bad = {k: v for k, v in body.items() if k != omit}
                    status = 422 if "422" in responses else 400
                    neg = _case(f"{name} — missing '{omit}' is rejected",
                                method.upper(), endpoint, bad, status)
                    if headers:
                        neg["headers"] = headers
                    cases.append(neg)

            # Not-found case: only when documented and clearly sensible.
            if method == "get" and path_param_names and "404" in responses \
                    and len(cases) < 100:
                nf_endpoint = str(path)
                for pname in path_param_names:
                    original = next((p for p in params if p["name"] == pname), {})
                    example = _param_example(spec, original)
                    missing = "999999" if isinstance(example, (int, float)) \
                        or str(example).isdigit() else "does-not-exist"
                    nf_endpoint = nf_endpoint.replace("{" + pname + "}", missing)
                if query:
                    nf_endpoint += "?" + urllib.parse.urlencode(query)
                nf = _case(f"{name} — unknown resource returns 404",
                           "GET", nf_endpoint, None, 404)
                if headers:
                    nf["headers"] = headers
                cases.append(nf)

            spec_lines.append(f"{method.upper()} {path}" +
                              (f" — {summary}" if summary else ""))
            if isinstance(body, dict) and body:
                spec_lines.append(f"  Body: {json.dumps(body)}")
            if responses:
                spec_lines.append("  Responses: " +
                                  ", ".join(str(c) for c in responses))
            if len(cases) >= 100:
                break
        if len(cases) >= 100:
            break

    if not cases:
        raise ValueError("No operations found in OpenAPI document")
    return {
        "title": title, "version": version,
        "base_url_suggestion": base_url,
        "spec_text": "\n".join(spec_lines).strip() + "\n",
        "test_cases": cases[:100],
        "endpoint_count": endpoint_count,
    }


class _GuardedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url_allowed(newurl)  # redirects must pass the same SSRF guard
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_openapi_url(url: str) -> dict[str, Any]:
    """Fetch + parse an OpenAPI JSON document from a URL (guarded, capped)."""
    url = (url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError("url must start with http:// or https://")
    check_url_allowed(url)
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    opener = urllib.request.build_opener(_GuardedRedirect)
    try:
        with opener.open(req, timeout=10) as resp:
            raw = resp.read(2 * 1024 * 1024 + 1)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Could not fetch OpenAPI document: {exc}") from exc
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("OpenAPI document is larger than 2 MB")
    try:
        doc = json.loads(raw.decode("utf-8", "replace"))
    except ValueError as exc:
        raise ValueError("URL did not return valid JSON (YAML specs are not "
                         "supported; paste the JSON instead)") from exc
    return parse_openapi(doc)


# ---------------------------------------------------------------------------
# Postman Collection import (v2.1)
# ---------------------------------------------------------------------------

def _postman_kv_list(entries: Any) -> dict[str, Any]:
    """Postman [{key, value, disabled}] list (or plain dict) -> dict."""
    out: dict[str, Any] = {}
    if isinstance(entries, dict):
        return {str(k): v for k, v in entries.items()}
    if isinstance(entries, list):
        for entry in entries:
            if isinstance(entry, dict) and entry.get("key") \
                    and not entry.get("disabled"):
                out[str(entry["key"])] = entry.get("value", "")
    return out


def _postman_auth_headers(auth: Any) -> dict[str, str]:
    """Bearer/basic auth -> Authorization header with a placeholder value,
    so imported cases never carry a real secret into the dashboard."""
    if not isinstance(auth, dict):
        return {}
    auth_type = str(auth.get("type") or "").lower()
    if auth_type == "bearer":
        token = str(_postman_kv_list(auth.get("bearer")).get("token") or "")
        if _PLACEHOLDER_RE.fullmatch(token.strip()):
            return {"Authorization": f"Bearer {token.strip()}"}
        return {"Authorization": "Bearer {{token}}"}
    if auth_type == "basic":
        return {"Authorization": "Basic {{basic_auth}}"}
    if auth_type == "apikey":
        cfg = _postman_kv_list(auth.get("apikey"))
        key_name = str(cfg.get("key") or "X-Api-Key")
        if str(cfg.get("in") or "header").lower() == "header":
            return {key_name: "{{api_key}}"}
    return {}


def _postman_url(url: Any, collection_vars: dict) -> tuple[str, str]:
    """Return (endpoint, origin). Endpoint is path+query when possible."""
    raw = ""
    if isinstance(url, str):
        raw = url.strip()
    elif isinstance(url, dict):
        host = url.get("host")
        path = url.get("path")
        if host or path:
            protocol = str(url.get("protocol") or "https")
            host_str = ".".join(str(h) for h in host) if isinstance(host, list) \
                else str(host or "")
            path_str = "/".join(str(p) for p in path) if isinstance(path, list) \
                else str(path or "")
            # Substitute :pathParams from url.variable values when present.
            for var in url.get("variable") or []:
                if isinstance(var, dict) and var.get("key") \
                        and var.get("value") not in (None, ""):
                    path_str = path_str.replace(":" + str(var["key"]),
                                                str(var["value"]))
            query = _postman_kv_list(url.get("query"))
            endpoint = "/" + path_str.lstrip("/") if path_str else "/"
            if query:
                endpoint += "?" + urllib.parse.urlencode(query)
            origin = f"{protocol}://{host_str}" if host_str \
                and "{{" not in host_str else ""
            return endpoint, origin
        raw = str(url.get("raw") or "").strip()
    if not raw:
        return "/", ""
    # {{baseUrl}}/login style: resolve a known collection variable, else
    # just drop the variable segment and keep the path.
    match = re.match(r"^\{\{\s*([\w.\-]+)\s*\}\}(/.*)?$", raw)
    if match:
        endpoint = match.group(2) or "/"
        base = str(collection_vars.get(match.group(1)) or "")
        origin = ""
        if base.startswith(("http://", "https://")):
            parts = urllib.parse.urlparse(base)
            origin = f"{parts.scheme}://{parts.netloc}"
            if parts.path.strip("/"):
                endpoint = parts.path.rstrip("/") + endpoint
        return endpoint, origin
    if raw.startswith(("http://", "https://")):
        parts = urllib.parse.urlparse(raw)
        endpoint = parts.path or "/"
        if parts.query:
            endpoint += "?" + parts.query
        return endpoint, f"{parts.scheme}://{parts.netloc}"
    return (raw if raw.startswith("/") else "/" + raw), ""


def _postman_body(body: Any) -> Any:
    if not isinstance(body, dict):
        return None
    mode = str(body.get("mode") or "").lower()
    if mode == "raw":
        raw = body.get("raw")
        if not isinstance(raw, str) or not raw.strip():
            return None
        try:
            return json.loads(raw)
        except ValueError:
            return raw
    if mode in ("urlencoded", "formdata"):
        fields = {k: v for k, v in _postman_kv_list(body.get(mode)).items()
                  if v != ""}
        return fields or None
    if mode == "graphql" and isinstance(body.get("graphql"), dict):
        return {"query": body["graphql"].get("query", "")}
    return None


def parse_postman(collection: Any) -> dict[str, Any]:
    """Turn a Postman Collection v2.1 document into runnable test cases."""
    if not isinstance(collection, dict):
        raise ValueError("Postman collection must be a JSON object")
    items = collection.get("item")
    if not isinstance(items, list) or not items:
        raise ValueError("Not a Postman collection: missing 'item' list "
                         "(export the collection as Collection v2.1 JSON)")
    info = collection.get("info") if isinstance(collection.get("info"), dict) else {}
    title = str(info.get("name") or "Imported Postman Collection")
    collection_vars = _postman_kv_list(collection.get("variable"))

    cases: list[dict[str, Any]] = []
    origins: set[str] = set()
    spec_lines = [title, ""]

    def walk(nodes: list, inherited_auth: Any) -> None:
        for node in nodes:
            if not isinstance(node, dict):
                continue
            auth = node.get("auth") or inherited_auth
            if isinstance(node.get("item"), list):  # folder
                walk(node["item"], auth)
                continue
            request = node.get("request")
            if request is None:
                continue
            if isinstance(request, str):  # shorthand: GET <url>
                request = {"method": "GET", "url": request}
            if not isinstance(request, dict):
                continue
            method = str(request.get("method") or "GET").upper()
            if method not in ALLOWED_METHODS:
                continue
            name = str(node.get("name") or f"{method} request").strip()
            endpoint, origin = _postman_url(request.get("url"), collection_vars)
            if origin:
                origins.add(origin)
            headers = {str(k): str(v) for k, v in
                       _postman_kv_list(request.get("header")).items()}
            for k, v in _postman_auth_headers(request.get("auth") or auth).items():
                headers.setdefault(k, v)
            body = _postman_body(request.get("body")) \
                if method in ("POST", "PUT", "PATCH") else None
            expected = 200
            for example in node.get("response") or []:
                if isinstance(example, dict) \
                        and isinstance(example.get("code"), int):
                    expected = example["code"]
                    break
            case = _case(name, method, endpoint, body, expected)
            if headers:
                case["headers"] = headers
            cases.append(case)
            spec_lines.append(f"{method} {endpoint} — {name}")
            if isinstance(body, dict) and body:
                spec_lines.append(f"  Body: {json.dumps(body)}")
            spec_lines.append(f"  Expected: {expected}")

    walk(items, collection.get("auth"))
    if not cases:
        raise ValueError("No requests found in Postman collection")
    base_url = origins.pop() if len(origins) == 1 else ""
    if base_url:
        spec_lines.insert(1, f"Base URL: {base_url}")
    return {
        "title": title,
        "base_url_suggestion": base_url,
        "spec_text": "\n".join(spec_lines).strip() + "\n",
        "test_cases": cases[:100],
        "request_count": len(cases),
    }


# ---------------------------------------------------------------------------
# Export test cases as a runnable pytest file (stdlib only)
# ---------------------------------------------------------------------------

def _pytest_name(test_name: str, used: set) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", str(test_name).lower()).strip("_") or "case"
    if slug[0].isdigit():
        slug = "case_" + slug
    name, suffix = f"test_{slug}", 2
    while name in used:
        name = f"test_{slug}_{suffix}"
        suffix += 1
    used.add(name)
    return name


def generate_pytest(base_url: str, test_cases: list[dict[str, Any]],
                    headers: dict | None = None) -> str:
    """Render test cases as a standalone pytest file using only urllib."""
    lines = [
        '"""API tests generated by Automated API Testing.',
        "",
        "Run with:  pip install pytest && python -m pytest test_api_generated.py -q",
        "Override the target with the BASE_URL environment variable.",
        '"""',
        "import json",
        "import os",
        "import time",
        "import urllib.error",
        "import urllib.parse",
        "import urllib.request",
        "",
        f'BASE_URL = os.environ.get("BASE_URL", {base_url!r}).rstrip("/")',
        f"DEFAULT_HEADERS = {dict(headers or {})!r}",
        "",
        "",
        "def _url(endpoint):",
        '    endpoint = endpoint.replace("{{base_url}}", BASE_URL)',
        '    if endpoint.startswith(("http://", "https://")):',
        "        return endpoint",
        "    base_path = urllib.parse.urlparse(BASE_URL).path.rstrip(\"/\")",
        '    if endpoint.startswith("/") and base_path and (',
        '            endpoint == base_path or endpoint.startswith(base_path + "/")):',
        '        parts = urllib.parse.urlparse(BASE_URL)',
        '        return f"{parts.scheme}://{parts.netloc}{endpoint}"',
        '    return BASE_URL + (endpoint if endpoint.startswith("/") else "/" + endpoint)',
        "",
        "",
        "def _request(method, endpoint, body=None, headers=None):",
        '    hdrs = {"Accept": "application/json", **DEFAULT_HEADERS, **(headers or {})}',
        "    data = None",
        '    if body is not None and method not in ("GET", "DELETE"):',
        "        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()",
        '        hdrs.setdefault("Content-Type", "application/json")',
        "    req = urllib.request.Request(_url(endpoint), data=data,",
        "                                 method=method, headers=hdrs)",
        "    start = time.perf_counter()",
        "    try:",
        "        with urllib.request.urlopen(req, timeout=30) as resp:",
        "            status, raw = resp.status, resp.read()",
        "    except urllib.error.HTTPError as exc:",
        "        status, raw = exc.code, exc.read()",
        "    latency_ms = (time.perf_counter() - start) * 1000",
        '    return status, raw.decode("utf-8", "replace"), latency_ms',
        "",
        "",
        "def _json_subset(expected, actual):",
        "    if isinstance(expected, dict):",
        "        return isinstance(actual, dict) and all(",
        "            k in actual and _json_subset(v, actual[k])",
        "            for k, v in expected.items())",
        "    if isinstance(expected, list):",
        "        return isinstance(actual, list) and len(actual) >= len(expected) and all(",
        "            _json_subset(e, a) for e, a in zip(expected, actual))",
        "    return expected == actual",
        "",
    ]
    used: set = set()
    for raw_case in test_cases:
        case = normalise_case(raw_case)
        expected = case["expected_result"]
        lines += [
            "",
            f"def {_pytest_name(case['test_name'], used)}():",
            f"    status, body, latency_ms = _request(",
            f"        {case['method']!r}, {case['endpoint']!r},",
            f"        body={case['test_data']!r}, headers={case.get('headers')!r})",
            f"    assert status == {expected['status_code']!r}, (",
            f"        f\"expected {expected['status_code']}, got {{status}}: {{body[:500]}}\")",
        ]
        if expected.get("json_contains") is not None:
            lines += [
                f"    assert _json_subset({expected['json_contains']!r},",
                "                        json.loads(body)), body[:500]",
            ]
        if expected.get("max_response_ms") is not None:
            lines.append(
                f"    assert latency_ms <= {float(expected['max_response_ms'])!r}, "
                "f\"too slow: {latency_ms:.0f} ms\"")
    return "\n".join(lines) + "\n"
