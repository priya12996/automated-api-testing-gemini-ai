
import json
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path

BASE_URL = "http://127.0.0.1:8081"
GENERATOR_URL = "http://127.0.0.1:8080/generate-tests"

ROOT = Path(__file__).resolve().parent
SPEC_FILE = ROOT / "api_specification.txt"
CASES_FILE = ROOT / "test_cases.json"
REPORT_FILE = ROOT / "test_report.json"


def send_request(url, data, timeout=60):
    body = json.dumps(data).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            return response.status, raw
    except urllib.error.HTTPError as error:
        # 400 aur 401 expected HTTP responses ho sakte hain.
        raw = error.read().decode("utf-8", errors="replace")
        return error.code, raw


def generate_test_cases():
    if not SPEC_FILE.exists():
        raise RuntimeError("api_specification.txt nahi mili.")

    specification = SPEC_FILE.read_text(encoding="utf-8")
    print("1. Gemini se test cases generate ho rahe hain...")

    status = None
    raw = None
    try:
        status, raw = send_request(
            GENERATOR_URL,
            {"api_specification": specification},
        )
    except Exception as exc:
        print(f"   [Notice] Generator connection error: {exc}")

    if status == 200 and raw:
        try:
            response = json.loads(raw)
            cases = response.get("test_cases")
            if isinstance(cases, list) and cases:
                CASES_FILE.write_text(
                    json.dumps(cases, indent=2),
                    encoding="utf-8",
                )
                print(f"   {len(cases)} test cases save hue: test_cases.json")
                return cases
        except Exception as err:
            print(f"   [Notice] Parse error from Gemini response: {err}")

    # Fallback to existing test_cases.json if available
    if CASES_FILE.exists():
        try:
            cached_cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))
            if isinstance(cached_cases, list) and cached_cases:
                reason = "GEMINI_API_KEY not configured or generator unavailable" if status != 200 else "Invalid generator response"
                print(f"   [Notice] {reason}.")
                print(f"   Loaded {len(cached_cases)} cached test cases from test_cases.json.")
                return cached_cases
        except Exception:
            pass

    if status is not None and status != 200:
        raise RuntimeError(
            f"Gemini generator HTTP {status}: {raw}"
        )
    raise RuntimeError("Gemini ne valid test cases return nahi kiye aur test_cases.json nahi mila.")


def get_expected_status(case):
    expected = case.get("expected_result")

    if not isinstance(expected, dict):
        raise ValueError("expected_result JSON object nahi hai.")

    status = expected.get("status_code")

    if not isinstance(status, int) or not 100 <= status <= 599:
        raise ValueError("expected_result.status_code valid nahi hai.")

    return status


def execute_test(case):
    endpoint = case.get("endpoint", "/login")
    method = str(case.get("method", "POST")).upper()

    if not isinstance(endpoint, str):
        raise ValueError("Endpoint string hona chahiye.")

    if endpoint.startswith(BASE_URL):
        endpoint = endpoint[len(BASE_URL):]

    if (
        not endpoint.startswith("/")
        or endpoint.startswith("//")
        or "://" in endpoint
        or "\\" in endpoint
    ):
        raise ValueError("Invalid endpoint.")

    if endpoint.split("?", 1)[0] != "/login":
        raise ValueError("Sirf local demo API ka /login endpoint allowed hai.")

    if method != "POST":
        raise ValueError(f"Unsupported method: {method}")

    # JSON object, list, string, ya other JSON value allow karein.
    # Isse invalid-body test bhi actual API tak pahunch sakega.
    if "test_data" not in case:
        test_data = {}
    else:
        test_data = case["test_data"]

    body = json.dumps(test_data).encode("utf-8")
    req = urllib.request.Request(
        BASE_URL + endpoint,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def main():
    cases = generate_test_cases()
    results = []

    print("\n2. Generated tests execute ho rahe hain...\n")

    for index, case in enumerate(cases, start=1):
        name = str(case.get("test_name", f"Test {index}"))

        try:
            expected = get_expected_status(case)
            actual = execute_test(case)
            outcome = "PASS" if actual == expected else "FAIL"
            message = None
        except Exception as error:
            expected = None
            actual = None
            outcome = "ERROR"
            message = str(error)

        item = {
            "test_name": name,
            "expected_status": expected,
            "actual_status": actual,
            "result": outcome,
        }

        if message:
            item["error"] = message

        results.append(item)
        print(
            f"{outcome} | {name} | "
            f"Expected: {expected} | Actual: {actual}"
        )

        if message:
            print(f"   Details: {message}")

    passed = sum(x["result"] == "PASS" for x in results)
    failed = sum(x["result"] == "FAIL" for x in results)
    errors = sum(x["result"] == "ERROR" for x in results)

    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": "Gemini-generated test cases",
        "total": len(results),
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "results": results,
    }

    REPORT_FILE.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("\n--- AI TEST SUMMARY ---")
    print(f"Total: {len(results)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Errors: {errors}")
    print("Generated cases: test_cases.json")
    print("Execution report: test_report.json")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"\nPROJECT ERROR: {error}")
