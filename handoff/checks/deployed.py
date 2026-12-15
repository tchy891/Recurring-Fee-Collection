# -*- coding: utf-8 -*-
"""Is the hosted copy actually working?

Everything else in this folder drives the application on this machine. This
one drives a deployment, over the wire, and answers the questions a serverless
host raises that a laptop never does: is the stylesheet being served, does the
film play from wherever it was put, are the shipped logins really off, does a
browser's work survive the instance that was answering it.

    python deployed.py https://your-project.vercel.app
    python deployed.py https://your-project.vercel.app <username> <password>

Without credentials it checks what anyone with the address can see. With them
it signs in and runs the engine, which is the only way to know the whole path
works where it is hosted. It creates nothing and deletes nothing.
"""
from __future__ import annotations

import http.cookiejar
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

fails = []
NOTES = []


def check(label, got, want):
    ok = got == want
    print(("   [PASS] " if ok else "   [FAIL] ") + label)
    if not ok:
        print("          got  " + repr(got))
        print("          want " + repr(want))
        fails.append(label)


def note(line):
    print("   [note] " + line)
    NOTES.append(line)


class Browser:
    """One browser: its own cookie jar, and nobody else's."""

    def __init__(self, base):
        self.base = base.rstrip("/")
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar))
        self.opener.addheaders = [("User-Agent", "rfc-deployment-check")]

    def get(self, path, headers=None):
        url = path if path.startswith("http") else self.base + path
        req = urllib.request.Request(url, headers=headers or {})
        try:
            with self.opener.open(req, timeout=30) as answer:
                return answer.status, dict(answer.headers), answer.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def head(self, url):
        req = urllib.request.Request(url, method="HEAD")
        try:
            with self.opener.open(req, timeout=30) as answer:
                return answer.status, dict(answer.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers)

    def post(self, path, fields):
        body = urllib.parse.urlencode(fields).encode()
        req = urllib.request.Request(self.base + path, data=body)
        try:
            with self.opener.open(req, timeout=60) as answer:
                return answer.status, answer.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", "replace")

    def page(self, path):
        status, _headers, body = self.get(path)
        return status, body.decode("utf-8", "replace")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    base = sys.argv[1]
    user = sys.argv[2] if len(sys.argv) > 2 else ""
    password = sys.argv[3] if len(sys.argv) > 3 else ""

    pg = Browser(base)
    print()
    print("== 1. The way in answers")
    status, page = pg.page("/login.html")
    check("the sign-in page is served", status, 200)
    if status != 200:
        print("\n   nothing else can be checked until it is. Stopping.")
        return 1
    check("and it is the sign-in page, not a host's error",
          ('class="gate__card"' in page, "Collect Recurring Fees" in page,
           'name="password"' in page), (True, True, True))
    check("the root redirects into it",
          pg.page("/")[0], 200)

    print()
    print("== 2. The stylesheet is being served")
    # The one thing a host can quietly take away: Vercel asks for static files
    # in public/**, and this application serves its own from /static. If this
    # fails, the hosted pages are unstyled.
    href = re.search(r'href="([^"]*app\.css[^"]*)"', page)
    check("the page names a stylesheet", bool(href), True)
    if href:
        status, headers, body = pg.get(href.group(1))
        kind = headers.get("Content-Type", "")
        check("it answers, as CSS", (status, "css" in kind.lower()), (200, True))
        check("and it is this application's, not a placeholder",
              ("--reco-skin" in body.decode("utf-8", "replace"),
               len(body) > 20000), (True, True))

    print()
    print("== 3. The film")
    src = re.search(r'<source src="([^"]+)"', page)
    if src:
        where = src.group(1)
        if where.startswith("http"):
            status, headers = pg.head(where)
            check("it plays from where it was put, and that answers",
                  (status, "video" in headers.get("Content-Type", "").lower()),
                  (200, True))
            if pg.get("/media/demo.mp4")[0] == 404:
                note("and the deployment is not carrying a copy of its own, "
                     "which is the point of the address.")
            else:
                note("the deployment is carrying a copy as well - harmless, "
                     "but it is weight on every cold start.")
        else:
            status, headers, body = pg.get(where + "")
            check("it plays from the deployment itself",
                  (status in (200, 206), "video" in headers.get("Content-Type", "").lower()),
                  (True, True))
            note("the film is in the deployment bundle - 68 MB on every cold "
                 "start. RFC_DEMO_URL moves it off.")
    else:
        check("the page says the film is not on this copy",
              "player--none" in page, True)
        note("no film: set RFC_DEMO_URL to the address it was uploaded to.")

    print()
    print("== 4. Who can get in")
    public = "public URL" in page or "Shared demo logins are switched off" in page
    if public:
        check("the page says it is on a public URL", public, True)
        shut = Browser(base)
        status, body = shut.post("/login.html",
                                 {"username": "admin", "password": "rfc@2025"})
        check("and the shipped admin login is refused",
              ("flash error" in body or "gate__card" in body) and status in (200, 401),
              True)
        check("so is the shipped operator login",
              "/schedule.html" not in shut.post(
                  "/login.html", {"username": "operator", "password": "fee@2025"})[1][:400],
              True)
    else:
        note("RFC_PUBLIC is not set: the page does not say it is public, and "
             "the shipped logins may still work. Set RFC_PUBLIC=1 and "
             "RFC_NO_DEMO_ACCOUNTS=1 on anything shared.")

    print()
    print("== 5. The whole path, signed in")
    if not user:
        note("no credentials given, so the engine was not run. Pass a username "
             "and password to check it end to end.")
    else:
        status, body = pg.post("/login.html", {"username": user, "password": password})
        signed_in = "CARD HOLDERS FEE SCHEDULE" in body or "Card Holders Fee Schedule" in body
        check("the account signs in", signed_in, True)
        if signed_in:
            status, body = pg.post("/schedule.html", {"action": "samplehardblock"})
            check("a sample sheet loads", "Hard Block Replacement" in body, True)
            status, body = pg.post("/engine.html",
                                   {"action": "run", "proc_date": "2029-03-05"})
            check("the engine runs on it", status, 200)
            status, records = pg.page("/deduction.html")
            check("and the records it wrote are there",
                  ("C5120934" in records, "Success" in records or "Declined" in records),
                  (True, True))
            status, charts = pg.page("/graphs.html")
            check("the charts draw from them", status, 200)

        print()
        print("== 6. And it outlives the instance that answered")
        # A second browser, with no cookie of the first one's. If the accounts
        # live only in one instance's temporary folder, this is where it shows.
        again = Browser(base)
        status, body = again.post("/login.html", {"username": user, "password": password})
        check("the same account signs in on a fresh connection",
              "Card Holders Fee Schedule" in body or "CARD HOLDERS FEE SCHEDULE" in body,
              True)
        note("if that failed, the deployment has no key/value store: connect "
             "Upstash Redis and the accounts stop disappearing.")

    print()
    print("=" * 62)
    if fails:
        print("FAILED %d" % len(fails))
        for item in fails:
            print("  - " + item)
        return 1
    print("the deployment is serving the application")
    return 0


if __name__ == "__main__":
    sys.exit(main())
