"""CLI runner: generate tests, run them, write JSON reports.

    python app.py            # terminal 1 (or use any API as BASE_URL)
    python run_ai_tests.py   # terminal 2

Environment:
    BASE_URL        API to test (default http://127.0.0.1:5000/demo)
    GEMINI_API_KEY  optional - without it the built-in generator is used
    SPEC_FILE       API spec to generate from (default api_specification.txt)

Writes test_cases.json and test_report.json, prints a summary, and
exits non-zero if any test failed (handy for CI).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import core

core.load_env()


def main() -> int:
    base_url = os.environ.get("BASE_URL", "http://127.0.0.1:5000/demo")
    spec_file = Path(os.environ.get("SPEC_FILE", "api_specification.txt"))
    spec = spec_file.read_text(encoding="utf-8") if spec_file.is_file() else (
        "POST /login with JSON {\"email\": \"user@example.com\", "
        "\"password\": \"ValidPassword123\"} returns 200 with a token; "
        "wrong credentials return 401; missing fields return 400.")

    generated = core.generate_tests(spec)
    cases = generated["test_cases"]
    print(f"Generated {len(cases)} test cases (source: {generated['source']})")
    if generated.get("notice"):
        print(generated["notice"])
    Path("test_cases.json").write_text(json.dumps(cases, indent=2), encoding="utf-8")

    report = core.run_tests(base_url, cases)
    report["base_url"] = base_url
    Path("test_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    for r in report["results"]:
        mark = {"passed": "PASS", "failed": "FAIL", "error": "ERROR"}[r["result"]]
        print(f"[{mark}] {r['method']} {r['url']} - {r['test_name']} "
              f"(expected {r['expected_status']}, got {r['actual_status']}, "
              f"{r['latency_ms']} ms)")
    print(f"\n{report['passed']}/{report['total']} passed "
          f"({report['pass_rate']}%), {report['failed']} failed, "
          f"{report['errors']} errors, avg latency {report['avg_latency_ms']} ms")
    print("Wrote test_cases.json and test_report.json")
    return 0 if report["failed"] == 0 and report["errors"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
