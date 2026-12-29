"""Local operator setup and server-side identity for fictional Northstar accounts."""

import argparse
import sqlite3
from dataclasses import dataclass
from getpass import getpass
from pathlib import Path
from time import monotonic
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from .models import Identity
from .portal_store import connect, initialize, portal_path
from .tools import IDENTITIES, RELIEF

STAFF = {
    "mira": IDENTITIES["employee"],
    "ari": RELIEF,
    "jo": IDENTITIES["supervisor"],
    "lee": IDENTITIES["administrator"],
}
HASHER = PasswordHasher()


class ExpiredSession(Exception):
    """The local account changed or the session ended."""


@dataclass(frozen=True)
class Login:
    username: str
    revision: str
    expires: float

    def resolve(self, db: sqlite3.Connection) -> tuple[Identity, str]:
        if monotonic() >= self.expires:
            raise ExpiredSession
        if self.username == "guest":
            return IDENTITIES["guest"], "guest"
        row = db.execute("SELECT actor_ref FROM accounts WHERE username=? AND revision=?",
                         (self.username, self.revision)).fetchone()
        if row is None or self.username not in STAFF:
            raise ExpiredSession
        return STAFF[self.username], row["actor_ref"]


def guest() -> Login:
    return Login("guest", "", monotonic() + 3600)


def set_password(path: Path, username: str, password: str) -> None:
    if username not in STAFF or not 12 <= len(password) <= 512 or not password.strip():
        raise ValueError("Choose a demo account and a passphrase of 12 to 512 characters.")
    verifier = HASHER.hash(password)
    with connect(path, write=True) as db:
        db.execute("""
            INSERT INTO accounts VALUES (?,?,?,?)
            ON CONFLICT(username) DO UPDATE SET verifier=excluded.verifier, revision=excluded.revision
        """, (username, verifier, uuid4().hex, uuid4().hex))


def sign_in(path: Path, username: str, password: str) -> Login | None:
    with connect(path) as db:
        row = db.execute("SELECT verifier, revision FROM accounts WHERE username=?", (username,)).fetchone()
    if row is None or username not in STAFF:
        return None
    try:
        HASHER.verify(row["verifier"], password)
    except (VerificationError, ValueError):
        return None
    return Login(username, row["revision"], monotonic() + 3600)


def main() -> None:
    parser = argparse.ArgumentParser(description="Set local fictional account passphrases.")
    parser.add_argument("accounts", nargs="+", choices=tuple(STAFF))
    names = parser.parse_args().accounts
    path = portal_path()
    initialize(path)
    for name in names:
        password = getpass(f"{name} ({STAFF[name].role}) · new passphrase, 12+ characters: ")
        if password != getpass("Repeat passphrase: "):
            parser.error("Passphrases differ. Account skipped.")
        try:
            set_password(path, name, password)
        except ValueError as error:
            parser.error(str(error))
        print(f"Configured {name}.")


if __name__ == "__main__":
    main()
