
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "code"))

from modules.test_result import save_test_result, get_test_results

# Test case IDs 6 and 7 already exist
save_test_result(
    test_id=6,
    actual_status=200,
    pass_fail="PASS",
    details="Valid login returned HTTP 200"
)

save_test_result(
    test_id=7,
    actual_status=401,
    pass_fail="PASS",
    details="Wrong password returned HTTP 401 as expected"
)

print("\nSaved test results:")

for result in get_test_results():
    print(result)
