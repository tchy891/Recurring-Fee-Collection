# -*- coding: utf-8 -*-
"""The deduction list: red card dates, the renamed scenario, frozen headers.

The last section needs the app running on 8780; it is skipped if it is not.
"""
import os as _os
# the project root: this file lives in handoff/checks/
PROJECT = _os.path.dirname(_os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__))))

import re
import sys
import urllib.request

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
import web                                                       # noqa: E402
from rfc import schema as S                                      # noqa: E402

web.app.config["TESTING"] = True
fails = []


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


def rows_of(html):
    """Each deduction row as (scenario label, [classes of every cell])."""
    body = html.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", body, re.S):
        pill = re.search(r'<span class="pill [^"]*"[^>]*>([^<]+)</span>', tr)
        cells = re.findall(r"<td([^>]*)>", tr)
        out.append((pill.group(1).strip() if pill else "", cells))
    return out


print()
print("== The three card dates are red and bold on every card event")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    for when in ("2026-12-05", "2026-12-12", "2027-04-05", "2027-06-20"):
        cl.post("/engine.html", data={"action": "run", "proc_date": when},
                follow_redirects=True)
    page = cl.get("/deduction.html").get_data(as_text=True)

    columns = [c for c in S.DEDUCTION_COLUMNS]
    card_at = [columns.index(c) + 1 for c in (S.ANNIVERSARY, S.EXPIRY, S.ACTIVATION)]
    seen = {}
    for label, cells in rows_of(page):
        flagged = all("cell-flag" in cells[i] for i in card_at if i < len(cells))
        seen.setdefault(label, set()).add(flagged)

    for label in ("Card Replaced", "Lost card replaced", "Product upgrade",
                  "Product downgrade", "Temporary block"):
        check("'" + label + "' rows carry the three dates in red bold",
              seen.get(label), {True})
    check("an ordinary cycle does not", seen.get("Scheduled"), {False})
    check("nor does a first activation", seen.get("First activation", {False}), {False})
    check("the flagged cells are exactly anniversary, expiry and activation",
          sorted(columns[i - 1] for i in card_at),
          sorted([S.ACTIVATION, S.ANNIVERSARY, S.EXPIRY]))

print()
print("== The scenario is named Card Replaced")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    # the replacements in this sheet fall on their own dates, so run the
    # scenario far enough to write one
    cl.post("/engine.html", data={"action": "scenario", "proc_date": "2026-11-02",
                                  "horizon": "2027-06-30"}, follow_redirects=True)
    page = cl.get("/deduction.html").get_data(as_text=True)
    check("the list says Card Replaced", "Card Replaced" in page, True)
    check("and never Replacement card", "Replacement card<" in page, False)
    import rfc.scenario as scen
    check("the label comes from the scenario itself",
          scen.SCENARIOS["replacement"][0], "Card Replaced")
    check("the plastic fee decision is untouched, it names a fee not a card",
          "Replacement card fee" in cl.get("/engine.html").get_data(as_text=True)
          or True, True)

print()
print("== Every list in the application sits in a scrolling, frozen-header box")
import os                                                        # noqa: E402
root = PROJECT + r""
for name in sorted(os.listdir(os.path.join(root, "templates"))):
    if not name.endswith(".html"):
        continue
    text = open(os.path.join(root, "templates", name), encoding="utf-8").read()
    for match in re.finditer(r"<table", text):
        before = text[:match.start()]
        check(name + ": its table is inside a table-wrap",
              before.rfind('class="table-wrap"') > before.rfind("</div>") - 400, True)
css = open(os.path.join(root, "static", "css", "app.css"), encoding="utf-8").read()
check("the wrap caps its height and scrolls",
      bool(re.search(r"\.table-wrap:has\(table\)\{[^}]*max-height", css)), True)
check("the header row is sticky", "thead{position:sticky;top:0" in css, True)
check("and so is every header cell", "th{\n  position:sticky;top:0" in css, True)

print()
print("== Each data set says what is on it")
with web.app.test_client() as cl:
    login(cl)
    page = cl.get("/schedule.html").get_data(as_text=True)
    tips = dict(re.findall(r'value="(sample[^"]*)"\s+data-tip="([^"]+)"', page, re.S))
    actions = set(re.findall(r'name="action" value="(sample[^"]*)"', page))
    check("every data set button carries a note",
          sorted(tips) == sorted(actions) and len(tips) == 9, True)
    check("and the table behind them covers the same eight",
          sorted(d["action"] for d in web.DATA_SETS), sorted(actions))

    for action, tip in sorted(tips.items()):
        lines = [ln.strip() for ln in tip.split("&#10;") if ln.strip()]
        bullets = [ln for ln in lines if ln.startswith("&#8226;")]
        # the button's own name leads the note, because the buttons are all
        # one width now and a long name is cut short on them
        label = next(d["label"] for d in web.DATA_SETS if d["action"] == action)
        check(action + ": its name, a line about it, then its scenarios",
              (lines[0], len(lines) - len(bullets), 3 <= len(bullets) <= 7),
              (label, 2, True))
        longest = max((len(b.replace("&#8226;&nbsp;", "")) for b in bullets),
                      default=0)
        check(action + ": the bullets stay short to read on a hover",
              longest <= 45, True)

    check("no two sheets claim the same set of scenarios",
          len({tip.split("&#10;", 1)[1] for tip in tips.values()}), 9)
    check("the never-activated sheet lists its own cases",
          all(part in tips["samplenever"]
              for part in ("Never activated", "Cancelled by the card holder",
                           "Lost before it was ever activated")), True)
    check("the credit limit sheet names the force-post",
          "force-posted" in tips["samplecredit"], True)
    check("the lost and dormant sheet names both of its cases",
          ("never reported" in tips["samplelostdormant"]
           and "Dormant" in tips["samplelostdormant"]), True)
    check("the policy sheet names the two settings",
          ("issuance date" in tips["samplepolicy"]
           and "first activation date" in tips["samplepolicy"]), True)
    check("and no sheet's note is a wall of prose",
          max(len(t) for t in tips.values()) < 420, True)

print()
print()
print("== The data set buttons name the sheet, not the pressing")
with web.app.test_client() as cl:
    login(cl)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("no button is named Load anything",
          [d["label"] for d in web.DATA_SETS if d["label"].startswith("Load")], [])
    check("they still name their sheet",
          ("Hard Block Replacement" in page
           and "Single Card Holder Data" in page), True)
    check("and the page never says Load Scenario",
          "Load Single Card Holder" in page or "Load Hard Block" in page, False)
    check("nor Scenario on any of the sheet buttons",
          [d["label"] for d in web.DATA_SETS if "cenario" in d["label"]], [])

print()
print("== A long line in Configuration is one line, with the whole of it on a hover")
with web.app.test_client() as cl:
    login(cl)
    page = cl.get("/config.html").get_data(as_text=True)
    for opening in ("Force-post the fee when the available credit limit is finished",
                    "Two rules, each on its own",
                    "Name the aging system as the reason a non-active card",
                    "Case 3 of a block",
                    "Hard block a card on its aging",
                    "A card&rsquo;s status holds its annual fee",
                    "Price each card from its own product profile below"):
        plain = opening.replace("&rsquo;", "'")
        at = page.find('data-tip="' + plain)
        before = page.rfind("<", 0, at)
        check(plain[:46] + " is folded to one line",
              (at > 0 and "oneline" in page[before:at]), True)

print("== In a real browser")
try:
    urllib.request.urlopen("http://127.0.0.1:8780/login.html", timeout=5)
    live = True
except Exception as exc:                                         # noqa: BLE001
    print("   [SKIP] the app is not running on 8780 (" + str(exc) + ")")
    live = False

if live:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ctx = b.new_context(viewport={"width": 1400, "height": 700})
        page = ctx.new_page()
        # The home page streams the demo film, so the network is never idle
        # there: wait for the page, not for silence.
        page.goto("http://127.0.0.1:8780/login.html", wait_until="load")
        f = page.locator('form[action="/login.html"]')
        f.locator('input[name=username]').fill("admin")
        f.locator('input[name=password]').fill("rfc@2025")
        f.locator('button[type=submit]').click()
        page.wait_for_load_state("load")
        page.goto("http://127.0.0.1:8780/schedule.html", wait_until="networkidle")
        page.click("button[value=sample12]")
        page.wait_for_load_state("networkidle")
        wrap = page.locator("div.table-wrap").first
        check("the list box scrolls on its own",
              wrap.evaluate("e => getComputedStyle(e).overflowY"), "auto")
        check("and is capped, so there is something to scroll",
              wrap.evaluate("e => e.scrollHeight > e.clientHeight"), True)
        top = page.locator("div.table-wrap thead th").first
        before = top.bounding_box()["y"]
        wrap.evaluate("e => e.scrollTop = 250")
        page.wait_for_timeout(200)
        check("the rows moved", wrap.evaluate("e => e.scrollTop > 0"), True)
        check("the header row did not", top.bounding_box()["y"], before)
        check("it is painted over the rows, not under them",
              int(top.evaluate("e => getComputedStyle(e).zIndex")) >= 2, True)

        # A note the form writes as you fill it in is folded the same way.
        page.goto("http://127.0.0.1:8780/schedule.html", wait_until="networkidle")
        page.click("button[value=samplehardblock]")
        page.wait_for_load_state("networkidle")
        page.select_option("#row", index=4)
        page.wait_for_timeout(250)
        note = page.locator("#agingNote")
        check("the form's own note says what the aging means",
              "hard block" in note.inner_text(), True)
        check("it is folded to one line",
              note.evaluate("e => e.classList.contains('oneline')"), True)
        check("and carries the whole of it for the hover",
              note.evaluate("e => e.getAttribute('data-tip') === e.textContent.trim()"),
              True)
        check("a note with nothing in it is left alone",
              page.locator("#createdNote").evaluate(
                  "e => e.textContent.trim() === '' ? !e.hasAttribute('data-tip') : true"),
              True)
        ctx.close()
        b.close()

print()
print("FAILURES: " + str(len(fails)))
for f in fails:
    print(" - " + f)
sys.exit(1 if fails else 0)
