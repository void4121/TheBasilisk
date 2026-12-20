"""Write the API schema to apps/web/openapi.json (no server needed). Used by `make api-types`."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from app.main import app  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "apps" / "web" / "openapi.json"


def schema_text() -> str:
    return json.dumps(app.openapi(), indent=1, sort_keys=True) + "\n"


if __name__ == "__main__":
    OUT.write_text(schema_text())
    print(f"wrote {OUT}")
