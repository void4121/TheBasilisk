"""Admin commands run from a shell on the machine: `python -m app.cli reset-password <username>`.

Used by `make reset-password u=<name>`. Having shell access to the box is the authorisation.
"""
import argparse
import getpass
import sys

from sqlalchemy import select

from . import auth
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("reset-password", help="set a new password for a user").add_argument("username")
    args = parser.parse_args(argv)
    return reset_password(args.username)


if __name__ == "__main__":
    sys.exit(main())
