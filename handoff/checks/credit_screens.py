# -*- coding: utf-8 -*-
"""The exhausted credit limit, through the real screens, on every data set."""
import re
import sys

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
import web                                                       # noqa: E402
from rfc import engine as eng                                    # noqa: E402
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


def sid_of(cl):
    with cl.session_transaction() as sess:
        return sess.get("sid")


def store_of(cl):
    return web.SESSIONS[sid_of(cl)]["store"]


def cfg_of(cl):
    return web.SESSIONS[sid_of(cl)]["config"]


def login(cl):
    cl.post("/login.html", data={"username": "admin", "password": "rfc@2025"},
            follow_redirects=True)


SETS = [("Single Card Holder", "sample", "C001"),
        ("Card Lost", "samplelost", "C001"),
        ("Mixed 12 Holders", "samplemixed", "C4471920"),
        ("Multiple Card Holders", "sample12", "C3907499")]

for name, action, holder in SETS:
    print()
    print("== " + name)
    with web.app.test_client() as cl:
        login(cl)
        page = cl.post("/schedule.html", data={"action": action},
                       follow_redirects=True).get_data(as_text=True)
        check("the schedule page carries both credit columns",
              ("Credit Limit" in page and "Outstanding" in page), True)
        check("and warns that the line will not cover the next fee",
              "has no credit limit left" in page, True)
        check("naming the card", holder in page, True)
        check("and what force-posting will do",
              "is <b>force-posted</b>" in page, True)

        store = store_of(cl)
        index = next(i for i, r in enumerate(store.schedule)
                     if r[S.CARD_HOLDER] == holder
                     and eng.money_value(r.get(S.CREDIT_LIMIT)) is not None
                     and eng.money_value(r.get(S.CREDIT_LIMIT))
                     == eng.money_value(r.get(S.OUTSTANDING)))
        row = store.schedule[index]
        when = web.parse_date(row[S.NEXT_DUE])
        print("      " + holder + " limit " + row[S.CREDIT_LIMIT] + ", outstanding "
              + row[S.OUTSTANDING] + ", due " + row[S.NEXT_DUE])

        eng_page = cl.post("/engine.html",
                           data={"action": "preview", "proc_date": when.isoformat(),
                                 "horizon": when.isoformat()},
                           follow_redirects=True).get_data(as_text=True)
        # a single card holder sheet has several panels for the same card, so
        # the chip is looked for on the record headers themselves
        headers = re.findall(r'<p style="margin:0 0 10px">(.*?)</p>', eng_page, re.S)
        chipped = [h for h in headers if "Force-posted" in h]
        check(holder + ": a record carries a force-posted chip", len(chipped), 1)
        check(holder + ": on that card holder's own record",
              holder in chipped[0] if chipped else False, True)
        check(holder + ": the trail says there is no available credit limit",
              "no available credit limit" in eng_page, True)
        check(holder + ": and shows the line after the posting",
              "Available credit limit" in eng_page, True)

        cl.post("/engine.html", data={"action": "run", "proc_date": when.isoformat()},
                follow_redirects=True)
        store = store_of(cl)
        rec = next((r for r in store.deductions
                    if r.get(S.CARD_HOLDER) == holder and r.get(S.BANK_FEE)
                    and eng.money_value(r.get(S.CREDIT_LIMIT)) is not None), None)
        check(holder + ": the fee was charged all the same",
              bool(rec and rec.get(S.BANK_FEE)), True)
        check(holder + ": the available credit limit went negative",
              (rec or {}).get(S.AVAILABLE, "").startswith("-"), True)
        check(holder + ": by exactly the amount the account is over by",
              round(eng.money_value(rec[S.OUTSTANDING])
                    - eng.money_value(rec[S.CREDIT_LIMIT]), 2),
              round(-eng.money_value(rec[S.AVAILABLE]), 2))
        check(holder + ": the card carries the new balance",
              store.schedule[index][S.OUTSTANDING], rec[S.OUTSTANDING])
        ded = cl.get("/deduction.html").get_data(as_text=True)
        check(holder + ": the deduction list reads it in red",
              "cell-over" in ded, True)
        check(holder + ": and says CR in its own words",
              "BDT CR" in ded, True)

# What the screens do when the bank declines instead of force-posting.
print()
print("== The other rule: decline rather than force-post")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "sample12"}, follow_redirects=True)
    page = cl.get("/config.html").get_data(as_text=True)
    check("configuration offers the switch",
          ('name="force_post_over_limit"' in page
           and "Force-post the fee when the available credit" in page), True)
    check("and it is on by default", cfg_of(cl).fee.force_post_over_limit, True)
    cl.post("/config.html", data={"use_catalogue": "on"}, follow_redirects=True)
    check("unticking it saves", cfg_of(cl).fee.force_post_over_limit, False)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("the note now says the charge is declined",
          "declines rather than force-posts" in page, True)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2026-11-05"},
            follow_redirects=True)
    store = store_of(cl)
    rec = next((r for r in store.deductions if r.get(S.CARD_HOLDER) == "C3907499"), None)
    check("nothing was collected",
          ((rec or {}).get(S.BANK_FEE), (rec or {}).get(S.FEE_STATUS)), ("", "Failed"))
    index = next(i for i, r in enumerate(store.schedule)
                 if r[S.CARD_HOLDER] == "C3907499")
    check("the due date stayed where it was",
          store.schedule[index][S.NEXT_DUE], "November 5, 2026")
    check("and the balance is untouched",
          store.schedule[index][S.OUTSTANDING], "500,000.00")

# The columns travel with the sheet.
print()
print("== The credit line travels with the sheet")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    csv_text = cl.get("/download/schedule.csv").get_data(as_text=True)
    check("the downloaded schedule carries both columns",
          ("Total Credit Limit" in csv_text and "Purchase Outstanding" in csv_text), True)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2026-12-12"},
            follow_redirects=True)
    ded_csv = cl.get("/download/deduction.csv").get_data(as_text=True)
    check("and the deduction CSV carries the available credit limit",
          "Available Credit Limit" in ded_csv, True)
    check("with the negative figure in it", re.search(r"-[\d,]+\.\d\d", ded_csv) is not None,
          True)
    import io as _io
    cl.post("/schedule.html", data={"action": "sample"}, follow_redirects=True)
    cl.post("/schedule.html", data={
        "action": "upload",
        "file": (_io.BytesIO(csv_text.encode("utf-8")), "mixed.csv")},
        follow_redirects=True, content_type="multipart/form-data")
    back = [r for r in store_of(cl).schedule if r.get(S.CREDIT_LIMIT)]
    check("an uploaded sheet brings its credit lines back", len(back), 12)

# The sheet that holds this scenario and nothing else.
print()
print("== The Credit Limit data set: one card, one calculation")
with web.app.test_client() as cl:
    login(cl)
    page = cl.post("/schedule.html", data={"action": "samplecredit"},
                   follow_redirects=True).get_data(as_text=True)
    store, cfg = store_of(cl), cfg_of(cl)
    check("it loads one card holder, one row", len(store.schedule), 1)
    check("priced flat, with no VAT and no waiver",
          (cfg.use_catalogue, cfg.fee.vat_enabled, cfg.product.waiver_enabled),
          (False, False, False))
    row = store.schedule[0]
    check("the card is the scenario's own",
          (row[S.CARD_HOLDER], row[S.PRODUCT], row[S.CARD_STATUS]),
          ("C001", "Platinum", "Active"))
    check("with the credit line fully drawn",
          (row[S.CREDIT_LIMIT], row[S.OUTSTANDING]), ("500,000.00", "500,000.00"))
    check("and the fee falling due on the business's date",
          row[S.NEXT_DUE], "March 5, 2027")
    check("nothing else is on the row: no move, no block, no replacement",
          (row[S.UPGRADE_FROM], row[S.UPGRADE_DATE], row[S.BLOCK_REASON],
           row[S.REPLACEMENT]), ("", "", "", ""))
    check("the sheet carries the business's own three steps",
          len([n for n in store.schedule_notes if "force-post" in n.lower()]) >= 2, True)
    check("the page warns the line will not cover it",
          "has no credit limit left" in page, True)

    eng_page = cl.post("/engine.html", data={"action": "preview",
                                             "proc_date": "2027-03-05",
                                             "horizon": "2027-03-05"},
                       follow_redirects=True).get_data(as_text=True)
    check("the run would take exactly one record",
          eng_page.count('<p style="margin:0 0 10px">'), 1)
    check("force-posted, with the figure on the chip",
          ("Force-posted" in eng_page and "-5,000.00" in eng_page), True)

    cl.post("/engine.html", data={"action": "run", "proc_date": "2027-03-05"},
            follow_redirects=True)
    store = store_of(cl)
    check("one deduction, and only one", len(store.deductions), 1)
    rec = store.deductions[0]
    check("before: limit 500,000.00 and outstanding 500,000.00, so nothing available",
          (row[S.CREDIT_LIMIT], row[S.OUTSTANDING],
           eng.credit_state(row, 5000.0, cfg)["available"]),
          ("500,000.00", "500,000.00", 0.0))
    check("the annual fee of 5,000.00 is charged all the same",
          (rec[S.BANK_FEE], rec[S.FEE_STATUS]), ("5,000.00", "Success"))
    check("after: the outstanding balance is 505,000.00",
          rec[S.OUTSTANDING], "505,000.00")
    check("and the available credit limit is -5,000.00",
          rec[S.AVAILABLE], "-5,000.00")
    check("which is BDT CR 5,000.00 in the record's own words",
          "BDT CR 5,000.00" in rec[S.REMARKS], True)
    check("the card now carries the balance and the next year's date",
          (store.schedule[0][S.OUTSTANDING], store.schedule[0][S.NEXT_DUE]),
          ("505,000.00", "March 5, 2028"))
    check("the money collected is the fee itself",
          web._total_collected(store), 5000.0)

    # every screen takes the one-row sheet in its stride
    for path in ("/dashboard.html", "/schedule.html", "/engine.html",
                 "/deduction.html", "/validation.html", "/howitworks.html",
                 "/config.html", "/download/schedule.csv", "/download/deduction.csv"):
        check("the sheet works on " + path, cl.get(path).status_code, 200)
    ded = cl.get("/deduction.html").get_data(as_text=True)
    check("the deduction list reads the negative in red", "cell-over" in ded, True)

print()
print("FAILURES: " + str(len(fails)))
for f in fails:
    print(" - " + f)
sys.exit(1 if fails else 0)
