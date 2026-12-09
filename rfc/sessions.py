"""The working state of one signed-in browser, and where it is kept.

Every browser that signs in gets a working state of its own: the sheet it has
loaded, the configuration it is running, and the runs it has made. The state
is not the user's account and it is not the data the app ships - it is the
desk they are working at, and it has to be there on the next click.

Where it lives depends on where the app is running.

  memory  One process serving every request - a laptop, a container, a VM.
          The state stays in the process, which is what this app has always
          done and what the tests read.
  files   A serverless host. The deployed files are read only, so the state is
          written to the temporary folder instead. It survives one instance
          being re-used, which is most of the time on a quiet deployment, and
          it is lost when the host starts a fresh instance.
  redis   A key/value store reached over HTTP - Upstash, which is what Vercel's
          marketplace provisions. The state outlives any instance, so it is
          the one to use for anything more than a demo.

Nothing here decides business behaviour. A state that cannot be found is not
an error: the app opens a fresh one, exactly as it does for a new browser.
"""
from __future__ import annotations

import base64
import os
import pickle
import time

from . import kv
from . import runtime

# How long an idle desk is kept. The signed-in cookie lasts twelve hours, so
# the state it points at is kept for the same stretch and no longer.
LIFETIME_SECONDS = 12 * 60 * 60

KEY_PREFIX = "rfc:session:"


class MemoryStore:
    """The state stays in this process. One process, one set of desks."""

    name = "memory"

    def __init__(self, live: dict | None = None):
        # The very dict the app holds, so reading it directly still works.
        self.live = live if live is not None else {}

    def get(self, sid: str):
        return self.live.get(sid)

    def set(self, sid: str, data: dict) -> None:
        self.live[sid] = data

    def drop(self, sid: str) -> None:
        self.live.pop(sid, None)


class FileStore:
    """One file per desk, in the only folder a serverless host may write."""

    name = "files"

    def __init__(self, folder: str):
        self.folder = folder
        self.live: dict = {}
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            pass

    def _path(self, sid: str) -> str:
        # The id is hex from secrets.token_hex, so it is already a safe name;
        # it is stripped of anything else all the same.
        safe = "".join(ch for ch in sid if ch.isalnum())[:64]
        return os.path.join(self.folder, safe + ".state")

    def get(self, sid: str):
        path = self._path(sid)
        try:
            if time.time() - os.path.getmtime(path) > LIFETIME_SECONDS:
                self.drop(sid)
                return None
            with open(path, "rb") as fh:
                return pickle.load(fh)
        except (OSError, pickle.PickleError, EOFError, AttributeError):
            # A half-written or outdated file is not worth an error page: the
            # browser is given a fresh desk instead.
            return None

    def set(self, sid: str, data: dict) -> None:
        path = self._path(sid)
        tmp = path + ".tmp"
        try:
            with open(tmp, "wb") as fh:
                pickle.dump(data, fh, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(tmp, path)
        except (OSError, pickle.PickleError):
            pass

    def drop(self, sid: str) -> None:
        try:
            os.remove(self._path(sid))
        except OSError:
            pass


class RedisRestStore:
    """A key/value store over HTTP, so the desk outlives the instance.

    Upstash's REST interface, which is what the Vercel marketplace sets up.
    The state is pickled and base64'd, because what travels is a string.
    """

    name = "redis"

    def __init__(self, backup=None):
        # Where to keep things when the store is not answering. Without it a
        # browser would lose its desk between one click and the next, which
        # reads as a broken app rather than a store that is down.
        self.backup = backup
        self.live: dict = {}

    def get(self, sid: str):
        held = kv.get(KEY_PREFIX + sid)
        if held is kv.FAILED:
            return self.backup.get(sid) if self.backup else None
        if not held:
            return None
        try:
            return pickle.loads(base64.b64decode(held))
        except (ValueError, pickle.PickleError, EOFError, AttributeError,
                ImportError, IndexError):
            # Written by an older version of the code, or half written: the
            # browser is given a fresh desk rather than an error page.
            return None

    def set(self, sid: str, data: dict) -> None:
        try:
            packed = base64.b64encode(
                pickle.dumps(data, protocol=pickle.HIGHEST_PROTOCOL)).decode("ascii")
        except (pickle.PickleError, TypeError):
            return
        if kv.set(KEY_PREFIX + sid, packed, LIFETIME_SECONDS) is kv.FAILED and self.backup:
            self.backup.set(sid, data)

    def drop(self, sid: str) -> None:
        kv.delete(KEY_PREFIX + sid)
        if self.backup:
            self.backup.drop(sid)


def default_store(live: dict | None = None):
    """The store this run should use, chosen from where it is running.

    RFC_SESSION_BACKEND names one outright - memory, files or redis - for a
    host that needs telling. Otherwise: a key/value store where one is
    configured, the temporary folder on a serverless host, and this process
    anywhere else.
    """
    asked = os.environ.get("RFC_SESSION_BACKEND", "").strip().lower()

    if asked == "memory":
        return MemoryStore(live)
    if asked == "files":
        return FileStore(os.path.join(runtime.state_dir(), "sessions"))
    if asked == "redis" or (not asked and kv.available()):
        if kv.available():
            return RedisRestStore(FileStore(os.path.join(runtime.state_dir(),
                                                         "sessions")))
        # Asked for, but nothing to reach: say so in the log and carry on
        # rather than refuse to start.
        print("RFC: the redis session store was asked for, but no REST url and "
              "token are set. Falling back.", flush=True)

    if runtime.on_serverless():
        return FileStore(os.path.join(runtime.state_dir(), "sessions"))
    return MemoryStore(live)
