"""Point the app at a throwaway data dir BEFORE app.config is imported by any test module."""
import os
import tempfile

os.environ.setdefault("OSINT_DATA_DIR", tempfile.mkdtemp(prefix="osint-test-"))
os.environ.setdefault("OSINT_AUTH_DISABLED", "1")  # most tests exercise features; test_auth.py turns auth on
