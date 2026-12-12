"""Tests for v3 features: Postman import, failure explanation, chaining."""
import json
import os
import sys
import threading

import pytest
from werkzeug.serving import make_server

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.pop("GEMINI_API_KEY", None)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "history.db"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    import app as app_module
    app_module.app.config["TESTING"] = True
    app_module._generate_hits.clear()
    return app_module.app.test_client()


@pytest.fixture()
def live_base(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "history.db"))
    import app as app_module
    server = make_server("127.0.0.1", 0, app_module.app)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


POSTMAN = {
    "info": {"name": "Shop API",
             "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
    "variable": [{"key": "baseUrl", "value": "https://api.example.com/v1"}],
    "item": [
        {"name": "Auth", "item": [
            {"name": "Login",
             "request": {
                 "method": "POST",
                 "header": [{"key": "Content-Type", "value": "application/json"},
                            {"key": "X-Debug", "value": "1", "disabled": True}],
                 "body": {"mode": "raw",
                          "raw": '{"email": "user@example.com", '
                                 '"password": "ValidPassword123"}'},
                 "url": {"raw": "{{baseUrl}}/login"}},
             "response": [{"name": "OK", "code": 200}]},
        ]},
        {"name": "Create order",
         "request": {
             "method": "POST",
             "auth": {"type": "bearer",
                      "bearer": [{"key": "token", "value": "real-secret-value"}]},
             "body": {"mode": "urlencoded",
                      "urlencoded": [{"key": "item", "value": "Shoes"},
                                     {"key": "qty", "value": "2"}]},
             "url": {"protocol": "https", "host": ["api", "example", "com"],
                     "path": ["v1", "orders"],
                     "query": [{"key": "dry_run", "value": "true"},
                               {"key": "off", "value": "x", "disabled": True}]}},
         "response": [{"name": "Created", "code": 201}]},
        {"name": "Get user",
         "request": {
             "method": "GET",
             "auth": {"type": "basic",
                      "basic": [{"key": "username", "value": "u"},
                                {"key": "password", "value": "p"}]},
             "url": "https://api.example.com/v1/users/42?verbose=true"}},
    ],
}


def test_import_postman_nested_auth_and_example_codes(client):
    resp = client.post("/api/import-postman", json={"collection": POSTMAN})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["title"] == "Shop API"
    assert data["request_count"] == 3
    assert data["base_url_suggestion"] == "https://api.example.com"
    assert "POST /v1/login" in data["spec_text"]

    login, order, user = data["test_cases"]
    # Nested folder flattened; {{baseUrl}} resolved via collection variable.
    assert login["test_name"] == "Login"
    assert login["endpoint"] == "/v1/login"
    assert login["test_data"] == {"email": "user@example.com",
                                  "password": "ValidPassword123"}
    assert login["headers"] == {"Content-Type": "application/json"}  # disabled dropped
    assert login["expected_result"]["status_code"] == 200  # example response

    # Bearer auth becomes a placeholder, never the real secret.
    assert order["endpoint"] == "/v1/orders?dry_run=true"
    assert order["headers"]["Authorization"] == "Bearer {{token}}"
    assert "real-secret-value" not in json.dumps(data)
    assert order["test_data"] == {"item": "Shoes", "qty": "2"}
    assert order["expected_result"]["status_code"] == 201

    # String URL + basic auth placeholder + default expected status.
    assert user["endpoint"] == "/v1/users/42?verbose=true"
    assert user["headers"]["Authorization"] == "Basic {{basic_auth}}"
    assert user["expected_result"]["status_code"] == 200


def test_import_postman_from_text_and_invalid(client):
    data = client.post("/api/import-postman",
                       json={"text": json.dumps(POSTMAN)}).get_json()
    assert data["request_count"] == 3
    assert client.post("/api/import-postman", json={}).status_code == 400
    assert client.post("/api/import-postman",
                       json={"collection": {"info": {}}}).status_code == 400
    assert client.post("/api/import-postman",
                       json={"text": "not json {"}).status_code == 400
    assert client.post("/api/import-postman",
                       json={"collection": {"item": []}}).status_code == 400


def test_explain_failure_built_in_heuristic(client):
    case = {"test_name": "List users", "method": "GET", "endpoint": "/users",
            "expected_result": {"status_code": 200}}
    result = {"test_name": "List users", "method": "GET",
              "url": "https://api.example.com/users", "expected_status": 200,
              "actual_status": 401, "result": "failed", "latency_ms": 40,
              "response_preview": '{"error": "unauthorized"}'}
    data = client.post("/api/explain-failure",
                       json={"test_case": case, "result": result}).get_json()
    assert data["source"] == "built-in"  # no Gemini key in tests
    assert "401" in data["explanation"]
    assert "token" in data["explanation"].lower()

    not_found = client.post("/api/explain-failure", json={
        "test_case": case,
        "result": {**result, "actual_status": 404}}).get_json()
    assert "404" in not_found["explanation"]
    assert "path" in not_found["explanation"].lower()

    timeout = client.post("/api/explain-failure", json={
        "test_case": case,
        "result": {**result, "actual_status": None, "result": "error",
                   "error": "The read operation timed out"}}).get_json()
    assert "timed out" in timeout["explanation"].lower()

    assert client.post("/api/explain-failure", json={}).status_code == 400
    assert client.post("/api/explain-failure",
                       json={"test_case": case}).status_code == 400


def test_variable_substitution_units():
    import core
    variables = {"token": "abc123", "user_id": 42, "nested": {"id": 7}}
    assert core.substitute_variables("Bearer {{token}}", variables) == "Bearer abc123"
    assert core.substitute_variables("{{ user_id }}", variables) == 42  # raw type
    assert core.substitute_variables(
        {"id": "{{user_id}}", "tags": ["{{token}}", "plain"]}, variables) == \
        {"id": 42, "tags": ["abc123", "plain"]}
    # Unknown placeholders stay as-is.
    assert core.substitute_variables("/x/{{missing}}", variables) == "/x/{{missing}}"
    assert core.extract_variables(
        {"token": "token", "uid": "data.user.id", "first": "items.0.name",
         "gone": "nope.deep"},
        json.dumps({"token": "t1", "data": {"user": {"id": 9}},
                    "items": [{"name": "first"}]})) == \
        {"token": "t1", "uid": 9, "first": "first"}
    assert core.extract_variables({"token": "token"}, "not json") == {}


def test_variable_chaining_login_then_authorized(client, live_base):
    cases = [
        {"test_name": "Login and extract token", "method": "POST",
         "endpoint": "/login",
         "test_data": {"email": "user@example.com",
                       "password": "ValidPassword123"},
         "extract": {"token": "token"},
         "expected_result": {"status_code": 200}},
        {"test_name": "Users with chained token", "method": "GET",
         "endpoint": "/users",
         "headers": {"Authorization": "Bearer {{token}}"},
         "test_data": None,
         "expected_result": {"status_code": 200}},
        {"test_name": "Unknown placeholder is noted", "method": "GET",
         "endpoint": "/health?probe={{missing_var}}",
         "test_data": None,
         "expected_result": {"status_code": 200}},
    ]
    report = client.post("/api/run-tests", json={
        "base_url": f"{live_base}/demo", "test_cases": cases}).get_json()
    assert report["passed"] == 3 and report["failed"] == 0
    assert report["results"][0]["extracted"] == ["token"]
    assert report["variables"] == ["token"]  # names only, no token value
    assert "demo-token" not in json.dumps(report["variables"])
    assert report["results"][2]["unresolved_variables"] == ["missing_var"]

    # Initial variables supplied with the run are substituted too.
    report2 = client.post("/api/run-tests", json={
        "base_url": f"{live_base}/demo",
        "variables": {"token": "initial-token"},
        "test_cases": [cases[1]]}).get_json()
    assert report2["passed"] == 1
    assert report2["variables"] == ["token"]

    # variables must be an object.
    assert client.post("/api/run-tests", json={
        "base_url": f"{live_base}/demo", "test_cases": cases,
        "variables": ["nope"]}).status_code == 400
