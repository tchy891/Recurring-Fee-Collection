# -*- coding: utf-8 -*-
"""The Lost and Dormant sheet: its due dates, and the replay they come from.

Case 4 - the card is lost two days after activation and never reported, so
nothing in CMS changes and the fee runs on. Case 5 - no transaction for three
months, so the card is dormanted, and the fee runs on through that too.

The sheet is four snapshots of one card, and a snapshot is only worth anything
if it is a state the engine itself would reach. That is what section 2 checks.
"""
import os as _os
# the project root: this file lives in handoff/checks/
PROJECT = _os.path.dirname(_os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__))))

import glob
import io
import sys
from datetime import date, timedelta

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
from rfc import schema as S                                      # noqa: E402
from rfc import store as store_mod                               # noqa: E402
from rfc.config import default_config                            # noqa: E402
from rfc.dateutils import parse_date                             # noqa: E402
from rfc.engine import run_batch                                 # noqa: E402

SHEET = PROJECT + r"\data\Card Holders Fee Schedule - Lost and Dormant"
fails = []


def check(label, got, want):
    ok = got == want
    print(("   [PASS] " if ok else "   [FAIL] ") + label)
    if not ok:
        print("          got  " + repr(got))
        print("          want " + repr(want))
        fails.append(label)


def terms():
    """The sheet as the application loads it: a flat fee, no waiver."""
    cfg = default_config()
    cfg.product.waiver_enabled = False
    return cfg


rows, _ = store_mod.load_sample(SHEET + ".csv", S.SCHEDULE_COLUMNS)

print()
print("== 1. The four snapshots say one thing between them")
check("four card rows, the notes left out", len(rows), 4)
check("one card holder, activated once",
      sorted({(r.get(S.CARD_HOLDER), r.get(S.ACTIVATION)) for r in rows}),
      [("C001", "April 12, 2025")])
check("the opening record has nothing charged on it",
      [rows[0].get(c) or "" for c in (S.NEXT_DUE, S.LAST_DUE, S.LAST_CHARGED)],
      ["", "", ""])
check("the other three are past the activation charge",
      [(r.get(S.NEXT_DUE), r.get(S.LAST_CHARGED)) for r in rows[1:]],
      [("March 5, 2026", "April 12, 2025")] * 3)
check("none of them calls the activation a due date",
      [r.get(S.LAST_DUE) or "" for r in rows], [""] * 4)
check("the lost card is still Active and the dormant one Dormant",
      [r.get(S.CARD_STATUS) for r in rows],
      ["Active", "Active", "Active", "Dormant"])

# 'Due Date to Onwards' always reads forward from the due date on the row.
for i, row in enumerate(rows, 1):
    cover = (row.get(S.COVER_1) or "").strip()
    due = parse_date(row.get(S.NEXT_DUE)) or parse_date(row.get(S.ACTIVATION))
    check("row %d reads its cover forward from %s" % (i, due),
          cover.startswith(str(due.year)) or cover.startswith(due.strftime("%B")),
          True)

print()
print("== 2. Every snapshot is a state the engine actually reaches")
cfg = terms()
after = run_batch([dict(rows[0])], date(2025, 4, 12), cfg, deductions=[]).schedule[0]
for col in (S.NEXT_DUE, S.LAST_DUE, S.LAST_CHARGED):
    check("after the activation charge, %s" % col,
          [after.get(col) or ""] * 3, [r.get(col) or "" for r in rows[1:]])
check("and the fee it took was the annual one, in full",
      run_batch([dict(rows[0])], date(2025, 4, 12), cfg,
                deductions=[]).new_records[0].get(S.BANK_FEE), "5,000.00")

print()
print("== 3. The next due date, replayed night after night")
sched, records, covers = [dict(rows[0])], [], []
day, end = date(2025, 1, 1), date(2031, 12, 31)
while day <= end:
    res = run_batch(sched, day, cfg, deductions=records)
    sched = res.schedule
    for rec in res.new_records:
        records.append(rec)
        covers.append((day, rec.get(S.COVER_1)))
    day += timedelta(days=1)

check("seven years, seven charges", len(covers), 7)
check("the first lands on the activation date, not on an anniversary",
      covers[0][0], date(2025, 4, 12))
check("and buys the year to the day before the next due date",
      covers[0][1], "April 12, 2025 to March 4, 2026")
check("every one after it falls on the billing day of the anniversary month",
      sorted({(d.month, d.day) for d, _ in covers[1:]}), [(3, 5)])
check("one a year, no year missed",
      [d.year for d, _ in covers[1:]], [2026, 2027, 2028, 2029, 2030, 2031])

gaps = []
previous = None
for _, cover in covers:
    start, _, finish = (cover or "").partition(" to ")
    start, finish = parse_date(start), parse_date(finish)
    if previous is not None and (start - previous).days != 1:
        gaps.append((previous, start))
    previous = finish
check("the years paid for tile the timeline, with no gap and no overlap", gaps, [])
check("and the card is left due on its own cycle",
      sched[0].get(S.NEXT_DUE), "March 5, 2032")

print()
print("== 4. Both cases are charged, whatever the status says")
charged = run_batch([dict(r) for r in rows], date(2026, 3, 5), cfg, deductions=[])
check("all four rows are charged on the due date", charged.charged, 4)
check("the dormant card among them",
      [r.get(S.FEE_STATUS) for r in charged.new_records
       if r.get(S.CARD_STATUS) == "Dormant"], ["Success"])
check("and the dormant record says the status it was taken in",
      [("Dormant" in (r.get(S.REMARKS) or "")) for r in charged.new_records
       if r.get(S.CARD_STATUS) == "Dormant"], [True])
check("the three that had already paid move on a year",
      [r.get(S.NEXT_DUE) for r in charged.schedule[1:]], ["March 5, 2027"] * 3)
# The opening record is a card the engine is meeting for the first time, on a
# date its activation is long past: that run takes the fee the activation
# triggered, which leaves the year that fell due the same day still owing.
check("the opening record is caught up as far as its activation",
      charged.schedule[0].get(S.NEXT_DUE), "March 5, 2026")
again = run_batch([dict(r) for r in charged.schedule], date(2026, 3, 5), cfg,
                  deductions=list(charged.new_records))
check("and the next run takes that year and no more",
      (again.charged, again.schedule[0].get(S.NEXT_DUE)), (1, "March 5, 2027"))
third = run_batch([dict(r) for r in again.schedule], date(2026, 3, 5), cfg,
                  deductions=list(charged.new_records) + list(again.new_records))
check("after which the date is settled and nothing more is taken",
      (third.charged, len(third.new_records)), (0, 0))

print()
print("== 5. The .xlsx says exactly what the .csv says")
excel, _ = store_mod.load_any(SHEET + ".xlsx", io.open(SHEET + ".xlsx", "rb").read(),
                              S.SCHEDULE_COLUMNS)
check("same rows", len(excel), len(rows))
check("same cells",
      [(i, c) for i, (a, b) in enumerate(zip(rows, excel), 1)
       for c in S.SCHEDULE_COLUMNS if (a.get(c) or "") != (b.get(c) or "")], [])

print()
print("== 6. The same two conventions, across every sheet that ships")
loose = []
for path in sorted(glob.glob(PROJECT + r""
                             r"\data\Card Holders Fee Schedule*.csv")):
    sheet, _ = store_mod.load_sample(path, S.SCHEDULE_COLUMNS)
    name = path.split(" - ")[-1].replace(".csv", "") or "workbook"
    for i, row in enumerate(sheet, 1):
        activation = parse_date(row.get(S.ACTIVATION))
        next_due = parse_date(row.get(S.NEXT_DUE))
        last_due = parse_date(row.get(S.LAST_DUE))
        last_charged = parse_date(row.get(S.LAST_CHARGED))
        if activation and next_due and next_due > activation and last_charged is None:
            loose.append((name, i, "due date has moved with nothing charged"))
        if last_charged and activation == last_charged and last_due is not None:
            loose.append((name, i, "an activation charge carrying a due date"))
check("no sheet moves a due date without saying what paid for it", loose, [])

print()
print("=" * 62)
if fails:
    print("FAILED %d" % len(fails))
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("all checks passed")
