"""Tests for v2 features: OpenAPI import, pytest export, rate limit."""
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.pop("GEMINI_API_KEY", None)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "history.db"))
    import app as app_module
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


OPENAPI_3 = {
    "openapi": "3.0.3",
    "info": {"title": "Shop API", "version": "2.1"},
    "servers": [{"url": "https://api.example.com/v1"}],
    "paths": {
        "/login": {"post": {
            "summary": "Login",
            "requestBody": {"required": True, "content": {
                "application/json": {
                    "schema": {"$ref": "#/components/schemas/LoginRequest"}}}},
            "responses": {"200": {"description": "OK"},
                          "400": {"description": "Bad request"},
                          "401": {"description": "Unauthorized"}}}},
        "/users/{id}": {"get": {
            "operationId": "getUserById",
            "parameters": [{"name": "id", "in": "path", "required": True,
                            "schema": {"type": "integer", "example": 42}},
                           {"name": "verbose", "in": "query", "required": True,
                            "schema": {"type": "boolean", "example": True}},
                           {"name": "X-Api-Key", "in": "header", "required": True,
                            "schema": {"type": "string", "example": "secret-key"}}],
            "responses": {"200": {"description": "OK"},
                          "404": {"description": "Not found"}}}},
    },
    "components": {"schemas": {"LoginRequest": {
        "type": "object", "required": ["email", "password"],
        "properties": {
            "email": {"type": "string", "format": "email",
                      "example": "user@example.com"},
            "password": {"type": "string", "format": "password"},
            "remember": {"type": "boolean", "default": False}}}}},
}

SWAGGER_2 = {
    "swagger": "2.0",
    "info": {"title": "Legacy API", "version": "1.0"},
    "host": "legacy.example.com", "basePath": "/api", "schemes": ["https"],
    "paths": {"/items": {"post": {
        "summary": "Create item",
        "parameters": [{"name": "body", "in": "body", "required": True,
                        "schema": {"$ref": "#/definitions/Item"}}],
        "responses": {"201": {"description": "Created"},
                      "422": {"description": "Invalid"}}}}},
    "definitions": {"Item": {
        "type": "object", "required": ["name", "price"],
        "properties": {"name": {"type": "string", "example": "Shoes"},
                       "price": {"type": "number", "example": 999}}}},
}


def test_import_openapi_3_with_ref_and_path_param(client):
    resp = client.post("/api/import-openapi", json={"openapi": OPENAPI_3})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["title"] == "Shop API" and data["version"] == "2.1"
    assert data["base_url_suggestion"] == "https://api.example.com/v1"
    assert data["endpoint_count"] == 2
    assert "POST /login" in data["spec_text"]

    cases = data["test_cases"]
    login = next(c for c in cases if c["endpoint"] == "/login"
                 and c["expected_result"]["status_code"] == 200)
    assert login["test_data"]["email"] == "user@example.com"
    assert login["test_data"]["password"]  # built from format: password
    assert login["test_data"]["remember"] is False

    # Missing-required-field validation case (400 documented, no 422).
    missing = [c for c in cases if "missing 'email'" in c["test_name"]]
    assert missing and missing[0]["expected_result"]["status_code"] == 400
    assert "email" not in missing[0]["test_data"]

    # Path param substituted, required query + header included, 404 case added.
    user = next(c for c in cases if c["endpoint"].startswith("/users/42"))
    assert "verbose=true" in user["endpoint"].lower()
    assert user["headers"]["X-Api-Key"] == "secret-key"
    not_found = [c for c in cases if c["expected_result"]["status_code"] == 404]
    assert not_found and "/users/999999" in not_found[0]["endpoint"]


def test_import_openapi_from_text(client):
    data = client.post("/api/import-openapi",
                       json={"text": json.dumps(OPENAPI_3)}).get_json()
    assert data["endpoint_count"] == 2 and data["test_cases"]


def test_import_swagger_2(client):
    data = client.post("/api/import-openapi", json={"openapi": SWAGGER_2}).get_json()
    assert data["base_url_suggestion"] == "https://legacy.example.com/api"
    create = data["test_cases"][0]
    assert create["method"] == "POST" and create["endpoint"] == "/items"
    assert create["test_data"] == {"name": "Shoes", "price": 999}
    assert create["expected_result"]["status_code"] == 201
    # 422 documented -> validation case expects 422.
    assert any(c["expected_result"]["status_code"] == 422
               for c in data["test_cases"])


def test_import_openapi_invalid_input(client):
    assert client.post("/api/import-openapi", json={}).status_code == 400
    assert client.post("/api/import-openapi",
                       json={"openapi": {"hello": "world"}}).status_code == 400
    assert client.post("/api/import-openapi",
                       json={"text": "not json {"}).status_code == 400
    assert client.post("/api/import-openapi",
                       json={"url": "ftp://example.com/openapi.json"}).status_code == 400
    blocked = client.post("/api/import-openapi",
                          json={"url": "http://169.254.169.254/openapi.json"})
    assert blocked.status_code == 400


def test_import_openapi_from_url(client):
    payload = json.dumps(OPENAPI_3).encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/openapi.json"
        data = client.post("/api/import-openapi", json={"url": url}).get_json()
        assert data["title"] == "Shop API" and data["test_cases"]
    finally:
        server.shutdown()


def test_export_pytest(client):
    cases = [
        {"test_name": "Valid login succeeds!", "method": "POST",
         "endpoint": "/login",
         "test_data": {"email": "user@example.com", "password": "ValidPassword123"},
         "expected_result": {"status_code": 200,
                             "json_contains": {"token": "demo-token-12345"},
                             "max_response_ms": 5000}},
        {"test_name": "Valid login succeeds!", "method": "GET",
         "endpoint": "/health", "test_data": None,
         "expected_result": {"status_code": 200}},
    ]
    resp = client.post("/api/export-pytest", json={
        "base_url": "https://api.example.com/demo", "test_cases": cases,
        "headers": {"X-Api-Key": "abc"}})
    assert resp.status_code == 200
    assert "attachment" in resp.headers["Content-Disposition"]
    assert "test_api_generated.py" in resp.headers["Content-Disposition"]
    code = resp.get_data(as_text=True)
    assert "BASE_URL" in code and "https://api.example.com/demo" in code
    assert "def test_valid_login_succeeds():" in code
    assert "def test_valid_login_succeeds_2():" in code  # unique names
    assert "assert status == 200" in code
    assert "demo-token-12345" in code and "5000" in code
    compile(code, "test_api_generated.py", "exec")  # must be valid Python

    assert client.post("/api/export-pytest", json={
        "base_url": "nope", "test_cases": cases}).status_code == 400
    assert client.post("/api/export-pytest", json={
        "base_url": "https://api.example.com", "test_cases": []}).status_code == 400


def test_generate_rate_limit(client, monkeypatch):
    import app as app_module
    monkeypatch.setenv("GENERATE_RATE_LIMIT_PER_HOUR", "2")
    app_module._generate_hits.clear()
    spec = {"api_specification": "GET /health returns 200"}
    assert client.post("/api/generate-tests", json=spec).status_code == 200
    assert client.post("/api/generate-tests", json=spec).status_code == 200
    assert client.post("/api/generate-tests", json=spec).status_code == 429
    app_module._generate_hits.clear()
