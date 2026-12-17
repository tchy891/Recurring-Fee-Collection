# -*- coding: utf-8 -*-
"""The home page: the pitch, the door beside it, the demo under them both.

The browser section needs the app on 8780 and Playwright; it is skipped if
either is missing.
"""
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
import web                                                       # noqa: E402
from rfc import auth                                             # noqa: E402

web.app.config["TESTING"] = True
fails = []
# Where the film is asked for. The name has spaces in it, so the page's src is
# the escaped form of it.
FILM = "/" + urllib.parse.quote(web.DEMO_PATH)
SRC = 'src="%s"' % FILM
SHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")


def check(label, got, want):
    ok = got == want
    print(("   [PASS] " if ok else "   [FAIL] ") + label)
    if not ok:
        print("          got  " + repr(got))
        print("          want " + repr(want))
        fails.append(label)


print()
print("== 1. The page a visitor lands on")
with web.app.test_client() as cl:
    page = cl.get("/login.html").get_data(as_text=True)
    check("the sign-in card is on the page itself, where it used to be",
          ('<section class="gate__card">' in page, "Welcome back" in page), (True, True))
    check("nothing is parked in the top right corner any more",
          ('id="loginBtn"' in page, 'gate__bar' in page, 'signSheet' in page),
          (False, False, False))
    check("both tabs are still reachable from it",
          ('href="/login.html">Sign in' in page,
           'href="/signup.html">Create account' in page), (True, True))
    check("the form is still the same form",
          ('name="username"' in page, 'name="password"' in page,
           'class="btn btn--primary gate__go"' in page),
          (True, True, True))
    check("the demo is on the page, played from public/, where a host serves it",
          SRC in page, True)
    check("the frame is the WebView API Console's, down to the class names",
          ('<figure class="gate__demo">' in page,
           'class="gate__video"' in page,
           'class="gate__demo-cap"' in page), (True, True, True))
    check("the options inside it are the browser's own", "controls" in page, True)
    check("and it is named underneath, so nobody has to guess what is playing",
          ("Annual Fee Recurring Engine &mdash; a two-minute tour" in page,
           "Starts muted" in page), (True, False))
    check("a browser that cannot play it is offered the file",
          ('class="gate__demo-fallback"' in page, "Download it instead" in page),
          (True, True))
    check("playing by itself, quietly",
          ("autoplay" in page, "muted" in page, "loop" in page,
           "playsinline" in page),
          (True, True, True, True))

print()
print("   the other ways in draw the same page")
with web.app.test_client() as cl:
    signup = cl.get("/signup.html").get_data(as_text=True)
    check("Create account is the same page with the other tab on",
          ("Create your account" in signup, '<section class="gate__card">' in signup,
           SRC in signup), (True, True, True))
    page = cl.post("/login.html",
                   data={"username": "admin", "password": "nope"}).get_data(as_text=True)
    check("a password that did not work says so on the card",
          ("flash error" in page, '<section class="gate__card">' in page), (True, True))

print()
print("== 2. Signing in still works, exactly as it did")
with web.app.test_client() as cl:
    out = cl.post("/login.html", data={"username": "admin", "password": "rfc@2025"})
    check("the form posts and lands on the schedule",
          (out.status_code, out.headers.get("Location", "").endswith("/schedule.html")),
          (302, True))
    check("and the page behind the login is honoured",
          cl.post("/login.html?next=/engine.html",
                  data={"username": "admin", "password": "rfc@2025"}
                  ).headers.get("Location", "").endswith("/engine.html"), True)

print()
print("   the sample login is printed on the card, and it works")
with web.app.test_client() as cl:
    page = cl.get("/login.html").get_data(as_text=True)
    name, word = auth.guest_login()
    check("the box is there, and says what it is",
          ('class="gate__guest"' in page
           and "Sign in with the demo account" in page), True)
    check("it prints the username and the password",
          (name in page, word in page), (True, True))
    check("and signing in with exactly what it prints lands on the schedule",
          cl.post("/login.html", data={"username": name, "password": word}
                  ).headers.get("Location", "").endswith("/schedule.html"), True)
    check("the create-account tab does not carry it",
          'class="gate__guest"' in cl.get("/signup.html").get_data(as_text=True), False)

print()
print("   on a public URL it is still the one login that works")
os.environ["RFC_PUBLIC"] = "1"
try:
    with web.app.test_client() as cl:
        name, word = auth.guest_login()
        check("the guest gets in", cl.post("/login.html",
              data={"username": name, "password": word}
              ).headers.get("Location", "").endswith("/schedule.html"), True)
        check("and the shipped operator login does not",
              cl.post("/login.html", data={"username": "admin", "password": "rfc@2025"}
                      ).status_code, 200)
finally:
    os.environ.pop("RFC_PUBLIC", None)

print()
print("   and RFC_NO_GUEST takes it off the page altogether")
os.environ["RFC_NO_GUEST"] = "1"
try:
    with web.app.test_client() as cl:
        page = cl.get("/login.html").get_data(as_text=True)
        check("no box, and the password is nowhere on the page",
              ('class="gate__guest"' in page or "reco@123" in page), False)
        check("and the login is refused",
              cl.post("/login.html", data={"username": "reco", "password": "reco@123"}
                      ).status_code, 200)
finally:
    os.environ.pop("RFC_NO_GUEST", None)

print()
print("== 3. The film itself")
check("the file is where the page looks for it", web.demo_video_here(), True)
with web.app.test_client() as cl:
    whole = cl.get(FILM)
    check("it is served as a video", whole.headers.get("Content-Type"), "video/mp4")
    check("and in pieces, so it starts playing instead of downloading first",
          whole.headers.get("Accept-Ranges"), "bytes")
    part = cl.get(FILM, headers={"Range": "bytes=0-2047"})
    check("a range request gets a range back",
          (part.status_code, part.headers.get("Content-Range", "").startswith("bytes 0-2047/")),
          (206, True))
    check("it is not loaded into memory to do it",
          int(part.headers.get("Content-Length", 0)), 2048)

print()
print("   a copy without the film says so instead of breaking")
real, real_old = web.DEMO_VIDEO, web.DEMO_VIDEO_OLD
try:
    web.DEMO_VIDEO = os.path.join(web.ROOT, "no-such-demo.mp4")
    web.DEMO_VIDEO_OLD = (os.path.join(web.ROOT, "no-such-demo-either.mp4"),)
    with web.app.test_client() as cl:
        page = cl.get("/login.html").get_data(as_text=True)
        check("the page still draws", "Collect Recurring Fees" in page, True)
        check("with a note where the player was",
              ("player--none" in page, SRC in page), (True, False))
        check("that says how to give it one",
              ("RFC_DEMO_URL" in page, "public/" + web.DEMO_PATH in page), (True, True))
        check("and the file itself is a plain not-found",
              cl.get(FILM).status_code, 404)
finally:
    web.DEMO_VIDEO, web.DEMO_VIDEO_OLD = real, real_old
check("the real file is back", web.demo_video_here(), True)
check("and it is the one in public/", web.demo_video_file(), web.DEMO_VIDEO)

print()
print("   a host that serves public/ itself still plays it")
# The film is served by the host at /demo.mp4 and is not inside the function
# at all, so asking this filesystem says there is no film. The page must not
# draw the note over something that is playing.
real, real_old = web.DEMO_VIDEO, web.DEMO_VIDEO_OLD
os.environ["RFC_SERVERLESS"] = "1"
try:
    from rfc import runtime as runtime_mod
    runtime_mod.reset_for_tests()
    web.DEMO_VIDEO = os.path.join(web.ROOT, "not-in-the-function.mp4")
    web.DEMO_VIDEO_OLD = (os.path.join(web.ROOT, "nor-here.mp4"),)
    check("the film is nowhere on the function's own disk",
          web.demo_video_here(), False)
    with web.app.test_request_context():
        check("and the page points at where the host serves it from",
              web.demo_video_src(), FILM)
    with web.app.test_client() as cl:
        page = cl.get("/login.html").get_data(as_text=True)
        check("so the player is drawn, not the note",
              (SRC in page, "player--none" in page), (True, False))
finally:
    web.DEMO_VIDEO, web.DEMO_VIDEO_OLD = real, real_old
    os.environ.pop("RFC_SERVERLESS", None)
    runtime_mod.reset_for_tests()
check("and a laptop with no film still says so",
      web.demo_video_here(), True)

print()
print("   and a hosted copy plays it from wherever it was put")
ELSEWHERE = "https://example.blob.vercel-storage.com/demo-film.mp4"
held_url, held_file, held_old = (web.DEMO_VIDEO_URL, web.DEMO_VIDEO,
                                 web.DEMO_VIDEO_OLD)
try:
    web.DEMO_VIDEO_URL = ELSEWHERE
    with web.app.test_request_context():
        check("the address is what the page plays", web.demo_video_src(), ELSEWHERE)
    with web.app.test_client() as cl:
        page = cl.get("/login.html").get_data(as_text=True)
        check("the player points at it, and the frame is the same frame",
              (ELSEWHERE in page, '<figure class="gate__demo">' in page,
               "player--none" in page), (True, True, False))
        check("the copy beside the code is not asked for",
              SRC in page, False)
        check("and the download link follows it too",
              page.count(ELSEWHERE), 2)
        check("the Create account tab plays it as well",
              ELSEWHERE in cl.get("/signup.html").get_data(as_text=True), True)

    # an address given where there is no local file at all - the hosted case
    web.DEMO_VIDEO = os.path.join(web.ROOT, "no-such-demo.mp4")
    with web.app.test_request_context():
        check("an address is enough on its own, with no file to fall back on",
              (web.demo_video_src(), web.demo_video_here()), (ELSEWHERE, False))
    with web.app.test_client() as cl:
        check("so the hosted page still plays rather than apologises",
              "player--none" in cl.get("/login.html").get_data(as_text=True), False)
finally:
    web.DEMO_VIDEO_URL, web.DEMO_VIDEO = held_url, held_file
    web.DEMO_VIDEO_OLD = held_old
with web.app.test_request_context():
    check("and nothing of that is left behind",
          (web.DEMO_VIDEO_URL, web.demo_video_src()), ("", FILM))

print()
print("== 4. In a real browser")
try:
    urllib.request.urlopen("http://127.0.0.1:8780/login.html", timeout=3).read()
    from playwright.sync_api import sync_playwright
except (urllib.error.URLError, OSError, ImportError) as exc:
    print("   [skip]  %r" % (exc,))
else:
    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(viewport={"width": 1440, "height": 900},
                             reduced_motion="reduce")
        pg = ctx.new_page()
        pg.goto("http://127.0.0.1:8780/login.html")
        pg.wait_for_timeout(2600)

        film = pg.evaluate("""() => {
            var v = document.getElementById('demoVideo');
            return {paused: v.paused, muted: v.muted, played: v.currentTime,
                    w: v.videoWidth, h: v.videoHeight};
        }""")
        check("the demo is playing on its own", film["paused"], False)
        check("silently, which is the only way a browser allows it",
              film["muted"], True)
        check("and it is really playing, not a still frame",
              film["played"] > 1.0, True)
        check("the film is the one that was recorded",
              (film["w"], film["h"]), (1920, 1080))
        check("the card is on the page, not over it",
              (pg.is_visible(".gate__card"), pg.locator(".sheet").count()), (True, 0))
        pg.screenshot(path=SHOT + r"\home-playing.png")

        # where everything sits: pitch and card side by side, film under them
        boxes = {name: pg.locator(name).bounding_box()
                 for name in (".gate__pitch", ".gate__card", ".gate__demo",
                              "#demoVideo", ".gate__wrap")}
        pitch, card = boxes[".gate__pitch"], boxes[".gate__card"]
        demo, film, wrap = boxes[".gate__demo"], boxes["#demoVideo"], boxes[".gate__wrap"]
        check("the pitch is on the left and the door back on its right",
              card["x"] > pitch["x"] + pitch["width"] - 4, True)
        check("the film is directly under the pitch, at the same edges",
              (demo["y"] >= pitch["y"] + pitch["height"] - 2,
               abs(demo["x"] - pitch["x"]) < 4,
               abs(demo["width"] - pitch["width"]) < 4), (True, True, True))
        check("and the card stands level with the middle of the two",
              abs((card["y"] + card["height"] / 2)
                  - (pitch["y"] + (demo["y"] + demo["height"] - pitch["y"]) / 2)) < 30,
              True)

        # the height: enough to read, and the whole page still in the window
        vh = pg.viewport_size["height"]
        check("the frame is neither too high nor too low",
              (300 < film["height"] < 460, film["height"] / vh < 0.45),
              (True, True))
        page_h = pg.evaluate("document.documentElement.scrollHeight")
        check("and the whole page fits in the window, caption and all",
              page_h <= vh + 2, True)
        check("and it is drawn at its own shape, 16 by 9",
              abs(film["width"] / film["height"] - 16 / 9) < 0.05, True)

        # the frame, rule for rule against the other console's stylesheet
        frame = pg.evaluate("""() => {
            var v = document.getElementById('demoVideo');
            var s = getComputedStyle(v);
            return {radius: s.borderTopLeftRadius, ratio: s.aspectRatio,
                    border: s.borderTopWidth, shadow: s.boxShadow.indexOf('44px') > 0,
                    display: s.display};
        }""")
        check("the corners, the shape, the rule and the shadow are theirs",
              (frame["radius"], frame["ratio"], frame["border"], frame["shadow"],
               frame["display"]),
              ("14px", "16 / 9", "1px", True, "block"))

        # the options inside it
        check("the controls are the browser's own",
              pg.evaluate("document.getElementById('demoVideo').controls"), True)
        check("which is where full screen comes from",
              pg.evaluate("typeof document.getElementById('demoVideo')"
                          ".requestFullscreen === 'function'"), True)
        check("and the sound, since the film has a track to play",
              pg.evaluate("""() => {
                  var v = document.getElementById('demoVideo');
                  v.muted = false;
                  var off = !v.muted;
                  v.muted = true;
                  return off;
              }"""), True)
        check("nothing of mine is bolted on beside them",
              (pg.locator("#demoSound").count(), pg.locator("#demoBig").count(),
               pg.locator(".player__bar").count()), (0, 0, 0))

        # the name, underneath
        cap = " ".join(pg.inner_text(".gate__demo-cap").split())
        check("the caption is the name of the film and nothing else",
              cap, "Annual Fee Recurring Engine \u2014 a two-minute tour")

        # the taller Create account card does not push anything off the page
        pg.goto("http://127.0.0.1:8780/signup.html")
        pg.wait_for_timeout(900)
        check("the Create account tab fits in the window as well",
              pg.evaluate("document.documentElement.scrollHeight") <= vh + 2, True)
        check("with the film still the same size under the pitch",
              abs(pg.locator("#demoVideo").bounding_box()["height"] - film["height"]) < 2,
              True)
        pg.goto("http://127.0.0.1:8780/login.html")
        pg.wait_for_timeout(900)

        # nothing to press before you can type
        check("the cursor is in the username from the start",
              pg.evaluate("document.activeElement.name"), "username")
        pg.screenshot(path=SHOT + r"\home-signin.png", full_page=True)

        # and it still lets you in
        pg.fill('input[name="username"]', "admin")
        pg.fill('input[name="password"]', "rfc@2025")
        pg.click(".gate__go")
        pg.wait_for_url("**/schedule.html", timeout=8000)
        check("signing in from the card works", pg.url.endswith("/schedule.html"), True)

        # the application behind the login is untouched
        check("no stray sign-in card inside the application",
              pg.locator(".gate__card").count(), 0)
        check("and no demo player in there either",
              pg.locator("#demoVideo").count(), 0)
        br.close()

print()
print("=" * 62)
if fails:
    print("FAILED %d" % len(fails))
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("all checks passed")
