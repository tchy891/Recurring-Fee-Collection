# -*- coding: utf-8 -*-
"""RECO, the toast, and the two smaller screen changes.

Sections 1-5 run against the app in-process. Section 6 needs it serving on
8780 and Playwright installed; it is skipped if either is missing.
"""
import json
import re
import sys
import urllib.error
import urllib.request

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
import web                                                       # noqa: E402
from rfc import assistant as A                                   # noqa: E402

web.app.config["TESTING"] = True
fails = []


def check(label, got, want):
    ok = got == want
    print(("   [PASS] " if ok else "   [FAIL] ") + label)
    if not ok:
        print("          got  " + repr(got))
        print("          want " + repr(want))
        fails.append(label)


def login(cl, user="admin", pwd="rfc@2025"):
    cl.post("/login.html", data={"username": user, "password": pwd},
            follow_redirects=True)


def ask(cl, **body):
    r = cl.post("/assistant/ask", json=body)
    return r.status_code, json.loads(r.get_data(as_text=True))


print()
print("== 1. The schedule screen asks you to upload, not to load")
with web.app.test_client() as cl:
    login(cl)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("the button reads 'Upload file'", "Upload file" in page, True)
    check("'Load this file' is gone", "Load this file" in page, False)
    check("no data set button still says 'Load'",
          re.findall(r'value="sample[a-z0-9]*"[^>]*>\s*Load', page), [])


print()
print("== 2. Create account: no checkbox, and a toast on the way in")
with web.app.test_client() as cl:
    page = cl.get("/signup.html").get_data(as_text=True)
    check("the confirmation checkbox is gone", 'name="agreed"' in page, False)
    check("no stray check row is left behind", 'class="check"' in page, False)
    check("the form still asks for the four things",
          [n in page for n in ('name="full_name"', 'name="username"',
                               'name="password"', 'name="confirm"')],
          [True, True, True, True])

    # A name that is not in data/users.json, removed again below.
    made = cl.post("/signup.html",
                   data={"full_name": "Toast Tester", "username": "toasttester",
                         "password": "bot@2025x", "confirm": "bot@2025x"})
    check("it signs you in and sends you to the schedule",
          (made.status_code, made.headers.get("Location", "").endswith("/schedule.html")),
          (302, True))
    landed = cl.get("/schedule.html").get_data(as_text=True)
    check("a toast is drawn, not a banner", 'class="toast"' in landed, True)
    check("it carries the heading and the welcome",
          ("<b>Account created</b>" in landed
           and "Welcome, Toast Tester" in landed), True)
    check("the toast knows how to take itself away", 'class="toast__x"' in landed, True)
    check("the next page is clean of it",
          'class="toast"' in cl.get("/schedule.html").get_data(as_text=True), False)

# put the account file back as it was
try:
    from rfc import auth
    users = auth._load()
    if users.pop("toasttester", None) is not None:
        auth._save(users)
        print("   [note]  the test account was removed again")
except Exception as exc:                                         # pragma: no cover
    print("   [note]  could not remove the test account: %r" % (exc,))
    fails.append("test account cleanup")

print()
print("   an account that cannot be made still says so in a banner")
with web.app.test_client() as cl:
    page = cl.post("/signup.html", data={"full_name": "X", "username": "admin",
                                         "password": "short", "confirm": "nope"},
                   follow_redirects=True).get_data(as_text=True)
    check("the error is a flash banner", 'class="flash error"' in page, True)
    check("and no toast went out with it", 'class="toast"' in page, False)


print()
print("== 3. What the bot may and may not say")
outside = A.topics_for(A.SCOPE_OUTSIDE)
inside = A.topics_for(A.SCOPE_INSIDE)
check("there are answers on both sides",
      (len(outside) > 8, len(inside) > len(outside)), (True, True))
check("the outside scope is a subset of the inside one",
      set(t.key for t in outside) <= set(t.key for t in inside), True)

# Nothing a visitor can reach may carry test data, a credential, a file or a
# figure off a sheet.
# Nothing a visitor can reach may carry test data, a credential or a figure.
FORBIDDEN = ("C001", "C5120934", "5120934", "rfc@2025", "fee@2025", "admin",
             "operator", "users.json", "secret.key", "appearance.json",
             "Tamanna", "Signal", "BDT", "Doubtful", "Bad / Loss")
# The sheets are named in capitals; "never activated" in a sentence is
# ordinary English and says nothing about what ships.
SHEETS = ("Hard Block Replacement", "Never Activated", "Card Lost and Dormant",
          "Fee Start Policy", "Mixed 12 Card Holders", "Multiple Card Holder",
          "Single Card Holder", "Report Card Lost", "Credit Limit")
leaks = {}
for topic in outside:
    body = " ".join(topic.answer) + " " + topic.question
    hit = [word for word in FORBIDDEN if word.lower() in body.lower()]
    hit += [name for name in SHEETS if name in body]
    hit += re.findall(r"\b\d{4}\b", body)          # a year, or an amount
    hit += re.findall(r"\b\d[\d,]*\.\d\d\b", body)  # money
    if hit:
        leaks[topic.key] = hit
check("no outside answer carries test data, a credential or a figure", leaks, {})

greet_out = A.opening(A.SCOPE_OUTSIDE)["html"] + "".join(
    "".join(b) for b in A.GREETING[A.SCOPE_OUTSIDE])
check("the greeting outside names no card holder either",
      [w for w in FORBIDDEN if w.lower() in greet_out.lower()]
      + [n for n in SHEETS if n in greet_out], [])

check("every suggestion points at an answer that exists",
      sorted({k for t in A.TOPICS for k in t.suggests if k not in A.BY_KEY}), [])
check("an outside topic only suggests outside topics",
      sorted({k for t in outside for k in t.suggests
              if k in A.BY_KEY and not A.BY_KEY[k].outside}), [])
check("every opener exists in its own scope",
      [(scope, k) for scope, keys in A.OPENERS.items() for k in keys
       if k not in {t.key for t in A.topics_for(scope)}], [])
check("no key is used twice", len({t.key for t in A.TOPICS}), len(A.TOPICS))
check("every answer says something", [t.key for t in A.TOPICS if not t.answer], [])


print()
print("== 4. It answers what it knows and admits what it does not")
cases = (
    ("inside", "how do I test the hard block", "test-hardblock"),
    ("inside", "what is the aging score", "rule-hardblock"),
    ("inside", "nothing was charged", "troubleshoot"),
    ("inside", "how does the waiver work", "waiver"),
    ("inside", "which sample sheets are there", "sheets"),
    ("inside", "can I upload my own excel file", "upload"),
    ("inside", "how do I change my password", "account-inside"),
    ("inside", "deploy on vercel", "hosting"),
    ("inside", "upgrade refund unused months", "rule-move"),
    ("outside", "what is this app", "what"),
    ("outside", "when is the first fee charged", "when-first"),
    ("outside", "how do I sign up", "account"),
    ("outside", "are you an AI model", "privacy"),
)
for scope, question, want in cases:
    got = A.ask(question, scope=scope)
    check("%-8s %-36s -> %s" % (scope, question, want), got["key"], want)

junk = A.ask("recipe for biriyani", scope=A.SCOPE_INSIDE)
check("a question off the subject is not guessed at",
      (junk["found"], junk["key"], len(junk["suggestions"]) > 0),
      (False, "", True))
hello = A.ask("hello", scope=A.SCOPE_INSIDE)
check("a greeting opens the conversation", hello["found"], True)

held = A.ask("which sample sheets can I load", scope=A.SCOPE_OUTSIDE)
check("an inside question asked outside is held, not answered",
      (held["found"], "sign in" in held["html"].lower(),
       "never activated" in held["html"].lower()),
      (False, True, False))
near = A.ask("how do I test the hard block", scope=A.SCOPE_OUTSIDE)
check("one the outside scope can half answer is answered that far",
      (near["key"], "Update aging" in near["html"]),
      ("aging-public", False))

print()
print("   the follow-ups move the conversation on")
first = A.ask(key="rule-hardblock", scope=A.SCOPE_INSIDE)
check("an answer offers up to four next questions",
      1 <= len(first["suggestions"]) <= 4, True)
check("it does not offer itself back",
      [s for s in first["suggestions"] if s["key"] == "rule-hardblock"], [])
seen = ["rule-hardblock"] + [s["key"] for s in first["suggestions"]]
second = A.ask(key="test-hardblock", scope=A.SCOPE_INSIDE, seen=seen)
check("nor anything already answered",
      [s["key"] for s in second["suggestions"] if s["key"] in seen], [])
check("and it still has something to offer", len(second["suggestions"]) > 0, True)

print()
print("   the answers are HTML, and they are safe")
html = A.ask(key="sheets", scope=A.SCOPE_INSIDE)["html"]
check("a list comes out as a list", html.count("<li>") >= 8, True)
check("bold comes out as bold", "<b>" in html, True)
probe = A._html(("a <script>alert(1)</script> and **bold**",))
check("anything that looks like a tag is escaped",
      ("<script>" in probe, "&lt;script&gt;" in probe, "<b>bold</b>" in probe),
      (False, True, True))


print()
print("== 5. The endpoint decides the scope, not the browser")
with web.app.test_client() as cl:
    code, out = ask(cl, scope="inside", q="which sample sheets can I load")
    check("a visitor asking for the inside scope does not get it",
          (code, out["found"], "sign in" in out["html"].lower()),
          (200, False, True))
    code, out = ask(cl, key="test-hardblock", scope="inside")
    check("nor by naming an inside answer outright",
          (code, out["found"], out["key"]), (200, False, ""))
    code, out = ask(cl, q="what is this application")
    check("what it does answer, it answers", (code, out["key"]), (200, "what"))

with web.app.test_client() as cl:
    login(cl)
    code, out = ask(cl, key="test-hardblock", scope="inside")
    check("signed in, the same question is answered",
          (code, out["key"], "Update aging" in out["html"]),
          (200, "test-hardblock", True))
    check("and it says what it did to answer it",
          (len(out["trace"]), "test" in out["trace"][1].lower()
           or "hard block" in out["trace"][1].lower()),
          (3, True))
    code, out = ask(cl, scope="inside")
    check("an empty ask opens the conversation",
          (code, out["found"], len(out["suggestions"])), (200, True, 4))
    code, out = ask(cl, q="x" * 4000, scope="inside", seen="not a list")
    check("junk in the body is survived", code, 200)
    check("an unsigned-in scope cannot be forced the other way",
          ask(cl, q="what is this", scope="outside")[1]["found"], True)

print()
print("   the panel is on both sides of the door")
with web.app.test_client() as cl:
    gate = cl.get("/login.html").get_data(as_text=True)
    check("the sign-in page carries it", 'id="botPanel"' in gate, True)
    check("out there it is in the outside scope",
          'data-scope="outside"' in gate, True)
    check("the mascot is drawn", 'class="mascot__body"' in gate, True)
    check("and it is the one you can pick up", 'id="botDock"' in gate, True)
    check("no answer of any kind is sitting in the page source",
          [t.question for t in A.TOPICS if t.question in gate], [])
    opening = ask(cl, scope="outside")[1]
    check("the opening offers four questions, all of them outside ones",
          (len(opening["suggestions"]),
           [s["key"] for s in opening["suggestions"]
            if not A.BY_KEY[s["key"]].outside]),
          (4, []))
    check("and it says how it got there",
          len(opening["trace"]) >= 2, True)
    login(cl)
    page = cl.get("/engine.html").get_data(as_text=True)
    check("every screen inside carries it too", 'id="botPanel"' in page, True)
    check("and inside it is in the inside scope",
          'data-scope="inside"' in page, True)


print()
print("== 6. In a real browser")
try:
    urllib.request.urlopen("http://127.0.0.1:8780/login.html", timeout=3).read()
    from playwright.sync_api import sync_playwright
except (urllib.error.URLError, OSError, ImportError) as exc:
    print("   [skip]  %r" % (exc,))
else:
    SHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")

    def chips(pg):
        """The questions on offer right now: the last group in the thread."""
        last = pg.locator(".bot__chips").last
        return last.locator(".bot__chip").all_inner_texts()

    def answer(pg):
        return pg.locator(".bot__turn--bot .bot__bubble").last.inner_text()

    def tap(pg):
        """Press the mascot: move to it first, as a hand would."""
        pg.mouse.move(640, 430)
        pg.wait_for_timeout(200)
        pg.locator("#botDock").click(force=True)

    def onscreen(pg, selector):
        box = pg.locator(selector).bounding_box()
        size = pg.viewport_size
        return (box["x"] >= -1 and box["y"] >= -1
                and box["x"] + box["width"] <= size["width"] + 1
                and box["y"] + box["height"] <= size["height"] + 1)

    with sync_playwright() as p:
        br = p.chromium.launch()
        # Everything here is about the panel, not the flying: with motion
        # reduced the mascot stays parked, so a press lands where it is aimed.
        # Section 7 runs with motion on, because there the flight is the point.
        ctx = br.new_context(viewport={"width": 1280, "height": 860},
                             reduced_motion="reduce")
        pg = ctx.new_page()

        pg.goto("http://127.0.0.1:8780/login.html")
        pg.wait_for_timeout(400)
        check("the mascot is standing in the corner",
              pg.is_visible("#botDock .mascot"), True)
        parked = pg.locator("#bot").bounding_box()
        check("it is the size of a mascot and nothing more",
              (round(parked["width"]), round(parked["height"])), (76, 94))

        pg.hover("#botDock")
        pg.wait_for_timeout(350)
        said = " ".join(pg.inner_text("#botHint").split())
        check("hovering it offers a hand, and a way to take it",
              ("Need a hand?" in said, "Ask RECO" in said,
               "drag me anywhere" in said), (True, True, True))

        tap(pg)
        pg.wait_for_selector(".bot__turn--bot", timeout=4000)
        pg.wait_for_timeout(400)
        check("it says hello by name", "RECO" in pg.inner_text(".bot__log"), True)
        check("the panel stays on the screen", onscreen(pg, "#botPanel"), True)
        check("the mascot stays out where it was", pg.is_visible("#botDock"), True)
        opening = chips(pg)
        check("it offers four questions to press", len(opening), 4)
        check("under a heading that says so",
              "TRY ONE OF THESE" in pg.inner_text(".bot__chips"), True)
        pg.screenshot(path=SHOT + r"\bot-gate.png")

        first = opening[0]
        pg.locator(".bot__chip").first.click()
        pg.wait_for_timeout(900)
        check("the question is shown as asked, with your own mark on it",
              (first in pg.inner_text(".bot__log"),
               pg.locator(".bot__turn--me .bot__avatar").last.inner_text()),
              (True, "You"))
        check("an answer comes back", len(answer(pg)) > 60, True)
        check("it says how long it took and in how many steps",
              bool(re.match(r"Thought for \d+ms . \d steps",
                            pg.locator(".bot__think summary").last.inner_text())), True)
        pg.locator(".bot__think").last.click()
        pg.wait_for_timeout(250)
        check("and unfolds into what those steps were",
              pg.locator(".bot__think li").count() >= 3, True)
        check("the next questions have changed", first in chips(pg), False)
        check("the panel is still on the screen", onscreen(pg, "#botPanel"), True)
        pg.screenshot(path=SHOT + r"\bot-answer.png")

        pg.fill("#botInput", "are you a real AI?")
        pg.press("#botInput", "Enter")
        pg.wait_for_timeout(900)
        check("a typed question is answered too",
              "written into this application" in answer(pg).lower(), True)

        pg.fill("#botInput", "which sample sheets can I load")
        pg.press("#botInput", "Enter")
        pg.wait_for_timeout(900)
        guard = answer(pg).lower()
        check("and an inside question is held at the door",
              ("sign in" in guard, "never activated" in guard), (True, False))

        # bigger, and back again
        was = pg.locator("#botPanel").bounding_box()["width"]
        pg.click("#botGrow")
        pg.wait_for_timeout(350)
        grown = pg.locator("#botPanel").bounding_box()["width"]
        check("it can be opened out", grown > was + 100, True)
        check("and it still fits on the screen", onscreen(pg, "#botPanel"), True)
        pg.screenshot(path=SHOT + r"\bot-big.png")
        pg.click("#botGrow")
        pg.wait_for_timeout(300)

        # the thread survives a page turn
        pg.goto("http://127.0.0.1:8780/signup.html")
        pg.wait_for_timeout(500)
        check("the conversation is still there on the next page",
              "are you a real AI?" in pg.inner_text(".bot__log"), True)
        check("and the panel is still open", pg.is_visible("#botPanel"), True)

        # start over
        pg.click("#botOver")
        pg.wait_for_timeout(900)
        check("Start over drops the thread and greets you again",
              ("are you a real AI?" in pg.inner_text(".bot__log"),
               "RECO" in pg.inner_text(".bot__log")),
              (False, True))

        # drag it somewhere else, and check it stays there
        pg.click("#botClose")
        before = pg.locator("#bot").bounding_box()
        pg.mouse.move(before["x"] + 38, before["y"] + 47)
        pg.mouse.down()
        pg.mouse.move(300, 250, steps=12)
        pg.mouse.up()
        pg.wait_for_timeout(300)
        moved = pg.locator("#bot").bounding_box()
        check("the mascot goes where it is dragged",
              (abs(moved["x"] - 262) < 6, abs(moved["y"] - 203) < 6), (True, True))
        check("dragging it did not open the panel", pg.is_visible("#botPanel"), False)
        pg.reload()
        pg.wait_for_timeout(500)
        kept = pg.locator("#bot").bounding_box()
        check("and it is still there on the next page",
              (abs(kept["x"] - moved["x"]) < 4, abs(kept["y"] - moved["y"]) < 4),
              (True, True))
        tap(pg)
        pg.wait_for_selector(".bot__turn--bot", timeout=4000)
        pg.wait_for_timeout(500)
        check("the panel follows it, and still fits",
              onscreen(pg, "#botPanel"), True)
        pg.screenshot(path=SHOT + r"\bot-dragged.png")
        pg.click("#botClose")

        # the sign-up form, with the bot out of the way
        check("the sign-up form has no checkbox",
              pg.locator('input[type="checkbox"]').count(), 0)
        pg.fill('input[name="full_name"]', "Browser Tester")
        pg.fill('input[name="username"]', "browsertester")
        pg.fill('input[name="password"]', "bot@2025x")
        pg.fill('input[name="confirm"]', "bot@2025x")
        pg.click(".gate__go")
        pg.wait_for_selector(".toast.is-in", timeout=5000)
        check("the toast comes up on the screen it lands on",
              "Account created" in pg.inner_text(".toast"), True)
        check("it landed on the schedule", pg.url.endswith("/schedule.html"), True)
        pg.screenshot(path=SHOT + r"\bot-toast.png")
        pg.wait_for_selector(".toast", state="detached", timeout=10000)
        check("and it takes itself away again", pg.locator(".toast").count(), 0)

        # inside: a fresh thread, in the inside scope
        tap(pg)
        pg.wait_for_selector(".bot__turn--bot", timeout=4000)
        pg.wait_for_timeout(400)
        pg.fill("#botInput", "how do I test the hard block")
        pg.press("#botInput", "Enter")
        pg.wait_for_timeout(1100)
        inside = answer(pg)
        check("inside, the hard block walkthrough is given",
              ("Update aging" in inside, "Hard block replacement" in inside),
              (True, True))
        check("it still offers somewhere to go next", len(chips(pg)) > 0, True)
        check("and your own initials are on what you asked",
              pg.locator(".bot__turn--me .bot__avatar").last.inner_text(), "BT")
        pg.screenshot(path=SHOT + r"\bot-inside.png")

        pg.click("#botClose")
        check("it closes", pg.is_visible("#botPanel"), False)
        check("and the mascot is still there", pg.is_visible("#botDock"), True)

        # dark, so the mascot is checked in both
        pg.click("#themeBtn")
        pg.wait_for_timeout(250)
        tap(pg)
        pg.wait_for_timeout(600)
        pg.screenshot(path=SHOT + r"\bot-dark.png")
        check("the mascot is drawn in dark too",
              pg.is_visible("#botPanel .mascot"), True)
        br.close()

    try:
        from rfc import auth
        users = auth._load()
        if users.pop("browsertester", None) is not None:
            auth._save(users)
            print("   [note]  the browser test account was removed again")
    except Exception as exc:                                     # pragma: no cover
        print("   [note]  could not remove it: %r" % (exc,))
        fails.append("browser account cleanup")


print()
print("== 7. A word over its head, while the pointer is on it")
try:
    urllib.request.urlopen("http://127.0.0.1:8780/login.html", timeout=3).read()
    from playwright.sync_api import sync_playwright
except (urllib.error.URLError, OSError, ImportError) as exc:
    print("   [skip]  %r" % (exc,))
else:
    SHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")
    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(viewport={"width": 1280, "height": 860},
                             reduced_motion="reduce")
        pg = ctx.new_page()

        def card():
            """What the card is doing right now, as the page has it."""
            seen = pg.evaluate("""() => {
                const h = document.getElementById('botHint');
                const d = document.getElementById('botDock');
                const cs = getComputedStyle(h);
                const hb = h.getBoundingClientRect(), db = d.getBoundingClientRect();
                return {shown: cs.visibility === 'visible' && cs.opacity === '1',
                        over: Math.round(db.top - hb.bottom),
                        under: Math.round(hb.top - db.bottom),
                        rightEdge: Math.round(db.right - hb.right),
                        onscreen: hb.left >= 0 && hb.top >= 0
                                  && hb.right <= window.innerWidth
                                  && hb.bottom <= window.innerHeight,
                        tailUnder: h.classList.contains('is-under'),
                        words: h.innerText};
            }""")
            seen["words"] = " ".join(seen["words"].split())
            return seen

        pg.goto("http://127.0.0.1:8780/login.html")
        pg.wait_for_timeout(700)
        check("nothing over its head until somebody looks at it",
              card()["shown"], False)

        pg.hover("#botDock")
        pg.wait_for_timeout(350)
        now = card()
        check("the pointer on the mascot brings the card up",
              now["shown"], True)
        check("over its head, lined up with it, and on the screen",
              (8 <= now["over"] <= 24, abs(now["rightEdge"]) < 3, now["onscreen"]),
              (True, True, True))
        check("saying what it is for, and how to take it up",
              ("Need a hand?" in now["words"], "Ask RECO" in now["words"],
               "drag me anywhere" in now["words"]), (True, True, True))
        pg.screenshot(path=SHOT + r"\hint-card.png")

        # the pointer travels from the robot to the card: it must not vanish
        box = pg.locator("#botHint").bounding_box()
        pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        pg.wait_for_timeout(400)
        check("moving onto the card keeps it there, so the offer can be taken",
              card()["shown"], True)

        pg.click("#botHintGo")
        pg.wait_for_timeout(500)
        check("and taking it opens the panel, with the card out of the way",
              (pg.is_visible("#botPanel"), card()["shown"]), (True, False))

        pg.click("#botClose")
        pg.wait_for_timeout(300)
        pg.mouse.move(400, 300)
        pg.wait_for_timeout(300)
        check("the pointer elsewhere leaves nothing behind", card()["shown"], False)

        # dragged to the top of the page, the card goes underneath instead
        pg.mouse.move(1180, 760)
        pg.mouse.down()
        pg.mouse.move(700, 40, steps=12)
        pg.mouse.up()
        pg.wait_for_timeout(450)
        high = card()
        check("with no room above it the card goes underneath, tail and all",
              (high["shown"], 8 <= high["under"] <= 24, high["tailUnder"],
               high["onscreen"]), (True, True, True, True))

        # and a cross for anyone who would rather not see it again
        pg.click("#botHintX")
        pg.wait_for_timeout(300)
        check("the cross puts it away", card()["shown"], False)
        pg.mouse.move(400, 300)
        pg.wait_for_timeout(250)
        pg.hover("#botDock")
        pg.wait_for_timeout(350)
        check("and it stays away for the rest of the visit", card()["shown"], False)
        check("the mascot still opens on a press", (lambda: (
            pg.locator("#botDock").click(force=True),
            pg.wait_for_timeout(400),
            pg.is_visible("#botPanel"))[-1])(), True)

        # a new tab is a new visit
        other = ctx.new_page()
        other.goto("http://127.0.0.1:8780/login.html")
        other.wait_for_timeout(600)
        other.hover("#botDock")
        other.wait_for_timeout(350)
        check("a fresh page offers it again",
              other.evaluate("getComputedStyle(document.getElementById("
                             "'botHint')).visibility"), "visible")
        other.close()
        br.close()

print()
print("== 8. The cycle turns, and on the sign-in page it goes for a fly")
try:
    urllib.request.urlopen("http://127.0.0.1:8780/login.html", timeout=3).read()
    from playwright.sync_api import sync_playwright
except (urllib.error.URLError, OSError, ImportError) as exc:
    print("   [skip]  %r" % (exc,))
else:
    SHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 1280, "height": 860})

        def ring():
            return pg.evaluate("getComputedStyle(document.querySelector("
                               "'#botDock .mascot__ring')).transform")

        def where():
            box = pg.locator("#botDock").bounding_box()
            return (round(box["x"]), round(box["y"]))

        # a page nobody is touching
        pg.goto("http://127.0.0.1:8780/login.html")
        pg.wait_for_timeout(700)
        parked = where()
        turned = ring()
        check("it is parked and still, a moment after landing on the page",
              (where() == parked,
               pg.evaluate("document.getElementById('bot')"
                           ".classList.contains('is-flying')")),
              (True, False))

        pg.wait_for_timeout(4600)      # past five seconds of nothing at all
        check("after five seconds of stillness it takes off",
              pg.evaluate("document.getElementById('bot')"
                          ".classList.contains('is-flying')"), True)

        # the figure of eight takes about twelve seconds to come round, so
        # watch it for long enough to see it travel
        seen = set()
        for _ in range(11):
            pg.wait_for_timeout(950)
            seen.add(where())
        check("and it goes right round the screen, not in a corner",
              (len(seen) >= 3,
               max(abs(x - parked[0]) for x, _ in seen) > 300,
               max(abs(y - parked[1]) for _, y in seen) > 200),
              (True, True, True))
        check("the cycle on it is turning all the while",
              ring() != turned and ring() != "none", True)
        check("and it is flying on its jets, under both feet and both hands",
              pg.evaluate("""() => {
                  const jets = [...document.querySelectorAll(
                      '.mascot--big .mascot__jet')];
                  const lit = jets.filter(
                      j => getComputedStyle(j).opacity === '1');
                  return [jets.length, lit.length,
                          getComputedStyle(jets[0]).animationName,
                          jets.filter(j => j.classList.contains(
                              'mascot__jet--hand')).length];
              }"""), [4, 4, "reco-thrust", 2])
        check("each jet burns out of its own nozzle, below the piece it is under",
              pg.evaluate("""() => {
                  const at = [...document.querySelectorAll(
                      '.mascot--big .mascot__jet')]
                      .map(j => j.parentNode.getAttribute('transform'));
                  return at.map(a => a.split(/[ ]+/).join(' '));
              }"""),
              ["translate(30.5 92)", "translate(45.5 92)",
               "translate(13.75 82) scale(.76)", "translate(62.25 82) scale(.76)"])
        check("and nothing of the old highlight is left on its head",
              pg.locator(".mascot__shine").count(), 0)
        check("it never leaves the window",
              [at for at in seen
               if at[0] < -4 or at[1] < -4 or at[0] > 1280 - 60 or at[1] > 860 - 60],
              [])
        pg.screenshot(path=SHOT + r"\bot-flying.png")

        # the visitor stirs
        pg.mouse.move(420, 420)
        # the glide home takes nine tenths of a second: let it land
        home = None
        for _ in range(16):
            pg.wait_for_timeout(150)
            home = where()
            if abs(home[0] - parked[0]) < 3 and abs(home[1] - parked[1]) < 3:
                break
        check("a hand on the mouse brings it home",
              (abs(home[0] - parked[0]) < 3, abs(home[1] - parked[1]) < 3,
               pg.evaluate("document.getElementById('bot')"
                           ".classList.contains('is-flying')")),
              (True, True, False))

        pg.wait_for_timeout(1100)          # the homing glide, then the ground
        check("the jets go out once it is back on the ground",
              (pg.evaluate("getComputedStyle(document.querySelector("
                           "'.mascot--big .mascot__jet')).opacity"),
               pg.evaluate("document.getElementById('bot')"
                           ".classList.contains('is-homing')")), ("0", False))

        # it does not fly off while it is being talked to
        tap(pg)
        pg.wait_for_selector(".bot__turn--bot", timeout=4000)
        pg.wait_for_timeout(6200)
        # the pointer is resting on it after the click, so the hover lift is
        # in the box: a few pixels, not a flight
        near = where()
        check("nor does it fly off mid-conversation",
              (pg.evaluate("document.getElementById('bot')"
                           ".classList.contains('is-flying')"),
               abs(near[0] - parked[0]) < 8, abs(near[1] - parked[1]) < 8),
              (False, True, True))
        pg.click("#botClose")

        # and never inside the application
        pg.fill('input[name="username"]', "admin")
        pg.fill('input[name="password"]', "rfc@2025")
        pg.click(".gate__go")
        pg.wait_for_url("**/schedule.html", timeout=8000)
        pg.wait_for_timeout(700)
        at = where()
        pg.wait_for_timeout(6300)      # well past the five it would need
        check("inside the application it stays where it was put",
              (where(), pg.evaluate("document.getElementById('bot')"
                                    ".classList.contains('is-flying')")),
              (at, False))
        check("though its cycle still turns there",
              ring() not in ("none", "matrix(1, 0, 0, 1, 0, 0)"), True)

        # ------------------------------------- the shine running over the glass
        def sweep_at(ms):
            return pg.evaluate("""ms => {
                const e = document.querySelector('.mascot--big .mascot__sweep');
                const a = e.getAnimations()[0];
                a.pause(); a.currentTime = ms;
                const m = new DOMMatrix(getComputedStyle(e).transform);
                return m.m41;
            }""", ms)

        check("the big one has a shine of its own, and it runs",
              pg.evaluate("""() => {
                  const e = document.querySelector('.mascot--big .mascot__sweep');
                  const cs = getComputedStyle(e);
                  return [cs.animationName, cs.animationPlayState,
                          e.getAnimations().length];
              }"""), ["reco-sweep", "running", 1])
        start, middle, end = sweep_at(3000), sweep_at(4150), sweep_at(4850)
        check("it waits off the top corner, crosses, and leaves at the bottom",
              (start < -60, -20 < middle < 20, end > 60), (True, True, True))
        check("and it is square to the diagonal, head corner to foot corner",
              " ".join(pg.evaluate(
                  "document.querySelector('.mascot__sweep').parentNode"
                  ".getAttribute('transform')").split()),
              "translate(38 47) rotate(45)")
        check("nothing of it shows off the robot",
              pg.evaluate("document.querySelector('.mascot__glare')"
                          ".getAttribute('clip-path')"), "url(#reco76-shape)")
        check("the little ones beside an answer keep theirs parked",
              pg.evaluate("""() => {
                  const e = document.querySelector('.bot__face .mascot__sweep');
                  if (!e) return 'no small mascot';
                  return [getComputedStyle(e).animationName,
                          e.getAnimations().length];
              }"""), ["none", 0])
        pg.evaluate("""() => {
            const a = document.querySelector('.mascot--big .mascot__sweep')
                        .getAnimations()[0];
            a.currentTime = 4150; a.play();
        }""")
        pg.wait_for_timeout(200)
        pg.screenshot(path=SHOT + r"\reco-shine.png")
        br.close()


print()
print("=" * 62)
if fails:
    print("FAILED %d" % len(fails))
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("all checks passed")
