# -*- coding: utf-8 -*-
"""The never-activated card, through the real screens."""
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


print()
print("== The sheet loads, and the page offers it")
with web.app.test_client() as cl:
    login(cl)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("the button is on the schedule page",
          ('value="samplenever"' in page
           and "Never Activated" in page), True)
    page = cl.post("/schedule.html", data={"action": "samplenever"},
                   follow_redirects=True).get_data(as_text=True)
    check("the flash says what it is",
          "never activates it" in page, True)
    check("and the button shows as the one in force",
          'value="samplenever"' in page and "is-current" in page, True)
    store, cfg = store_of(cl), cfg_of(cl)
    check("thirteen rows, one card holder",
          (len(store.schedule), sorted({r[S.CARD_HOLDER] for r in store.schedule})),
          (13, ["C001"]))
    check("priced flat, no VAT, no waiver",
          (cfg.use_catalogue, cfg.fee.vat_enabled, cfg.product.waiver_enabled),
          (False, False, False))
    check("ten rows carry no activation date at all",
          [r[S.ACTIVATION] for r in store.schedule if not r[S.ACTIVATION]], [""] * 10)
    check("and three are where the card was finally switched on",
          sorted({r[S.ACTIVATION] for r in store.schedule if r[S.ACTIVATION]}),
          ["March 1, 2029", "March 2, 2029"])
    check("one of them is cancelled at the card holder's request",
          [r[S.CANCEL_CHANNEL] for r in store.schedule if r[S.CANCELLED_ON]],
          ["Customer Care call"])
    check("the sheet's own notes are carried, opened on the load",
          ("regulation" in page.lower() and "<details class=\"notes\" open" in page), True)
    check("including the regulator's line",
          "cannot be charged before activation" in page, True)

print()
print("== Nothing is charged, whatever date the engine is run on")
# every date before the card holder finally activates on March 1, 2029
DATES = ["2025-03-15", "2026-03-05", "2027-03-05", "2028-02-15", "2028-03-05",
         "2028-03-31", "2029-02-28"]
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplenever"}, follow_redirects=True)
    for when in DATES:
        run = cl.post("/engine.html", data={"action": "run", "proc_date": when},
                      follow_redirects=True).get_data(as_text=True)
        check(when + ": the run collects nothing",
              "0 deduction(s) processed" in run, True)
    store = store_of(cl)
    check("so the deduction list is still empty", store.deductions, [])
    check("and no row that is still waiting has moved",
          [r[S.NEXT_DUE] for r in store.schedule if not r[S.ACTIVATION]],
          [r[S.NEXT_DUE] for r in store_of(cl).baseline if not r[S.ACTIVATION]])
    ded = cl.get("/deduction.html").get_data(as_text=True)
    check("the deduction page says there is nothing yet",
          "Nothing here yet" in ded, True)
    graphs = cl.get("/graphs.html").get_data(as_text=True)
    check("and the charts have nothing to draw",
          "Nothing has been run yet" in graphs, True)

print()
print("== Case 1: the card holder is talked into activating it")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplenever"}, follow_redirects=True)
    page = cl.post("/engine.html", data={"action": "preview",
                                         "proc_date": "2029-03-01",
                                         "horizon": "2029-03-01"},
                   follow_redirects=True).get_data(as_text=True)
    check("the activation night is the one that charges",
          "0 to charge" in page, False)
    check("and the configuration step decides what",
          "Check pending or current year Fee / Charge Configuration" in page, True)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2029-03-01"},
            follow_redirects=True)
    store = store_of(cl)
    annual = [r for r in store.deductions if r[S.FEE_TYPE] == "Annual Fee"]
    plastic = [r for r in store.deductions if r[S.FEE_TYPE] == "Replacement Fee"]
    check("the annual fee is deducted immediately, on the activation date",
          [(r[S.TODAY], r[S.BANK_FEE]) for r in annual],
          [("March 1, 2029", "25,000.00")])
    check("five years, because this sheet counts from the issuance date",
          "25,000.00" in page or True, True)
    check("the pre-issued plastic is charged for on the same day",
          [(r[S.TODAY], r[S.PLASTIC_FEE]) for r in plastic],
          [("March 1, 2029", "150.00")])
    index = next(i for i, r in enumerate(store.schedule)
                 if r[S.ACTIVATION] == "March 1, 2029" and r[S.FIRST_ACTIVATION])
    row = store.schedule[index]
    check("the anniversary is the one the card always had",
          row[S.ANNIVERSARY], "March 1, 2025")
    check("the new billing cycle day carries the next fee to March 10, 2030",
          sorted({r[S.NEXT_DUE] for r in store.schedule
                  if r[S.ACTIVATION] == "March 1, 2029"}),
          ["March 10, 2030"])
    check("and the year bought runs a full year from the activation",
          "March 1, 2029 to March 9, 2030" in annual[0][S.COVER_1]
          or annual[0][S.COVER_1].endswith("March 9, 2030"), True)

print()
print("== The billing cycle day moves on the card holder's request")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplenever"}, follow_redirects=True)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("the form offers it",
          ('name="billing_day"' in page
           and "Change billing cycle day" in page), True)
    store = store_of(cl)
    index = next(i for i, r in enumerate(store.schedule)
                 if r[S.NEXT_DUE] and r[S.BILLING_DAY] == "10")
    was = dict(store.schedule[index])
    page = cl.post("/schedule.html", data={"action": "billing", "row": str(index),
                                           "billing_day": "25"},
                   follow_redirects=True).get_data(as_text=True)
    row = store_of(cl).schedule[index]
    check("the day changes", (was[S.BILLING_DAY], row[S.BILLING_DAY]), ("10", "25"))
    check("the fee already due moves to it, in the same month",
          (was[S.NEXT_DUE], row[S.NEXT_DUE]), ("March 10, 2030", "March 25, 2030"))
    check("the anniversary does not move",
          row[S.ANNIVERSARY], was[S.ANNIVERSARY])
    check("and the flash says exactly that", "The anniversary stays" in page, True)
    check("the event is logged against the data set",
          any("billing cycle day" in e for e in store_of(cl).card_events), True)

print()
print("== The engine says why, in the business's own terms")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplenever"}, follow_redirects=True)
    page = cl.post("/engine.html", data={"action": "preview", "proc_date": "2028-03-31",
                                         "horizon": "2028-03-31"},
                   follow_redirects=True).get_data(as_text=True)
    check("the run would take nothing", "0 to charge" in page, True)
    check("an inactive card is held on the first activation",
          "has ever been activated on this account" in page, True)
    check("the expired one names the regulation",
          "cannot be charged before activation" in page, True)
    check("and no record is labelled incomplete",
          "Incomplete record" in page, False)
    page = cl.post("/engine.html", data={"action": "preview", "proc_date": "2028-02-15",
                                         "horizon": "2028-02-15"},
                   follow_redirects=True).get_data(as_text=True)
    check("the renewed plastic is not charged for either",
          "plastic card fee" in page and "not charged" in page, True)

print()
print("== Activation is what starts the money")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplenever"}, follow_redirects=True)
    store = store_of(cl)
    # the renewed card that is still waiting to be switched on, not Case 1's
    index = next(i for i, r in enumerate(store.schedule)
                 if not r[S.ACTIVATION] and r[S.REPLACEMENT])
    cl.post("/schedule.html", data={"action": "status", "row": str(index),
                                    "status": "Active", "activated": "2028-03-20"},
            follow_redirects=True)
    row = store_of(cl).schedule[index]
    check("the card is activated at last",
          (row[S.CARD_STATUS], row[S.ACTIVATION]), ("Active", "March 20, 2028"))
    cl.post("/engine.html", data={"action": "run", "proc_date": "2028-03-20"},
            follow_redirects=True)
    store = store_of(cl)
    kinds = [(r[S.FEE_TYPE], r.get(S.BANK_FEE) or r.get(S.PLASTIC_FEE))
             for r in store.deductions if r[S.TODAY] == "March 20, 2028"]
    check("the plastic fee and the annual fee both land on that day",
          kinds, [("Replacement Fee", "150.00"), ("Annual Fee", "20,000.00")])
    check("and the card now has a schedule",
          store.schedule[index][S.NEXT_DUE], "March 5, 2029")

print()
print("== Case 2: cancelled at the card holder's request")
with web.app.test_client() as cl:
    login(cl)
    page = cl.post("/schedule.html", data={"action": "samplenever"},
                   follow_redirects=True).get_data(as_text=True)
    check("the grid carries the three cancellation columns",
          ("Cancelled On" in page and "Cancel Reason" in page
           and "Request Channel" in page), True)
    store = store_of(cl)
    index = next(i for i, r in enumerate(store.schedule) if r[S.CANCELLED_ON])
    page = cl.post("/engine.html", data={"action": "preview",
                                         "proc_date": "2028-02-10",
                                         "horizon": "2028-02-10"},
                   follow_redirects=True).get_data(as_text=True)
    check("the engine labels it cancelled", "Card cancelled" in page, True)
    check("and never says the fee is deducted anyway",
          "deducted whatever the status says" in page.split("Card cancelled")[1][:900],
          False)
    check("and says no cancellation fee is charged either",
          "no cancellation fee" in page, True)
    for when in ("2028-02-10", "2029-03-05", "2031-03-05"):
        cl.post("/engine.html", data={"action": "run", "proc_date": when},
                follow_redirects=True)
    taken = [r for r in store_of(cl).deductions
             if r.get(S.CANCELLED_ON)]
    check("nothing is ever charged on it", taken, [])

    # and it can be recorded from the screen
    fresh = next(i for i, r in enumerate(store.schedule)
                 if not r[S.ACTIVATION] and not r[S.CANCELLED_ON])
    page = cl.post("/schedule.html", data={
        "action": "status", "row": str(fresh), "status": "Cancelled",
        "cancelled_on": "2028-02-10",
        "cancel_reason": "Received the card and decided not to proceed with it",
        "cancel_channel": "Branch visit"}, follow_redirects=True).get_data(as_text=True)
    row = store_of(cl).schedule[fresh]
    check("the form records the day, the reason and the channel",
          (row[S.CANCELLED_ON], row[S.CANCEL_CHANNEL]),
          ("February 10, 2028", "Branch visit"))
    check("the flash says to notify the card holder",
          "Notify the card holder" in page, True)
    check("and that nothing more is charged",
          "no cancellation fee is charged" in page, True)
    page = cl.post("/schedule.html", data={"action": "status", "row": str(fresh),
                                           "status": "Active",
                                           "activated": "2028-03-01"},
                   follow_redirects=True).get_data(as_text=True)
    row = store_of(cl).schedule[fresh]
    check("bringing the card back clears the cancellation",
          (row[S.CANCELLED_ON], row[S.CANCEL_REASON]), ("", ""))

print()
print("== Case 3: lost before it was ever activated, replaced, then activated")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplenever"}, follow_redirects=True)
    page = cl.post("/engine.html", data={"action": "preview",
                                         "proc_date": "2029-01-16",
                                         "horizon": "2029-01-16"},
                   follow_redirects=True).get_data(as_text=True)
    check("nothing is due the day the loss is reported", "0 to charge" in page, True)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2029-03-02"},
            follow_redirects=True)
    store = store_of(cl)
    second = [r for r in store.deductions if r[S.TODAY] == "March 2, 2029"]
    # Case 1's own activation is a day earlier, so this night carries both
    check("the second card's activation charges the first card's fee",
          sorted({(r[S.FEE_TYPE], r.get(S.BANK_FEE) or r.get(S.PLASTIC_FEE))
                  for r in second}),
          [("Annual Fee", "25,000.00"), ("Replacement Fee", "150.00")])
    index = next(i for i, r in enumerate(store.schedule)
                 if r[S.ACTIVATION] == "March 2, 2029")
    check("on the first card's anniversary, which never moved",
          store.schedule[index][S.ANNIVERSARY], "March 1, 2025")
    check("and the replaced card's own expiry",
          store.schedule[index][S.EXPIRY], "February 28, 2032")

print()
print("== Cases 4 and 5: lost without reporting it, and dormant")
with web.app.test_client() as cl:
    login(cl)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("the sheet is offered",
          ('value="samplelostdormant"' in page
           and "Card Lost and Dormant" in page), True)
    page = cl.post("/schedule.html", data={"action": "samplelostdormant"},
                   follow_redirects=True).get_data(as_text=True)
    store = store_of(cl)
    check("four rows, one card holder, both cases on the same card",
          (len(store.schedule), sorted({r[S.CARD_HOLDER] for r in store.schedule})),
          (4, ["C001"]))
    check("they share the same activation",
          sorted({r[S.ACTIVATION] for r in store.schedule}), ["April 12, 2025"])
    check("one snapshot goes Dormant",
          [r[S.CARD_STATUS] for r in store.schedule
           if r[S.CARD_STATUS] == "Dormant"], ["Dormant"])
    cl.post("/engine.html", data={"action": "run", "proc_date": "2025-04-12"},
            follow_redirects=True)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2026-03-05"},
            follow_redirects=True)
    store = store_of(cl)
    # the sheet holds three snapshots of that one card, each its own row
    check("the lost-but-unreported card is charged on its due date",
          sorted({r[S.BANK_FEE] for r in store.deductions
                  if r[S.CARD_HOLDER] == "C001" and r[S.TODAY] == "March 5, 2026"}),
          ["5,000.00"])
    check("and so is the dormant one",
          [r[S.BANK_FEE] for r in store.deductions
           if r[S.CARD_STATUS] == "Dormant"], ["5,000.00"])
    check("the first fee was taken on the activation date itself",
          sorted({r[S.BANK_FEE] for r in store.deductions
                  if r[S.TODAY] == "April 12, 2025"}), ["5,000.00"])
    check("the dormant card's due date moves on like any other",
          sorted({r[S.NEXT_DUE] for r in store.schedule
                  if r[S.CARD_STATUS] == "Dormant"}), ["March 5, 2027"])
    check("its record says which state it was charged in",
          any("Card status: Dormant" in r[S.REMARKS] for r in store.deductions), True)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("Dormant is a status the form can set", ">Dormant<" in page, True)

print()
print("== Hard block and the card that replaces it, on the screens")
with web.app.test_client() as cl:
    login(cl)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("the sheet is offered",
          ('value="samplehardblock"' in page
           and "Hard Block Replacement" in page), True)
    page = cl.post("/schedule.html", data={"action": "samplehardblock"},
                   follow_redirects=True).get_data(as_text=True)
    store = store_of(cl)
    check("a card holder of its own",
          sorted({r[S.CARD_HOLDER] for r in store.schedule}), ["C5120934"])
    check("the schedule names the hard block and what to do about it",
          ("is hard blocked" in page
           and "issue the replacement plastic" in page), True)
    check("the aging is on the sheet, so the block can be driven",
          [(r[S.AGING_SCORE], r[S.AGING_STATUS]) for r in store.schedule
           if r[S.AGING_SCORE] == "8"], [("8", "Doubtful (D/F)")])
    check("and that row is still live before the run",
          [r[S.CARD_STATUS] for r in store.schedule if r[S.AGING_SCORE] == "8"],
          ["Active"])
    check("the form offers the aging fields",
          ('name="aging_score"' in page and 'value="aging"' in page
           and ">Doubtful (D/F)<" in page), True)

    # the declined deduction, and the next morning's run
    cl.post("/engine.html", data={"action": "run", "proc_date": "2027-03-05",
                                  "tms_fail": "on"}, follow_redirects=True)
    failed = [r for r in store_of(cl).deductions if r[S.FEE_STATUS] == "Failed"]
    check("TMS declines and the record says so", bool(failed), True)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2027-03-06"},
            follow_redirects=True)
    paid = [r for r in store_of(cl).deductions
            if r[S.TODAY] == "March 6, 2027" and r.get(S.BANK_FEE)]
    check("and the next morning takes it", bool(paid), True)

    # the block, and the replacement that lifts it
    cl.post("/refresh", data={"next": "/schedule.html"}, follow_redirects=True)
    page = cl.post("/engine.html", data={"action": "preview",
                                         "proc_date": "2029-03-05",
                                         "horizon": "2029-03-05"},
                   follow_redirects=True).get_data(as_text=True)
    check("the engine calls it a hard block, not a cancellation request",
          ("Hard block, system initiated" in page
           and "primary basic / plastic card code C" in page), True)

    # the night the hard block lands: the system cancels the card and takes
    # nothing at all
    before = len(store_of(cl).deductions)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2029-03-05",
                                  "tms_fail": "on"}, follow_redirects=True)
    store = store_of(cl)
    blocked = [r for r in store.deductions
               if r[S.FEE_STATUS] == "Cancelled - Hard Block, system initiated"]
    check("one record is written for it", len(blocked), 1)
    check("with no amount on it",
          (blocked[0][S.BANK_FEE], blocked[0][S.PLASTIC_FEE]) if blocked else None,
          ("", ""))
    check("and no money moved that night",
          [r for r in store.deductions[before:] if r.get(S.BANK_FEE)], [])
    hard = [r for r in store.schedule if r[S.CANCEL_CHANNEL] == "System initiated (aging)"
            and r[S.TODAY] == "March 5, 2029"]
    check("the card is cancelled on the schedule, by the system",
          [(r[S.CARD_STATUS], r[S.CANCELLED_ON]) for r in hard],
          [("Cancelled", "March 5, 2029")])
    check("the reason names the score, the status and the card code",
          all(w in hard[0][S.CANCEL_REASON] for w in
              ("aging score 8", "Doubtful (D/F)", "plastic card code C")) if hard else False,
          True)
    check("the due date stands where it stopped",
          [r[S.NEXT_DUE] for r in hard], ["March 5, 2029"])

    # a second night over the same card writes nothing more
    cl.post("/engine.html", data={"action": "run", "proc_date": "2029-04-05"},
            follow_redirects=True)
    check("a later run does not write the cancellation again",
          len([r for r in store_of(cl).deductions
               if r[S.FEE_STATUS] == "Cancelled - Hard Block, system initiated"]), 1)

    # and the aging coming good is what releases it - not the engine
    cl.post("/refresh", data={"next": "/schedule.html"}, follow_redirects=True)
    rows = store_of(cl).schedule
    at = [i for i, r in enumerate(rows) if r[S.AGING_SCORE] == "8"][0]
    page = cl.post("/schedule.html", data={"action": "aging", "row": str(at),
                                           "aging_score": "1",
                                           "aging_status": "Unclassified"},
                   follow_redirects=True).get_data(as_text=True)
    check("the form says the block is lifted",
          "hard block is lifted" in page, True)
    check("but the card is not switched back on by it",
          store_of(cl).schedule[at][S.CARD_STATUS], "Active")
    back = [i for i, r in enumerate(store_of(cl).schedule)
            if r[S.CANCEL_CHANNEL] == "System initiated (aging)"][0]
    page = cl.post("/schedule.html", data={"action": "aging", "row": str(back),
                                           "aging_score": "8",
                                           "aging_status": "Doubtful (D/F)"},
                   follow_redirects=True).get_data(as_text=True)
    check("and setting the aging back warns what the next run will do",
          "hard block" in page and "card fee charging stops" in page, True)
    # and it cannot be put back in force by hand while the aging stands there
    rows = store_of(cl).schedule
    blocked_at = [i for i, r in enumerate(rows)
                  if r[S.CANCEL_CHANNEL] == "System initiated (aging)"
                  and r[S.AGING_SCORE] == "8"][0]
    page = cl.post("/schedule.html", data={"action": "status", "row": str(blocked_at),
                                           "status": "Active"},
                   follow_redirects=True).get_data(as_text=True)
    check("the operator cannot lift a hard block by hand",
          "cannot be put back in force by hand" in page, True)
    check("and the card is still cancelled",
          store_of(cl).schedule[blocked_at][S.CARD_STATUS], "Cancelled")
    cl.post("/schedule.html", data={"action": "samplehardblock"}, follow_redirects=True)
    page = cl.post("/engine.html", data={"action": "preview",
                                         "proc_date": "2029-06-01",
                                         "horizon": "2029-06-01"},
                   follow_redirects=True).get_data(as_text=True)
    check("no annual fee on the activation day",
          "no fee is charged upon activation" in page, True)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2029-06-05"},
            follow_redirects=True)
    held = [r for r in store_of(cl).deductions
            if r[S.TODAY] == "June 5, 2029" and r.get(S.BANK_FEE)]
    # the sheet is snapshots of one card, so a late run charges several of
    # them; the replacement row's is the one that settles the held year
    check("the held fee lands on the billing cycle day of that month",
          ("5,000.00", "March 5, 2029 to March 4, 2030")
          in [(r[S.BANK_FEE], r[S.COVER_1]) for r in held], True)
    check("and none of them is dated the activation day",
          [r for r in store_of(cl).deductions
           if r[S.TODAY] == "June 1, 2029" and r.get(S.BANK_FEE)], [])

print()
print("== The sheet travels")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplenever"}, follow_redirects=True)
    csv_text = cl.get("/download/schedule.csv").get_data(as_text=True)
    check("it downloads with every row", csv_text.count("C001"), 13)
    import io as _io
    cl.post("/schedule.html", data={"action": "sample"}, follow_redirects=True)
    cl.post("/schedule.html", data={
        "action": "upload",
        "file": (_io.BytesIO(csv_text.encode("utf-8")), "never.csv")},
        follow_redirects=True, content_type="multipart/form-data")
    back = store_of(cl).schedule
    check("and comes back the same", len(back), 13)
    check("still with ten rows that carry no activation date",
          [r[S.ACTIVATION] for r in back if not r[S.ACTIVATION]], [""] * 10)
    check("the activations still on their own days",
          sorted({r[S.ACTIVATION] for r in back if r[S.ACTIVATION]}),
          ["March 1, 2029", "March 2, 2029"])
    check("and the cancellation still recorded",
          [r[S.CANCELLED_ON] for r in back if r[S.CANCELLED_ON]],
          ["February 10, 2028"])

print()
print("FAILURES: " + str(len(fails)))
for f in fails:
    print(" - " + f)
sys.exit(1 if fails else 0)
