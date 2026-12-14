# -*- coding: utf-8 -*-
"""The temporary block, through the real screens, on every data set."""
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


SETS = [("Single Card Holder", "sample"), ("Card Lost", "samplelost"),
        ("Mixed 12 Holders", "samplemixed"), ("Multiple Card Holders", "sample12")]

for name, action in SETS:
    print()
    print("== " + name)
    with web.app.test_client() as cl:
        login(cl)
        page = cl.post("/schedule.html", data={"action": action},
                       follow_redirects=True).get_data(as_text=True)
        check("the schedule page carries the block column", "Block Reason" in page, True)
        check("and names the card that is on one",
              "is on a temporary block" in page, True)
        check("the status form offers a reason for action",
              ('name="block_reason"' in page and "Reason for action" in page), True)
        check("with all three cases in it",
              (eng.BLOCK_HOLDER_REQUEST in page, eng.BLOCK_SUSPECTED_FRAUD in page,
               "Incorrect PIN entered more than 3 time(s)" in page), (True, True, True))

        store = store_of(cl)
        hits = [i for i, r in enumerate(store.schedule) if eng.is_temporarily_blocked(r)]
        check("the data set carries at least one block", len(hits) >= 1, True)

    for index in hits:
        with web.app.test_client() as cl:
            login(cl)
            cl.post("/schedule.html", data={"action": action}, follow_redirects=True)
            store = store_of(cl)
            row = store.schedule[index]
            holder, reason = row[S.CARD_HOLDER], row[S.BLOCK_REASON]
            when = web.parse_date(row[S.NEXT_DUE])
            print("      " + holder + " " + row[S.CARD_STATUS] + ", due "
                  + row[S.NEXT_DUE] + " - " + reason[:40])

            eng_page = cl.post("/engine.html",
                               data={"action": "preview", "proc_date": when.isoformat(),
                                     "horizon": when.isoformat()},
                               follow_redirects=True).get_data(as_text=True)
            check(holder + ": the engine labels it a temporary block",
                  "Temporary block" in eng_page, True)
            check(holder + ": the trail names the case",
                  reason in eng_page, True)
            check(holder + ": and it is due, not halted",
                  ("Collection halted" in eng_page.split(holder)[1][:600]), False)

            cl.post("/engine.html", data={"action": "run",
                                          "proc_date": when.isoformat()},
                    follow_redirects=True)
            store = store_of(cl)
            rec = next((r for r in store.deductions
                        if r.get(S.CARD_HOLDER) == holder and r.get(S.BANK_FEE)
                        and r.get(S.BLOCK_REASON) == reason), None)
            check(holder + ": the annual fee was still collected",
                  bool(rec and rec.get(S.BANK_FEE)), True)
            check(holder + ": the record names the block",
                  "Card temporarily blocked" in (rec or {}).get(S.REMARKS, ""), True)
            check(holder + ": the card stays blocked after the run",
                  (store.schedule[index][S.CARD_STATUS],
                   store.schedule[index][S.BLOCK_REASON]),
                  (row[S.CARD_STATUS], reason))
            check(holder + ": the due date moved on a year",
                  web.parse_date(store.schedule[index][S.NEXT_DUE]).year, when.year + 1)
            ded = cl.get("/deduction.html").get_data(as_text=True)
            check(holder + ": the deduction list shows the block",
                  "Temporary block" in ded, True)

# Putting a card on a block, and taking it off, through the form.
print()
print("== Blocking and unblocking a card through the form")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    store = store_of(cl)
    # C7725138: Titanium, Active, due 8 December 2026.
    index = next(i for i, r in enumerate(store.schedule)
                 if r[S.CARD_HOLDER] == "C7725138")
    page = cl.post("/schedule.html", data={
        "action": "status", "row": str(index), "status": "Suspended",
        "block_reason": eng.BLOCK_SUSPECTED_FRAUD}, follow_redirects=True
    ).get_data(as_text=True)
    check("the flash names the block and the case",
          ("Temporary block" in page and eng.BLOCK_SUSPECTED_FRAUD in page), True)
    check("and says the annual fee still goes out",
          "still collected on its due date" in page, True)
    store = store_of(cl)
    row = store.schedule[index]
    check("the card is Suspended", row[S.CARD_STATUS], "Suspended")
    check("and carries the reason", row[S.BLOCK_REASON], eng.BLOCK_SUSPECTED_FRAUD)
    check("the event is logged against the data set",
          any("Suspended" in e for e in store.card_events), True)
    cl.get("/refresh", follow_redirects=True)
    check("a refresh keeps it: a block is a CMS fact",
          store_of(cl).schedule[index][S.BLOCK_REASON], eng.BLOCK_SUSPECTED_FRAUD)

    cl.post("/engine.html", data={"action": "run", "proc_date": "2026-12-08"},
            follow_redirects=True)
    rec = next((r for r in store_of(cl).deductions
                if r.get(S.CARD_HOLDER) == "C7725138" and r.get(S.BANK_FEE)), None)
    check("a blocked card is still charged on its due date",
          (rec or {}).get(S.BANK_FEE), "6,900.00")
    check("and the reason travels onto the record",
          (rec or {}).get(S.BLOCK_REASON), eng.BLOCK_SUSPECTED_FRAUD)

    page = cl.post("/schedule.html", data={
        "action": "status", "row": str(index), "status": "Active"},
        follow_redirects=True).get_data(as_text=True)
    check("lifting it says so", "temporary block is lifted" in page, True)
    row = store_of(cl).schedule[index]
    check("the card is Active again with no reason left on it",
          (row[S.CARD_STATUS], row[S.BLOCK_REASON]), ("Active", ""))

# The other rule: a block that stops the fee as well.
print()
print("== The bank's other rule: a card's status holds its annual fee")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "sample12"}, follow_redirects=True)
    page = cl.get("/config.html").get_data(as_text=True)
    check("configuration offers the switch",
          ('name="status_stops_fee"' in page
           and "status holds its annual fee" in page), True)
    check("and the PIN limit", 'name="pin_retry_limit"' in page, True)
    cl.post("/config.html", data={"use_catalogue": "on", "waiver_enabled": "on",
                                  "status_stops_fee": "on", "pin_retry_limit": "5"},
            follow_redirects=True)
    cfg = cfg_of(cl)
    check("both are saved",
          (cfg.aging.status_stops_fee, cfg.aging.pin_retry_limit), (True, 5))
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("the form's PIN case follows the limit",
          "Incorrect PIN entered more than 5 time(s)" in page, True)
    check("the schedule note now says the fee is held",
          "holds the annual fee" in page, True)

    store = store_of(cl)
    index = next(i for i, r in enumerate(store.schedule)
                 if r[S.CARD_HOLDER] == "C1017560")
    page = cl.post("/engine.html", data={"action": "preview",
                                         "proc_date": "2026-10-25",
                                         "horizon": "2026-10-25"},
                   follow_redirects=True).get_data(as_text=True)
    check("the engine halts the blocked card instead",
          "Collection halted" in page.split("C1017560")[1][:900], True)
    check("and says whose rule it is",
          "This bank&#39;s rule holds the annual fee" in page
          or "This bank's rule holds the annual fee" in page, True)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2026-10-25"},
            follow_redirects=True)
    store = store_of(cl)
    check("nothing was taken from it",
          [r for r in store.deductions if r.get(S.CARD_HOLDER) == "C1017560"], [])
    check("and its due date stood still",
          store.schedule[index][S.NEXT_DUE], "October 25, 2026")

    # lift it a year later: both years come together
    cl.post("/schedule.html", data={"action": "status", "row": str(index),
                                    "status": "Active"}, follow_redirects=True)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2027-10-25"},
            follow_redirects=True)
    rec = next((r for r in store_of(cl).deductions
                if r.get(S.CARD_HOLDER) == "C1017560" and r.get(S.BANK_FEE)), None)
    check("lifting the block collects both years together",
          ((rec or {}).get(S.BANK_FEE), "2 missed year(s)" in (rec or {}).get(S.REMARKS, "")),
          ("3,000.00", True))

# The column survives a download and an upload.
print()
print("== The block travels with the sheet")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    csv_text = cl.get("/download/schedule.csv").get_data(as_text=True)
    check("the downloaded schedule carries the column",
          "Block/Suspension Reason" in csv_text, True)
    check("and the reason itself", eng.BLOCK_SUSPECTED_FRAUD in csv_text, True)
    import io as _io
    cl.post("/schedule.html", data={"action": "sample"}, follow_redirects=True)
    cl.post("/schedule.html", data={
        "action": "upload",
        "file": (_io.BytesIO(csv_text.encode("utf-8")), "mixed.csv")},
        follow_redirects=True, content_type="multipart/form-data")
    back = [r for r in store_of(cl).schedule if eng.is_temporarily_blocked(r)]
    check("an uploaded sheet brings its blocks back", len(back), 2)

print()
print("FAILURES: " + str(len(fails)))
for f in fails:
    print(" - " + f)
sys.exit(1 if fails else 0)
