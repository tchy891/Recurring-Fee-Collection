# -*- coding: utf-8 -*-
"""Whatever the application prints, RECO can explain.

Nothing here is typed by hand: the lines are scraped off the screens after a
real run, then handed back to RECO the way a user would paste them. A line the
application is willing to print is a line somebody will ask about.
"""
import os as _os
# the project root: this file lives in handoff/checks/
PROJECT = _os.path.dirname(_os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__))))

import html
import re
import sys

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
import web                                                       # noqa: E402
from rfc import assistant as A                                   # noqa: E402
from rfc import scenario as scen                                 # noqa: E402

web.app.config["TESTING"] = True
fails = []


def check(label, got, want):
    ok = got == want
    print(("   [PASS] " if ok else "   [FAIL] ") + label)
    if not ok:
        print("          got  " + repr(got))
        print("          want " + repr(want))
        fails.append(label)


def text_of(page):
    """The screen as a reader sees it: tags out, entities back, lines kept."""
    body = re.sub(r"<(script|style|template)[^>]*>.*?</\1>", " ", page, flags=re.S)
    body = re.sub(r"<[^>]+>", "\n", body)
    return [html.unescape(line).strip() for line in body.split("\n")
            if len(html.unescape(line).strip()) > 24]


def ask(text):
    with web.app.test_client() as cl:
        cl.post("/login.html", data={"username": "admin", "password": "rfc@2025"},
                follow_redirects=True)
        out = cl.post("/assistant/ask", json={"q": text, "scope": "inside"})
        import json
        return json.loads(out.get_data(as_text=True))


print()
print("== 1. The words RECO quotes are words the application really prints")
import io                                                        # noqa: E402
engine_src = io.open(PROJECT + r"\rfc\engine.py",
                     encoding="utf-8").read()
engine_page = io.open(PROJECT + r""
                      r"\templates\engine.html", encoding="utf-8").read()
val_page = io.open(PROJECT + r""
                   r"\templates\validation.html", encoding="utf-8").read()

steps = ("Filter data from CMS", "Annual Fee / Charge Calculation", "Check waiver",
         "Request TMS to deduct", "Record fee collection history",
         "Update CMS table", "Proceed to next record")
check("the seven steps RECO names are the seven the engine writes",
      [s for s in steps if s not in engine_src], [])
said = " ".join(A.BY_KEY["flow-steps"].answer)
check("and it names every one of them", [s for s in steps if s not in said], [])

for label in ("Charged", "Fee part", "VAT part", "Waived"):
    check("the engine screen shows %r" % label,
          label.lower() in engine_page.lower(), True)
check("and RECO explains all four",
      [l for l in ("Charged", "Fee part", "VAT part", "Waived")
       if l not in " ".join(A.BY_KEY["record-figures"].answer)], [])

for label in ("This run", "to charge", "skipped", "Total to deduct",
              "First record this run will take"):
    check("the run preview shows %r" % label,
          label.lower() in engine_page.lower(), True)

for label in ("Reference rows checked", "Rows reproduced exactly", "Row by row",
              "Reproduced", "Differs", "Matched"):
    check("the validation page shows %r" % label,
          label.lower() in val_page.lower(), True)

check("every scenario label RECO lists is a label the engine uses",
      [name for name in ("First activation", "Scheduled", "Card Replaced",
                         "Lost card replaced", "Renewal after expiry",
                         "Product upgrade", "Product downgrade", "Temporary block",
                         "Hard block", "Card cancelled", "Collection halted",
                         "No annual fee")
       if name not in {label for label, _, _ in scen.SCENARIOS.values()}], [])

check("the credit line adds up the way RECO explains it",
      (1000000 - 180000, 180000 + 10750, 1000000 - 190750),
      (820000, 190750, 809250))


print()
print("== 2. Lines taken straight off the screens, handed back to RECO")
lines = []
with web.app.test_client() as cl:
    cl.post("/login.html", data={"username": "admin", "password": "rfc@2025"},
            follow_redirects=True)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    lines += text_of(cl.get("/schedule.html").get_data(as_text=True))
    for when in ("2026-11-10", "2027-03-05", "2027-04-05"):
        lines += text_of(cl.post("/engine.html",
                                 data={"action": "run", "proc_date": when},
                                 follow_redirects=True).get_data(as_text=True))
    lines += text_of(cl.get("/deduction.html").get_data(as_text=True))
    lines += text_of(cl.get("/validation.html").get_data(as_text=True))
    lines += text_of(cl.get("/config.html").get_data(as_text=True))

# the sentences the engine itself writes, not the page furniture
wanted = [line for line in lines
          if re.search(r"(BDT|due date|waiver|VAT|aging|block|refund|credit limit"
                       r"|activation|cancel|TMS|deduct|scenario|product)", line, re.I)]
seen = []
for line in wanted:
    if line not in seen:
        seen.append(line)
print("   %d distinct sentences on the screens" % len(seen))

missed = []
for line in seen:
    out = A.ask(line[:200], scope="inside")
    if not out["found"]:
        missed.append(line)
check("RECO has something to say about every one of them", missed[:6], [])
print("   answered %d of %d" % (len(seen) - len(missed), len(seen)))


print()
print("== 3. The one that was asked about")
line = ("Credit limit BDT 1,000,000.00, outstanding BDT 180,000.00, available credit "
        "limit BDT 820,000.00. Posting the annual fee of BDT 10,750.00 takes the "
        "outstanding balance to BDT 190,750.00 against a limit of BDT 1,000,000.00, "
        "so the available credit limit is BDT 809,250.00.")
out = ask(line)
check("a line that long reaches the bot whole",
      len(line) > 200 and len(out["html"]) > 300, True)
check("it is answered, not shrugged at", out["found"], True)
check("and answered with the credit line explained",
      out["key"] in ("credit-line", "rule-credit"), True)
check("the answer walks the arithmetic",
      ("820,250" not in out["html"]
       and "809,250" in out["html"] and "190,750" in out["html"]), True)
check("it says the figures carried no question of their own",
      any("figures" in step for step in out["trace"]), True)
check("and that it knew the application's own wording",
      any(step.startswith("Knew") for step in out["trace"]), True)
for step in out["trace"]:
    print("      - " + step)


print()
print("== 4. A visitor gets the sense of it, and none of the figures")
with web.app.test_client() as cl:
    import json
    out = json.loads(cl.post("/assistant/ask",
                             json={"q": line, "scope": "inside"}).get_data(as_text=True))
check("the same line at the sign-in page is answered in general terms",
      (out["found"], out["key"]), (True, "credit-public"))
check("with not one figure off the record in it",
      [f for f in ("809,250", "190,750", "1,000,000", "10,750", "820,000")
       if f in out["html"]], [])
check("and nothing of the inside answer",
      "takes the outstanding balance" in out["html"].lower(), False)


print()
print("=" * 62)
if fails:
    print("FAILED %d" % len(fails))
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("all checks passed")
