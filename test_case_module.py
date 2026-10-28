
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "code"))

from modules.test_case import create_test_case, get_test_cases

# Latest test run ki ID
run_id = 6

create_test_case(
    run_id=run_id,
    test_name="Valid Login",
    method="POST",
    endpoint="/login",
    test_data='{"email":"user@example.com","password":"Pass123"}',
    expected_result="Successful login response"
)

create_test_case(
    run_id=run_id,
    test_name="Wrong Password",
    method="POST",
    endpoint="/login",
    test_data='{"email":"user@example.com","password":"Wrong123"}',
    expected_result="401 Unauthorized"
)

print("\nSaved test cases:")
for case in get_test_cases(run_id):
    print(case)
