# -*- coding: utf-8 -*-
"""Three small things: the mascot follows the accent, messages copy, the
menu folds away.

The browser section needs the app on 8780 and Playwright; it is skipped if
either is missing.
"""
import sys
import urllib.error
import urllib.request

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
import web                                                       # noqa: E402
from rfc import appearance as A                                  # noqa: E402

web.app.config["TESTING"] = True
fails = []
SHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")


def check(label, got, want):
    ok = got == want
    print(("   [PASS] " if ok else "   [FAIL] ") + label)
    if not ok:
        print("          got  " + repr(got))
        print("          want " + repr(want))
        fails.append(label)


def apart(a, b):
    gap = abs(a - b) % 1.0
    return min(gap, 1.0 - gap)


print()
print("== 1. The mascot takes its colour from the accent, and turns away from it")
for accent, name, _ in A.ACCENT_PRESETS:
    hue = A.mascot_hue(accent)
    skin = A._from_hsl(hue, *A.SKIN_LIGHT)
    off = apart(hue, A._hsl(accent)[0]) * 360
    gold = apart(hue, A.GOLD_HUE) * 360
    sat, light = A._hsl(skin)[1], A._hsl(skin)[2]
    # far enough to be a different colour, near enough not to vibrate, and
    # strong enough to see without being neon
    ok = (65 <= off <= 115 and gold >= 60
          and 0.45 < sat < 0.72 and 0.40 < light < 0.56)
    print(("   [PASS] " if ok else "   [FAIL] ")
          + "%-10s accent %s -> %s  (%3.0f deg off the accent, %3.0f off gold)"
          % (name, accent, skin, off, gold))
    if not ok:
        fails.append("mascot colour for " + name)

check("a grey accent still gets a colour, not a grey mascot",
      A._hsl(A._from_hsl(A.mascot_hue("#334155"), *A.SKIN_LIGHT))[1] > 0.5, True)
check("and the dark theme's is a shade lighter, not brighter",
      (A.SKIN_DARK[0] < A.SKIN_LIGHT[0], A.SKIN_DARK[1] > A.SKIN_LIGHT[1]),
      (True, True))
check("two different accents do not give the same mascot",
      len({round(A.mascot_hue(a) * 360) for a, _, _ in A.ACCENT_PRESETS}) >= 5, True)

print()
print("   and the colours reach the page")
for accent, name, _ in A.ACCENT_PRESETS[:3]:
    css = A.css({"accent": accent})
    light = css.split(':root[data-theme="dark"]')[0]
    dark = css.split(':root[data-theme="dark"]')[1]
    check("%-10s writes a skin, a ring and a glow for both themes" % name,
          ([t in light for t in ("--reco-skin:", "--reco-ring:", "--reco-glow:")],
           [t in dark for t in ("--reco-skin:", "--reco-ring:", "--reco-glow:")]),
          ([True] * 3, [True] * 3))
check("the ring keeps the accent, so it still belongs to the application",
      "--reco-ring:#B91C5C;" in A.css({"accent": "#B91C5C"}), True)


print()
print("== 2. What the page carries")
with web.app.test_client() as cl:
    cl.post("/login.html", data={"username": "admin", "password": "rfc@2025"},
            follow_redirects=True)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("the menu has a button to fold it away", 'id="navBtn"' in page, True)
    check("which says what it controls",
          'aria-controls="sidebar"' in page and 'id="sidebar"' in page, True)
    check("and the fold is applied before the first paint",
          'localStorage.getItem("rfcNav")' in page, True)
    check("the panel can copy a message and the thread",
          ('bot__copy' in page, 'id="botCopyAll"' in page), (True, True))
    gate = cl.get("/login.html").get_data(as_text=True)
    check("the sign-in page has no menu to fold", 'id="navBtn"' in gate, False)
    check("but it can still copy", 'id="botCopyAll"' in gate, True)


print()
print("== 3. In a real browser")
try:
    urllib.request.urlopen("http://127.0.0.1:8780/login.html", timeout=3).read()
    from playwright.sync_api import sync_playwright
except (urllib.error.URLError, OSError, ImportError) as exc:
    print("   [skip]  %r" % (exc,))
else:
    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(viewport={"width": 1280, "height": 860},
                             permissions=["clipboard-read", "clipboard-write"])
        pg = ctx.new_page()
        pg.goto("http://127.0.0.1:8780/login.html")
        # the card is behind the Log in button on the home page now
        pg.fill('input[name="username"]', "admin")
        pg.fill('input[name="password"]', "rfc@2025")
        pg.click(".gate__go")
        pg.wait_for_url("**/schedule.html", timeout=8000)
        pg.wait_for_timeout(500)

        # ---------------------------------------------------- the menu
        def menu_width():
            return pg.locator(".sidebar").bounding_box()["width"]

        def settle(want_open):
            # the fold is an animation on a page with a long table on it:
            # let it finish rather than catching it part way
            for _ in range(24):
                pg.wait_for_timeout(150)
                now = menu_width()
                if (now > 200) if want_open else (now < 2):
                    return now
            return menu_width()

        wide = menu_width()
        content = pg.locator(".content").bounding_box()["width"]
        pg.click("#navBtn")
        tight = settle(False)
        check("the menu folds away", (wide > 200, tight < 2), (True, True))
        check("and the content takes the room",
              pg.locator(".content").bounding_box()["width"] > content + 200, True)
        check("the button says what it will do now",
              pg.get_attribute("#navBtn", "title"), "Show the menu")
        pg.screenshot(path=SHOT + r"\nav-closed.png")

        pg.reload()
        pg.wait_for_timeout(600)
        check("it is still folded on the next page", menu_width() < 2, True)
        pg.click("#navBtn")
        check("and it comes back", settle(True) > 200, True)
        check("with the button offering to hide it again",
              pg.get_attribute("#navBtn", "title"), "Hide the menu")

        # ------------------------------------------------- the copying
        pg.locator("#botDock").click(force=True)
        pg.wait_for_selector(".bot__turn--bot", timeout=5000)
        pg.wait_for_timeout(500)
        pg.locator(".bot__chip").first.click()
        pg.wait_for_timeout(1000)

        last = pg.locator(".bot__turn--bot").last
        answer = last.locator(".bot__bubble").inner_text()

        def same(a, b):
            # the clipboard hands text back with Windows line endings
            return a.replace("\r\n", "\n").strip() == b.replace("\r\n", "\n").strip()
        check("every turn carries a copy button",
              pg.locator(".bot__turn .bot__copy").count()
              >= pg.locator(".bot__turn").count(), True)
        # hover what is actually on the screen: the thread may have scrolled
        # when the follow-up questions arrived
        last.scroll_into_view_if_needed()
        pg.wait_for_timeout(200)

        # Read it on the greeting, which the pointer has never been near: the
        # answer we just pressed for still has the mouse sitting over it.
        quiet = pg.locator(".bot__turn--bot").first

        def fade():
            return float(quiet.locator(".bot__copy").evaluate(
                "el => getComputedStyle(el).opacity"))

        pg.mouse.move(12, 12)
        pg.wait_for_timeout(350)
        resting = fade()
        check("an answer's copy button is there without being hunted for",
              0.3 < resting < 1, True)
        quiet.locator(".bot__bubble").hover()
        lifted = resting
        for _ in range(12):
            pg.wait_for_timeout(120)
            lifted = fade()
            if lifted > 0.99:
                break
        check("and it comes up full when the turn is hovered",
              lifted > resting, True)
        last.locator(".bot__copy").click()
        pg.wait_for_timeout(400)
        copied = pg.evaluate("navigator.clipboard.readText()")
        check("and the answer lands on the clipboard, in full",
              (same(copied, answer), len(copied) > 80), (True, True))
        check("the button says it took it",
              last.locator(".bot__copy").get_attribute("title"), "Copied")
        pg.screenshot(path=SHOT + r"\copy-buttons.png")

        pg.click("#botCopyAll")
        pg.wait_for_timeout(400)
        thread = pg.evaluate("navigator.clipboard.readText()")
        check("the whole thread copies with who said what",
              ("RECO:" in thread, "You:" in thread, len(thread) > len(copied)),
              (True, True, True))
        check("and the footer button says so",
              pg.inner_text("#botCopyAll"), "Copied")

        # --------------------------------- the mascot against the theme
        def skin():
            return pg.evaluate("getComputedStyle(document.querySelector("
                               "'#botDock .mascot__body')).fill")

        was = skin()
        pg.goto("http://127.0.0.1:8780/appearance.html")
        pg.wait_for_timeout(600)
        pg.evaluate("""() => {
            var swatch = [...document.querySelectorAll('input[name=accent]')]
                .find(i => i.value.toUpperCase() === '#B91C5C');
            swatch.checked = true;
            swatch.form.submit();
        }""")
        pg.wait_for_timeout(1200)
        rose = skin()
        check("changing the accent changes the mascot with it",
              (rose != was, rose != "none"), (True, True))
        pg.screenshot(path=SHOT + r"\mascot-rose-theme.png")

        pg.evaluate("""() => {
            var swatch = [...document.querySelectorAll('input[name=accent]')]
                .find(i => i.value.toUpperCase() === '#5B3F94');
            swatch.checked = true;
            swatch.form.submit();
        }""")
        pg.wait_for_timeout(1200)
        check("and putting the accent back puts the mascot back", skin(), was)
        br.close()


print()
print("=" * 62)
if fails:
    print("FAILED %d" % len(fails))
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("all checks passed")
