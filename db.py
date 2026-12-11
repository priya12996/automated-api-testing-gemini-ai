"""SQLite storage for run history and saved test suites.

Replaces the old MySQL connector (db.py) which needed a running MySQL
server. SQLite is in the Python standard library, so history works
out of the box with zero setup.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def db_path() -> Path:
    return Path(os.environ.get("DATABASE_PATH") or "instance/history.db")


def get_connection() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                base_url TEXT NOT NULL,
                total INTEGER NOT NULL, passed INTEGER NOT NULL,
                failed INTEGER NOT NULL, errors INTEGER NOT NULL,
                pass_rate REAL NOT NULL, avg_latency_ms REAL,
                report_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS suites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                name TEXT NOT NULL, base_url TEXT NOT NULL,
                test_cases_json TEXT NOT NULL
            );
        """)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- Run history -----------------------------------------------------------

def save_run(base_url: str, report: dict[str, Any]) -> int:
    init_db()
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO runs (created_at, base_url, total, passed, failed, errors,"
            " pass_rate, avg_latency_ms, report_json) VALUES (?,?,?,?,?,?,?,?,?)",
            (_now(), base_url, report["total"], report["passed"], report["failed"],
             report["errors"], report["pass_rate"], report.get("avg_latency_ms"),
             json.dumps(report)))
        return int(cur.lastrowid)


def list_runs(limit: int = 50) -> list[dict[str, Any]]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, created_at, base_url, total, passed, failed, errors,"
            " pass_rate, avg_latency_ms FROM runs ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 500)),)).fetchall()
    return [dict(r) for r in rows]


def get_run(run_id: int) -> dict[str, Any] | None:
    init_db()
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        return None
    run = dict(row)
    run["report"] = json.loads(run.pop("report_json"))
    return run


def delete_run(run_id: int) -> bool:
    init_db()
    with get_connection() as conn:
        return conn.execute("DELETE FROM runs WHERE id = ?", (run_id,)).rowcount > 0


def stats() -> dict[str, Any]:
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) runs, COALESCE(SUM(total),0) tests,"
            " COALESCE(SUM(passed),0) passed, AVG(avg_latency_ms) latency,"
            " MAX(created_at) last_run FROM runs").fetchone()
    total_tests = row["tests"]
    return {
        "total_runs": row["runs"],
        "total_tests": total_tests,
        "pass_rate": round(row["passed"] / total_tests * 100, 1) if total_tests else 0.0,
        "avg_latency_ms": round(row["latency"], 1) if row["latency"] is not None else None,
        "last_run_at": row["last_run"],
    }


# --- Saved suites ----------------------------------------------------------

def save_suite(name: str, base_url: str, test_cases: list) -> int:
    init_db()
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO suites (created_at, name, base_url, test_cases_json)"
            " VALUES (?,?,?,?)", (_now(), name, base_url, json.dumps(test_cases)))
        return int(cur.lastrowid)


def list_suites() -> list[dict[str, Any]]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, created_at, name, base_url, test_cases_json"
            " FROM suites ORDER BY id DESC").fetchall()
    suites = []
    for r in rows:
        suite = dict(r)
        suite["test_cases"] = json.loads(suite.pop("test_cases_json"))
        suites.append(suite)
    return suites


def get_suite(suite_id: int) -> dict[str, Any] | None:
    init_db()
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM suites WHERE id = ?", (suite_id,)).fetchone()
    if row is None:
        return None
    suite = dict(row)
    suite["test_cases"] = json.loads(suite.pop("test_cases_json"))
    return suite


def delete_suite(suite_id: int) -> bool:
    init_db()
    with get_connection() as conn:
        return conn.execute("DELETE FROM suites WHERE id = ?", (suite_id,)).rowcount > 0
