import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "code"))

from modules.api_authentication import (
    save_authentication,
    get_authentication
)

save_authentication(
    spec_id=6,
    auth_type="Basic",
    auth_config="Demo login authentication configuration"
)

print("\nSaved authentication records:")

for record in get_authentication(spec_id=6):
    print(record)