"""Tests for the Automated API Testing app. Run: python -m pytest -q"""
import os
import sys
import threading

import pytest
from werkzeug.serving import make_server

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.pop("GEMINI_API_KEY", None)  # tests must use the built-in generator


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "history.db"))
    import app as app_module
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


@pytest.fixture()
def live_base(tmp_path, monkeypatch):
    """Real HTTP server on an ephemeral port, for run-tests/manual requests."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "history.db"))
    import app as app_module
    server = make_server("127.0.0.1", 0, app_module.app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


LOGIN_SPEC = ('POST /login with {"email": "user@example.com", '
              '"password": "ValidPassword123"} returns 200 with token; '
              'wrong credentials 401; missing fields 400.')


def test_health(client):
    data = client.get("/api/health").get_json()
    assert data["status"] == "ok"
    assert data["gemini_configured"] is False
    assert data["version"]


def test_index_serves_dashboard(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"Automated API Testing" in resp.data


def test_demo_login_success_and_failures(client):
    ok = client.post("/demo/login", json={
        "email": "user@example.com", "password": "ValidPassword123"})
    assert ok.status_code == 200 and ok.get_json()["token"]

    wrong = client.post("/demo/login", json={
        "email": "user@example.com", "password": "nope"})
    assert wrong.status_code == 401

    missing = client.post("/demo/login", json={"email": "user@example.com"})
    assert missing.status_code == 400

    not_object = client.post("/demo/login", json=["x"])
    assert not_object.status_code == 400


def test_demo_users_register_health(client):
    assert client.get("/demo/health").get_json()["status"] == "ok"
    users = client.get("/demo/users").get_json()["users"]
    assert any(u["email"] == "user@example.com" for u in users)

    created = client.post("/demo/register", json={
        "name": "New User", "email": "new-user-test@example.com",
        "password": "ValidPassword123"})
    assert created.status_code == 201
    dupe = client.post("/demo/register", json={
        "name": "New User", "email": "new-user-test@example.com",
        "password": "ValidPassword123"})
    assert dupe.status_code == 409
    invalid = client.post("/demo/register", json={
        "name": "X", "email": "not-an-email", "password": "short"})
    assert invalid.status_code == 400


def test_generate_fallback_without_key(client):
    data = client.post("/api/generate-tests",
                       json={"api_specification": LOGIN_SPEC}).get_json()
    assert data["source"] == "built-in"
    assert len(data["test_cases"]) >= 10
    first = data["test_cases"][0]
    assert first["method"] == "POST" and first["endpoint"] == "/login"
    assert first["expected_result"]["status_code"] == 200

    assert client.post("/api/generate-tests", json={}).status_code == 400


def test_run_tests_against_demo(client, live_base):
    cases = client.post("/api/generate-tests",
                        json={"api_specification": LOGIN_SPEC}).get_json()["test_cases"]
    # Add one deliberately wrong expectation to prove failures are counted.
    cases.append({"test_name": "Deliberately wrong", "method": "GET",
                  "endpoint": "/health", "test_data": None,
                  "expected_result": {"status_code": 299}})
    report = client.post("/api/run-tests", json={
        "base_url": f"{live_base}/demo", "test_cases": cases}).get_json()
    assert report["total"] == len(cases)
    assert report["passed"] == len(cases) - 1
    assert report["failed"] == 1 and report["errors"] == 0
    assert report["run_id"]

    # History + stats reflect the run.
    runs = client.get("/api/history").get_json()["runs"]
    assert runs and runs[0]["id"] == report["run_id"]
    stats = client.get("/api/stats").get_json()
    assert stats["total_runs"] >= 1 and stats["total_tests"] >= len(cases)

    # Export CSV + JSON, then delete.
    csv_resp = client.get(f"/api/history/{report['run_id']}/export?format=csv")
    assert csv_resp.status_code == 200
    assert b"test_name,method,url" in csv_resp.data
    assert client.get(f"/api/history/{report['run_id']}/export").status_code == 200
    assert client.delete(f"/api/history/{report['run_id']}").status_code == 200
    assert client.get(f"/api/history/{report['run_id']}").status_code == 404


def test_run_tests_validation(client):
    assert client.post("/api/run-tests", json={
        "base_url": "not-a-url", "test_cases": [{}]}).status_code == 400
    assert client.post("/api/run-tests", json={
        "base_url": "http://127.0.0.1:5000/demo", "test_cases": []}).status_code == 400
    blocked = client.post("/api/run-tests", json={
        "base_url": "http://169.254.169.254/latest",
        "test_cases": [{"test_name": "x", "method": "GET", "endpoint": "/",
                        "expected_result": {"status_code": 200}}]})
    assert blocked.status_code == 400


def test_manual_request(client, live_base):
    data = client.post("/api/request", json={
        "method": "POST", "url": f"{live_base}/demo/login",
        "body": {"email": "user@example.com", "password": "ValidPassword123"}}).get_json()
    assert data["status"] == 200
    assert data["json"]["token"]
    assert data["latency_ms"] is not None


def test_suites_crud(client):
    cases = [{"test_name": "Health", "method": "GET", "endpoint": "/health",
              "test_data": None, "expected_result": {"status_code": 200}}]
    created = client.post("/api/suites", json={
        "name": "Smoke", "base_url": "http://127.0.0.1:5000/demo", "test_cases": cases})
    assert created.status_code == 201
    suite_id = created.get_json()["id"]
    assert client.get(f"/api/suites/{suite_id}").get_json()["name"] == "Smoke"
    assert any(s["id"] == suite_id for s in client.get("/api/suites").get_json()["suites"])
    assert client.delete(f"/api/suites/{suite_id}").status_code == 200
    assert client.get(f"/api/suites/{suite_id}").status_code == 404
