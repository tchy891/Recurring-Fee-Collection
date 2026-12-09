"""Where the app is running, and where it is allowed to write.

Run from a folder on a machine - a laptop, a VM, a container - the data folder
beside the code is writable, and everything the app keeps between runs lives
there, as it always has: the account file, the appearance preferences and the
cookie signing key.

Run on a serverless host - Vercel, Lambda and the like - the deployed files are
read only and the temporary folder is the only place that may be written to.
The same files live there instead, seeded once from the copies that shipped
with the code, so nothing in the app has to know which of the two it is on.

Nothing here decides business behaviour. It is only about the filesystem.
"""
from __future__ import annotations

import os
import shutil
import tempfile

# The data folder that travels with the code: the sample sheets, and the
# starting copy of anything the app later writes.
BUNDLE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "data")

_state_dir: str | None = None


def on_serverless() -> bool:
    """Is this a serverless invocation rather than a server of our own?

    Vercel sets VERCEL on every build and every invocation; Lambda and the
    runtimes built on it set AWS_LAMBDA_FUNCTION_NAME. RFC_SERVERLESS forces
    it on, which is what the tests use to walk the same path on a laptop.
    """
    return bool(os.environ.get("VERCEL")
                or os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
                or os.environ.get("RFC_SERVERLESS") == "1")


def _writable(path: str) -> bool:
    """Can this folder actually be written to? Ask it, do not assume."""
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".write-probe")
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


def state_dir() -> str:
    """The folder this run keeps its own files in.

    RFC_STATE_DIR wins, for a host that offers a disk of its own. Otherwise
    the data folder where it can be written to, and the temporary folder where
    it cannot - which is every serverless host.
    """
    global _state_dir
    if _state_dir is not None:
        return _state_dir

    chosen = os.environ.get("RFC_STATE_DIR", "").strip()
    if chosen and _writable(chosen):
        _state_dir = chosen
        return _state_dir

    if not on_serverless() and _writable(BUNDLE_DIR):
        _state_dir = BUNDLE_DIR
        return _state_dir

    fallback = os.path.join(tempfile.gettempdir(), "rfc-state")
    _state_dir = fallback if _writable(fallback) else BUNDLE_DIR
    return _state_dir


def state_path(name: str) -> str:
    """The path to a file the app writes, seeded from the shipped copy.

    On a laptop this is the file in the data folder itself. Anywhere the data
    folder is read only it is a copy in the writable folder, made once from
    whatever shipped - so an account file baked into the deployment is still
    read, and the accounts made after it are still kept.
    """
    folder = state_dir()
    path = os.path.join(folder, name)
    if folder != BUNDLE_DIR and not os.path.exists(path):
        shipped = os.path.join(BUNDLE_DIR, name)
        if os.path.exists(shipped):
            try:
                shutil.copyfile(shipped, path)
            except OSError:
                pass
    return path


def reset_for_tests() -> None:
    """Forget the chosen folder, so a test may point the app somewhere else."""
    global _state_dir
    _state_dir = None
