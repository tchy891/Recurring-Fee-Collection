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

from . import kv
from . import runtime

# Where the accounts are kept. The data folder on a machine of our own, the
# writable folder on a host whose deployed files are read only - runtime knows
# which, and seeds the file from the shipped copy where there is one.
DATA_DIR = runtime.BUNDLE_DIR


# Where the accounts are kept when the host provides a key/value store. A
# serverless instance writes to a temporary folder of its own, so an account
# made on one would be unknown to the next; held here, it is every instance's.
USERS_KEY = "rfc:users"


def user_file() -> str:
    return runtime.state_path("users.json")

ITERATIONS = 200_000
MIN_PASSWORD = 8
USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,32}$")

# Created on first run so the app is usable immediately. These two carry
# the rights of a real operator, so a public URL turns them off.
SEED_ACCOUNTS = [("admin", "rfc@2025", "Administrator"),
                 ("operator", "fee@2025", "Fee Operator")]

# The sample login, printed on the sign-in page for anyone who only wants a
# look round. It is deliberately not a secret, and unlike the two above it is
# created and accepted everywhere, a public URL included: an application
# nobody can get into cannot be demonstrated. Every instance makes it again,
# so it survives a serverless host recycling the one that answered last.
GUEST_ACCOUNT = ("reco", "reco@123", "Guest User")


@dataclass
class AuthResult:
    ok: bool
    message: str = ""
    username: str = ""
    full_name: str = ""


def _hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS).hex()


def _load() -> dict:
    if kv.available():
        held = kv.get(USERS_KEY)
        if held and held is not kv.FAILED:
            try:
                data = json.loads(held)
                if isinstance(data, dict) and data:
                    return data
            except (json.JSONDecodeError, TypeError):
                pass          # unreadable: fall through to the file

    path = user_file()
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def _save(users: dict) -> None:
    """Keep the accounts, in both places the host may offer.

    The file is the record on a machine of our own. The key/value store, where
    the host provides one, is what makes an account outlive the instance that
    created it. A read-only folder is not an error when the store has it.
    """
    if kv.available():
        kv.set(USERS_KEY, json.dumps(users))

    path = user_file()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(users, fh, indent=2)
        os.replace(tmp, path)
    except OSError:
        if not kv.available():
            raise


def demo_accounts_allowed() -> bool:
    """Live mode turns the shared demo logins off."""
    return os.environ.get("RFC_NO_DEMO_ACCOUNTS") != "1"


def guest_allowed() -> bool:
    """RFC_NO_GUEST=1 takes the sample login away, page and all."""
    return os.environ.get("RFC_NO_GUEST") != "1"


def is_public_mode() -> bool:
    """True when the app is being served on a public URL."""
    return os.environ.get("RFC_PUBLIC") == "1"


def seeded_accounts() -> list:
    """Accounts still sitting on their shipped demo password.

    The guest login is left out: its password is printed on the sign-in page
    on purpose, so naming it as a thing to fix would be noise.
    """
    return sorted(n for n, r in _load().items()
                  if r.get("seeded") and not r.get("guest"))


def guest_login() -> tuple:
    """The sample username and password, for the page to show.

    ("", "") where the sample login is switched off, so the page says
    nothing about a login that would be refused.
    """
    if not guest_allowed():
        return "", ""
    return GUEST_ACCOUNT[0], GUEST_ACCOUNT[1]


def _add(users: dict, username: str, password: str, full_name: str,
         guest: bool = False) -> bool:
    """Put one shipped account in, if it is not there already."""
    if username in users:
        return False
    salt = secrets.token_bytes(16)
    users[username] = {
        "full_name": full_name,
        "salt": salt.hex(),
        "hash": _hash(password, salt),
        "created": datetime.now().isoformat(timespec="seconds"),
        "seeded": True,
    }
    if guest:
        users[username]["guest"] = True
    return True


def ensure_seed_accounts() -> None:
    """Create the shipped accounts the first time the app runs.

    The guest login is made wherever the app runs. The two operator logins
    are made unless RFC_NO_DEMO_ACCOUNTS says not to.
    """
    users = _load()
    # Where the host keeps a store and the store is empty, whatever this
    # instance already has is written into it: the accounts that shipped with
    # the deployment, or the ones seeded just below. Every later instance
    # reads them from there instead of starting again.
    changed = bool(kv.available() and not kv.get(USERS_KEY) and users)
    if guest_allowed():
        changed |= _add(users, GUEST_ACCOUNT[0], GUEST_ACCOUNT[1], GUEST_ACCOUNT[2],
                        guest=True)
    # one made by an older copy of this file, before the mark existed
    held = users.get(GUEST_ACCOUNT[0])
    if held is not None and held.get("seeded") and not held.get("guest"):
        held["guest"] = True
        changed = True
    if demo_accounts_allowed():
        for username, password, full_name in SEED_ACCOUNTS:
            changed |= _add(users, username, password, full_name)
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
        # The sign-in page tells a visitor to a public URL that the shared
        # demo logins are switched off. They have to actually be off, or the
        # page is lying and the address is the only thing protecting the
        # application. An account that is still on the password it shipped
        # with cannot sign in there; changing the password clears the mark and
        # the account works again.
        if record.get("guest") and not guest_allowed():
            return AuthResult(False, "The sample login is switched off on this "
                                     "instance. Create an account instead.")
        if is_public_mode() and record.get("seeded") and not record.get("guest"):
            return AuthResult(False, "The shared demo logins are switched off on "
                                     "this instance. Create an account instead.")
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
