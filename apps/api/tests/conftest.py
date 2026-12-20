"""Point the app at a throwaway data dir BEFORE app.config is imported by any test module."""
import os
import tempfile

os.environ.setdefault("OSINT_DATA_DIR", tempfile.mkdtemp(prefix="osint-test-"))
