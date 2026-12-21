"""Admin commands run from a shell on the machine: `python -m app.cli reset-password|backup|restore|where`.

Used by `make reset-password u=<name>`, `make backup`, `make restore f=<zip>`, `make where`.
Having shell access to the box is the authorisation (so `backup` here includes API keys; the web one does not).
"""
import argparse
import getpass
import socket
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from . import auth, config, datadir
from .db import SessionLocal, init_db
from .models import User


def reset_password(username: str) -> int:
    init_db()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == username.strip().lower()))
        if user is None:
            names = ", ".join(db.scalars(select(User.username))) or "(none - open the app to create one)"
            print(f"no user {username!r}. Existing users: {names}", file=sys.stderr)
            return 1
        pw = getpass.getpass("New password: ")
        if pw != getpass.getpass("Repeat: "):
            print("passwords differ", file=sys.stderr)
            return 1
        try:
            auth.set_password(db, user, pw)
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 1
        db.commit()
    print(f"password for {user.username} changed; all its sessions were logged out")
    return 0


def backup(dest: str) -> int:
    """Complete backup of the data folder, API keys included, as a zip only the current user can read."""
    path = Path(dest or Path.home() / f"osint-platform-backup-{datetime.now():%Y%m%d-%H%M}.zip").expanduser()
    path.touch(mode=0o600)
    datadir.write_backup(path, include_secrets=True)
    print(f"backup written: {path}  (contains your API keys and passwords: keep it private)")
    return 0


def _server_running(port: int = 8000) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def restore(archive: str, yes: bool = False) -> int:
    """Replace the data folder with a backup. The current one is kept next to it."""
    if _server_running():
        print("the platform is running on :8000: stop it first (Ctrl+C in its terminal)", file=sys.stderr)
        return 1
    if not yes and input(f"Replace {config.DATA_DIR} with {archive}? [y/N] ").strip().lower() != "y":
        print("cancelled")
        return 1
    try:
        kept = datadir.restore_backup(Path(archive).expanduser())
    except (OSError, ValueError) as exc:
        print(f"restore failed: {exc}", file=sys.stderr)
        return 1
    print(f"restored into {config.DATA_DIR}; the previous data is in {kept}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("reset-password", help="set a new password for a user").add_argument("username")
    sub.add_parser("backup", help="zip the whole data folder, API keys included").add_argument("dest", nargs="?", default="")
    r = sub.add_parser("restore", help="replace the data folder with a backup zip (server stopped)")
    r.add_argument("archive")
    r.add_argument("-y", "--yes", action="store_true")
    sub.add_parser("where", help="print the data folder")
    args = parser.parse_args(argv)
    if args.cmd == "backup":
        return backup(args.dest)
    if args.cmd == "restore":
        return restore(args.archive, args.yes)
    if args.cmd == "where":
        print(config.DATA_DIR)
        return 0
    return reset_password(args.username)


if __name__ == "__main__":
    sys.exit(main())
