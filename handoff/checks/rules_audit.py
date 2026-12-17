# -*- coding: utf-8 -*-
"""A last look: does the engine still obey the rules, on every sheet that ships?

This is not the suites again. It drives the engine over each sample sheet day
by day, from the opening record to years past the last thing on it, and then
asks of everything it wrote whether the rules hold - the rules themselves,
restated here, not the ones the other checks were written from.

Anything it finds is either a defect to fix or a rule this file has wrong.
"""
from __future__ import annotations

import os
import sys
from datetime import date, timedelta

# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

from rfc import engine as E                                   # noqa: E402
from rfc import schema as S                                   # noqa: E402
from rfc import store as store_mod                            # noqa: E402
from rfc import scenario as scenario_mod                      # noqa: E402
from rfc.calculator import calculate                          # noqa: E402
from rfc.config import default_config, AGING_GOOD             # noqa: E402
from rfc.dateutils import parse_date, next_due_date, clamp_day  # noqa: E402
from rfc.validation import replay                             # noqa: E402

findings = []


def fault(sheet, rule, detail):
    findings.append((sheet, rule, detail))
    print("   [FAULT] %-26s %s" % (rule, detail))


def ok(rule, note=""):
    print("   [ok]    %-26s %s" % (rule, note))


def refused(rec):
    """Did TMS turn this one down? The engine's word for it is Failed."""
    says = str(rec.get(S.FEE_STATUS, "")).strip().lower()
    return says.startswith("declin") or says.startswith("fail")


def money(value):
    try:
        return round(float(str(value).replace(",", "").replace("BDT", "").strip() or 0), 2)
    except ValueError:
        return 0.0


SHEETS = [
    ("Single Card Holder", store_mod.DataStore.from_sample),
    ("Report Card Lost", store_mod.DataStore.from_lost_sample),
    ("Card Lost and Dormant", store_mod.DataStore.from_lost_dormant_sample),
    ("Hard Block Replacement", store_mod.DataStore.from_hard_block_sample),
    ("Never Activated", store_mod.DataStore.from_never_sample),
    ("Credit Limit", store_mod.DataStore.from_credit_sample),
    ("Fee Start Policy", store_mod.DataStore.from_policy_sample),
    ("Mixed 12 Card Holders", store_mod.DataStore.from_mixed_sample),
    ("Multiple Card Holders", store_mod.DataStore.from_multi_sample),
]


def run_the_years(row, config, start, finish):
    """One row, every day from start to finish, as the scheduler sees it."""
    schedule = [dict(row)]
    written = []
    day = start
    while day <= finish:
        out = E.run_batch(schedule, day, config, True, None, written)
        schedule = out.schedule
        written.extend(out.new_records)
        day += timedelta(days=1)
    return schedule[0], written


def audit(name, make):
    print()
    print("== " + name)
    store = make()
    config = default_config()
    if name in ("Mixed 12 Card Holders", "Multiple Card Holders", "Fee Start Policy"):
        config.use_catalogue = True
    store.reset_working_state()

    opening = [dict(row) for row in store.schedule]
    days = [parse_date(r.get(S.ANNIVERSARY)) for r in opening]
    days = [d for d in days if d]
    start = min(days) if days else date(2025, 1, 1)
    finish = date(2032, 12, 31)

    # row -> what the engine made of it, over seven years of days
    after = []
    records = []
    per_row = []
    for row in opening:
        ended, wrote = run_the_years(row, config, start, finish)
        after.append(ended)
        per_row.append(wrote)
        records.extend(wrote)
    print("   %d rows, %d records written over %s - %s"
          % (len(opening), len(records), start, finish))

    # ---------------------------------------------------------------- rule 10
    # No activation, no fee. A card never switched on is never charged.
    for index, row in enumerate(opening):
        if E.ever_activated(row, finish):
            continue
        for rec in per_row[index]:
            if money(rec.get(S.BANK_FEE)) > 0:
                fault(name, "no activation, no fee",
                      "row %d (%s) was charged %s though it was never activated"
                      % (index + 1, rec.get(S.CARD_HOLDER), rec.get(S.BANK_FEE)))
                break

    # ----------------------------------------------------------------- rule 3
    # The next due date is the billing-cycle day inside the anniversary month,
    # in the first such month after the charge date.
    for index, row in enumerate(after):
        charged_on = parse_date(row.get(S.LAST_CHARGED))
        anniversary = parse_date(row.get(S.ANNIVERSARY))
        due = parse_date(row.get(S.NEXT_DUE))
        day = str(row.get(S.BILLING_DAY, "")).strip()
        if not (charged_on and anniversary and due and day.isdigit()):
            continue
        if E.is_cancelled(row) or E.hard_blocked_by_aging(row, config):
            continue            # a stopped card keeps the date it stopped on
        want = next_due_date(charged_on, anniversary.month, int(day))
        if want and due != want:
            fault(name, "next due date",
                  "row %d (%s): last charged %s, next due %s, the rule gives %s"
                  % (index + 1, row.get(S.CARD_HOLDER), charged_on, due, want))

    # ----------------------------------------------------------------- rule 5
    # Nothing is charged twice for the same due date.
    for index, wrote in enumerate(per_row):
        seen = set()
        for rec in wrote:
            if money(rec.get(S.BANK_FEE)) <= 0:
                continue
            if refused(rec):
                continue
            due = str(rec.get(S.LAST_DUE, "")).strip()
            if due and due in seen:
                fault(name, "one charge per due date",
                      "row %d (%s) paid for %s twice"
                      % (index + 1, rec.get(S.CARD_HOLDER), due))
            seen.add(due)

    # ---------------------------------------------------------------- rule 17
    # What is charged is what the configuration says, waiver then VAT.
    for rec in records:
        amount = money(rec.get(S.BANK_FEE))
        if amount <= 0:
            continue
        says = " ".join(str(rec.get(S.REMARKS, "")).split()).lower()
        if says != "scheduled":
            continue        # a catch-up, a move, a replacement: priced its own way
        product = str(rec.get(S.PRODUCT, "")).strip()
        profile = config.profile_for(product)
        fee = profile.annual_fee if profile else config.fee.annual_fee
        vat_on = profile.vat_enabled if profile else config.fee.vat_enabled
        mode = (profile.vat_mode if profile else config.fee.vat_mode) or "exclusive"
        rate = config.fee.vat_rate
        ceiling = fee * (1 + rate) if (vat_on and mode == "exclusive") else fee
        if amount > ceiling + 0.5:
            fault(name, "fee amount",
                  "%s charged %.2f where a year of %s is at most %.2f"
                  % (rec.get(S.CARD_HOLDER), amount, product or "the product", ceiling))
        if amount < 0:
            fault(name, "fee amount",
                  "%s charged %.2f" % (rec.get(S.CARD_HOLDER), amount))

    # ------------------------------------------------------------- the ledger
    # Available credit limit = limit - outstanding, on every record that has
    # the figures.
    for rec in records:
        limit = money(rec.get(S.CREDIT_LIMIT))
        out = money(rec.get(S.OUTSTANDING))
        left = rec.get(S.AVAILABLE)
        if not limit or left in (None, ""):
            continue
        if abs(money(left) - (limit - out)) > 0.5:
            fault(name, "available credit limit",
                  "%s: %s - %s should leave %.2f, the record says %s"
                  % (rec.get(S.CARD_HOLDER), limit, out, limit - out, left))

    # ------------------------------------------------- the sheet's convention
    # A due date that has moved is paid for by a last due and a last charged
    # date; a row never charged carries neither.
    for before, row in zip(opening, after):
        moved = (str(row.get(S.NEXT_DUE, "")).strip()
                 != str(before.get(S.NEXT_DUE, "")).strip())
        paid_for = (str(row.get(S.LAST_CHARGED, "")).strip()
                    or str(row.get(S.LAST_DUE, "")).strip())
        if moved and not paid_for:
            fault(name, "a move has something behind it",
                  "%s: next due moved to %s with nothing charged"
                  % (row.get(S.CARD_HOLDER), row.get(S.NEXT_DUE)))
        if not E.ever_activated(row, finish) and str(row.get(S.LAST_CHARGED, "")).strip():
            fault(name, "never activated, never charged",
                  "%s carries a last charged date" % (row.get(S.CARD_HOLDER),))

    # --------------------------------------------------------- the hard block
    # A card the engine hard blocked is charged nothing while it lasts.
    for index, row in enumerate(opening):
        if not E.hard_blocked_by_aging(row, config):
            continue
        for rec in per_row[index]:
            says = " ".join(str(rec.get(S.REMARKS, "")).split()).lower()
            if money(rec.get(S.BANK_FEE)) > 0 and "replacement" not in says:
                fault(name, "a hard block stops charging",
                      "row %d (%s) was charged %s while hard blocked"
                      % (index + 1, rec.get(S.CARD_HOLDER), rec.get(S.BANK_FEE)))
                break

    # ------------------------------------------------------- what it is named
    for rec in records:
        named = scenario_mod.from_record(rec, str(rec.get(S.FEE_STATUS, "")), config)
        if named is None or not getattr(named, "label", ""):
            fault(name, "every record is named",
                  "%s on %s has no scenario" % (rec.get(S.CARD_HOLDER),
                                                rec.get(S.TODAY)))
            break

    if not [f for f in findings if f[0] == name]:
        ok("every rule above holds", "on %d records" % len(records))


print("=" * 70)
print("  A last look at the rules, sheet by sheet")
print("=" * 70)

for sheet, maker in SHEETS:
    audit(sheet, maker)

# ------------------------------------------------- the rules that need asking
# Six rules that a sweep cannot see, because each one is about what happens
# in a particular circumstance. Each is put to the engine directly.

def run_days(rows, config, start, finish, succeeds=True, written=None):
    schedule = [dict(r) for r in rows]
    wrote = list(written or [])
    day = start
    while day <= finish:
        out = E.run_batch(schedule, day, config, succeeds, None, wrote)
        schedule = out.schedule
        wrote.extend(out.new_records)
        day += timedelta(days=1)
    return schedule, wrote


print()
print("== Rule 9: the fee is force-posted when the credit line has finished")
store = store_mod.DataStore.from_credit_sample(); store.reset_working_state()
config = default_config()
_, wrote = run_days(store.schedule, config, date(2025, 1, 1), date(2027, 12, 31))
posted = [r for r in wrote if money(r.get(S.BANK_FEE)) > 0]
over = [r for r in posted if money(r.get(S.AVAILABLE)) < 0]
if not posted:
    fault("Credit Limit", "force-post", "nothing was charged at all")
elif not over:
    fault("Credit Limit", "force-post",
          "the fee was charged but the available credit limit never went below zero")
else:
    says = str(over[0].get(S.FEE_STATUS, ""))
    if says.lower().startswith("declin"):
        fault("Credit Limit", "force-post", "it was posted over the limit and declined")
    else:
        ok("force-posted over the limit",
           "%s, leaving %s" % (over[0].get(S.BANK_FEE), over[0].get(S.AVAILABLE)))

print()
print("== Rule 9 again: switched off, the same deduction is declined instead")
held = default_config()
held.fee.force_post_over_limit = False
store = store_mod.DataStore.from_credit_sample(); store.reset_working_state()
before = str(store.schedule[0].get(S.NEXT_DUE, "")).strip()
after_rows, wrote = run_days(store.schedule, held, date(2025, 1, 1), date(2027, 3, 6))
declined = [r for r in wrote if refused(r)]
if not declined:
    fault("Credit Limit", "declined instead", "nothing was declined with force-post off")
else:
    standing = str(after_rows[0].get(S.NEXT_DUE, "")).strip()
    if standing != before:
        fault("Credit Limit", "a refusal moves nothing",
              "the due date moved from %s to %s on a refusal" % (before, standing))
    else:
        ok("turned down, and the due date stands still",
           "%s, still due %s" % (declined[0].get(S.FEE_STATUS), standing))

print()
print("== Rule 15: a decline is retried the next day, not lost")
store = store_mod.DataStore.from_sample(); store.reset_working_state()
row = [r for r in store.schedule if parse_date(r.get(S.NEXT_DUE))][0]
due = parse_date(row.get(S.NEXT_DUE))
config = default_config()
after_fail, failed = run_days([row], config, due, due, succeeds=False)
after_ok, paid = run_days(after_fail, config, due + timedelta(days=1),
                          due + timedelta(days=1), written=failed)
turned_down = [r for r in failed if refused(r)]
took = [r for r in paid if str(r.get(S.FEE_STATUS, "")).strip().lower().startswith("succ")]
if not turned_down:
    fault("Single Card Holder", "a decline is recorded", "TMS said no and nothing was written")
elif str(after_fail[0].get(S.NEXT_DUE, "")).strip() != str(row.get(S.NEXT_DUE, "")).strip():
    fault("Single Card Holder", "a decline moves nothing",
          "the due date moved to %s on a decline" % after_fail[0].get(S.NEXT_DUE))
elif not took:
    fault("Single Card Holder", "a decline is retried",
          "the next day charged nothing")
else:
    ok("declined, then taken the next day", "%s" % took[0].get(S.BANK_FEE))

print()
print("== Rule 7: a product move gives back before it takes")
store = store_mod.DataStore.from_sample(); store.reset_working_state()
moving = [r for r in store.schedule if str(r.get(S.UPGRADE_FROM, "") or "").strip()]
if not moving:
    fault("Single Card Holder", "a move to settle", "no row carries a product move")
else:
    _, wrote = run_days(moving, default_config(), date(2025, 1, 1), date(2032, 12, 31))
    moved = [r for r in wrote if money(r.get(S.REFUND)) > 0]
    if not moved:
        fault("Single Card Holder", "a move refunds", "no record gave anything back")
    else:
        rec = moved[0]
        if money(rec.get(S.BANK_FEE)) <= 0:
            fault("Single Card Holder", "a move then charges",
                  "it gave %s back and charged nothing" % rec.get(S.REFUND))
        else:
            ok("gave back, then charged",
               "%s back, %s charged, on %s"
               % (rec.get(S.REFUND), rec.get(S.BANK_FEE), rec.get(S.TODAY)))

print()
print("== Rule 13: a cancelled card is charged nothing after it")
store = store_mod.DataStore.from_sample(); store.reset_working_state()
done = [r for r in store.schedule if E.is_cancelled(r)]
if not done:
    done = [r for r in store_mod.DataStore.from_never_sample().schedule if E.is_cancelled(r)]
if not done:
    ok("no cancelled row to try", "none of the sheets opens on one")
else:
    _, wrote = run_days(done, default_config(), date(2025, 1, 1), date(2032, 12, 31))
    charged = [r for r in wrote if money(r.get(S.BANK_FEE)) > 0]
    if charged:
        fault("Cancelled", "a cancelled card is the end",
              "%s was charged %s after cancellation"
              % (charged[0].get(S.CARD_HOLDER), charged[0].get(S.BANK_FEE)))
    else:
        ok("nothing after a cancellation", "%d cancelled row(s) tried" % len(done))

print()
print("== Rule 16: the hard block, and the replacement that lifts it")
# Each row of this sheet is a stage of one card's story, so each is put the
# question on its own date rather than replayed from years before it.
store = store_mod.DataStore.from_hard_block_sample(); store.reset_working_state()
config = default_config()
rows = store.schedule
stages = {
    "aging reached the hard block score": (4, date(2029, 3, 5), "HARD_BLOCK"),
    "cancelled by it, waiting on a new plastic": (5, date(2029, 6, 5), "CANCELLED"),
    "the replacement is activated, on the 1st": (6, date(2029, 6, 1), "NOT_DUE"),
    "and the held fee falls on the billing day": (6, date(2029, 6, 5), "DUE"),
    "the year after that, back on the anniversary": (7, date(2030, 3, 5), "DUE"),
}
for what, (index, when, want) in stages.items():
    if index >= len(rows):
        fault("Hard Block Replacement", "the sheet has the stage",
              "there is no row %d" % (index + 1))
        continue
    got = str(E.evaluate(rows[index], when, config).decision).split(".")[-1]
    if got != want:
        fault("Hard Block Replacement", "stage: " + what,
              "row %d on %s gives %s, the rule says %s"
              % (index + 1, when, got, want))
    else:
        ok(what, "row %d on %s -> %s" % (index + 1, when, got))

# and nothing at all is charged while it is blocked or cancelled
for index in (4, 5):
    _, wrote = run_days([rows[index]], config, date(2029, 1, 1), date(2031, 12, 31))
    took = [r for r in wrote if money(r.get(S.BANK_FEE)) > 0]
    if took:
        fault("Hard Block Replacement", "nothing is charged while it is off",
              "row %d was charged %s" % (index + 1, took[0].get(S.BANK_FEE)))
if not [f for f in findings if f[0] == "Hard Block Replacement"]:
    ok("and nothing is charged while it is off", "rows 5 and 6, three years")

print()
print("== The plastic card fee, in its own column")
_, wrote = run_days(rows, config, date(2029, 1, 1), date(2030, 12, 31))
plastic = [r for r in wrote if money(r.get(S.PLASTIC_FEE)) > 0]
if not plastic:
    fault("Hard Block Replacement", "the plastic fee", "no replacement fee was taken")
else:
    rec = plastic[0]
    product = str(rec.get(S.PRODUCT, "")).strip()
    profile = config.catalogue.get(product)
    want = profile.replacement_fee if profile else config.fee.replacement_fee
    when = parse_date(rec.get(S.TODAY))
    activated = parse_date(rec.get(S.ACTIVATION))
    if abs(money(rec.get(S.PLASTIC_FEE)) - want) > 0.5:
        fault("Hard Block Replacement", "the plastic fee",
              "%s taken where %s is %.2f" % (rec.get(S.PLASTIC_FEE), product, want))
    elif money(rec.get(S.BANK_FEE)) > 0:
        fault("Hard Block Replacement", "the plastic fee stands alone",
              "the annual fee was taken on the same record")
    elif when != activated:
        fault("Hard Block Replacement", "the plastic fee's day",
              "taken on %s, the plastic was activated %s" % (when, activated))
    else:
        ok("the plastic fee, on the day it is activated",
           "%s on %s, and nothing else with it" % (rec.get(S.PLASTIC_FEE), when))

# ------------------------------------------------------------------ the replay
print()
print("== The reference workbook, replayed field by field")
store = store_mod.DataStore.from_sample()
store.reset_working_state()
# The sheet was recorded on a flat fee, with no VAT and no waiver, so the
# replay is run on those terms - the same three the Validation screen pins.
terms = default_config()
terms.use_catalogue = False
terms.fee.vat_enabled = False
terms.product.waiver_enabled = False
report = replay(store.schedule, store.reference_deductions, terms)
print("   %d of %d checks match the deduction sheet that shipped"
      % (report.passed, report.total))
if report.passed != report.total:
    for check in report.checks:
        if not check.passed:
            fault("Validation", "replay", repr(check)[:160])

print()
print("=" * 70)
if findings:
    print("  %d thing%s to look at" % (len(findings), "" if len(findings) == 1 else "s"))
    for sheet, rule, detail in findings:
        print("   - [%s] %s: %s" % (sheet, rule, detail))
    sys.exit(1)
print("  every rule holds on every sheet")
print("=" * 70)
