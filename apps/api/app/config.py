"""Central configuration. Override any value with an OSINT_* environment variable."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = Path(os.environ.get("OSINT_DATA_DIR", ROOT / "data"))
PLUGINS_DIR = Path(os.environ.get("OSINT_PLUGINS_DIR", ROOT / "plugins"))
WEB_DIST = ROOT / "apps" / "web" / "dist"
DB_URL = os.environ.get("OSINT_DB_URL", f"sqlite:///{DATA_DIR / 'osint.db'}")
TRANSFORM_TIMEOUT = int(os.environ.get("OSINT_TRANSFORM_TIMEOUT", "60"))
MAX_JOBS = int(os.environ.get("OSINT_MAX_JOBS", "2"))  # jobs running at once; the rest wait queued
JOB_RETENTION_DAYS = int(os.environ.get("OSINT_JOB_RETENTION_DAYS", "90"))  # 0 = keep job history forever
AUTH_DISABLED = os.environ.get("OSINT_AUTH_DISABLED", "") == "1"  # only for tests/dev; never when exposed
COOKIE_SECURE = os.environ.get("OSINT_COOKIE_SECURE", "") == "1"  # set to 1 behind HTTPS
SESSION_DAYS = int(os.environ.get("OSINT_SESSION_DAYS", "14"))
EVIDENCE_MAX_MB = int(os.environ.get("OSINT_EVIDENCE_MAX_MB", "50"))  # largest evidence upload
