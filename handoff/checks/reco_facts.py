# -*- coding: utf-8 -*-
"""Every business claim RECO makes, checked against the engine itself.

Nothing goes into the knowledge base that does not pass here. Each check
prints the claim in the words RECO uses, so the two can be read side by side.
"""
import os as _os
# the project root: this file lives in handoff/checks/
PROJECT = _os.path.dirname(_os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__))))

import copy
import sys
from datetime import date

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
from rfc import schema as S                                      # noqa: E402
from rfc import store as store_mod                               # noqa: E402
from rfc.config import AGING_GOOD, AGING_STATUSES, default_config                            # noqa: E402
from rfc.engine import run_batch                                 # noqa: E402

fails = []


def claim(text, got, want):
    ok = got == want
    print(("   [VERIFIED] " if ok else "   [ WRONG  ] ") + text)
    if not ok:
        print("               got  " + repr(got))
        print("               want " + repr(want))
        fails.append(text)


def card(**over):
    """One schedule row, with only what a check needs filled in."""
    row = {c: "" for c in S.SCHEDULE_COLUMNS}
    row.update({S.CARD_HOLDER: "C900", S.PRODUCT: "Platinum",
                S.CARD_STATUS: "Active", S.FEE_TYPE: "Annual Fee",
                S.TRIGGER: "Anniversary", S.ANNIVERSARY: "March 1, 2025",
                S.EXPIRY: "March 31, 2028", S.ACTIVATION: "March 15, 2025",
                S.BILLING_DAY: "5"})
    row.update(over)
    return row


def plain():
    cfg = default_config()
    cfg.product.waiver_enabled = False       # the terms the sheets load under
    return cfg


def run(rows, when, cfg=None, records=None, tms=True):
    return run_batch([dict(r) for r in rows], when, cfg or plain(),
                     tms_succeeds=tms, deductions=records or [])


def only(res):
    return res.schedule[0], (res.new_records[0] if res.new_records else {})


cfg0 = default_config()

print()
print("== What the application ships set to")
claim("the annual fee is BDT 5,000.00 and the plastic card fee BDT 150.00",
      (cfg0.fee.annual_fee, cfg0.fee.replacement_fee, cfg0.fee.currency),
      (5000.0, 150.0, "BDT"))
claim("VAT is off to begin with, 15% and exclusive when it is switched on",
      (cfg0.fee.vat_enabled, cfg0.fee.vat_rate, cfg0.fee.vat_mode),
      (False, 0.15, "exclusive"))
claim("the waiver is on: year 1 free, year 2 pays 20%, year 3 50%, year 4 all",
      (cfg0.product.waiver_enabled, cfg0.product.waiver_schedule),
      (True, {1: 0, 2: 20, 3: 50, 4: 100}))
claim("force-posting over a finished credit limit is on",
      cfg0.fee.force_post_over_limit, True)
claim("per-product pricing is off, so one fee covers every product",
      cfg0.use_catalogue, False)
claim("the hard block is on, at score 8, for Doubtful (D/F) - the "
      "classification that score lands in",
      (cfg0.aging.hard_block_enabled, cfg0.aging.hard_block_score,
       cfg0.aging.hard_block_statuses),
      (True, 8, ("Doubtful (D/F)",)))
claim("Bad / Loss is offered beside it, for a bank that wants it",
      "Bad / Loss" in AGING_STATUSES, True)
claim("and Unclassified is the one that lets a card live",
      (AGING_GOOD, AGING_STATUSES[0]), ("Unclassified", "Unclassified"))
claim("'a card's status holds its annual fee' is off",
      cfg0.aging.status_stops_fee, False)
claim("the aging system holding named statuses is off too",
      cfg0.aging.stop_on_status_enabled, False)
claim("three wrong PINs is the configured limit",
      cfg0.aging.pin_retry_limit, 3)
claim("a Platinum card runs three years",
      cfg0.product.card_validity_years, 3)
claim("the fee counts from the card issuance date and collects every pending year",
      (cfg0.product.fee_start, cfg0.product.pending_policy), ("issuance", "all"))

print()
print("   the five products, when per-product pricing is switched on")
cat = cfg0.catalogue
claim("Platinum 5,000 · Signature 12,000 · Titanium 6,000 · Gold 3,000 · Classic 1,500",
      [cat[n].annual_fee for n in ("Platinum", "Signature", "Titanium", "Gold", "Classic")],
      [5000.0, 12000.0, 6000.0, 3000.0, 1500.0])
claim("Platinum and Classic are VAT inclusive",
      [(cat[n].vat_enabled, cat[n].vat_mode) for n in ("Platinum", "Classic")],
      [(True, "inclusive"), (True, "inclusive")])
claim("Titanium and Gold are VAT exclusive",
      [(cat[n].vat_enabled, cat[n].vat_mode) for n in ("Titanium", "Gold")],
      [(True, "exclusive"), (True, "exclusive")])
claim("Signature carries no VAT at all", cat["Signature"].vat_enabled, False)
claim("Gold and Classic carry no waiver",
      [cat[n].waiver_enabled for n in ("Gold", "Classic")], [False, False])
claim("the schedule is 26 columns and the deduction table 32",
      (len(S.SCHEDULE_COLUMNS), len(S.DEDUCTION_COLUMNS)), (26, 32))


print()
print("== The first fee, and the cycle after it")
row, rec = only(run([card()], date(2025, 3, 15)))
claim("a card with no next due date is charged on the day it is activated",
      (rec.get(S.BANK_FEE), row.get(S.LAST_CHARGED)), ("5,000.00", "March 15, 2025"))
claim("that first record carries no due date behind it, as the workbook has it",
      (rec.get(S.LAST_DUE), rec.get(S.NEXT_DUE)), ("", ""))
claim("that first charge covers from the activation to the day before the next due",
      rec.get(S.COVER_1), "March 15, 2025 to March 4, 2026")
claim("the next due date is the billing day in the anniversary month, a year on",
      row.get(S.NEXT_DUE), "March 5, 2026")

late = only(run([card(**{S.ANNIVERSARY: "March 1, 2029",
                         S.ACTIVATION: "March 1, 2029",
                         S.BILLING_DAY: "10"})], date(2029, 3, 1)))[0]
claim("a card activated days before its billing day waits a whole year, "
      "not a few days",
      late.get(S.NEXT_DUE), "March 10, 2030")

row2, rec2 = only(run([card(**{S.NEXT_DUE: "March 5, 2026",
                               S.LAST_CHARGED: "March 15, 2025"})], date(2026, 3, 5)))
claim("on the due date the fee goes out and the schedule moves on a year",
      (rec2.get(S.BANK_FEE), row2.get(S.LAST_DUE), row2.get(S.LAST_CHARGED),
       row2.get(S.NEXT_DUE)),
      ("5,000.00", "March 5, 2026", "March 5, 2026", "March 5, 2027"))
claim("nothing is taken before the due date arrives",
      run([card(**{S.NEXT_DUE: "March 5, 2026",
                   S.LAST_CHARGED: "March 15, 2025"})], date(2026, 3, 4)).charged, 0)


print()
print("== A card that was never switched on")
never = card(**{S.ACTIVATION: ""})
claim("no activation date, no fee - on any anniversary",
      [run([never], when).charged
       for when in (date(2026, 3, 5), date(2027, 3, 5), date(2028, 3, 5))],
      [0, 0, 0])
claim("and the plastic card fee waits with it",
      run([card(**{S.ACTIVATION: "", S.REPLACEMENT: "February 15, 2026"})],
          date(2026, 2, 15)).charged, 0)


print()
print("== A card that is off, or in trouble")
for status in ("Suspended", "Dormant", "Terminated", "Suspended / Lost marked"):
    claim("a %s card still pays when its month comes round" % status,
          run([card(**{S.CARD_STATUS: status, S.NEXT_DUE: "March 5, 2026",
                       S.LAST_CHARGED: "March 15, 2025"})],
              date(2026, 3, 5)).charged, 1)

held = plain()
held.aging.status_stops_fee = True
claim("switch 'a card's status holds its annual fee' on and it does stop",
      run([card(**{S.CARD_STATUS: "Suspended", S.NEXT_DUE: "March 5, 2026",
                   S.LAST_CHARGED: "March 15, 2025"})], date(2026, 3, 5),
          held).charged, 0)
claim("the due date stands still while it is held",
      only(run([card(**{S.CARD_STATUS: "Suspended", S.NEXT_DUE: "March 5, 2026",
                        S.LAST_CHARGED: "March 15, 2025"})], date(2026, 3, 5),
               held))[0].get(S.NEXT_DUE), "March 5, 2026")

cancelled = card(**{S.CARD_STATUS: "Cancelled", S.NEXT_DUE: "March 5, 2026",
                    S.CANCELLED_ON: "February 10, 2026",
                    S.CANCEL_REASON: "Closed by card holder",
                    S.LAST_CHARGED: "March 15, 2025"})
res = run([cancelled], date(2026, 3, 5))
claim("a cancelled card is charged nothing, and its due date stands where it stopped",
      (res.charged, res.schedule[0].get(S.NEXT_DUE)), (0, "March 5, 2026"))


print()
print("== TMS declining")
dec = card(**{S.NEXT_DUE: "March 5, 2027", S.LAST_CHARGED: "March 5, 2026"})
out = run([dec], date(2027, 3, 5), tms=False)
claim("a declined deduction writes a record with no amount and a Failed status",
      (out.new_records[0].get(S.BANK_FEE), out.new_records[0].get(S.FEE_STATUS)),
      ("", "Failed"))
claim("the due date does not move, so the next run takes it",
      out.schedule[0].get(S.NEXT_DUE), "March 5, 2027")
again = only(run([out.schedule[0]], date(2027, 3, 6)))
claim("taken the next morning, it reads due 5 March, charged 6 March",
      (again[0].get(S.LAST_DUE), again[0].get(S.LAST_CHARGED)),
      ("March 5, 2027", "March 6, 2027"))


print()
print("== The credit limit")
tight = card(**{S.NEXT_DUE: "March 5, 2027", S.LAST_CHARGED: "March 5, 2026",
                S.CREDIT_LIMIT: "500,000.00", S.OUTSTANDING: "500,000.00"})
row, rec = only(run([tight], date(2027, 3, 5)))
claim("with nothing left on the limit the fee is force-posted anyway",
      (rec.get(S.BANK_FEE), rec.get(S.FEE_STATUS)), ("5,000.00", "Success"))
claim("and the available credit limit goes negative by what the account is over by",
      rec.get(S.AVAILABLE), "-5,000.00")
claim("the outstanding balance carries the fee",
      row.get(S.OUTSTANDING), "505,000.00")

decline = plain()
decline.fee.force_post_over_limit = False
out = run([tight], date(2027, 3, 5), decline)
claim("switch force-posting off and the charge is declined instead",
      (out.new_records[0].get(S.BANK_FEE), out.new_records[0].get(S.FEE_STATUS),
       out.schedule[0].get(S.NEXT_DUE)),
      ("", "Failed", "March 5, 2027"))


print()
print("== The waiver and VAT")
waived = plain()
waived.product.waiver_enabled = True
first = only(run([card()], date(2025, 3, 15), waived))[1]
claim("with the waiver on, a card's first year is free",
      first.get(S.BANK_FEE), "0.00")
second = only(run([card(**{S.NEXT_DUE: "March 5, 2026",
                           S.LAST_CHARGED: "March 15, 2025"})],
                  date(2026, 3, 5), waived))[1]
claim("its second year pays 20% - BDT 1,000.00 of a BDT 5,000.00 fee",
      second.get(S.BANK_FEE), "1,000.00")

vat_on = plain()
vat_on.fee.vat_enabled = True
rec = only(run([card()], date(2025, 3, 15), vat_on))[1]
claim("VAT exclusive adds 15% on top: BDT 5,750.00",
      rec.get(S.BANK_FEE), "5,750.00")
vat_in = plain()
vat_in.fee.vat_enabled = True
vat_in.fee.vat_mode = "inclusive"
rec = only(run([card()], date(2025, 3, 15), vat_in))[1]
claim("VAT inclusive leaves the amount at BDT 5,000.00 and takes the VAT out of it",
      rec.get(S.BANK_FEE), "5,000.00")


print()
print("== Where the fee starts, per product")
late_card = card(**{S.ANNIVERSARY: "March 20, 2025", S.ACTIVATION: "March 20, 2028",
                    S.EXPIRY: "March 31, 2030", S.BILLING_DAY: "20",
                    S.FIRST_ACTIVATION: "March 20, 2028"})
issuance = plain()
issuance.product.fee_start = "issuance"
issuance.product.pending_policy = "all"
rec = only(run([late_card], date(2028, 3, 20), issuance))[1]
claim("counting from issuance and collecting every pending year: BDT 20,000.00",
      rec.get(S.BANK_FEE), "20,000.00")

upcoming = plain()
upcoming.product.fee_start = "activation"
upcoming.product.pending_policy = "upcoming"
rec = only(run([late_card], date(2028, 3, 20), upcoming))[1]
claim("counting from the first activation, upcoming year only: BDT 5,000.00",
      rec.get(S.BANK_FEE), "5,000.00")


print()
print("== A product move")
move = plain()
move.use_catalogue = True
mv = card(**{S.PRODUCT: "Signature", S.ANNIVERSARY: "January 2, 2029",
             S.EXPIRY: "January 31, 2034", S.NEXT_DUE: "January 5, 2029",
             S.LAST_DUE: "March 5, 2028", S.LAST_CHARGED: "March 5, 2028",
             S.UPGRADE_FROM: "Platinum", S.UPGRADE_DATE: "January 2, 2029",
             S.ACTIVATION: "January 2, 2029"})
rec = only(run([mv], date(2029, 1, 5), move))[1]
claim("moving up refunds the unused months of the old year first",
      rec.get(S.REFUND), "1,250.00")
claim("and then deducts the new product's year",
      rec.get(S.BANK_FEE) != "", True)

down = card(**{S.PRODUCT: "Platinum", S.ANNIVERSARY: "January 2, 2029",
               S.EXPIRY: "January 31, 2032", S.NEXT_DUE: "January 5, 2029",
               S.LAST_DUE: "March 5, 2028", S.LAST_CHARGED: "March 5, 2028",
               S.UPGRADE_FROM: "Signature", S.UPGRADE_DATE: "January 2, 2029",
               S.ACTIVATION: "January 2, 2029"})
rec = only(run([down], date(2029, 1, 5), move))[1]
claim("moving down refunds the same way - three months of 12,000 is 3,000.00",
      rec.get(S.REFUND), "3,000.00")


print()
print("== The aging hard block")
sick = card(**{S.NEXT_DUE: "March 5, 2029", S.LAST_CHARGED: "March 5, 2028",
               S.AGING_SCORE: "8", S.AGING_STATUS: "Doubtful (D/F)"})
out = run([sick], date(2029, 3, 5))
row, rec = out.schedule[0], out.new_records[0]
claim("at score 8 and Doubtful (D/F) the system cancels the card itself",
      (row.get(S.CARD_STATUS), rec.get(S.BANK_FEE)), ("Cancelled", ""))
claim("the cancellation says it was the system, not the card holder",
      "system" in (row.get(S.CANCEL_CHANNEL, "") or "").lower(), True)
claim("the due date stands where it stopped",
      row.get(S.NEXT_DUE), "March 5, 2029")
claim("and nothing more is written on the next run",
      run([row], date(2029, 4, 5)).charged, 0)

good = dict(row)
good[S.AGING_SCORE] = "1"
good[S.AGING_STATUS] = "Unclassified"
claim("the aging coming back to Good does not bring the card back on its own",
      (run([good], date(2029, 4, 5)).charged,
       run([good], date(2029, 4, 5)).schedule[0].get(S.CARD_STATUS)),
      (0, "Cancelled"))

print()
print("   and the replacement that does bring it back")
rows, _ = store_mod.load_sample(
    PROJECT + r""
    r"\data\Card Holders Fee Schedule - Hard Block Replacement.csv",
    S.SCHEDULE_COLUMNS)
back = [r for r in rows
        if (r.get(S.ACTIVATION) or "").strip() == "June 1, 2029"
        and (r.get(S.REPLACEMENT) or "").strip() == "May 25, 2029"
        and (r.get(S.NEXT_DUE) or "").strip() == "March 5, 2029"]
claim("the replacement sheet carries the card that comes back, fee still owing",
      len(back), 1)
if back:
    day_one = run([back[0]], date(2029, 6, 1))
    claim("on the day it is activated only the plastic card fee is taken",
          [(r.get(S.BANK_FEE), r.get(S.PLASTIC_FEE)) for r in day_one.new_records],
          [("", "150.00")])
    later = run(day_one.schedule, date(2029, 6, 5), records=list(day_one.new_records))
    fees = [r for r in later.new_records if r.get(S.BANK_FEE)]
    claim("the held annual fee lands on the billing day of that month: BDT 5,000.00",
          [r.get(S.BANK_FEE) for r in fees], ["5,000.00"])
    claim("covering the year from the date it first fell due",
          [r.get(S.COVER_1) for r in fees], ["March 5, 2029 to March 4, 2030"])
    claim("and the plastic card fee is not taken a second time",
          len(later.new_records), 1)


print()
print("== The billing cycle day")
moved = card(**{S.ANNIVERSARY: "March 1, 2029", S.ACTIVATION: "March 1, 2029",
                S.BILLING_DAY: "10"})
claim("change the day and the fee moves to that day of the same month",
      only(run([moved], date(2029, 3, 1)))[0].get(S.NEXT_DUE), "March 10, 2030")


print()
print("== The sheets that ship with it")
import glob                                                      # noqa: E402
sheets = sorted(glob.glob(PROJECT + r""
                          r"\data\Card Holders Fee Schedule*.csv"))
claim("nine sample sheets", len(sheets), 9)
claim("and a reference deduction sheet to check against",
      len(glob.glob(PROJECT + r""
                    r"\data\Card Holder Fee Deduction.csv")), 1)

from rfc.validation import replay                                # noqa: E402
book, _ = store_mod.load_sample(
    PROJECT + r""
    r"\data\Card Holders Fee Schedule.csv", S.SCHEDULE_COLUMNS)
ref, _ = store_mod.load_sample(
    PROJECT + r""
    r"\data\Card Holder Fee Deduction.csv", S.DEDUCTION_COLUMNS)
terms = copy.deepcopy(default_config())
terms.use_catalogue = False
terms.fee.vat_enabled = False
terms.product.waiver_enabled = False
report = replay(book, ref, terms)
claim("the replay of the workbook matches every row of the reference sheet",
      (report.passed, report.total), (7, 7))
claim("with no open question on any engine-owned field",
      report.open_questions, [])


print()
print("== The plastic card fee, as RECO now states it")
plastic = default_config()
claim("BDT 150.00 out of the box", plastic.fee.replacement_fee, 150.0)
claim("and per product: Platinum 150, Signature 250, Titanium 200, Gold 120, "
      "Classic 100",
      [plastic.catalogue[n].replacement_fee
       for n in ("Platinum", "Signature", "Titanium", "Gold", "Classic")],
      [150.0, 250.0, 200.0, 120.0, 100.0])
rec = only(run([card(**{S.REPLACEMENT: "February 15, 2026",
                        S.ACTIVATION: "March 1, 2026",
                        S.NEXT_DUE: "March 5, 2027",
                        S.LAST_CHARGED: "March 5, 2025"})], date(2026, 3, 1)))[1]
claim("it is taken on the day the new plastic is activated, in its own column",
      (rec.get(S.PLASTIC_FEE), rec.get(S.BANK_FEE)), ("150.00", ""))
claim("a card nobody ever activated is not charged it",
      run([card(**{S.ACTIVATION: "", S.REPLACEMENT: "February 15, 2026"})],
          date(2026, 2, 15)).charged, 0)

print()
print("=" * 70)
if fails:
    print("NOT VERIFIED: %d claim(s) - these must not go into the answers" % len(fails))
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("every claim verified against the engine")
