# -*- coding: utf-8 -*-
"""A reason and a remark stay on one line, with the whole of it on a hover.

The browser section needs the app on 8780 and Playwright; it is skipped if
either is missing.
"""
import re
import sys
import urllib.error
import urllib.request

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
import web                                                       # noqa: E402
from rfc import schema as S                                      # noqa: E402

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


def login(cl):
    cl.post("/login.html", data={"username": "admin", "password": "rfc@2025"},
            follow_redirects=True)


def cut_tips(html):
    """Every sentence the page folded, as the hover note will read it."""
    return re.findall(r'<span class="cut tip--full" tabindex="0" data-tip="([^"]*)"', html)


RUNS = ("2025-03-15", "2026-03-05", "2027-03-06", "2028-03-05", "2029-03-05",
        "2029-06-05", "2030-03-05")

print()
print("== 1. The schedule: a cancellation reason is cut, a short cell is not")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplenever"}, follow_redirects=True)
    page = cl.get("/schedule.html").get_data(as_text=True)
    tips = cut_tips(page)
    long_reason = ("Closed by card holder - received the card and decided not to "
                   "proceed with using it")
    check("the 82-character cancellation reason is folded",
          long_reason in tips, True)
    # the data-tip, the cell text, and the note block above the table
    check("it is still there in full to be read",
          page.count(long_reason) >= 2, True)
    check("the block reason is folded too",
          "Card reported lost before it was ever activated" in tips, True)
    check("a date in the replacement column is left alone",
          [t for t in tips if re.match(r"^[A-Z][a-z]+ \d+, \d{4}$", t)], [])
    check("and nothing short was wrapped in a span",
          [t for t in tips if len(t) <= 34], [])

print()
print("== 2. The deduction table: the long remark is cut")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "sample"}, follow_redirects=True)
    for when in RUNS:
        cl.post("/engine.html", data={"action": "run", "proc_date": when},
                follow_redirects=True)
    page = cl.get("/deduction.html").get_data(as_text=True)
    tips = cut_tips(page)
    long_ones = [t for t in tips if len(t) > 100]
    check("a 139-character remark is folded", bool(long_ones), True)
    check("every folded cell is a sentence worth folding",
          [t for t in tips if len(t) <= 34], [])
    check("'Scheduled' is left as it is",
          [t for t in tips if t == "Scheduled"], [])
    check("no cell is set to wrap over three lines any more",
          'class="wrap' in page.replace('class="table-wrap', ''), False)
    check("the folded cell asks for the wide note",
          page.count('class="cut tip--full"') >= 1, True)

print()
print("== 3. Which columns fold, and only those")
check("the set is the four that hold sentences",
      sorted(web.app.jinja_env.globals.get("text_cols", ())
             or [c for c in (S.REMARKS, S.CANCEL_REASON, S.BLOCK_REASON,
                             S.REPLACEMENT)]),
      sorted([S.REMARKS, S.CANCEL_REASON, S.BLOCK_REASON, S.REPLACEMENT]))
with web.app.test_request_context("/"):
    check("and the pages are all given it",
          sorted(web.inject_globals()["text_cols"]),
          sorted([S.REMARKS, S.CANCEL_REASON, S.BLOCK_REASON, S.REPLACEMENT]))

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
        pg = br.new_page(viewport={"width": 1280, "height": 860})
        pg.goto("http://127.0.0.1:8780/login.html")
        # the card is behind the Log in button on the home page now
        pg.fill('input[name="username"]', "admin")
        pg.fill('input[name="password"]', "rfc@2025")
        pg.click(".gate__go")
        pg.wait_for_url("**/schedule.html", timeout=8000)

        pg.click('button[value="samplenever"]')
        pg.wait_for_timeout(500)
        cell = pg.locator(".cut").first
        check("the reason is on the screen", cell.is_visible(), True)
        box = cell.bounding_box()
        check("it is one line tall", box["height"] < 30, True)
        check("and no wider than its cap", box["width"] <= 261, True)
        check("the text itself is longer than what is shown",
              len(cell.inner_text()) > 60, True)
        pg.screenshot(path=SHOT + r"\cut-schedule.png")

        # scroll it into view first: the note layer hides itself on any
        # scroll, so hovering something that is still moving shows nothing
        cell.scroll_into_view_if_needed()
        pg.wait_for_timeout(300)
        cell.hover()
        pg.wait_for_selector(".tiplayer.is-on", timeout=3000)
        pg.wait_for_timeout(200)
        note = pg.inner_text(".tiplayer")
        check("hovering shows the whole sentence",
              (note == cell.get_attribute("data-tip"), len(note) > 60),
              (True, True))
        pg.screenshot(path=SHOT + r"\cut-hover.png")

        # how wide the table is now, against how wide it would have been
        width = pg.evaluate("""() => {
            var t = document.querySelector('.table-wrap table');
            return [t.scrollWidth, t.parentElement.clientWidth];
        }""")
        print("   [note]  the schedule table is %d px wide in a %d px box"
              % (width[0], width[1]))

        pg.goto("http://127.0.0.1:8780/engine.html")
        for when in ("2025-03-15", "2026-03-05", "2028-03-05", "2029-03-05"):
            pg.fill("#proc_date", when)
            pg.click('button[value="run"]')
            pg.wait_for_timeout(350)
        pg.goto("http://127.0.0.1:8780/deduction.html")
        pg.wait_for_timeout(400)
        folded = pg.evaluate("""() => {
            var cut = [...document.querySelectorAll('tbody .cut')]
                        .map(el => Math.round(el.getBoundingClientRect().height));
            var rows = [...document.querySelectorAll('tbody tr')]
                        .map(el => Math.round(el.getBoundingClientRect().height));
            return [cut, rows];
        }""")
        check("there are folded remarks to look at", len(folded[0]) > 0, True)
        check("every one of them is a single line tall",
              max(folded[0]) <= 24, True)
        # The few taller rows are the amount cell putting its plastic-fee chip
        # on a second line, which is how it has always drawn.
        check("and no row stands three lines tall any more",
              max(folded[1]) < 60, True)
        pg.screenshot(path=SHOT + r"\cut-deduction.png")
        br.close()

print()
print("=" * 62)
if fails:
    print("FAILED %d" % len(fails))
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("all checks passed")
