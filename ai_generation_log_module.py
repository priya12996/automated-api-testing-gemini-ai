
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "code"))

from modules.ai_generation_log import (
    save_generation_log,
    get_generation_logs
)

save_generation_log(
    run_id=6,
    model_name="Gemini",
    prompt_summary="Generate test cases for the Login API",
    generation_status="success"
)

print("\nSaved AI generation logs:")

for log in get_generation_logs(run_id=6):
    print(log)
