# -*- coding: utf-8 -*-
"""What a scenario says about a record: one fact to a line.

A block, the status it put the card in, and what that does to the fee are
three different things, and a reader should be able to take them one at a
time. The browser section needs the app on 8780 and Playwright.
"""
import sys
import urllib.error
import urllib.request
from datetime import date

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
from rfc import schema as S                                      # noqa: E402
from rfc import scenario as scen                                 # noqa: E402
from rfc.config import AGING_GOOD, default_config                # noqa: E402

fails = []
SHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")


def check(label, got, want):
    ok = got == want
    print(("   [PASS] " if ok else "   [FAIL] ") + label)
    if not ok:
        print("          got  " + repr(got))
        print("          want " + repr(want))
        fails.append(label)


def row(**over):
    r = {c: "" for c in S.SCHEDULE_COLUMNS}
    r.update({S.CARD_HOLDER: "C001", S.PRODUCT: "Platinum", S.CARD_STATUS: "Active",
              S.ANNIVERSARY: "March 1, 2025", S.ACTIVATION: "March 15, 2025",
              S.BILLING_DAY: "5"})
    r.update(over)
    return r


print()
print("== 1. A temporary block, read a line at a time")
sc = scen.from_record(row(**{S.BLOCK_REASON: "Suspected suspicious or fraudulent activity",
                             S.CARD_STATUS: "Blocked"}), "halted")
check("the block, the status and what it does to the fee are four lines",
      sc.extras,
      ["Temporary block: Suspected suspicious or fraudulent activity.",
       "Card status: Blocked.",
       "The bank's rule halts the annual fee while the block lasts.",
       "Every year that falls due meanwhile is collected together when the block "
       "is lifted."])

sc = scen.from_record(row(**{S.BLOCK_REASON: "Incorrect PIN entered more than 3 time(s), "
                                             "the configured limit",
                             S.CARD_STATUS: "Suspended"}), "halted")
check("the PIN block reads the same way",
      (sc.extras[0], sc.extras[1], len(sc.extras)),
      ("Temporary block: Incorrect PIN entered more than 3 time(s), the configured "
       "limit.", "Card status: Suspended.", 4))

sc = scen.from_record(row(**{S.BLOCK_REASON: "Card holder requested a temporary block",
                             S.CARD_STATUS: "Suspended"}), "due")
check("and where the fee is not halted, it says so in one line of its own",
      sc.extras[2], "The annual fee is still collected on its due date.")


print()
print("== 2. A card that is off and charged anyway")
for status in ("Suspended / Lost marked", "Terminated"):
    sc = scen.from_record(row(**{S.CARD_STATUS: status}), "due")
    check("%s: the status, the trigger, the rule - three lines" % status,
          sc.extras,
          ["Card status: " + status + ".",
           "The first annual fee is triggered by activation.",
           "Every year after it follows the schedule, so the fee is deducted "
           "whatever the status says."])

sc = scen.from_record(row(**{S.CARD_STATUS: "Suspended / Lost marked",
                             S.ACTIVATION: "November 2, 2026",
                             S.LAST_CHARGED: "March 5, 2026",
                             S.EXPIRY: "November 30, 2029"}), "no charge")
check("a replacement adds its activation and its reason, a line each",
      sc.extras[-2:],
      ["Card activated November 2, 2026.",
       "The paid period still covers that date, so no annual fee."])


print()
print("== 3. A product move")
sc = scen.from_record(row(**{S.UPGRADE_FROM: "Platinum", S.PRODUCT: "Signature",
                             S.NEXT_DUE: "December 5, 2026"}), "due",
                      default_config())
check("the move, the refund and the new fee are three lines",
      sc.extras,
      ["Moving from Platinum to Signature.",
       "The unused months of the Platinum year are refunded at end of day on "
       "December 5, 2026.",
       "The Signature annual fee is deducted after it."])


print()
print("== 4. The hard block, and the word that lifts it")
blocked = row(**{S.CARD_STATUS: "Cancelled", S.CANCELLED_ON: "March 5, 2029",
                 S.CANCEL_REASON: "Hard block, system initiated",
                 S.CANCEL_CHANNEL: "System initiated (aging)",
                 S.AGING_SCORE: "8", S.AGING_STATUS: "Doubtful (D/F)"})
sc = scen.from_record(blocked, "hard block")
check("it is told in lines, not in a paragraph", len(sc.extras) >= 4, True)
check("none of them is a wall of text",
      [line for line in sc.extras if len(line) > 110], [])
check("while the holder is in trouble it says the status has to come back",
      any(("returns to " + AGING_GOOD) in line for line in sc.extras), True)

better = dict(blocked, **{S.AGING_SCORE: "1", S.AGING_STATUS: AGING_GOOD})
sc = scen.from_record(better, "hard block")
check("and once it has, it says the replacement is owed now",
      any(("is " + AGING_GOOD + " again") in line for line in sc.extras), True)
check("the old word for it is gone",
      [line for line in sc.extras if "Good" in line and "Unclassified" not in line], [])


print()
print("== 5. Every line is a line, in all of them")
seen = []
for maker, arg in ((scen.from_record, "halted"), (scen.from_record, "due"),
                   (scen.from_record, "no charge")):
    for extra in (row(**{S.BLOCK_REASON: "Card holder requested a temporary block",
                         S.CARD_STATUS: "Suspended"}),
                  row(**{S.CARD_STATUS: "Terminated"}),
                  row(**{S.UPGRADE_FROM: "Platinum", S.PRODUCT: "Signature",
                         S.NEXT_DUE: "December 5, 2026"})):
        seen += maker(extra, arg, default_config()).extras
check("each one ends in a full stop",
      [line for line in seen if not line.endswith(".")], [])
check("and none of them runs past two sentences",
      [line for line in seen if line.count(". ") > 1], [])


print()
print("== 6. On the screen")
try:
    urllib.request.urlopen("http://127.0.0.1:8780/login.html", timeout=3).read()
    from playwright.sync_api import sync_playwright
except (urllib.error.URLError, OSError, ImportError) as exc:
    print("   [skip]  %r" % (exc,))
else:
    with sync_playwright() as p:
        br = p.chromium.launch()
        ctx = br.new_context(viewport={"width": 1280, "height": 900},
                             reduced_motion="reduce")
        pg = ctx.new_page()
        pg.goto("http://127.0.0.1:8780/login.html")
        # the card is behind the Log in button on the home page now
        pg.fill('input[name="username"]', "admin")
        pg.fill('input[name="password"]', "rfc@2025")
        pg.click(".gate__go")
        pg.wait_for_url("**/schedule.html", timeout=8000)
        pg.click('button[value="samplemixed"]')
        pg.wait_for_timeout(1200)
        pg.goto("http://127.0.0.1:8780/engine.html")
        pg.wait_for_timeout(700)
        pg.fill("#proc_date", "2027-04-05")
        pg.click('button[value="run"]')
        pg.wait_for_timeout(1500)

        notes = pg.locator(".scnote")
        check("the records carry their notes", notes.count() > 0, True)
        lines = pg.evaluate("""() => {
            var box = document.querySelector('.scnote');
            return box ? [...box.querySelectorAll('p')].map(p => p.innerText.trim())
                       : [];
        }""")
        print("   first note on screen:")
        for line in lines:
            print("      - " + line)
        check("it is drawn as separate lines, not one paragraph",
              len(lines) >= 2, True)
        check("and each line is its own short sentence",
              [line for line in lines if len(line) > 115], [])
        pg.screenshot(path=SHOT + r"\scenario-lines.png")
        br.close()


print()
print("=" * 62)
if fails:
    print("FAILED %d" % len(fails))
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("all checks passed")
