import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "code"))

from modules.api_error_log import save_api_error, get_api_errors

save_api_error(
    run_id=6,
    error_type="Authentication Error",
    error_message="Invalid password returned 401 Unauthorized",
    endpoint="/login",
    http_status_code=401
)

print("\nSaved API errors:")

for error in get_api_errors(run_id=6):
    print(error)