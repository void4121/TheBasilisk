"""Building and running recon-cli safely (argv lists only, via app.sdk.run_process)."""
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from app.sdk import get_secret, get_setting, plugin_data_dir, run_process

PLUGIN_ID = "recon_ng"
PROGRAM = "recon-cli"
BASE = [PROGRAM, "--no-version", "--no-analytics"]
MODULE = re.compile(r"^[a-z0-9_]+(?:/[a-z0-9_.\-]+){1,4}$")
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
KEY_NAMES = ["shodan_api", "github_api", "hunter_api", "ipinfo_api", "virustotal_api", "censysio_id",
             "censysio_secret", "bing_api", "builtwith_api", "google_api", "google_cse"]  # = secret settings


def clean(text: str) -> str:
    """Strip terminal colour codes recon-ng prints."""
    return ANSI.sub("", text).rstrip()


def check_module(path: str) -> str:
    """Validate a module path like recon/domains-hosts/hackertarget. Raises ValueError."""
    path = str(path).strip()
    if not MODULE.match(path) or ".." in path:
        raise ValueError(f"not a valid recon-ng module path: {path!r}")
    return path


def home() -> Path:
    """HOME given to recon-ng: a private folder unless the home_dir setting says otherwise."""
    custom = str(get_setting("home_dir") or "").strip()
    if custom:
        return Path(custom).expanduser()
    path = plugin_data_dir(PLUGIN_ID) / "home"
    path.mkdir(exist_ok=True)
    return path


def env() -> dict[str, str]:
    return {"HOME": str(home())}


def workspace_name(case_id: int) -> str:
    return f"osint_case_{int(case_id)}"


def workspace_db(case_id: int) -> Path:
    return home() / ".recon-ng" / "workspaces" / workspace_name(case_id) / "data.db"


def sync_keys() -> int:
    """Mirror the secrets store into recon-ng's keys.db (never via argv). Returns how many keys are set."""
    folder = home() / ".recon-ng"
    folder.mkdir(parents=True, exist_ok=True)
    count = 0
    with closing(sqlite3.connect(folder / "keys.db")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS keys (name TEXT PRIMARY KEY, value TEXT)")
        for name in KEY_NAMES:
            value = get_secret(name)
            if value:
                db.execute("INSERT OR REPLACE INTO keys (name, value) VALUES (?, ?)", (name, value))
                count += 1
            else:
                db.execute("DELETE FROM keys WHERE name = ?", (name,))
        db.commit()
    return count


async def run_collect(args: list[str]) -> tuple[list[str], int | None]:
    """Run recon-cli with BASE + args and return (clean output lines, exit code)."""
    proc = run_process([*BASE, *args], allow={PROGRAM}, env=env())
    lines = [clean(line.text) async for line in proc]
    return [ln for ln in lines if ln.strip()], proc.returncode


def parse_marketplace(lines: list[str]) -> list[dict]:
    """Parse `marketplace search` table rows: | Path | Version | Status | Updated | D | K |."""
    modules = []
    for line in lines:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and MODULE.match(cells[0]):
            modules.append({"path": cells[0], "version": cells[1], "status": cells[2],
                            "updated": cells[3] if len(cells) > 3 else "",
                            "dependencies": len(cells) > 4 and cells[4] == "*",
                            "needs_keys": len(cells) > 5 and cells[5] == "*"})
    return modules
