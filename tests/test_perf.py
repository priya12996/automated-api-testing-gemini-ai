"""Parallel runner, response cap and validation hardening tests."""
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.pop("GEMINI_API_KEY", None)

import core  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body=b'{"ok": true, "token": "abc123"}'):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/slow":
            time.sleep(0.4)
            self._send(200)
        elif self.path == "/big":
            self._send(200, b"x" * (core.MAX_RESPONSE_BYTES + 5000))
        elif self.path == "/needs-token":
            ok = self.headers.get("Authorization") == "Bearer abc123"
            self._send(200 if ok else 401)
        else:
            self._send(200)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self._send(200)


@pytest.fixture()
def base():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def case(name, endpoint="/ok", **kw):
    return {"test_name": name, "method": "GET", "endpoint": endpoint,
            "expected_result": {"status_code": 200}, **kw}


def test_independent_cases_run_in_parallel(base):
    cases = [case(f"slow-{i}", "/slow") for i in range(6)]
    started = time.perf_counter()
    report = core.run_tests(base, cases)
    elapsed = time.perf_counter() - started
    assert report["passed"] == 6
    assert [r["test_name"] for r in report["results"]] == \
        [c["test_name"] for c in cases]  # order preserved
    assert elapsed < 1.6  # sequential would take >= 2.4s
    assert report["p50_latency_ms"] is not None
    assert report["p95_latency_ms"] >= report["p50_latency_ms"]
    assert report["duration_ms"] < 1600


def test_variable_chaining_still_sequential_and_correct(base):
    cases = [
        case("login", "/login", method="POST", extract={"token": "token"}),
        case("authed", "/needs-token",
             headers={"Authorization": "Bearer {{token}}"}),
        case("plain", "/ok"),
    ]
    report = core.run_tests(base, cases)
    assert report["passed"] == 3
    assert report["variables"] == ["token"]


def test_response_body_is_capped(base):
    resp = core.http_request("GET", base + "/big")
    assert resp["truncated"] is True
    assert len(resp["body"].encode()) <= core.MAX_RESPONSE_BYTES
    report = core.run_tests(base, [case("big", "/big")])
    assert report["results"][0]["response_truncated"] is True


def test_normalise_case_rejects_bad_expected_values():
    with pytest.raises(ValueError):
        core.normalise_case({"expected_result": {"status_code": "abc"}})
    with pytest.raises(ValueError):
        core.normalise_case({"expected_result": {"status_code": 999}})
    with pytest.raises(ValueError):
        core.normalise_case({"expected_result": {
            "status_code": 200, "max_response_ms": "soon"}})
