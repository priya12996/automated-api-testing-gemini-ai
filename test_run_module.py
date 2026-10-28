import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "code"))

from modules.test_run import create_test_run, get_test_runs

# Existing Login API specification ki ID
run_id = create_test_run(6)

print("\nSaved test runs:")
for run in get_test_runs():
    print(run)