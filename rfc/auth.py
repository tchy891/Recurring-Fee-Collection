"""Account storage and password checking.

Passwords are stored as PBKDF2-HMAC-SHA256 hashes with a per-account salt, so
the account file never holds a readable password. This is enough for an
internal tool; a bank deployment should authenticate against the corporate
directory instead of this file.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
from dataclasses import dataclass
from datetime import datetime

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
USER_FILE = os.path.join(DATA_DIR, "users.json")

ITERATIONS = 200_000
MIN_PASSWORD = 8
USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,32}$")

# Created on first run so the app is usable immediately.
SEED_ACCOUNTS = [("admin", "rfc@2025", "Administrator"),
                 ("operator", "fee@2025", "Fee Operator")]


@dataclass
class AuthResult:
    ok: bool
    message: str = ""
    username: str = ""
    full_name: str = ""


def _hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS).hex()


def _load() -> dict:
    if not os.path.exists(USER_FILE):
        return {}
    try:
        with open(USER_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def _save(users: dict) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = USER_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(users, fh, indent=2)
    os.replace(tmp, USER_FILE)


def demo_accounts_allowed() -> bool:
    """Live mode turns the shared demo logins off."""
    return os.environ.get("RFC_NO_DEMO_ACCOUNTS") != "1"


def is_public_mode() -> bool:
    """True when the app is being served on a public URL."""
    return os.environ.get("RFC_PUBLIC") == "1"


def seeded_accounts() -> list:
    """Accounts still sitting on their shipped demo password."""
    return sorted(n for n, r in _load().items() if r.get("seeded"))


def ensure_seed_accounts() -> None:
    """Create the two demo accounts the first time the app runs."""
    if not demo_accounts_allowed():
        return
    users = _load()
    changed = False
    for username, password, full_name in SEED_ACCOUNTS:
        if username not in users:
            salt = secrets.token_bytes(16)
            users[username] = {
                "full_name": full_name,
                "salt": salt.hex(),
                "hash": _hash(password, salt),
                "created": datetime.now().isoformat(timespec="seconds"),
                "seeded": True,
            }
            changed = True
    if changed:
        _save(users)


def account_count() -> int:
    return len(_load())


def user_exists(username: str) -> bool:
    return username.strip().lower() in {u.lower() for u in _load()}


def validate_new_account(username: str, full_name: str, password: str,
                         confirm: str) -> str:
    """Return an error message, or an empty string when the input is good."""
    username = username.strip()
    if not username:
        return "Choose a user name."
    if not USERNAME_RE.match(username):
        return ("User names are 3 to 32 characters, letters, digits, dot, "
                "underscore or hyphen only.")
    if user_exists(username):
        return f"The user name '{username}' is already taken."
    if not full_name.strip():
        return "Enter your full name."
    if len(password) < MIN_PASSWORD:
        return f"Use a password of at least {MIN_PASSWORD} characters."
    if password != confirm:
        return "The two passwords do not match."
    return ""


def create_account(username: str, full_name: str, password: str,
                   confirm: str) -> AuthResult:
    error = validate_new_account(username, full_name, password, confirm)
    if error:
        return AuthResult(False, error)

    username = username.strip()
    salt = secrets.token_bytes(16)
    users = _load()
    users[username] = {
        "full_name": full_name.strip(),
        "salt": salt.hex(),
        "hash": _hash(password, salt),
        "created": datetime.now().isoformat(timespec="seconds"),
        "seeded": False,
    }
    _save(users)
    return AuthResult(True, "Account created.", username, full_name.strip())


def authenticate(username: str, password: str) -> AuthResult:
    users = _load()
    record = users.get(username.strip())
    if record is None:                      # try a case-insensitive match
        for name, value in users.items():
            if name.lower() == username.strip().lower():
                record, username = value, name
                break
    if record is None:
        return AuthResult(False, "Those credentials were not recognised.")

    try:
        salt = bytes.fromhex(record["salt"])
        expected = record["hash"]
    except (KeyError, ValueError):
        return AuthResult(False, "That account record is damaged. Create the account again.")

    if hmac.compare_digest(_hash(password, salt), expected):
        return AuthResult(True, "Signed in.", username, record.get("full_name", username))
    return AuthResult(False, "Those credentials were not recognised.")


def change_password(username: str, current: str, new: str, confirm: str) -> AuthResult:
    check = authenticate(username, current)
    if not check.ok:
        return AuthResult(False, "The current password is not correct.")
    if len(new) < MIN_PASSWORD:
        return AuthResult(False, f"Use a password of at least {MIN_PASSWORD} characters.")
    if new != confirm:
        return AuthResult(False, "The two passwords do not match.")

    users = _load()
    salt = secrets.token_bytes(16)
    users[check.username]["salt"] = salt.hex()
    users[check.username]["hash"] = _hash(new, salt)
    users[check.username]["seeded"] = False
    _save(users)
    return AuthResult(True, "Password changed.", check.username, check.full_name)
