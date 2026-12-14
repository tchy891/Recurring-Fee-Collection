# -*- coding: utf-8 -*-
"""The sample sheets: what the buttons are called, and where they sit.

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
from rfc import assistant as A                                   # noqa: E402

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


print()
print("== 1. What the buttons are called")
labels = [d["label"] for d in web.DATA_SETS]
check("the three renamed ones read as asked",
      [labels[i] for i in (1, 3, 4)],
      ["Report Card Lost", "Hard Block Replacement", "Card Lost and Dormant"])
check("not one of them still says 'Scenario'",
      [l for l in labels if "cenario" in l.lower()], [])
check("nor 'Load', from the round before",
      [l for l in labels if l.lower().startswith("load")], [])
check("all nine are still there, and all different",
      (len(labels), len(set(labels))), (9, 9))
check("the whole list, in the order it is drawn",
      labels,
      ["Single Card Holder Data", "Report Card Lost", "Credit Limit",
       "Hard Block Replacement", "Card Lost and Dormant", "Fee Start Policy",
       "Never Activated", "Mixed 12 Card Holders", "Multiple Card Holder Data"])
check("every one of them still loads a sheet",
      sorted({d["action"] for d in web.DATA_SETS}) == sorted(
          {d["action"] for d in web.DATA_SETS}) and
      all(d["action"].startswith("sample") for d in web.DATA_SETS), True)


print()
print("== 2. Where they sit on the screen")
with web.app.test_client() as cl:
    login(cl)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("there is a Scenario section", 'class="sets"' in page, True)
    check("and it is headed as one",
          re.search(r'class="sets__cap">\s*Scenario\s*<', page) is not None, True)

    block = page.split('class="sets"', 1)[1].split("</div>\n      </div>", 1)[0]
    inside = re.findall(r'value="(sample[a-z0-9]*)"', block)
    check("every sheet button is inside it",
          sorted(inside), sorted(d["action"] for d in web.DATA_SETS))
    check("and nothing else is",
          [v for v in re.findall(r'value="([a-z0-9]+)"', block)
           if not v.startswith("sample")], [])

    after = page.split('class="sets"', 1)[1].split("</div>\n      </div>", 1)[1]
    check("Reset and Download are outside it, acting on what is loaded",
          ('value="reset"' in after, "/download/schedule.csv" in after),
          (True, True))
    check("each button still carries what is on its sheet, for a hover",
          (block.count("tip--wide"), block.count("data-tip=")), (9, 9))


print()
print("== 3. The bot calls them what the buttons call them")
sheets = " ".join(A.BY_KEY["sheets"].answer)
for name in ("Report card lost", "Card lost and dormant", "Hard block replacement",
             "Mixed 12 card holders"):
    check("it names %r" % name, name in sheets, True)
check("and it has dropped the old names",
      [n for n in ("**Card lost**", "**Lost and dormant**", "**Mixed 12 holders**")
       if n in sheets], [])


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
        pg = br.new_page(viewport={"width": 1280, "height": 900})
        pg.goto("http://127.0.0.1:8780/login.html")
        # the card is behind the Log in button on the home page now
        pg.fill('input[name="username"]', "admin")
        pg.fill('input[name="password"]', "rfc@2025")
        pg.click(".gate__go")
        pg.wait_for_url("**/schedule.html", timeout=8000)

        seen = pg.locator(".sets .btn-row .btn").all_inner_texts()
        check("the nine sheets are drawn under the heading",
              [t.strip() for t in seen], [d["label"] for d in web.DATA_SETS])
        check("the heading sits above them",
              pg.locator(".sets__cap").bounding_box()["y"]
              < pg.locator(".sets .btn").first.bounding_box()["y"], True)
        check("and Reset is outside the box",
              pg.locator('.sets button[value="reset"]').count(), 0)

        pg.click('button[value="samplelostdormant"]')
        pg.wait_for_timeout(600)
        check("pressing one still loads its sheet",
              "Lost and Dormant" in pg.inner_text(".panel .hint"), True)
        check("and it is marked as the one that is loaded",
              pg.locator(".sets .btn.is-current").inner_text().strip(),
              "Card Lost and Dormant")
        pg.screenshot(path=SHOT + r"\sets-section.png")
        br.close()


print()
print("=" * 62)
if fails:
    print("FAILED %d" % len(fails))
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("all checks passed")
