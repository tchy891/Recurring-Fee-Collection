# -*- coding: utf-8 -*-
"""Can this be hosted somewhere that is not a laptop?

Three things have to hold on a serverless host, and all three are things the
app got for free when it was one long-running process:

  * it may not write to the folder it was deployed from,
  * the instance that answers the next request may not be the one that
    answered this one,
  * and it is imported, not run, so nothing in main() happens.

Each is checked here against the real app, with the host faked by environment
variables - and the key/value store faked by a small HTTP server that speaks
just enough of Upstash's REST interface to be the real thing's stand-in.
"""
from __future__ import annotations

import os as _os
# the project root: this file lives in handoff/checks/
PROJECT = _os.path.dirname(_os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__))))

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = PROJECT
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

fails = []


def check(label, got, want):
    if got == want:
        print("   [PASS] " + label)
    else:
        print("   [FAIL] " + label)
        print("          got  " + repr(got)[:300])
        print("          want " + repr(want)[:300])
        fails.append(label)


# --------------------------------------------------------------- the stand-in
class FakeUpstash(BaseHTTPRequestHandler):
    """SET, GET and DEL over HTTP, the way Upstash answers them."""

    store: dict = {}
    seen: list = []

    def do_POST(self):                                    # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        parts = json.loads(self.rfile.read(length).decode("utf-8"))
        FakeUpstash.seen.append(parts[0].upper())
        if self.headers.get("Authorization") != "Bearer test-token":
            self.send_response(401); self.end_headers(); return
        name = parts[0].upper()
        result = None
        if name == "SET":
            FakeUpstash.store[parts[1]] = parts[2]
            result = "OK"
        elif name == "GET":
            result = FakeUpstash.store.get(parts[1])
        elif name == "DEL":
            result = 1 if FakeUpstash.store.pop(parts[1], None) is not None else 0
        body = json.dumps({"result": result}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):                            # quiet
        return


def start_fake_kv():
    server = HTTPServer(("127.0.0.1", 0), FakeUpstash)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, "http://127.0.0.1:{0}".format(server.server_port)


# ------------------------------------------------------- the deployment files
print("== The files a host reads")
for name, must in (
        ("wsgi.py", "from web import app"),
        ("vercel.json", '"wsgi.py"'),
        ("pyproject.toml", 'entrypoint = "wsgi:app"'),
        ("requirements.txt", "flask"),
        (".python-version", "3.12"),
        (".vercelignore", "data/users.json")):
    path = os.path.join(ROOT, name)
    text = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    check(name + " is there and says what it must", must in text, True)

req = open(os.path.join(ROOT, "requirements.txt"), encoding="utf-8").read().lower()
check("the deployment does not carry streamlit or pandas",
      ("streamlit" in req or "pandas" in req), False)
check("and they are still installable for the older front end",
      "streamlit" in open(os.path.join(ROOT, "requirements-streamlit.txt"),
                          encoding="utf-8").read(), True)

ignored = open(os.path.join(ROOT, ".vercelignore"), encoding="utf-8").read()
for heavy in ("tools/", "Product Shots/", "app.py", "data/secret.key"):
    check("the bundle leaves out " + heavy, heavy in ignored, True)

vercel = json.load(open(os.path.join(ROOT, "vercel.json"), encoding="utf-8"))
check("the function is given room to run",
      vercel["functions"]["wsgi.py"]["maxDuration"] >= 30, True)

print()
print("== Imported, not run: a host never calls main()")
import web                                                   # noqa: E402
import wsgi                                                  # noqa: E402
from rfc import auth, kv, runtime, sessions                  # noqa: E402

check("the host finds an app to serve", wsgi.app.__class__.__name__, "Flask")
check("it is the very app web.py serves", wsgi.app is wsgi.main.__globals__["app"], True)
check("the demo accounts exist without main() being called",
      sorted(set(auth.seeded_accounts())), ["admin", "operator"])
check("and so does the guest login the sign-in page prints",
      (auth.guest_login(), auth.authenticate("reco", "reco@123").full_name),
      (("reco", "reco@123"), "Guest User"))

def _demo_allowed_with_flag():
    """Is seeding still on with the flag that turns it off?"""
    os.environ["RFC_NO_DEMO_ACCOUNTS"] = "1"
    try:
        return auth.demo_accounts_allowed()
    finally:
        os.environ.pop("RFC_NO_DEMO_ACCOUNTS", None)


print()
print("== Finding the store the host set up")
# Vercel lets whoever connects a store choose the prefix its variables get.
# A store connected under a name this code did not know about was a store it
# never used - and accounts quietly went on being written to a folder that
# does not outlive the instance.
for pair in (("KV_REST_API_URL", "KV_REST_API_TOKEN"),
             ("UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN"),
             ("STORAGE_KV_REST_API_URL", "STORAGE_KV_REST_API_TOKEN"),
             ("ANYTHING_OF_MY_OWN_REST_URL", "ANYTHING_OF_MY_OWN_REST_TOKEN")):
    os.environ[pair[0]] = "https://example.upstash.io/"
    os.environ[pair[1]] = "a-token"
    try:
        check("a store set up as %s is found" % pair[0],
              (kv.available(), kv.credentials()),
              (True, ("https://example.upstash.io", "a-token")))
    finally:
        os.environ.pop(pair[0], None)
        os.environ.pop(pair[1], None)

os.environ["REDIS_URL"] = "redis://user:secret@host:6379"
os.environ["REDIS_TOKEN"] = "a-token"
try:
    check("a redis:// address is not mistaken for a REST one", kv.available(), False)
finally:
    os.environ.pop("REDIS_URL", None)
    os.environ.pop("REDIS_TOKEN", None)
check("and with nothing set there is no store", kv.available(), False)

print()
print("== It says where the accounts are, rather than leaving it to be found out")
check("on a machine of its own", web.accounts_kept(), "this machine")
os.environ["RFC_SERVERLESS"] = "1"
try:
    runtime.reset_for_tests()
    check("on a host with no store, which is the case that loses them",
          web.accounts_kept(), "this instance only")
    os.environ["KV_REST_API_URL"] = "https://example.upstash.io"
    os.environ["KV_REST_API_TOKEN"] = "a-token"
    check("and on a host with one", web.accounts_kept(), "shared store")
finally:
    for name in ("RFC_SERVERLESS", "KV_REST_API_URL", "KV_REST_API_TOKEN"):
        os.environ.pop(name, None)
    runtime.reset_for_tests()

with web.app.test_client() as cl:
    told = json.loads(cl.get("/health.json").get_data(as_text=True))
check("and anyone can ask it, without signing in",
      (told["ok"], told["accounts"], told["serverless"]),
      (True, "this machine", False))
check("without giving away a thing about who has an account",
      ("admin" in json.dumps(told), "users" in json.dumps(told)), (False, False))

print()
print("== Who can sign in on a public URL")
# The sign-in page tells a visitor to a public URL that the shared demo logins
# are switched off. This is where that promise is kept or broken.
check("on a laptop the demo logins work, which is the point of them",
      auth.authenticate("admin", "rfc@2025").ok, True)
os.environ["RFC_PUBLIC"] = "1"
try:
    refused = auth.authenticate("admin", "rfc@2025")
    check("on a public URL they are refused, as the page says they are",
          (refused.ok, "switched off" in refused.message), (False, True))
    check("and so is the other one",
          auth.authenticate("operator", "fee@2025").ok, False)
    check("the guest login is not: it is the one way in on a public URL",
          auth.authenticate("reco", "reco@123").ok, True)
    check("and it is not named as an account still on a shipped password",
          "reco" in auth.seeded_accounts(), False)
    check("a wrong password is still just a wrong password",
          auth.authenticate("admin", "not-the-password").message,
          "Those credentials were not recognised.")
finally:
    os.environ.pop("RFC_PUBLIC", None)
check("off a public URL they work again, unchanged",
      auth.authenticate("admin", "rfc@2025").ok, True)
check("and the page knows which accounts are still on the shipped password",
      sorted(set(auth.seeded_accounts())), ["admin", "operator"])
check("RFC_NO_DEMO_ACCOUNTS stops them being made in the first place",
      (auth.demo_accounts_allowed(),
       _demo_allowed_with_flag()), (True, False))

print()
print("== Where it is allowed to write")
check("a laptop keeps everything in the data folder",
      runtime.state_dir(), runtime.BUNDLE_DIR)
check("and that is where the accounts are",
      os.path.dirname(auth.user_file()), runtime.BUNDLE_DIR)


def in_a_lambda(script, *args, **extra):
    """Run a script as a fresh serverless instance would."""
    env = dict(os.environ)
    env.update({"RFC_SERVERLESS": "1", "PYTHONIOENCODING": "utf-8",
                "RFC_PROJECT": ROOT})
    env.update(extra)
    done = subprocess.run([sys.executable, script] + list(args), env=env,
                          capture_output=True, text=True, cwd=ROOT)
    return done.stdout.strip(), done.stderr.strip()


probe = os.path.join(HERE, "lambda_probe.py")
open(probe, "w", encoding="utf-8").write('''
import json, os, sys
sys.path.insert(0, os.environ["RFC_PROJECT"])
import web
from rfc import auth, runtime, sessions
said = {"state_dir": runtime.state_dir(), "backend": web.SESSION_STORE.name,
        "users": auth.user_file(), "serverless": runtime.on_serverless(),
        "accounts": sorted(set(auth.seeded_accounts())),
        "guest": auth.authenticate(*auth.guest_login()).full_name}
with web.app.test_client() as cl:
    r = cl.post("/login.html", data={"username": "admin", "password": "rfc@2025"},
                follow_redirects=True)
    said["signed_in"] = "CARD HOLDERS FEE SCHEDULE" in r.get_data(as_text=True)
    cl.post("/schedule.html", data={"action": "samplehardblock"}, follow_redirects=True)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2029-03-05",
                                  "tms_fail": "on"}, follow_redirects=True)
    said["ran"] = "Hard block" in cl.get("/deduction.html").get_data(as_text=True)
    said["cookie"] = list(cl._cookies.values())[0].value
print(json.dumps(said))
''')

probe_again = os.path.join(HERE, "lambda_probe2.py")
open(probe_again, "w", encoding="utf-8").write('''
import json, os, sys
sys.path.insert(0, os.environ["RFC_PROJECT"])
import web
with web.app.test_client() as cl:
    cl.set_cookie("session", sys.argv[1], domain="localhost")
    page = cl.get("/deduction.html").get_data(as_text=True)
    sched = cl.get("/schedule.html").get_data(as_text=True)
    print(json.dumps({"backend": web.SESSION_STORE.name,
                      "signed_in": "Administrator" in page,
                      "same_sheet": "Hard Block Replacement.csv" in sched,
                      "run_held": "Hard block" in page}))
''')

temp_state = os.path.join(tempfile.gettempdir(), "rfc-hosting-test")
shutil.rmtree(temp_state, ignore_errors=True)

print()
print("== On a serverless host, with only a temporary folder")
out, err = in_a_lambda(probe, RFC_STATE_DIR=temp_state)
first = json.loads(out.splitlines()[-1]) if out else {"error": err[-400:]}
check("it knows it is serverless", first.get("serverless"), True)
check("it writes to the temporary folder, not the deployment",
      first.get("state_dir"), temp_state)
check("the state store is the one that survives an instance",
      first.get("backend"), "files")
check("the demo accounts are seeded there", first.get("accounts"),
      ["admin", "operator"])
check("and the guest login with them, on an instance of its own",
      first.get("guest"), "Guest User")
check("a user can sign in", first.get("signed_in"), True)
check("load a sheet and run the engine", first.get("ran"), True)

print()
print("== And the next request is answered by a new instance")
out2, err2 = in_a_lambda(probe_again, first.get("cookie", ""),
                         RFC_STATE_DIR=temp_state)
second = json.loads(out2.splitlines()[-1]) if out2 else {"error": err2[-400:]}
check("still signed in, with no new login", second.get("signed_in"), True)
check("still on the sheet the last instance loaded", second.get("same_sheet"), True)
check("and the run it made is still recorded", second.get("run_held"), True)

print()
print("== With a key/value store, which is what a shared deployment wants")
server, address = start_fake_kv()
kv_env = {"RFC_REDIS_REST_URL": address, "RFC_REDIS_REST_TOKEN": "test-token",
          "RFC_STATE_DIR": os.path.join(temp_state, "kv")}
out3, err3 = in_a_lambda(probe, **kv_env)
third = json.loads(out3.splitlines()[-1]) if out3 else {"error": err3[-400:]}
check("the store it picks is the key/value one", third.get("backend"), "redis")
check("a user can sign in", third.get("signed_in"), True)
check("load a sheet and run the engine", third.get("ran"), True)
check("the accounts went into the store",
      "rfc:users" in FakeUpstash.store, True)
check("and so did the working state",
      any(k.startswith("rfc:session:") for k in FakeUpstash.store), True)

# The whole folder goes, as it does when a host retires an instance. Only the
# key/value store is left, and it has to be enough on its own.
shutil.rmtree(os.path.join(temp_state, "kv"), ignore_errors=True)
out4, err4 = in_a_lambda(probe_again, third.get("cookie", ""), **kv_env)
fourth = json.loads(out4.splitlines()[-1]) if out4 else {"error": err4[-400:]}
check("an instance with nothing of its own still knows the user",
      fourth.get("signed_in"), True)
check("still has the sheet they loaded", fourth.get("same_sheet"), True)
check("and the run they made", fourth.get("run_held"), True)

print()
print("== A store that is not answering is not an error page")
server.shutdown()
out5, err5 = in_a_lambda(probe, **kv_env)
fifth = json.loads(out5.splitlines()[-1]) if out5 else {"error": err5[-400:]}
check("the app still starts", fifth.get("backend"), "redis")
check("a user can still sign in on the seeded accounts",
      fifth.get("signed_in"), True)
check("and still load a sheet and run the engine", fifth.get("ran"), True)

shutil.rmtree(temp_state, ignore_errors=True)
for leftover in (probe, probe_again):
    os.remove(leftover)

print()
print("FAILURES: " + str(len(fails)))
for f in fails:
    print(" - " + f)
sys.exit(1 if fails else 0)
