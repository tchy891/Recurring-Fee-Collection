"""A key/value store reached over HTTP, where the host provides one.

Serverless hosts give a function a temporary folder and nothing else: whatever
it writes there belongs to that instance and goes when the instance does. A
key/value store is what outlives it, and the one the hosts provision is
Upstash Redis - Vercel's marketplace sets it up and puts its address and token
in the environment.

Upstash speaks Redis over plain HTTP: one POST per command, the command itself
a JSON array. That is little enough to write here, so a deployment installs
nothing for it.

Everything is optional. Where no store is configured, available() is False and
the app keeps to its own files, exactly as it does on a laptop.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

TIMEOUT = 4.0

# Returned when the store itself could not be reached. It is not the same
# answer as "there is nothing under that key", and the difference matters: a
# missing key means a new browser, an unreachable store means fall back to
# what this instance can do on its own.
FAILED = object()

# The names the hosts use for the same two values. Anything else is found by
# looking, which is what _found_in_environment() below does.
_NAME_PAIRS = (("KV_REST_API_URL", "KV_REST_API_TOKEN"),
               ("UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN"),
               ("RFC_REDIS_REST_URL", "RFC_REDIS_REST_TOKEN"))


def _found_in_environment() -> tuple:
    """Any REST url and token a host has set under a name of its own.

    Vercel lets the person connecting a store choose the prefix its variables
    are given, so KV_REST_API_URL is only the commonest of many names, and a
    store connected under any other one would have gone unnoticed - the app
    would have quietly kept its accounts in a folder that does not outlive the
    instance that wrote them.

    Anything whose name ends in _URL and carries REST in it is a candidate,
    paired with the same name ending in _TOKEN. The REST part matters: a
    REDIS_URL is a redis:// connection string, which is a different protocol
    and no use over HTTP.
    """
    for name, value in sorted(os.environ.items()):
        url = (value or "").strip()
        if not name.endswith("_URL") or "REST" not in name.upper():
            continue
        if not url.lower().startswith("http"):
            continue
        token = os.environ.get(name[:-4] + "_TOKEN", "").strip()
        if token:
            return url.rstrip("/"), token
    return "", ""


def credentials() -> tuple:
    """The REST address and token, under whichever name they were given."""
    for url_key, token_key in _NAME_PAIRS:
        url = os.environ.get(url_key, "").strip()
        token = os.environ.get(token_key, "").strip()
        if url and token:
            return url.rstrip("/"), token
    return _found_in_environment()


def available() -> bool:
    return all(credentials())


def command(*parts):
    """Run one Redis command.

    The command's own result where it ran, FAILED where the store could not be
    reached or answered with something unreadable. A store that is down is
    never an error page: the caller falls back to the files this instance has,
    which is what it would have used had there been no store at all.
    """
    url, token = credentials()
    if not url or not token:
        return FAILED
    body = json.dumps([str(p) for p in parts]).encode("utf-8")
    request = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Authorization": "Bearer " + token,
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
            return json.loads(answer.read().decode("utf-8")).get("result")
    except (urllib.error.URLError, OSError, ValueError):
        return FAILED


def get(key: str):
    return command("GET", key)


def set(key: str, value: str, ttl_seconds: int | None = None):   # noqa: A001
    if ttl_seconds:
        return command("SET", key, value, "EX", ttl_seconds)
    return command("SET", key, value)


def delete(key: str):
    return command("DEL", key)
