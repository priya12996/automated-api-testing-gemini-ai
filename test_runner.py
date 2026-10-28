
import json
import urllib.request
import urllib.error
from datetime import datetime

DEMO_API = "http://127.0.0.1:8081/login"


def call_demo_api(test_data):
    body = json.dumps(test_data).encode("utf-8")
    request = urllib.request.Request(
        DEMO_API,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def main():
    with open("test_cases.json", "r", encoding="utf-8") as file:
        test_cases = json.load(file)

    results = []

    for case in test_cases:
        expected = case["expected_result"]["status_code"]
        actual = call_demo_api(case.get("test_data", {}))
        passed = actual == expected

        results.append({
            "test_name": case["test_name"],
            "expected_status": expected,
            "actual_status": actual,
            "result": "PASS" if passed else "FAIL",
        })

        print(
            f'{ "PASS" if passed else "FAIL" } | '
            f'{case["test_name"]} | '
            f"Expected: {expected} | Actual: {actual}"
        )

    passed_count = sum(r["result"] == "PASS" for r in results)
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "total": len(results),
        "passed": passed_count,
        "failed": len(results) - passed_count,
        "results": results,
    }

    with open("test_report.json", "w", encoding="utf-8") as file:
        json.dump(report, file, indent=2)

    print("\n--- TEST SUMMARY ---")
    print(f"Total: {report['total']}")
    print(f"Passed: {report['passed']}")
    print(f"Failed: {report['failed']}")
    print("Report saved to test_report.json")


if __name__ == "__main__":
    main()
