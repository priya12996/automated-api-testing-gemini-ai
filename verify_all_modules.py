
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "code"))

from db import get_connection
from modules.api_specification import get_specifications
from modules.test_run import get_test_runs
from modules.test_case import get_test_cases
from modules.test_result import get_test_results
from modules.ai_generation_log import get_generation_logs
from modules.api_error_log import get_api_errors
from modules.api_authentication import get_authentication


def verify_module(name, function):
    try:
        records = function()
        print(f"[PASS] {name}: {len(records)} record(s)")
    except Exception as error:
        print(f"[FAIL] {name}: {error}")


connection = get_connection()

if connection is None:
    print("[FAIL] Database connection")
    raise SystemExit(1)

print("[PASS] Database connection")
connection.close()

verify_module("API Specifications", get_specifications)
verify_module("Test Runs", get_test_runs)
verify_module("Test Cases", get_test_cases)
verify_module("Test Results", get_test_results)
verify_module("AI Generation Logs", get_generation_logs)
verify_module("API Error Logs", get_api_errors)
verify_module("API Authentication", get_authentication)
