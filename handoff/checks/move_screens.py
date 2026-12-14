"""Product upgrade and downgrade, through the real screens, on every data set."""
import re
import sys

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


def store_of(cl):
    with cl.session_transaction() as sess:
        sid = sess.get("sid")
    return web.SESSIONS[sid]["store"]


def cfg_of(cl):
    with cl.session_transaction() as sess:
        sid = sess.get("sid")
    return web.SESSIONS[sid]["config"]


def login(cl):
    cl.post("/login.html", data={"username": "admin", "password": "rfc@2025"},
            follow_redirects=True)


SETS = [("Single Card Holder", "sample"), ("Card Lost", "samplelost"),
        ("Mixed 12 Holders", "samplemixed"), ("Multiple Card Holders", "sample12")]

for name, action in SETS:
    print()
    print("== " + name)
    with web.app.test_client() as cl:
        login(cl)
        page = cl.post("/schedule.html", data={"action": action},
                       follow_redirects=True).get_data(as_text=True)
        check("the schedule page offers the move form",
              "Register a product upgrade or downgrade" in page, True)
        check("and shows the two move columns",
              ("Upgraded from" in page and "Upgrade Date" in page), True)

        store, cfg = store_of(cl), cfg_of(cl)
        hits = [i for i, r in enumerate(store.schedule) if r.get(S.UPGRADE_FROM)]
        check("the loaded data set carries both directions", len(hits), 2)
        ways = {cfg.move_kind(store.schedule[i][S.UPGRADE_FROM],
                              store.schedule[i][S.PRODUCT]): i for i in hits}
        check("one up and one down", sorted(ways), ["downgrade", "upgrade"])

    # Each direction is taken in a session of its own: on the single card holder
    # sheets both settle on the same night, so running one would settle both.
    for way, index in sorted(ways.items()):
        with web.app.test_client() as cl:
            login(cl)
            cl.post("/schedule.html", data={"action": action}, follow_redirects=True)
            store = store_of(cl)
            row = store.schedule[index]
            when = web.parse_date(row[S.NEXT_DUE])
            old_product = row[S.UPGRADE_FROM]
            label = "Product " + way
            print("      " + way + ": " + row[S.CARD_HOLDER] + " " + old_product
                  + " -> " + row[S.PRODUCT] + ", due " + row[S.NEXT_DUE])

            eng = cl.get("/engine.html?proc_date=" + when.isoformat()).get_data(as_text=True)
            check(way + ": the engine names it on that night", label in eng, True)
            check(way + ": and says the refund comes first", "refunded first" in eng, True)

            run = cl.post("/engine.html", data={"action": "run",
                                                "proc_date": when.isoformat()},
                          follow_redirects=True).get_data(as_text=True)
            check(way + ": the run reports a deduction", "deduction(s) processed" in run, True)

            store = store_of(cl)
            rec = next((r for r in store.deductions
                        if r.get(S.CARD_HOLDER) == row[S.CARD_HOLDER]
                        and r.get(S.UPGRADE_FROM) == old_product
                        and r.get(S.BANK_FEE)), None)
            check(way + ": the record carries the refund and the fee",
                  (bool(rec and rec.get(S.REFUND)), bool(rec and rec.get(S.BANK_FEE))),
                  (True, True))
            if rec:
                print("      refund " + rec[S.REFUND] + " then fee " + rec[S.BANK_FEE])
                check(way + ": the remark names the direction",
                      ("Product downgraded" if way == "downgrade" else "Product upgraded")
                      in rec[S.REMARKS], True)
                check(way + ": and never the other one",
                      ("Product upgraded" if way == "downgrade" else "Product downgraded")
                      in rec[S.REMARKS], False)
            after = store.schedule[index]
            check(way + ": the schedule moved the due date on a year",
                  web.parse_date(after[S.NEXT_DUE]).year, when.year + 1)
            check(way + ": and the row no longer carries the move",
                  after[S.UPGRADE_FROM], "")

            ded = cl.get("/deduction.html").get_data(as_text=True)
            check(way + ": the deduction list shows the row", label in ded, True)
            check(way + ": with the refund in its own column",
                  "Refund" in ded and (rec or {}).get(S.REFUND, "x") in ded, True)

# The business figures, where each product is priced from its own profile.
print()
print("== The two scenarios at the business figures")
for action, holder, want in [("samplemixed", "C2210045", ("1,250.00", "12,000.00")),
                             ("samplemixed", "C4471920", ("3,000.00", "5,000.00")),
                             ("sample12", "C8353752", ("3,000.00", "5,000.00"))]:
    with web.app.test_client() as cl:
        login(cl)
        cl.post("/schedule.html", data={"action": action}, follow_redirects=True)
        store = store_of(cl)
        index = next(i for i, r in enumerate(store.schedule)
                     if r[S.CARD_HOLDER] == holder)
        when = web.parse_date(store.schedule[index][S.NEXT_DUE])
        cl.post("/engine.html", data={"action": "run", "proc_date": when.isoformat()},
                follow_redirects=True)
        rec = next((r for r in store_of(cl).deductions
                    if r.get(S.CARD_HOLDER) == holder and r.get(S.BANK_FEE)), None)
        check(holder + " on " + when.isoformat() + ": refunded then deducted",
              ((rec or {}).get(S.REFUND), (rec or {}).get(S.BANK_FEE)), want)

# Registering each direction by hand, on the mixed data set.
print()
print("== Registering an upgrade through the form")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    store = store_of(cl)
    # C7725138: Titanium, paid from 8 December 2025, billing day 8.
    index = next(i for i, r in enumerate(store.schedule)
                 if r[S.CARD_HOLDER] == "C7725138")
    page = cl.post("/schedule.html", data={
        "action": "upgrade", "row": str(index), "product": "Signature",
        "requested": "2026-11-20", "anniversary": "2026-12-01",
        "activated": "2026-12-15", "new_expiry": "2031-12-31",
    }, follow_redirects=True).get_data(as_text=True)
    check("the flash calls it an upgrade",
          "Product upgrade recorded for C7725138" in page, True)
    check("and names the refund first", "is refunded first" in page, True)
    store = store_of(cl)
    row = store.schedule[index]
    check("the card now reads Signature", row[S.PRODUCT], "Signature")
    check("against its new anniversary", row[S.ANNIVERSARY], "December 1, 2026")
    check("with the re-issued card's expiry", row[S.EXPIRY], "December 31, 2031")
    check("the next due date is the billing day of that month",
          row[S.NEXT_DUE], "December 8, 2026")
    check("the row carries the product it came from", row[S.UPGRADE_FROM], "Titanium")
    check("and the day the move was asked for", row[S.UPGRADE_DATE],
          "November 20, 2026")
    check("the event is logged against the data set",
          any("product upgraded" in e for e in store.card_events), True)

    cl.get("/refresh", follow_redirects=True)
    check("a refresh keeps the move on the card",
          store_of(cl).schedule[index][S.UPGRADE_FROM], "Titanium")

    cl.post("/engine.html", data={"action": "run", "proc_date": "2026-12-08"},
            follow_redirects=True)
    rec = next((r for r in store_of(cl).deductions
                if r.get(S.CARD_HOLDER) == "C7725138" and r.get(S.BANK_FEE)), None)
    # Titanium 6,000 + 15% VAT = 6,900 paid for 8 Dec 2025 to 7 Dec 2026, so
    # the upgrade on 8 December 2026 leaves nothing unused.
    check("the year paid for had run out, so nothing is refunded",
          (rec or {}).get(S.REFUND), "")
    check("and the Signature fee is charged in full",
          (rec or {}).get(S.BANK_FEE), "12,000.00")

print()
print("== Registering a downgrade through the form")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    store = store_of(cl)
    # C7725138 again, the other way: Titanium (6,000) down to Gold (3,000).
    # Paid from 8 December 2025, so a move settling 8 October 2026 leaves
    # October, November and December unused - 3 of 12 months.
    index = next(i for i, r in enumerate(store.schedule)
                 if r[S.CARD_HOLDER] == "C7725138")
    page = cl.post("/schedule.html", data={
        "action": "upgrade", "row": str(index), "product": "Gold",
        "requested": "2026-09-20", "anniversary": "2026-10-01",
        "activated": "2026-10-15", "new_expiry": "2029-10-31",
    }, follow_redirects=True).get_data(as_text=True)
    check("the flash calls it a downgrade",
          "Product downgrade recorded for C7725138" in page, True)
    check("and never calls it an upgrade", "upgrade recorded" in page, False)
    check("it still states the refund first", "is refunded first" in page, True)
    store = store_of(cl)
    row = store.schedule[index]
    check("the card now reads Gold", row[S.PRODUCT], "Gold")
    check("the next due date is the billing day of the new anniversary month",
          row[S.NEXT_DUE], "October 8, 2026")
    check("the row carries the product it came down from",
          row[S.UPGRADE_FROM], "Titanium")
    check("the event is logged as a downgrade",
          any("product downgraded" in e for e in store.card_events), True)

    page = cl.get("/schedule.html").get_data(as_text=True)
    check("the schedule note calls it a downgrade",
          "carries a product downgrade" in page, True)
    dash = cl.get("/dashboard.html").get_data(as_text=True)
    check("so does the dashboard", "is on a product downgrade" in dash, True)

    eng = cl.post("/engine.html", data={"action": "preview", "proc_date": "2026-10-08",
                                        "horizon": "2026-12-31"},
                  follow_redirects=True).get_data(as_text=True)
    check("the engine previews it as a downgrade", "Product downgrade" in eng, True)
    # Titanium is priced VAT exclusive, so the year cost 6,900 and a month of
    # it is 575: the refund is a share of what actually left the account.
    check("with the refund chip on the record",
          "refunded first" in eng and "1,725.00" in eng, True)

    cl.post("/engine.html", data={"action": "run", "proc_date": "2026-10-08"},
            follow_redirects=True)
    rec = next((r for r in store_of(cl).deductions
                if r.get(S.CARD_HOLDER) == "C7725138" and r.get(S.BANK_FEE)), None)
    # 3 of 12 months of Titanium's 6,000 back, then Gold 3,000 + 15% VAT.
    check("three unused Titanium months come back, then Gold is deducted",
          ((rec or {}).get(S.REFUND), (rec or {}).get(S.BANK_FEE)),
          ("1,725.00", "3,450.00"))

# Every screen that reports money or state must report both directions.
print()
print("== The two moves through the rest of the application")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("the schedule page names the pending upgrade",
          "carries a product upgrade" in page, True)
    check("and the pending downgrade",
          "carries a product downgrade" in page, True)
    dash = cl.get("/dashboard.html").get_data(as_text=True)
    check("the dashboard names both",
          ("is on a product upgrade" in dash and "is on a product downgrade" in dash),
          True)
    eng = cl.get("/engine.html?proc_date=2026-12-05").get_data(as_text=True)
    check("the upgrade's night previews the refund on its record",
          ("Product upgrade" in eng and "refunded first" in eng), True)
    eng = cl.post("/engine.html", data={"action": "preview", "proc_date": "2026-12-12",
                                        "horizon": "2026-12-31"},
                  follow_redirects=True).get_data(as_text=True)
    check("the downgrade's night previews its own",
          ("Product downgrade" in eng and "3,000.00 refunded first" in eng), True)
    check("and the record panel breaks both legs out",
          ("Refunded first" in eng and "Net out of the account" in eng), True)
    check("the flow diagram explains the order for both",
          cl.get("/howitworks.html").get_data(as_text=True).count(
              "product upgrade or downgrade") >= 3, True)
    check("configuration says what the profiles are read for",
          "A <b>product upgrade or downgrade</b>" in
          cl.get("/config.html").get_data(as_text=True), True)

    cl.post("/engine.html", data={"action": "scenario", "proc_date": "2026-12-01",
                                  "horizon": "2026-12-31"}, follow_redirects=True)
    store = store_of(cl)
    check("money collected is net of everything that went back",
          web._total_collected(store),
          round(sum(web._amount(r, S.BANK_FEE) + web._amount(r, S.PLASTIC_FEE)
                    for r in store.deductions) - 4250.0, 2))
    check("and both refunds total on their own",
          web._total_refunded(store), 4250.0)
    ded = cl.get("/deduction.html").get_data(as_text=True)
    check("the deduction page reports them", "Refunded on product moves" in ded, True)
    check("and lists both directions",
          ("Product upgrade" in ded and "Product downgrade" in ded), True)
    check("the downloaded deduction CSV carries the column",
          "Refund/Reversal" in cl.get("/download/deduction.csv").get_data(as_text=True),
          True)
    check("the downloaded schedule CSV carries the move columns",
          "Upgraded from Product" in
          cl.get("/download/schedule.csv").get_data(as_text=True), True)

# The refund belongs to a card holder, so it is named on that record's own
# header and on no other.
print()
print("== The refund chip sits on the record it is paid back on")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    page = cl.post("/engine.html", data={"action": "preview", "proc_date": "2026-12-05",
                                         "horizon": "2026-12-31"},
                   follow_redirects=True).get_data(as_text=True)
    headers = re.findall(r'<p style="margin:0 0 10px">(.*?)</p>', page, re.S)
    carrying = [h for h in headers if "refunded first" in h]
    check("exactly one record header carries a refund chip", len(carrying), 1)
    check("and it is the card holder that moved product",
          "C2210045" in carrying[0], True)
    check("the chip states the amount", "1,250.00" in carrying[0], True)
    check("beside the decision and the scenario it already showed",
          ("Due" in carrying[0] and "Product upgrade" in carrying[0]), True)
    others = [h for h in headers if "C2210045" not in h]
    check("no other record claims it",
          any("refunded first" in h for h in others), False)
    check("the run header does not repeat it",
          "refunded first, this run" in page, False)
    # 12,000 Signature + 1,500 Classic + 200 plastic, less the 1,250 refunded.
    # C7034529's renewed plastic is still in the post, and no longer holds its
    # annual fee up, so that night now carries it too.
    check("but the total to deduct is still net of it",
          "12,450.00" in page, True)

    page = cl.post("/engine.html", data={"action": "preview", "proc_date": "2026-12-12",
                                         "horizon": "2026-12-31"},
                   follow_redirects=True).get_data(as_text=True)
    # By December 12 the upgrade of December 5 is still unsettled, so that
    # night carries both moves - one chip each, on the record each belongs to.
    headers = re.findall(r'<p style="margin:0 0 10px">(.*?)</p>', page, re.S)
    carrying = [h for h in headers if "refunded first" in h]
    check("the downgrade's night carries a chip for each move", len(carrying), 2)
    down = [h for h in carrying if "C4471920" in h]
    check("one of them is the card holder that moved down", len(down), 1)
    check("stating the 3,000 that goes back", "3,000.00" in down[0], True)
    check("beside the Product downgrade pill", "Product downgrade" in down[0], True)
    check("and the other is still the upgrade, named as one",
          all("Product upgrade" in h and "1,250.00" in h
              for h in carrying if "C2210045" in h), True)

# Looking at a date must be possible without charging it.
print()
print("== Looking at the settling date without charging it")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("the schedule note links straight to the upgrade's night",
          'href="/engine.html?proc_date=2026-12-05"' in page, True)
    check("and to the downgrade's",
          'href="/engine.html?proc_date=2026-12-12"' in page, True)
    opened = cl.get("/engine.html").get_data(as_text=True)
    check("so the page offers a button that only looks",
          'value="preview"' in opened, True)
    shown = cl.post("/engine.html", data={"action": "preview",
                                          "proc_date": "2026-12-12",
                                          "horizon": "2026-12-31"},
                    follow_redirects=True).get_data(as_text=True)
    check("pressing it shows the refund before anything is taken",
          ("refunded first" in shown and "Net out of the account" in shown), True)
    check("and takes nothing", store_of(cl).deductions, [])

with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "sample"}, follow_redirects=True)
    v = cl.get("/validation.html").get_data(as_text=True)
    check("the workbook still replays exactly, with the refund among the fields checked",
          ("7 of 7" in v and "Refund/Reversal" in v), True)

print()
print("FAILURES: " + str(len(fails)))
for f in fails:
    print(" - " + f)
sys.exit(1 if fails else 0)
