# -*- coding: utf-8 -*-
"""Where the thread stops when an answer arrives.

An answer is for reading: the thread should stop with the top of it in view,
and the follow-up questions should be below, for whoever scrolls down to them.
"""
import sys
import urllib.error
import urllib.request

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

fails = []
SHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")


def check(label, got, want):
    ok = got == want
    print(("   [PASS] " if ok else "   [FAIL] ") + label)
    if not ok:
        print("          got  " + repr(got))
        print("          want " + repr(want))
        fails.append(label)


print()
print("== Reading an answer")
try:
    urllib.request.urlopen("http://127.0.0.1:8780/login.html", timeout=3).read()
    from playwright.sync_api import sync_playwright
except (urllib.error.URLError, OSError, ImportError) as exc:
    print("   [skip]  %r" % (exc,))
else:
    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(viewport={"width": 1280, "height": 860},
                             reduced_motion="reduce")
        pg = ctx.new_page()
        pg.goto("http://127.0.0.1:8780/login.html")
        # the card is behind the Log in button on the home page now
        pg.fill('input[name="username"]', "admin")
        pg.fill('input[name="password"]', "rfc@2025")
        pg.click(".gate__go")
        pg.wait_for_url("**/schedule.html", timeout=8000)
        pg.wait_for_timeout(400)
        pg.locator("#botDock").click(force=True)
        pg.wait_for_selector(".bot__turn--bot", timeout=5000)
        pg.wait_for_timeout(500)

        def view():
            """What is where, in the scrolling thread, right now."""
            return pg.evaluate("""() => {
                var log = document.getElementById('botLog');
                var box = log.getBoundingClientRect();
                var turns = [...log.querySelectorAll('.bot__turn--bot')];
                var answer = turns[turns.length - 1];
                var groups = [...log.querySelectorAll('.bot__chips')];
                var chips = groups[groups.length - 1];
                var me = [...log.querySelectorAll('.bot__turn--me')].pop();
                var where = el => el ? Math.round(
                    el.getBoundingClientRect().top - box.top) : null;
                return {
                    asked: where(me),
                    answerTop: where(answer),
                    answerBottom: answer ? Math.round(
                        answer.getBoundingClientRect().bottom - box.top) : null,
                    chipsTop: where(chips),
                    height: Math.round(box.height),
                    scrollTop: Math.round(log.scrollTop),
                    scrollMax: Math.round(log.scrollHeight - log.clientHeight)
                };
            }""")

        # a long answer, so there is more of it than fits
        pg.fill("#botInput", "how do I test the hard block")
        pg.press("#botInput", "Enter")
        pg.wait_for_timeout(1400)
        at = view()
        print("   " + repr(at))

        check("the question you asked is at the top of the window",
              0 <= at["asked"] <= 30, True)
        check("the answer starts just under it, in view",
              0 < at["answerTop"] < at["height"], True)
        check("it is a long answer: the end of it is below the fold",
              at["answerBottom"] > at["height"], True)
        check("so the follow-up questions are below the fold too",
              at["chipsTop"] > at["height"], True)
        check("and the thread is not parked at the end",
              at["scrollTop"] < at["scrollMax"] - 40, True)
        pg.screenshot(path=SHOT + r"\reading-top.png")

        # the reader scrolls down: the questions are waiting at the end
        pg.evaluate("""() => {
            var log = document.getElementById('botLog');
            log.scrollTop = log.scrollHeight;
        }""")
        pg.wait_for_timeout(300)
        end = view()
        check("scrolling down reaches them",
              0 < end["chipsTop"] <= end["height"], True)
        pg.screenshot(path=SHOT + r"\reading-end.png")

        # a short answer still reads from its start
        pg.fill("#botInput", "what is the billing cycle day")
        pg.press("#botInput", "Enter")
        pg.wait_for_timeout(1400)
        short = view()
        check("a shorter answer starts at the top as well",
              0 <= short["asked"] <= 30, True)

        # pressing a suggested question does the same
        pg.locator(".bot__chip").last.click()
        pg.wait_for_timeout(1400)
        chipped = view()
        check("and so does pressing one of the suggestions",
              0 <= chipped["asked"] <= 30, True)

        # coming back to the thread
        pg.goto("http://127.0.0.1:8780/engine.html")
        pg.wait_for_timeout(900)
        back = view()
        check("coming back to a thread shows the last answer from its start",
              0 <= back["answerTop"] <= 40, True)
        br.close()

print()
print("=" * 62)
if fails:
    print("FAILED %d" % len(fails))
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("all checks passed")
