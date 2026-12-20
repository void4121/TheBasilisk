"""The committed OpenAPI schema (used to generate the frontend's types) must match the code."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_openapi_json_is_up_to_date():
    spec = importlib.util.spec_from_file_location("export_openapi", ROOT / "scripts/export_openapi.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    committed = (ROOT / "apps/web/openapi.json").read_text()
    assert committed == mod.schema_text(), "API changed: run `make api-types` and commit the result"
