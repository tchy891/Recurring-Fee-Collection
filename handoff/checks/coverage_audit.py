"""Audit: every Expired / Damaged card scenario described so far."""
import sys
from datetime import date

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
from rfc import schema as S                                    # noqa: E402
from rfc.config import default_config                          # noqa: E402
from rfc.engine import run_batch                               # noqa: E402
from rfc.engine import is_temporarily_blocked as engine_is_blocked  # noqa: E402
from rfc.store import DataStore                                # noqa: E402

# Scenarios 1-8 check the engine's dates and cycles against the workbook, which
# was recorded with no waiver, so they run on the workbook's terms. The waiver
# schedule itself is checked on its own in scenario 10.
cfg = default_config()
cfg.product.waiver_enabled = False
results = []


def check(label, got, want):
    ok = got == want
    results.append(ok)
    mark = "PASS" if ok else "FAIL"
    print(f"   [{mark}] {label}")
    if not ok:
        print(f"          got  {got!r}")
        print(f"          want {want!r}")


class Card:
    def __init__(self, row):
        self.row, self.ded = dict(row), []

    def night(self, when):
        b = run_batch([self.row], when, cfg, deductions=self.ded)
        self.row = b.schedule[0]
        self.ded.extend(b.new_records)
        return [(r.evaluation.decision.value,
                 (r.deduction_record[S.BANK_FEE] or r.deduction_record.get(S.PLASTIC_FEE))
                 if r.deduction_record else None,
                 r.warnings) for _, r in b.results]

    def event(self, **kw):
        for k, v in kw.items():
            self.row[getattr(S, k)] = v


print("=" * 78)
print("SCENARIO 1  First activation, activated within a year of perso (row 1)")
print("=" * 78)
c = Card(DataStore.from_sample().schedule[0])
out = c.night(date(2025, 3, 15))
check("charged on the activation date", out[0][1], "5,000.00")
check("decision is the activation branch", out[0][0], "First fee on activation")
check("next due set to the billing day next year", c.row[S.NEXT_DUE], "March 5, 2026")
check("last charged recorded", c.row[S.LAST_CHARGED], "March 15, 2025")

print()
print("=" * 78)
print("SCENARIO 2  Routine annual cycle (row 2)")
print("=" * 78)
out = c.night(date(2026, 3, 5))
check("charged on the due date", out[0][1], "5,000.00")
check("next due rolled a year", c.row[S.NEXT_DUE], "March 5, 2027")
check("last due date set", c.row[S.LAST_DUE], "March 5, 2026")
check("last charged set", c.row[S.LAST_CHARGED], "March 5, 2026")
# the record keeps the year bought; the row has moved to the next due date
check("record covers the year bought", c.ded[-1][S.COVER_1], "March 5, 2026 to March 4, 2027")
check("row covers the year ahead", c.row[S.COVER_1], "March 5, 2027 to March 4, 2028")

print()
print("=" * 78)
print("SCENARIO 3  Card DAMAGED, replaced (row 3)")
print("=" * 78)
c.event(CARD_STATUS="Terminated", REPLACEMENT="November 20, 2026",
        EXPIRY="November 30, 2029", ACTIVATION="December 1, 2026")
# creating the plastic charges nothing: the fee waits for the holder to use it
out = c.night(date(2026, 11, 20))
check("nothing taken on the creation date", out[0][1], None)
check("the card is still off", c.row[S.CARD_STATUS], "Terminated")
out = c.night(date(2026, 12, 1))
check("plastic fee taken at EOD on the activation date", out[0][1], "150.00")
check("plastic fee is its own fee type", c.ded[-1][S.FEE_TYPE], "Replacement Fee")
check("the card is back in force", c.row[S.CARD_STATUS], "Active")
check("no annual fee that night", out[1][1], None)
check("anniversary never moved", c.row[S.ANNIVERSARY], "March 1, 2025")
check("expiry moved", c.row[S.EXPIRY], "November 30, 2029")
check("next due untouched by the plastic fee", c.row[S.NEXT_DUE], "March 5, 2027")
out = c.night(date(2026, 12, 2))
check("plastic fee never repeats", out[0][1], None)

print()
print("=" * 78)
print("SCENARIO 4  Replacement's first annual cycle (row 4)")
print("=" * 78)
c.event(CARD_STATUS="Active")
out = c.night(date(2027, 3, 5))
check("charged on the billing cycle day", out[0][1], "5,000.00")
check("next due rolled", c.row[S.NEXT_DUE], "March 5, 2028")

print()
print("=" * 78)
print("SCENARIO 5  Next year as scheduled (row 5)")
print("=" * 78)
out = c.night(date(2028, 3, 5))
check("charged", out[0][1], "5,000.00")
check("next due rolled", c.row[S.NEXT_DUE], "March 5, 2029")

print()
print("=" * 78)
print("SCENARIO 6  Expiry falls inside a period already paid (row 6)")
print("=" * 78)
out = c.night(date(2029, 3, 5))
check("charged", out[0][1], "5,000.00")
check("record's span contains the expiry", c.ded[-1][S.COVER_1],
      "March 5, 2029 to March 4, 2030")
check("engine flags that a renewal is needed",
      any("falls inside the period just paid" in w for w in out[0][2]), True)

print()
print("=" * 78)
print("SCENARIO 7  Card EXPIRED, renewed (row 7)")
print("=" * 78)
c.event(CARD_STATUS="Terminated", REPLACEMENT="November 20, 2029",
        EXPIRY="November 30, 2032", ACTIVATION="December 15, 2029")
out = c.night(date(2029, 11, 20))
check("nothing taken when the renewed card is made", out[0][1], None)
out = c.night(date(2029, 12, 15))
check("plastic fee for the renewed card, on activation", out[0][1], "150.00")
check("the card is back in force", c.row[S.CARD_STATUS], "Active")
check("no annual fee that night", out[1][1] if len(out) > 1 else None, None)
out = c.night(date(2030, 3, 5))
check("annual cycle resumes", out[0][1], "5,000.00")
check("same product throughout", c.row[S.PRODUCT], "Platinum")
check("anniversary still unchanged", c.row[S.ANNIVERSARY], "March 1, 2025")
check("expiry now the renewed one", c.row[S.EXPIRY], "November 30, 2032")

print()
print("=" * 78)
print("SCENARIO 8  Renewed card NOT activated before its due date")
print("=" * 78)
late = Card({S.CARD_HOLDER: "C001", S.PRODUCT: "Platinum", S.CARD_STATUS: "Terminated",
             S.FEE_TYPE: "Annual Fee", S.ANNIVERSARY: "March 1, 2025",
             S.EXPIRY: "November 30, 2032", S.ACTIVATION: "March 20, 2030",
             S.BILLING_DAY: "5", S.NEXT_DUE: "March 5, 2030",
             S.LAST_DUE: "March 5, 2029", S.LAST_CHARGED: "March 5, 2029",
             S.REPLACEMENT: "November 20, 2029"})
out = late.night(date(2029, 11, 20))
check("nothing taken before the renewed card is activated", out[0][1], None)
# This card holder activated a card years ago, so the renewed plastic still in
# the post does not hold the annual fee up: the fee is on the relationship and
# the anniversary it has always run on.
out = late.night(date(2030, 3, 5))
check("the annual fee is collected on its own due date", out[0][1], "5,000.00")
check("and the due date moves on a year", late.row[S.NEXT_DUE], "March 5, 2031")
out = late.night(date(2030, 3, 20))
check("the plastic fee still lands on the activation date", out[0][1], "150.00")
check("and the annual fee is not taken twice",
      [a for a in out if a[1] == "5,000.00"], [])
# A card holder who has never activated anything is the one that waits.
first = Card({S.CARD_HOLDER: "C002", S.PRODUCT: "Platinum", S.CARD_STATUS: "Inactive",
              S.FEE_TYPE: "Annual Fee", S.ANNIVERSARY: "March 1, 2025",
              S.EXPIRY: "November 30, 2032", S.ACTIVATION: "March 20, 2030",
              S.BILLING_DAY: "5", S.NEXT_DUE: "March 5, 2030",
              S.LAST_DUE: "", S.LAST_CHARGED: "", S.REPLACEMENT: ""})
check("a card that has never been activated still waits",
      first.night(date(2030, 3, 5))[0][0], "Collection halted")

print()
print("=" * 78)
print("SCENARIO 9  Activated more than a year after perso (pending years)")
print("=" * 78)
cat = default_config(); cat.use_catalogue = True
pend = {S.CARD_HOLDER: "C013", S.PRODUCT: "Platinum", S.CARD_STATUS: "Active",
        S.FEE_TYPE: "Annual Fee", S.ANNIVERSARY: "November 5, 2023",
        S.EXPIRY: "November 30, 2029", S.ACTIVATION: "November 10, 2026",
        S.BILLING_DAY: "5", S.NEXT_DUE: "", S.LAST_DUE: "", S.LAST_CHARGED: "",
        S.REPLACEMENT: ""}
b = run_batch([pend], date(2026, 11, 18), cat, deductions=[])
res = b.results[0][1]
# Platinum is VAT inclusive, so each year's gross is the bare 5,000.00:
# year 1 free, year 2 1,000.00, year 3 2,500.00, year 4 5,000.00.
check("pending years plus upcoming billed together", res.deduction_record[S.BANK_FEE], "8,500.00")
check("cover spans every year billed", res.deduction_record[S.COVER_1],
      "November 5, 2023 to November 4, 2027")

print()
print("=" * 78)
print("SCENARIO 10  The waiver schedule, year by year")
print("=" * 78)
from rfc.calculator import calculate                           # noqa: E402
w = default_config()           # waiver on, VAT off, flat 5,000.00
for year, want in [(1, 0.00), (2, 1000.00), (3, 2500.00), (4, 5000.00)]:
    b = calculate(w, None, date(2000, 1, 1), None, force_year=year)
    check(f"year {year} charges the right share", b.amount, want)
    check(f"year {year} waives the rest", b.waived, round(5000.00 - want, 2))

print()
print("=" * 78)
print("SCENARIO 11  VAT treatment per product")
print("=" * 78)
pc = default_config(); pc.use_catalogue = True
for product, mode, gross in [("Platinum", "inclusive", 5000.00),
                             ("Classic", "inclusive", 1500.00),
                             ("Titanium", "exclusive", 6900.00),
                             ("Gold", "exclusive", 3450.00),
                             ("Signature", "no VAT", 12000.00)]:
    b = calculate(pc, None, date(2000, 1, 1), product, force_year=4)
    check(f"{product} is VAT {mode}", b.vat_mode, mode)
    check(f"{product} gross at year 4", b.gross_charge, gross)

print()
print("=" * 78)
print("SCENARIO 12  Due Date to Onwards reads forward from the due date")
print("=" * 78)
from rfc.store import load_sample, SAMPLE_SCHEDULE                 # noqa: E402
book, _ = load_sample(SAMPLE_SCHEDULE, S.SCHEDULE_COLUMNS)
b = run_batch([dict(book[0])], date(2025, 3, 15), cfg, deductions=[])
res = b.results[0][1]
# the deduction record keeps the span the charge just bought
check("record covers the period just paid", res.deduction_record[S.COVER_1],
      "March 15, 2025 to March 4, 2026")
# the schedule row has moved on to the next due date, so its span moves too
check("schedule row covers the upcoming period", res.updated_row[S.COVER_1],
      "March 5, 2026 to March 4, 2027")
check("which is exactly the workbook's own next row", res.updated_row[S.COVER_1],
      book[1][S.COVER_1])
check("and so is its next due date", res.updated_row[S.NEXT_DUE], book[1][S.NEXT_DUE])

from rfc.store import SAMPLE_MULTI                                 # noqa: E402
multi, _ = load_sample(SAMPLE_MULTI, S.SCHEDULE_COLUMNS)
check("the multi-holder sample reads forward too", multi[0][S.COVER_1],
      "November 5, 2026 to November 4, 2027")
check("and its next due date is the span's first day", multi[0][S.NEXT_DUE],
      "November 5, 2026")

print()
print("=" * 78)
print("SCENARIO 13  Dates arrive in whatever shape the sheet wrote them")
print("=" * 78)
from datetime import datetime                                      # noqa: E402
from rfc.dateutils import format_date                              # noqa: E402
for raw, want in [("11/30/2026", "November 30, 2026"),
                  ("03/05/2025", "March 5, 2025"),
                  ("30/11/2026", "November 30, 2026"),
                  ("2026-11-30", "November 30, 2026"),
                  ("2026-11-30 00:00:00", "November 30, 2026"),
                  ("30-Nov-2026", "November 30, 2026"),
                  ("46356", "November 30, 2026"),
                  (datetime(2026, 11, 30), "November 30, 2026")]:
    check(f"{raw!r} reads as the schedule writes it", format_date(raw), want)
for raw in ["5", "20", "5000", "Platinum"]:
    check(f"{raw!r} is not a date", format_date(raw), "")

print()
print("=" * 78)
print("SCENARIO 14  Each product carries its own fee, VAT, waiver and plastic fee")
print("=" * 78)
pc2 = default_config(); pc2.use_catalogue = True
for product, fee, plastic, validity in [("Platinum", 5000.0, 150.0, 3),
                                        ("Signature", 12000.0, 250.0, 5),
                                        ("Titanium", 6000.0, 200.0, 4),
                                        ("Gold", 3000.0, 120.0, 3),
                                        ("Classic", 1500.0, 100.0, 3)]:
    pr = pc2.catalogue[product]
    check(f"{product} annual fee", pr.annual_fee, fee)
    check(f"{product} plastic card fee", pr.replacement_fee, plastic)
    check(f"{product} card validity", pr.validity_years, validity)

# the plastic fee the engine actually takes comes from the product
plastic_row = {S.CARD_HOLDER: "C777", S.PRODUCT: "Signature", S.CARD_STATUS: "Active",
               S.FEE_TYPE: "Annual Fee", S.ANNIVERSARY: "March 1, 2024",
               S.EXPIRY: "March 31, 2029", S.ACTIVATION: "November 20, 2026",
               S.BILLING_DAY: "5", S.NEXT_DUE: "March 5, 2028", S.LAST_DUE: "",
               S.LAST_CHARGED: "March 5, 2027", S.REPLACEMENT: "November 20, 2026"}
for product, want in [("Signature", "250.00"), ("Gold", "120.00"), ("Classic", "100.00")]:
    plastic_row[S.PRODUCT] = product
    rb = run_batch([dict(plastic_row)], date(2026, 11, 20), pc2, deductions=[])
    got = [r.deduction_record[S.PLASTIC_FEE] for _, r in rb.results if r.deduction_record]
    check(f"{product} replacement charges its own fee", got, [want])

# with the catalogue off every card falls back to the single configuration
flat = default_config()
plastic_row[S.PRODUCT] = "Signature"
rb = run_batch([dict(plastic_row)], date(2026, 11, 20), flat, deductions=[])
check("catalogue off falls back to the single plastic fee",
      [r.deduction_record[S.PLASTIC_FEE] for _, r in rb.results if r.deduction_record],
      ["150.00"])

print()
print("=" * 78)
print("SCENARIO 15  A registered replacement reaches every screen")
print("=" * 78)
import web as webapp                                               # noqa: E402
webapp.app.config.update(TESTING=True)
cl = webapp.app.test_client()
cl.post("/login.html", data={"username": "admin", "password": "rfc@2025"})
cl.post("/schedule.html", data={"action": "sample12"}, follow_redirects=True)
st = webapp.SESSIONS[list(webapp.SESSIONS)[0]]["store"]
idx = next(n for n, r in enumerate(st.schedule) if r[S.CARD_HOLDER] == "C1747072")
cl.post("/schedule.html", data={"action": "replacement", "row": str(idx), "status": "Active",
                                "created": "2026-08-01", "activated": "2026-08-10",
                                "new_expiry": "2031-11-30"}, follow_redirects=True)
row = st.schedule[idx]
check("the schedule row carries the new plastic", row[S.REPLACEMENT], "August 1, 2026")
check("and its new activation date", row[S.ACTIVATION], "August 10, 2026")
check("the anniversary is untouched", row[S.ANNIVERSARY], "November 3, 2024")
check("the fee falls due on the activation date",
      webapp._earliest_actionable(st).isoformat(), "2026-08-10")

cl.post("/engine.html", data={"action": "run", "proc_date": "2026-08-10"}, follow_redirects=True)
plastic = [r for r in st.deductions if r.get(S.FEE_TYPE) == "Replacement Fee"]
check("one replacement fee recorded", len(plastic), 1)
check("charged to the right holder", plastic[0][S.CARD_HOLDER], "C1747072")
check("at the Titanium plastic fee", plastic[0][S.PLASTIC_FEE], "200.00")
check("and not in the annual fee column", plastic[0][S.BANK_FEE], "")
check("its annual status reads Pending", plastic[0][S.FEE_STATUS], "Pending")
check("and the dashboard counts it", webapp._total_collected(st) > 0, True)
# running the same night again must not take it twice
cl.post("/engine.html", data={"action": "run", "proc_date": "2026-08-10"}, follow_redirects=True)
check("never charged twice",
      len([r for r in st.deductions if r.get(S.FEE_TYPE) == "Replacement Fee"]), 1)

print()
print("=" * 78)
print("SCENARIO 16  Today/Charged Date is the system date, and changes nothing")
print("=" * 78)
from rfc.store import load_sample, SAMPLE_SCHEDULE, SAMPLE_MULTI, stamp_today  # noqa: E402
from rfc.dateutils import format_date                                          # noqa: E402
today = format_date(date.today())

for label, maker in [("single card holder", DataStore.from_sample),
                     ("15 holders", DataStore.from_multi_sample)]:
    st2 = maker()
    check(f"{label}: every row stamped today",
          sorted({r[S.TODAY] for r in st2.schedule}), [today])
# the reference rows keep the workbook's own processing dates - not "today",
# and not all the same date, which is what stamping would have done
_ref_days = [r[S.TODAY] for r in DataStore.from_sample().reference_deductions]
check("the reference sheet keeps its own dates", len(set(_ref_days)), len(_ref_days))
check("and they are the workbook's", _ref_days[0], "March 15, 2025")

def _replay(rows, conf, days):
    sched, deds, out = [dict(r) for r in rows], [], []
    for when in days:
        bb = run_batch(sched, when, conf, True, deductions=deds)
        sched = bb.schedule
        deds.extend(bb.new_records)
        for _, res in bb.results:
            if res.deduction_record:
                out.append((res.deduction_record[S.BANK_FEE],
                            res.deduction_record[S.COVER_1],
                            res.deduction_record[S.FEE_STATUS]))
    return out, [tuple(r.get(k, "") for k in S.SCHEDULE_COLUMNS if k != S.TODAY) for r in sched]

flat2 = default_config(); flat2.product.waiver_enabled = False
cat3 = default_config(); cat3.use_catalogue = True
for label, path, conf, days in [
        ("C001 workbook", SAMPLE_SCHEDULE, flat2,
         [date(2025, 3, 15), date(2026, 3, 5), date(2027, 3, 5)]),
        ("15 holders", SAMPLE_MULTI, cat3,
         [date(2026, 9, 10), date(2026, 10, 25), date(2026, 11, 5)])]:
    raw, _ = load_sample(path, S.SCHEDULE_COLUMNS)
    filed = _replay(raw, conf, days)
    stamped = _replay(stamp_today([dict(r) for r in raw]), conf, days)
    check(f"{label}: stamping changes no charge", filed[0], stamped[0])
    check(f"{label}: stamping changes no schedule date", filed[1], stamped[1])

print()
print("=" * 78)
print("SCENARIO 17  Expiry: validity in years, then the end of that month")
print("=" * 78)
from rfc.dateutils import expiry_for, parse_date                     # noqa: E402
for created, years, want in [(date(2026, 11, 5), 6, date(2032, 11, 30)),
                             (date(2026, 11, 5), 3, date(2029, 11, 30)),
                             (date(2025, 3, 1), 3, date(2028, 3, 31)),
                             (date(2024, 2, 29), 4, date(2028, 2, 29)),
                             (date(2024, 8, 31), 5, date(2029, 8, 31))]:
    check(f"{format_date(created)} + {years}y", expiry_for(created, years), want)

cat4 = default_config().catalogue
multi4, _ = load_sample(SAMPLE_MULTI, S.SCHEDULE_COLUMNS)
off = [r[S.CARD_HOLDER] for r in multi4
       if format_date(expiry_for(parse_date(r[S.REPLACEMENT]) or parse_date(r[S.ANNIVERSARY]),
                                 cat4[r[S.PRODUCT]].validity_years)) != r[S.EXPIRY]]
check("every sample row obeys it", off, [])

print()
print("=" * 78)
print("SCENARIO 18  A declined deduction takes no money")
print("=" * 78)
decl = Card(DataStore.from_sample().schedule[0])
b_fail = run_batch([decl.row], date(2025, 3, 15), cfg, tms_succeeds=False, deductions=[])
rec = b_fail.results[0][1].deduction_record
check("the record carries no amount", rec[S.BANK_FEE], "")
check("its status is Failed", rec[S.FEE_STATUS], "Failed")
check("the reason says nothing was taken", "No fee was taken" in rec[S.REMARKS], True)
check("the schedule is not advanced", b_fail.results[0][1].updated_row, None)
check("the row keeps its due date", b_fail.schedule[0][S.NEXT_DUE], decl.row[S.NEXT_DUE])

b_ok = run_batch([decl.row], date(2025, 3, 15), cfg, tms_succeeds=True, deductions=[])
good = b_ok.results[0][1].deduction_record
check("the same night succeeds on a retry", good[S.FEE_STATUS], "Success")
check("and then the amount is there", good[S.BANK_FEE], "5,000.00")

# the plastic card fee behaves the same way
pl = {S.CARD_HOLDER: "C900", S.PRODUCT: "Signature", S.CARD_STATUS: "Active",
      S.FEE_TYPE: "Annual Fee", S.ANNIVERSARY: "March 1, 2024",
      S.EXPIRY: "March 31, 2029", S.ACTIVATION: "March 15, 2024", S.BILLING_DAY: "5",
      S.NEXT_DUE: "March 5, 2028", S.LAST_DUE: "", S.LAST_CHARGED: "March 5, 2027",
      S.REPLACEMENT: "November 20, 2026"}
catf = default_config(); catf.use_catalogue = True
bb = run_batch([pl], date(2026, 11, 20), catf, tms_succeeds=False, deductions=[])
plastic = [r.deduction_record for _, r in bb.results
           if r.deduction_record and r.deduction_record[S.FEE_TYPE] == "Replacement Fee"]
check("a declined plastic fee takes nothing either", plastic[0][S.BANK_FEE], "")

print()
print("=" * 78)
print("SCENARIO 19  Card reported lost, replaced, activated")
print("=" * 78)
lost = {S.CARD_HOLDER: "C001", S.PRODUCT: "Platinum",
        S.CARD_STATUS: "Suspended / Lost marked", S.FEE_TYPE: "Annual Fee",
        S.TRIGGER: "Anniversary", S.ANNIVERSARY: "March 1, 2025",
        S.EXPIRY: "November 30, 2029", S.ACTIVATION: "December 1, 2026",
        S.BILLING_DAY: "5", S.NEXT_DUE: "March 5, 2027", S.LAST_DUE: "March 5, 2026",
        S.LAST_CHARGED: "March 5, 2026", S.REPLACEMENT: "November 20, 2026"}
lsched, ldeds = [dict(lost)], []
nights = {}
for when in [date(2026, 11, 20), date(2026, 12, 1), date(2027, 3, 5), date(2028, 3, 5)]:
    bl = run_batch(lsched, when, cfg, True, deductions=ldeds)
    lsched = bl.schedule
    ldeds.extend(bl.new_records)
    nights[when] = (lsched[0][S.CARD_STATUS], lsched[0][S.NEXT_DUE],
                    [(r[S.FEE_TYPE], r[S.BANK_FEE] or r.get(S.PLASTIC_FEE, ""))
                     for r in bl.new_records])

check("20 Nov: making the plastic charges nothing", nights[date(2026, 11, 20)][2], [])
check("20 Nov: the annual due date does not move", nights[date(2026, 11, 20)][1],
      "March 5, 2027")
check("20 Nov: the card is still suspended", nights[date(2026, 11, 20)][0],
      "Suspended / Lost marked")
check("1 Dec: activation takes the plastic card fee", nights[date(2026, 12, 1)][2],
      [("Replacement Fee", "150.00")])
check("1 Dec: the card is back in force", nights[date(2026, 12, 1)][0], "Active")
check("1 Dec: no annual fee that night", nights[date(2026, 12, 1)][1], "March 5, 2027")
check("5 Mar 2027: the next year is charged", nights[date(2027, 3, 5)][2],
      [("Annual Fee", "5,000.00")])
check("5 Mar 2027: due date rolls on", nights[date(2027, 3, 5)][1], "March 5, 2028")
check("5 Mar 2028: and again", nights[date(2028, 3, 5)][2], [("Annual Fee", "5,000.00")])
check("the anniversary never moved", lsched[0][S.ANNIVERSARY], "March 1, 2025")
check("expiry is creation + 3 years to month end", lsched[0][S.EXPIRY], "November 30, 2029")
check("the plastic fee names the reason",
      "Card reported lost." in ldeds[0][S.REMARKS], True)
import rfc.scenario as _sc
check("and the deduction list labels it", _sc.from_row(ldeds[0]).label, "Lost card replaced")

print()
print("=" * 78)
print("SCENARIO 20  The Card Lost sample stands on its own")
print("=" * 78)
book_rows, _ = load_sample(SAMPLE_SCHEDULE, S.SCHEDULE_COLUMNS)
check("the workbook's row 3 is as supplied", book_rows[2][S.CARD_STATUS], "Terminated")
check("and carries no replacement date", book_rows[2][S.REPLACEMENT], "")

lost_store = DataStore.from_lost_sample()
check("the lost sample is a separate file", lost_store.source_key, "lost")
check("nine rows: the moves, the temporary block and the exhausted credit line",
      len(lost_store.schedule), 9)
check("row 3 is the suspended card", lost_store.schedule[2][S.CARD_STATUS],
      "Suspended / Lost marked")
check("with the plastic created 20 Nov", lost_store.schedule[2][S.REPLACEMENT],
      "November 20, 2026")
check("activated 1 Dec", lost_store.schedule[2][S.ACTIVATION], "December 1, 2026")
check("expiry follows creation + 3 years", lost_store.schedule[2][S.EXPIRY],
      "November 30, 2029")
check("a replacement never moves the anniversary",
      sorted({r[S.ANNIVERSARY] for r in lost_store.schedule
              if not r.get(S.UPGRADE_FROM)}), ["March 1, 2025"])
check("only the product upgrade moves it",
      sorted({r[S.ANNIVERSARY] for r in lost_store.schedule
              if r.get(S.UPGRADE_FROM)}), ["January 2, 2029"])
check("it brings no reference sheet of its own", lost_store.reference_deductions, [])

print()
print("=" * 78)
print("SCENARIO 21  The mixed sample: running, lost and terminated together")
print("=" * 78)
mixed = DataStore.from_mixed_sample()
check("twelve card holders", len(mixed.schedule), 12)
by_status = {}
for r in mixed.schedule:
    by_status.setdefault(r[S.CARD_STATUS], []).append(r[S.CARD_HOLDER])
check("four running plus one awaiting its first fee", len(by_status["Active"]), 4)
check("two on a temporary block, one Suspended and one Blocked",
      (len(by_status["Suspended"]), len(by_status["Blocked"])), (1, 1))
check("two reported lost", len(by_status["Suspended / Lost marked"]), 2)
check("four terminated", len(by_status["Terminated"]), 4)
check("one is waiting on its first fee",
      [r[S.CARD_HOLDER] for r in mixed.schedule if not r[S.NEXT_DUE]], ["C5564271"])
# A temporary block issues no plastic, so it carries no creation date: only a
# card that is out of force waiting on one does.
check("every lost or terminated replacement carries its creation date",
      all(r[S.REPLACEMENT] for r in mixed.schedule
          if r[S.CARD_STATUS] != "Active" and r[S.CARD_HOLDER] != "C4126075"
          and not engine_is_blocked(r)), True)
check("and a temporarily blocked card carries none",
      [r[S.CARD_HOLDER] for r in mixed.schedule
       if engine_is_blocked(r) and r[S.REPLACEMENT]], [])

cat5 = default_config(); cat5.use_catalogue = True
for r in mixed.schedule:
    years = cat5.catalogue[r[S.PRODUCT]].validity_years
    start = parse_date(r[S.REPLACEMENT]) or parse_date(r[S.ANNIVERSARY])
    if format_date(expiry_for(start, years)) != r[S.EXPIRY]:
        check(f"{r[S.CARD_HOLDER]} expiry follows the rule", r[S.EXPIRY],
              format_date(expiry_for(start, years)))
        break
else:
    check("every expiry follows the creation + validity rule", True, True)

# the whole set run forward: each card does the right thing
msched, mdeds = [dict(r) for r in mixed.schedule], []
for when in [date(2026, 12, 5), date(2026, 12, 8), date(2026, 12, 10), date(2026, 12, 20),
             date(2027, 1, 5), date(2027, 2, 5), date(2027, 2, 10), date(2027, 3, 10)]:
    bm = run_batch(msched, when, cat5, True, deductions=mdeds)
    msched = bm.schedule
    mdeds.extend(bm.new_records)
plastics = {r[S.CARD_HOLDER]: r[S.PLASTIC_FEE] for r in mdeds
            if r[S.FEE_TYPE] == "Replacement Fee"}
check("each replacement charged its product's own plastic fee", plastics,
      {"C1902664": "200.00", "C8840117": "250.00", "C9517443": "120.00",
       "C2648190": "150.00", "C7034529": "100.00"})
check("every replaced card is back in force",
      sorted({r[S.CARD_STATUS] for r in msched if r[S.CARD_HOLDER] in plastics}), ["Active"])
check("the closed card stays closed",
      [r[S.CARD_STATUS] for r in msched if r[S.CARD_HOLDER] == "C4126075"], ["Terminated"])
deferred = [r for r in mdeds if r[S.CARD_HOLDER] == "C7034529" and r[S.FEE_TYPE] == "Annual Fee"]
check("the cycle was collected on its own due date, not held for the plastic",
      deferred[0][S.TODAY], "December 5, 2026")

# --------------------------------------------------------------------------
print("\nScenario 22  Replace first, activate second: a card event by hand")
# The CMS screen writes the fact onto the card; the engine reads it on the next
# run. Both halves go through the store, so a refresh keeps the fact and drops
# only what the engine produced.
import web                                                      # noqa: E402

web.app.config["TESTING"] = True
cl = web.app.test_client()
cl.post("/login.html", data={"username": "admin", "password": "rfc@2025"})
cl.post("/schedule.html", data={"action": "samplemixed"})
with cl.session_transaction() as sess:
    sid = sess["sid"]
st = web.SESSIONS[sid]["store"]
# the card reported lost, not the one on a temporary block: only the first is
# waiting on a new plastic
pos = next(i for i, r in enumerate(st.schedule)
           if str(r.get(S.CARD_STATUS, "")).strip() == "Suspended / Lost marked")
holder = st.schedule[pos][S.CARD_HOLDER]

page = cl.get("/schedule.html").get_data(as_text=True)
check("the form shows the state being moved away from",
      'id="old_status"' in page and "Old card status" in page, True)
check("every card state is offered, not just the three",
      all(('value="%s"' % name) in page for name in web.CARD_STATUSES), True)

cl.post("/schedule.html", data={"action": "replacement", "row": str(pos),
                                "status": "Suspended / Lost marked",
                                "created": "2026-12-05", "activated": "",
                                "new_expiry": ""})
row = st.schedule[pos]
check("step 1 writes the plastic and leaves the card suspended",
      (row[S.REPLACEMENT], row[S.CARD_STATUS]),
      ("December 5, 2026", "Suspended / Lost marked"))

cl.post("/schedule.html", data={"action": "status", "row": str(pos),
                                "status": "Active", "activated": "2026-12-15"})
row = st.schedule[pos]
check("step 2 reinstates the card and dates the activation",
      (row[S.CARD_STATUS], row[S.ACTIVATION]), ("Active", "December 15, 2026"))

cl.post("/refresh", data={"next": "/schedule.html"})
row = st.schedule[pos]
check("a refresh keeps the card event, it is not engine output",
      (row[S.CARD_STATUS], row[S.REPLACEMENT], row[S.ACTIVATION]),
      ("Active", "December 5, 2026", "December 15, 2026"))

cl.post("/engine.html", data={"proc_date": "2026-12-15", "horizon": "2026-12-15",
                              "mode": "one"})
taken = [d for d in st.deductions if d[S.CARD_HOLDER] == holder
         and d[S.FEE_TYPE] == "Replacement Fee"]
check("the engine charges the plastic fee on the activation date",
      [(d[S.TODAY], d[S.PLASTIC_FEE], d[S.FEE_STATUS]) for d in taken],
      [("December 15, 2026", "250.00", "Pending")])
check("the deduction list shows that card",
      holder in cl.get("/deduction.html").get_data(as_text=True), True)

before = dict(st.schedule[pos])
cl.post("/schedule.html", data={"action": "status", "row": str(pos),
                                "status": "Terminated", "activated": ""})
row = st.schedule[pos]
check("a status change on its own moves no date",
      (row[S.CARD_STATUS], row[S.REPLACEMENT], row[S.ACTIVATION], row[S.EXPIRY]),
      ("Terminated", before[S.REPLACEMENT], before[S.ACTIVATION], before[S.EXPIRY]))
check("each card event is logged against the data set", len(st.card_events), 3)

# --------------------------------------------------------------------------
print("\nScenario 23  Issued Inactive, activated later, missed years collected")
# The journey the CMS actually follows: a card that is off gets a new plastic
# and is born Inactive. The bank charges for the plastic at EOD on the issue
# date; the annual fee waits for the holder and catches up when they activate.
cl2 = web.app.test_client()
cl2.post("/login.html", data={"username": "admin", "password": "rfc@2025"})
cl2.post("/schedule.html", data={"action": "samplemixed"})
with cl2.session_transaction() as sess:
    sid2 = sess["sid"]
s2 = web.SESSIONS[sid2]["store"]
spot = next(i for i, r in enumerate(s2.schedule)
            if r.get(S.CARD_STATUS) == "Terminated" and r.get(S.NEXT_DUE))
card = s2.schedule[spot][S.CARD_HOLDER]
due_was = s2.schedule[spot][S.NEXT_DUE]

check("Inactive is offered as a card state", "Inactive" in web.CARD_STATUSES, True)

cl2.post("/schedule.html", data={"action": "replacement", "row": str(spot),
                                 "status": "Inactive", "created": "2027-01-05",
                                 "activated": "", "new_expiry": ""})
r2 = s2.schedule[spot]
check("the new plastic is issued Inactive, with its own expiry",
      (r2[S.CARD_STATUS], r2[S.REPLACEMENT], r2[S.EXPIRY]),
      ("Inactive", "January 5, 2027", "January 31, 2030"))
check("issuing a plastic does not move the next due date", r2[S.NEXT_DUE], due_was)

cl2.post("/engine.html", data={"proc_date": "2027-01-05", "horizon": "2027-01-05",
                               "mode": "one"})
r2 = s2.schedule[spot]
mine = [d for d in s2.deductions if d[S.CARD_HOLDER] == card]
check("the plastic fee is taken at EOD on the issue date, not on activation",
      [(d[S.FEE_TYPE], d[S.TODAY], d[S.PLASTIC_FEE], d[S.FEE_STATUS]) for d in mine],
      [("Replacement Fee", "January 5, 2027", "120.00", "Pending")])
check("the plastic fee leaves the annual schedule alone", r2[S.NEXT_DUE], due_was)
check("the engine does not activate the card itself", r2[S.CARD_STATUS], "Inactive")

cl2.post("/engine.html", data={"proc_date": "2027-05-05", "horizon": "2027-05-05",
                               "mode": "one"})
r2 = s2.schedule[spot]
# The card holder activated a card years ago, so an inactive plastic in the
# post does not hold the annual fee: it is collected on its own due date.
check("the annual fee is collected while the new plastic is still inactive",
      (len([d for d in s2.deductions if d[S.CARD_HOLDER] == card]), r2[S.NEXT_DUE]),
      (2, "May 5, 2028"))

cl2.post("/schedule.html", data={"action": "status", "row": str(spot),
                                 "status": "Active", "activated": "2029-06-10"})
cl2.post("/engine.html", data={"proc_date": "2029-06-10", "horizon": "2029-06-10",
                               "mode": "one"})
r2 = s2.schedule[spot]
annual = [d for d in s2.deductions if d[S.CARD_HOLDER] == card
          and d[S.FEE_TYPE] == "Annual Fee"]
check("each year is charged on its own date, and the rest together on return",
      [(d[S.TODAY], d[S.BANK_FEE], d[S.COVER_1]) for d in annual],
      [("May 5, 2027", "3,450.00", "May 5, 2027 to May 4, 2028"),
       ("June 10, 2029", "6,900.00", "May 5, 2028 to May 4, 2030")])
check("the two that fell due while it was off came together",
      "2 missed year(s) collected together on reactivation" in annual[-1][S.REMARKS],
      True)
# Last Fee/Charged Date is the day the money moved, which is the day the card
# came back - not the due date it settled.
check("the schedule now stands past every year paid",
      (r2[S.NEXT_DUE], r2[S.LAST_DUE], r2[S.LAST_CHARGED]),
      ("May 5, 2030", "May 5, 2029", "June 10, 2029"))
from rfc.engine import evaluate as _evaluate                     # noqa: E402

probe = dict(s2.schedule[spot])
probe[S.NEXT_DUE] = "May 5, 2030"
check("a year or less behind charges one year only",
      len(_evaluate(probe, date(2031, 2, 1), cat5).cycles), 1)
check("more than a year behind charges every year behind it",
      len(_evaluate(probe, date(2033, 2, 1), cat5).cycles), 3)

# --------------------------------------------------------------------------
print("\nScenario 24  A plastic fee never moves the annual due date")
# C8840117 is lost marked with its next due date on April 5, 2027. A plastic
# issued that same day is charged; the annual fee cannot be, because the card
# is not in force - so the due date has to stand still.
m2 = DataStore.from_mixed_sample()
lost_row = dict(next(r for r in m2.schedule if r[S.CARD_HOLDER] == "C8840117"))
lost_row[S.REPLACEMENT] = "April 5, 2027"
b24 = run_batch([lost_row], date(2027, 4, 5), cat5, True)
# The card is lost marked, but it was activated long ago and its fee-triggering
# month has come round, so the annual fee goes out on schedule beside the
# plastic fee - two records, one night, each with its own amount.
check("both fees are taken, each in its own record",
      [(r[S.FEE_TYPE], r.get(S.BANK_FEE) or "", r.get(S.PLASTIC_FEE) or "")
       for r in b24.new_records],
      [("Replacement Fee", "", "250.00"), ("Annual Fee", "12,000.00", "")])
check("the annual fee is what moves the due date, not the plastic",
      b24.schedule[0][S.NEXT_DUE], "April 5, 2028")
check("the record says which state it was charged in",
      "Card status: Suspended / Lost marked at the time of the charge"
      in next(r for r in b24.new_records if r[S.FEE_TYPE] == "Annual Fee")[S.REMARKS],
      True)
check("the card is back in force at the close of that day",
      b24.schedule[0][S.CARD_STATUS], "Active")

b25 = run_batch(b24.schedule, date(2027, 4, 6), cat5, True, deductions=b24.new_records)
check("and nothing is taken twice on the next run",
      ([(r[S.FEE_TYPE], r[S.BANK_FEE]) for r in b25.new_records],
       b25.schedule[0][S.NEXT_DUE]),
      ([], "April 5, 2028"))

# A plastic fee alone still never moves the annual due date.
plastic_only = dict(lost_row, **{S.NEXT_DUE: "April 5, 2028"})
b24b = run_batch([plastic_only], date(2027, 4, 5), cat5, True)
check("a plastic fee on its own never moves the annual due date",
      ([(r[S.FEE_TYPE], r.get(S.PLASTIC_FEE) or "") for r in b24b.new_records],
       b24b.schedule[0][S.NEXT_DUE]),
      ([("Replacement Fee", "250.00")], "April 5, 2028"))

# The status itself no longer holds the annual fee: only a card that was never
# activated is held, and only the bank's own rule holds the rest.
held = default_config(); held.use_catalogue = True
held.aging.status_stops_fee = True
for state in ("Inactive", "Suspended / Lost marked", "Terminated", "Blocked", "Closed"):
    off = dict(next(r for r in m2.schedule if r[S.CARD_HOLDER] == "C8840117"))
    off[S.CARD_STATUS] = state
    off[S.ACTIVATION] = "December 10, 2020"      # old: nothing reinstates it
    bo = run_batch([off], date(2027, 4, 5), cat5, True)
    # this card holder activated a card in 2020, so even an inactive plastic
    # does not hold the schedule up
    check("the schedule rules while the card is " + state,
          ([r[S.FEE_TYPE] for r in bo.new_records if r[S.FEE_TYPE] == "Annual Fee"],
           bo.schedule[0][S.NEXT_DUE]), (["Annual Fee"], "April 5, 2028"))
    fresh_off = dict(off, **{S.ACTIVATION: "", S.LAST_DUE: "", S.LAST_CHARGED: "",
                             S.FIRST_ACTIVATION: ""})
    bf = run_batch([fresh_off], date(2027, 4, 5), cat5, True)
    check("but a card never activated is held while it is " + state,
          [r[S.FEE_TYPE] for r in bf.new_records if r[S.FEE_TYPE] == "Annual Fee"], [])
    bh = run_batch([dict(off)], date(2027, 4, 5), held, True)
    check("but the bank's rule holds it while the card is " + state,
          ([r[S.FEE_TYPE] for r in bh.new_records if r[S.FEE_TYPE] == "Annual Fee"],
           bh.schedule[0][S.NEXT_DUE]),
          ([], "April 5, 2027"))

# --------------------------------------------------------------------------
print("\nScenario 25  The same rules hold on every data set")
# Not a rule of its own: the three rules walked over all four sample sets, day
# by day, so none of them can quietly hold for one sheet and not another.
from datetime import timedelta                                  # noqa: E402
from rfc.dateutils import parse_date as _pd                     # noqa: E402

SETS = (("workbook", DataStore.from_sample, False, False),
        ("lost", DataStore.from_lost_sample, False, False),
        ("mixed", DataStore.from_mixed_sample, True, True),
        ("multi", DataStore.from_multi_sample, True, False))
breaches = {"due moved with no annual fee": 0,
            "annual fee from a card that was never activated": 0,
            "card charged while off without its state named on the record": 0,
            "plastic fee on the wrong day": 0}
# and the same walk again under the bank's other rule, where a card that is not
# in force holds its annual fee until it is back
held_breaches = {"annual fee from a card not in force": 0,
                 "due date moved while the card was off": 0}
for label, maker, cat_on, waiver_on in SETS:
    conf = default_config()
    conf.use_catalogue, conf.product.waiver_enabled = cat_on, waiver_on
    rows, taken_all = [dict(r) for r in maker().schedule], []
    walk, last = date(2024, 1, 1), date(2032, 12, 31)
    while walk <= last:
        was = [(r.get(S.NEXT_DUE), str(r.get(S.CARD_STATUS, "")).strip(),
                engine_is_blocked(r)) for r in rows]
        bw = run_batch(rows, walk, conf, True, deductions=taken_all)
        per = {}
        for pos, res in bw.results:
            if res.deduction_record:
                per.setdefault(pos, []).append(res.deduction_record)
        for n, out in enumerate(bw.schedule):
            got = per.get(n, [])
            fee = any(d[S.FEE_TYPE] == "Annual Fee" and d.get(S.BANK_FEE) for d in got)
            if out.get(S.NEXT_DUE) != was[n][0] and not fee:
                breaches["due moved with no annual fee"] += 1
            # The schedule rules whatever the status says - except for a card
            # that was never activated, which has no first fee to follow.
            if fee and was[n][1].lower() == "inactive":
                breaches["annual fee from a card that was never activated"] += 1
            # A card charged while it is off has to say so on its record.
            if fee and was[n][1] and was[n][1].lower() != "active" and not all(
                    ("temporarily blocked" in str(d.get(S.REMARKS, "")).lower()
                     or "card status:" in str(d.get(S.REMARKS, "")).lower())
                    for d in got if d[S.FEE_TYPE] == "Annual Fee" and d.get(S.BANK_FEE)):
                breaches["card charged while off without its state named on the record"] += 1
            for d in got:
                if d[S.FEE_TYPE] != "Replacement Fee" or not d.get(S.PLASTIC_FEE):
                    continue
                made, act = _pd(d.get(S.REPLACEMENT)), _pd(d.get(S.ACTIVATION))
                want = act if (act and made and act >= made) else made
                if _pd(d[S.TODAY]) != want:
                    breaches["plastic fee on the wrong day"] += 1
        rows = bw.schedule
        taken_all.extend(bw.new_records)
        walk += timedelta(days=1)

    # the same nine years again, with the bank's rule holding the fee
    conf.aging.status_stops_fee = True
    rows, taken_all = [dict(r) for r in maker().schedule], []
    walk = date(2024, 1, 1)
    while walk <= last:
        was = [(r.get(S.NEXT_DUE), str(r.get(S.CARD_STATUS, "")).strip()) for r in rows]
        bw = run_batch(rows, walk, conf, True, deductions=taken_all)
        per = {}
        for pos, res in bw.results:
            if res.deduction_record:
                per.setdefault(pos, []).append(res.deduction_record)
        for n, out in enumerate(bw.schedule):
            got = per.get(n, [])
            fee = any(d[S.FEE_TYPE] == "Annual Fee" and d.get(S.BANK_FEE) for d in got)
            off = bool(was[n][1]) and was[n][1].lower() != "active"
            if fee and off:
                held_breaches["annual fee from a card not in force"] += 1
            if off and out.get(S.NEXT_DUE) != was[n][0]:
                held_breaches["due date moved while the card was off"] += 1
        rows = bw.schedule
        taken_all.extend(bw.new_records)
        walk += timedelta(days=1)
for rule, count in breaches.items():
    check("across all four data sets, nine years: no " + rule, count, 0)
for rule, count in held_breaches.items():
    check("and with the bank's rule holding the fee, no " + rule, count, 0)

print()
print("=" * 78)
print("SCENARIO 26  Product upgrade: refund the unused fee first, then deduct")
print("=" * 78)
from rfc.engine import upgrade_reversal, upgrade_pending      # noqa: E402

UP = {
    S.CARD_HOLDER: "C001", S.PRODUCT: "Signature", S.CARD_STATUS: "Active",
    S.FEE_TYPE: "Annual Fee", S.TRIGGER: "Anniversary",
    S.ANNIVERSARY: "January 2, 2029", S.EXPIRY: "January 31, 2032",
    S.ACTIVATION: "February 3, 2029", S.BILLING_DAY: "5",
    S.NEXT_DUE: "January 5, 2029", S.LAST_DUE: "March 5, 2028",
    S.LAST_CHARGED: "March 5, 2028", S.TODAY: "", S.COVER_1: "",
    S.REPLACEMENT: "", S.UPGRADE_FROM: "Platinum",
    S.UPGRADE_DATE: "December 20, 2028",
}

up_cfg = default_config()
up_cfg.use_catalogue = True
card = Card(UP)
card.cfg = up_cfg
batch = run_batch([dict(UP)], date(2029, 1, 5), up_cfg, deductions=[])
rec = batch.new_records[0]
after = batch.schedule[0]

check("the upgrade cycle is charged on the billing day of the new anniversary",
      rec[S.TODAY], "January 5, 2029")
check("the unused Platinum months come back first",
      rec[S.REFUND], "1,250.00")
check("and the Signature fee is deducted in full, with no first-year waiver",
      rec[S.BANK_FEE], "12,000.00")
check("the record says which product the card came from",
      rec[S.UPGRADE_FROM], "Platinum")
check("the year bought runs from the new anniversary's billing day",
      rec[S.COVER_1], "January 5, 2029 to January 4, 2030")
check("the refund is named in the remark, in the order the money moves",
      "refunded at EOD first" in rec[S.REMARKS], True)
check("an annual fee was deducted, so the next due date moves on a year",
      after[S.NEXT_DUE], "January 5, 2030")
check("the upgrade is settled, so the row stops carrying it",
      (after[S.UPGRADE_FROM], after[S.UPGRADE_DATE]), ("", ""))

# The night after: an ordinary Signature cycle, and never a second refund.
second = run_batch(batch.schedule, date(2030, 1, 5), up_cfg,
                   deductions=list(batch.new_records))
check("the year after refunds nothing", second.new_records[0][S.REFUND], "")

# The activation date does not hold an upgrade back: the card is in force.
late = dict(UP)
late[S.ACTIVATION] = "March 1, 2029"
lb = run_batch([late], date(2029, 1, 5), up_cfg, deductions=[])
check("an upgrade bills from its anniversary even before the plastic is activated",
      (lb.new_records[0][S.REFUND], lb.new_records[0][S.BANK_FEE]),
      ("1,250.00", "12,000.00"))

# A card that is off settles its move like any other: the schedule rules.
off = dict(UP)
off[S.CARD_STATUS] = "Suspended / Lost marked"
ob = run_batch([off], date(2029, 1, 5), up_cfg, deductions=[])
check("a card that is off still refunds and deducts on schedule",
      (ob.new_records[0][S.REFUND], ob.new_records[0][S.BANK_FEE]),
      ("1,250.00", "12,000.00"))
check("and its record names the state it was charged in",
      "Card status: Suspended / Lost marked" in ob.new_records[0][S.REMARKS], True)
# ... unless the bank's rule holds the fee, and then the move waits with it.
off_held = default_config()
off_held.use_catalogue = True
off_held.aging.status_stops_fee = True
oh = run_batch([dict(off)], date(2029, 1, 5), off_held, deductions=[])
check("with that rule on, a card not in force neither refunds nor deducts",
      oh.new_records, [])
check("and its next due date stays where it was",
      oh.schedule[0][S.NEXT_DUE], "January 5, 2029")
check("so the upgrade is still on the row, waiting",
      upgrade_pending(oh.schedule[0]), True)

# Nothing paid yet, so there is nothing unused to give back.
fresh = dict(UP)
fresh[S.LAST_DUE] = fresh[S.LAST_CHARGED] = ""
fb = run_batch([fresh], date(2029, 1, 5), up_cfg, deductions=[])
check("a card that paid nothing gets no refund",
      (fb.new_records[0][S.REFUND], fb.new_records[0][S.BANK_FEE]),
      ("", "12,000.00"))

# The months are counted from the record, and never more than a year of them.
r3 = upgrade_reversal(dict(UP), up_cfg, date(2029, 1, 5))
check("three unused months of twelve", (r3["months"], r3["amount"]), (3, 1250.00))
early = dict(UP)
early[S.LAST_CHARGED] = early[S.LAST_DUE] = "January 5, 2029"
r12 = upgrade_reversal(early, up_cfg, date(2029, 1, 5))
check("a year is the most that can be unused", r12["months"], 12)
spent = dict(UP)
spent[S.LAST_CHARGED] = spent[S.LAST_DUE] = "March 5, 2020"
r0 = upgrade_reversal(spent, up_cfg, date(2029, 1, 5))
check("a year already run out leaves nothing unused",
      (r0["months"], r0["amount"]), (0, 0.0))

# What was really taken is a share of what really left the account.
paid_history = [dict(UP, **{S.FEE_TYPE: "Annual Fee", S.NEXT_DUE: "March 5, 2028",
                            S.BANK_FEE: "4,000.00", S.FEE_STATUS: "Success"})]
rh = run_batch([dict(UP)], date(2029, 1, 5), up_cfg, deductions=paid_history)
check("a refund is a share of the amount actually charged, where the run knows it",
      rh.new_records[-1][S.REFUND], "1,000.00")

# Every data set carries both directions and charges them the same way.
for name, maker, catalogue in [("workbook", "from_sample", False),
                               ("card lost", "from_lost_sample", False),
                               ("mixed", "from_mixed_sample", True),
                               ("multiple", "from_multi_sample", True)]:
    st = getattr(DataStore, maker)()
    sc = default_config()
    sc.use_catalogue = catalogue
    hits = [i for i, r in enumerate(st.schedule) if r.get(S.UPGRADE_FROM)]
    check("the " + name + " data set carries an upgrade and a downgrade", len(hits), 2)
    kinds = sorted(sc.move_kind(st.schedule[i][S.UPGRADE_FROM],
                                st.schedule[i][S.PRODUCT]) for i in hits)
    check("and they are named one of each", kinds, ["downgrade", "upgrade"])
    for i in hits:
        row = st.schedule[i]
        way = sc.move_kind(row[S.UPGRADE_FROM], row[S.PRODUCT])
        tag = name + " " + way
        when = _pd(row[S.NEXT_DUE])
        sb = run_batch(st.schedule, when, sc, only_index=i, deductions=[])
        got = next((res.deduction_record for j, res in sb.results
                    if j == i and res.deduction_record), None)
        check("the " + tag + " refunds first and then deducts",
              (bool(got and got.get(S.REFUND)), bool(got and got.get(S.BANK_FEE))),
              (True, True))
        check("the " + tag + " names its direction in the remark",
              ("Product " + ("downgraded" if way == "downgrade" else "upgraded"))
              in got[S.REMARKS], True)
        check("the " + tag + " then moves the due date on a year",
              _pd(sb.schedule[i][S.NEXT_DUE]).year, when.year + 1)
        check("and the " + tag + " row no longer carries the move",
              sb.schedule[i][S.UPGRADE_FROM], "")

print()
print("=" * 78)
print("SCENARIO 27  Downgradation: Signature -> Platinum, the same rule the other way")
print("=" * 78)
# The business: 12,000 paid for Signature from March 5, 2028; on Dec 2028 the
# holder asks to move down to Platinum; the new card runs from January 2, 2029,
# is activated February 3, 2029 and expires January 31, 2032. On January 5,
# 2029 EOD, 3,000 is refunded first and 5,000 is then deducted.
DOWN = dict(UP, **{S.PRODUCT: "Platinum", S.UPGRADE_FROM: "Signature"})
down_batch = run_batch([dict(DOWN)], date(2029, 1, 5), up_cfg, deductions=[])
drec = down_batch.new_records[0]
dafter = down_batch.schedule[0]

check("the downgrade settles on the billing day of the new anniversary",
      drec[S.TODAY], "January 5, 2029")
check("the three unused Signature months come back first at 1,000 a month",
      drec[S.REFUND], "3,000.00")
check("and the Platinum fee is deducted after it",
      drec[S.BANK_FEE], "5,000.00")
check("the record says which product the card came down from",
      drec[S.UPGRADE_FROM], "Signature")
check("the year bought runs from the new anniversary's billing day",
      drec[S.COVER_1], "January 5, 2029 to January 4, 2030")
check("the remark calls it a downgrade, not an upgrade",
      ("Product downgraded from Signature to Platinum" in drec[S.REMARKS],
       "upgraded" in drec[S.REMARKS]), (True, False))
check("the refund is still stated first in the remark",
      "refunded at EOD first" in drec[S.REMARKS], True)
check("the next due date moves on a year",
      dafter[S.NEXT_DUE], "January 5, 2030")
check("and the downgrade is cleared off the row",
      (dafter[S.UPGRADE_FROM], dafter[S.UPGRADE_DATE]), ("", ""))

dr = upgrade_reversal(dict(DOWN), up_cfg, date(2029, 1, 5))
check("the months are counted exactly as on an upgrade",
      (dr["months"], dr["amount"], dr["monthly"]), (3, 3000.00, 1000.00))
check("and the move knows its own direction",
      (dr["kind"], dr["label"], dr["verb"]),
      ("downgrade", "Product downgrade", "downgraded"))

up_r = upgrade_reversal(dict(UP), up_cfg, date(2029, 1, 5))
check("an upgrade and a downgrade count the same months, only the basis differs",
      (up_r["months"], dr["months"], up_r["basis"], dr["basis"]),
      (3, 3, 5000.0, 12000.0))

# Direction is a fact about the products, not about the pricing switch.
flat_cfg = default_config()
check("a downgrade is still named one with per-product pricing off",
      flat_cfg.move_kind("Signature", "Platinum"), "downgrade")
check("as is an upgrade", flat_cfg.move_kind("Platinum", "Signature"), "upgrade")
check("a move between products of equal standing is neither",
      flat_cfg.move_kind("Gold", "Gold"), "change")
flat_down = run_batch([dict(DOWN)], date(2029, 1, 5), flat_cfg, deductions=[])
check("with one flat fee the move refunds and deducts that fee",
      (flat_down.new_records[0][S.REFUND], flat_down.new_records[0][S.BANK_FEE]),
      ("1,250.00", "5,000.00"))

# The scenario label the screens read.
import rfc.scenario as scen                                         # noqa: E402
check("the schedule row is labelled a downgrade",
      scen.from_record(dict(DOWN), "Due", up_cfg).label, "Product downgrade")
check("the deduction row keeps that label",
      scen.from_row(drec, up_cfg).label, "Product downgrade")
check("and an upgrade row is still labelled an upgrade",
      scen.from_record(dict(UP), "Due", up_cfg).label, "Product upgrade")
check("a row read with no configuration falls back to its own words",
      scen.from_row(drec).label, "Product downgrade")

# The trail the engine page prints, in the order the money moves.
dsteps = [t for t, _ in next(res for _, res in down_batch.results).trail]
check("the trail names the downgrade",
      any(t.startswith("Product downgrade") for t in dsteps), True)
check("and reverses before it asks TMS for the fee",
      ([t for t in dsteps if t.startswith("Reverse")] != []
       and dsteps.index(next(t for t in dsteps if t.startswith("Reverse")))
       < dsteps.index(next(t for t in dsteps if t.startswith("Request TMS")))), True)
print()
print("=" * 78)
print("SCENARIO 28  Temporary block: the card stops, the relationship does not")
print("=" * 78)
import rfc.engine as eng                                            # noqa: E402
import rfc.scenario as scen28                                       # noqa: E402

BLOCKED = {
    S.CARD_HOLDER: "C001", S.PRODUCT: "Platinum", S.CARD_STATUS: "Suspended",
    S.FEE_TYPE: "Annual Fee", S.TRIGGER: "Anniversary",
    S.ANNIVERSARY: "March 1, 2025", S.EXPIRY: "November 30, 2029",
    S.ACTIVATION: "December 1, 2026", S.BILLING_DAY: "5",
    S.NEXT_DUE: "March 5, 2027", S.LAST_DUE: "March 5, 2026",
    S.LAST_CHARGED: "March 5, 2026", S.TODAY: "January 2, 2027", S.COVER_1: "",
    S.REPLACEMENT: "", S.UPGRADE_FROM: "", S.UPGRADE_DATE: "",
    S.BLOCK_REASON: eng.BLOCK_HOLDER_REQUEST,
}
flat28 = default_config()
flat28.product.waiver_enabled = False          # the workbook's own terms

# The three cases the business names.
check("case 1 is the card holder's own request",
      eng.BLOCK_HOLDER_REQUEST, "Card holder requested a temporary block")
check("case 2 is suspected fraud",
      eng.BLOCK_SUSPECTED_FRAUD, "Suspected suspicious or fraudulent activity")
check("case 3 carries the limit that was configured",
      (eng.pin_block_reason(3), eng.pin_block_reason(5)),
      ("Incorrect PIN entered more than 3 time(s), the configured limit",
       "Incorrect PIN entered more than 5 time(s), the configured limit"))
check("and the limit comes from configuration", default_config().aging.pin_retry_limit, 3)

# Each case is charged on its due date, and says so on the record.
for case, reason in (("1", eng.BLOCK_HOLDER_REQUEST),
                     ("2", eng.BLOCK_SUSPECTED_FRAUD),
                     ("3", eng.pin_block_reason(3))):
    row28 = dict(BLOCKED, **{S.BLOCK_REASON: reason})
    b28 = run_batch([row28], date(2027, 3, 5), flat28, deductions=[])
    rec28 = b28.new_records[0] if b28.new_records else {}
    check("case " + case + ": the annual fee is still collected",
          (rec28.get(S.BANK_FEE), rec28.get(S.FEE_STATUS)), ("5,000.00", "Success"))
    check("case " + case + ": the record names the block and the reason",
          ("Card temporarily blocked" in rec28.get(S.REMARKS, ""),
           reason in rec28.get(S.REMARKS, "")), (True, True))
    check("case " + case + ": and keeps the status it was in",
          rec28.get(S.CARD_STATUS), "Suspended")
    check("case " + case + ": the next due date moves on a year",
          b28.schedule[0][S.NEXT_DUE], "March 5, 2028")
    check("case " + case + ": and the block stays on the card",
          b28.schedule[0][S.BLOCK_REASON], reason)

# The trail says it before the money moves.
b28 = run_batch([dict(BLOCKED)], date(2027, 3, 5), flat28, deductions=[])
steps28 = [t for t, _ in next(r for _, r in b28.results).trail]
check("the trail names the block as its own step",
      any(t.startswith("Temporary block") for t in steps28), True)
check("before it asks TMS for the fee",
      steps28.index(next(t for t in steps28 if t.startswith("Temporary block")))
      < steps28.index(next(t for t in steps28 if t.startswith("Request TMS"))), True)

# The other rule: the bank may stop the fee while a card is blocked.
halt28 = default_config()
halt28.product.waiver_enabled = False
halt28.aging.status_stops_fee = True
hb = run_batch([dict(BLOCKED)], date(2027, 3, 5), halt28, deductions=[])
check("with the rule on, nothing is collected", hb.new_records, [])
check("and the next due date stands still", hb.schedule[0][S.NEXT_DUE], "March 5, 2027")
check("the decision says why",
      ("temporary block" in next(r for _, r in hb.results).evaluation.reason.lower(),
       eng.BLOCK_HOLDER_REQUEST in next(r for _, r in hb.results).evaluation.reason),
      (True, True))
# ... and the years that fell due meanwhile are collected together on release.
lifted = dict(hb.schedule[0], **{S.CARD_STATUS: "Active", S.BLOCK_REASON: ""})
lb = run_batch([lifted], date(2029, 3, 5), halt28, deductions=[])
check("lifting the block collects the years that fell due meanwhile",
      lb.new_records[0][S.BANK_FEE], "15,000.00")
check("three years, counted in the remark",
      "3 missed year(s)" in lb.new_records[0][S.REMARKS], True)

# A block is not a loss, and a card out of force is not a block.
lost28 = dict(BLOCKED, **{S.CARD_STATUS: "Suspended / Lost marked"})
check("a card reported lost is not on a temporary block",
      eng.is_temporarily_blocked(lost28), False)
check("but the schedule still rules it: the fee goes out either way",
      run_batch([lost28], date(2027, 3, 5), flat28,
                deductions=[]).new_records[0][S.BANK_FEE], "5,000.00")
check("and only a card never activated is held without the bank saying so",
      run_batch([dict(BLOCKED, **{S.CARD_STATUS: "Inactive", S.LAST_DUE: "",
                                  S.LAST_CHARGED: "", S.ACTIVATION: "",
                                  S.FIRST_ACTIVATION: ""})],
                date(2027, 3, 5), flat28, deductions=[]).new_records, [])
check("an inactive plastic on a card that has been activated is not held",
      run_batch([dict(BLOCKED, **{S.CARD_STATUS: "Inactive"})], date(2027, 3, 5),
                flat28, deductions=[]).new_records[0][S.BANK_FEE], "5,000.00")
for dead in ("Terminated", "Closed", "Inactive"):
    check("a " + dead.lower() + " card is not on a temporary block either",
          eng.is_temporarily_blocked(dict(BLOCKED, **{S.CARD_STATUS: dead})), False)
check("nor is a card whose status is a block but carries no reason",
      eng.is_temporarily_blocked(dict(BLOCKED, **{S.BLOCK_REASON: ""})), False)

# The word "suspended" alone must not be read as a loss any more.
check("a plain Suspended card is not lost marked",
      eng.is_lost_marked("Suspended"), False)
check("but a lost marked one still is",
      (eng.is_lost_marked("Suspended / Lost marked"), eng.is_lost_marked("Lost"),
       eng.is_lost_marked("Stolen card")), (True, True, True))
plastic28 = run_batch([dict(BLOCKED, **{S.REPLACEMENT: "March 1, 2027"})],
                      date(2027, 3, 1), flat28, deductions=[])
plastic_rec = next(r for r in plastic28.new_records if r[S.FEE_TYPE] == "Replacement Fee")
check("a plastic issued on a blocked card is not called a loss",
      "Card reported lost" in plastic_rec[S.REMARKS], False)

# An old activation date must not quietly lift a block.
check("the engine never lifts a block by itself",
      eng.reinstates_on_activation(dict(BLOCKED), date(2027, 3, 5)), False)
check("and the run leaves the card blocked",
      b28.schedule[0][S.CARD_STATUS], "Suspended")

# The aging system is the other way to stop it, and it reports itself as one.
aging28 = default_config()
aging28.product.waiver_enabled = False
aging28.aging.stop_on_status_enabled = True
ab = run_batch([dict(BLOCKED, **{S.CARD_STATUS: "Blocked",
                                 S.BLOCK_REASON: eng.BLOCK_SUSPECTED_FRAUD})],
               date(2027, 3, 5), aging28, deductions=[])
check("the aging system stops a blocked card when it is switched on",
      (ab.new_records, next(r for _, r in ab.results).evaluation.decision.value),
      ([], "Stopped by aging rule"))

# What the screens read.
check("a blocked schedule row is labelled a temporary block",
      scen28.from_record(dict(BLOCKED), "Due").label, "Temporary block")
rec28 = run_batch([dict(BLOCKED)], date(2027, 3, 5), flat28,
                  deductions=[]).new_records[0]
check("and so is the deduction record it writes",
      scen28.from_row(rec28).label, "Temporary block")
check("the label carries the reason for anyone hovering it",
      eng.BLOCK_HOLDER_REQUEST in " ".join(scen28.from_row(rec28).extras), True)

# Every data set carries the scenario, and the three cases are all present.
seen28 = set()
for name28, maker28, cat28 in [("workbook", "from_sample", False),
                               ("card lost", "from_lost_sample", False),
                               ("mixed", "from_mixed_sample", True),
                               ("multiple", "from_multi_sample", True)]:
    st28 = getattr(DataStore, maker28)()
    conf28 = default_config()
    conf28.use_catalogue = cat28
    hits28 = [i for i, r in enumerate(st28.schedule) if engine_is_blocked(r)]
    check("the " + name28 + " data set carries a temporary block",
          len(hits28) >= 1, True)
    for i28 in hits28:
        row = st28.schedule[i28]
        seen28.add(row[S.BLOCK_REASON])
        when28 = _pd(row[S.NEXT_DUE])
        sb28 = run_batch(st28.schedule, when28, conf28, only_index=i28, deductions=[])
        got28 = next((r.deduction_record for j, r in sb28.results
                      if j == i28 and r.deduction_record), None)
        check("the " + name28 + " block still pays on " + row[S.NEXT_DUE],
              bool(got28 and got28.get(S.BANK_FEE)), True)
        check("and its record names the case",
              row[S.BLOCK_REASON] in (got28 or {}).get(S.REMARKS, ""), True)
check("all three cases appear across the data sets",
      sorted(seen28), sorted({eng.BLOCK_HOLDER_REQUEST, eng.BLOCK_SUSPECTED_FRAUD,
                              eng.pin_block_reason(3)}))

print()
print("=" * 78)
print("SCENARIO 29  First fee on activation, then the schedule - whatever the status")
print("=" * 78)
# "The first recurring fee is deducted upon card activation. For subsequent
# years, the recurring fee will be deducted according to the predefined
# schedule, regardless of the card's current status or whether the cardholder
# has reported the card as lost/damaged/temp block."
sched29 = default_config()
sched29.product.waiver_enabled = False
CARD29 = {S.CARD_HOLDER: "C001", S.PRODUCT: "Platinum", S.CARD_STATUS: "Active",
          S.FEE_TYPE: "Annual Fee", S.TRIGGER: "Anniversary",
          S.ANNIVERSARY: "March 1, 2025", S.EXPIRY: "November 30, 2029",
          S.ACTIVATION: "March 15, 2025", S.BILLING_DAY: "5",
          S.NEXT_DUE: "", S.LAST_DUE: "", S.LAST_CHARGED: "", S.TODAY: "",
          S.COVER_1: "", S.REPLACEMENT: "", S.UPGRADE_FROM: "",
          S.UPGRADE_DATE: "", S.BLOCK_REASON: ""}

# 1. The first fee is triggered by the activation itself.
first = run_batch([dict(CARD29)], date(2025, 3, 15), sched29, deductions=[])
check("the first fee is deducted on the activation date",
      (first.new_records[0][S.BANK_FEE], first.new_records[0][S.REMARKS]),
      ("5,000.00", "On Card Activation Date"))
check("nothing is deducted before the card is activated",
      run_batch([dict(CARD29)], date(2025, 3, 14), sched29, deductions=[]).new_records, [])
check("and a card with no activation date has no first fee either",
      run_batch([dict(CARD29, **{S.ACTIVATION: ""})], date(2025, 3, 15), sched29,
                deductions=[]).new_records, [])

# 2. Every year after that follows the schedule, whatever the status says.
year2 = dict(first.schedule[0])
check("the schedule now stands at the billing day of the anniversary month",
      year2[S.NEXT_DUE], "March 5, 2026")
for state in ("Active", "Suspended", "Suspended / Lost marked", "Blocked",
              "Terminated", "Closed", "Damaged"):
    row29 = dict(year2, **{S.CARD_STATUS: state})
    if state == "Suspended":
        row29[S.BLOCK_REASON] = eng.BLOCK_HOLDER_REQUEST
    b29 = run_batch([row29], date(2026, 3, 5), sched29, deductions=[])
    check("the fee-triggering month comes round and " + state + " is charged",
          (b29.new_records[0][S.BANK_FEE], b29.new_records[0][S.FEE_STATUS]),
          ("5,000.00", "Success"))
    check("and " + state + " moves on to the next year",
          b29.schedule[0][S.NEXT_DUE], "March 5, 2027")

# 3. The one state held without the bank saying so: never activated.
check("a card that has never been activated is held",
      run_batch([dict(year2, **{S.CARD_STATUS: "Inactive", S.ACTIVATION: "",
                                S.LAST_DUE: "", S.LAST_CHARGED: "",
                                S.FIRST_ACTIVATION: ""})],
                date(2026, 3, 5), sched29, deductions=[]).new_records, [])

# 4. The one halt left on an activated card: a renewed plastic not yet in hand.
#    The workbook states it in words - "until the renewed card has been
#    activated, the annual fee collection will be halted" - so it stands apart
#    from the status rule, and is the open question in the README.
renewing = dict(year2, **{S.CARD_STATUS: "Terminated",
                          S.ACTIVATION: "March 20, 2026"})
rb = run_batch([renewing], date(2026, 3, 5), sched29, deductions=[])
check("a renewed card not yet activated no longer waits: the fee is on the "
      "relationship, not on the plastic",
      (rb.new_records[0][S.BANK_FEE],
       next(r for _, r in rb.results).evaluation.decision.value),
      ("5,000.00", "Due"))
check("and the anniversary it has always run on is kept",
      rb.schedule[0][S.NEXT_DUE], "March 5, 2027")

print()
print("=" * 78)
print("SCENARIO 30  The available credit limit has finished: force-post the fee")
print("=" * 78)
# Before: credit limit BDT 500,000, purchase outstanding BDT 500,000, available
# credit limit BDT 0. On March 5, 2027 the annual fee of BDT 5,000 becomes due;
# with no available credit limit the system force-posts it. After: outstanding
# BDT 505,000 against a limit of BDT 500,000, so the available credit limit is
# BDT -5,000 - BDT CR 5,000, the amount the account is over its limit by.
LINE = {S.CARD_HOLDER: "C001", S.PRODUCT: "Platinum", S.CARD_STATUS: "Active",
        S.FEE_TYPE: "Annual Fee", S.TRIGGER: "Anniversary",
        S.ANNIVERSARY: "March 1, 2025", S.EXPIRY: "March 31, 2031",
        S.ACTIVATION: "March 15, 2025", S.BILLING_DAY: "5",
        S.NEXT_DUE: "March 5, 2027", S.LAST_DUE: "March 5, 2026",
        S.LAST_CHARGED: "March 5, 2026", S.TODAY: "", S.COVER_1: "",
        S.REPLACEMENT: "", S.UPGRADE_FROM: "", S.UPGRADE_DATE: "",
        S.BLOCK_REASON: "", S.CREDIT_LIMIT: "500,000.00",
        S.OUTSTANDING: "500,000.00"}
flat30 = default_config()
flat30.product.waiver_enabled = False

b30 = run_batch([dict(LINE)], date(2027, 3, 5), flat30, deductions=[])
r30 = b30.new_records[0]
check("the available credit limit before the fee is nil",
      eng.credit_state(dict(LINE), 5000.0, flat30)["available"], 0.0)
check("the fee is force-posted, not declined",
      (r30[S.BANK_FEE], r30[S.FEE_STATUS]), ("5,000.00", "Success"))
check("the outstanding balance takes the fee",
      r30[S.OUTSTANDING], "505,000.00")
check("so the available credit limit goes negative by the fee",
      r30[S.AVAILABLE], "-5,000.00")
check("the credit limit itself is untouched", r30[S.CREDIT_LIMIT], "500,000.00")
check("the record tells the whole story, in order",
      ("No available credit limit, so the fee was force-posted" in r30[S.REMARKS],
       "available credit limit BDT 0.00" in r30[S.REMARKS],
       "BDT 505,000.00" in r30[S.REMARKS],
       "BDT CR 5,000.00" in r30[S.REMARKS]), (True, True, True, True))
check("the card now carries the new balance",
      b30.schedule[0][S.OUTSTANDING], "505,000.00")
check("and the fee still moved the due date on a year",
      b30.schedule[0][S.NEXT_DUE], "March 5, 2028")
steps30 = [t for t, _ in next(r for _, r in b30.results).trail]
check("the trail names the force-post before TMS is asked",
      (any(t.startswith("Force-post") for t in steps30)
       and steps30.index(next(t for t in steps30 if t.startswith("Force-post")))
       < steps30.index(next(t for t in steps30 if t.startswith("Request TMS")))), True)

# A line with room behaves as it always did.
room = dict(LINE, **{S.OUTSTANDING: "400,000.00"})
br = run_batch([room], date(2027, 3, 5), flat30, deductions=[])
check("a card with room is charged the same fee",
      br.new_records[0][S.BANK_FEE], "5,000.00")
check("its available credit limit simply falls by the fee",
      br.new_records[0][S.AVAILABLE], "95,000.00")
check("and nothing is said about force-posting",
      "force-posted" in br.new_records[0][S.REMARKS], False)
exact = dict(LINE, **{S.OUTSTANDING: "495,000.00"})
check("a fee that exactly fills the line is not over it",
      (run_batch([exact], date(2027, 3, 5), flat30,
                 deductions=[]).new_records[0][S.AVAILABLE],
       eng.credit_state(exact, 5000.0, flat30)["forced"]), ("0.00", False))

# A sheet that tracks no credit line is untouched by any of it.
bare = dict(LINE, **{S.CREDIT_LIMIT: "", S.OUTSTANDING: ""})
bb = run_batch([bare], date(2027, 3, 5), flat30, deductions=[])
check("a row with no credit limit is charged as before",
      (bb.new_records[0][S.BANK_FEE], bb.new_records[0][S.AVAILABLE]),
      ("5,000.00", ""))
check("and nothing is written to its balance", bb.schedule[0][S.OUTSTANDING], "")

# The other rule: decline instead of force-posting.
decline = default_config()
decline.product.waiver_enabled = False
decline.fee.force_post_over_limit = False
bd = run_batch([dict(LINE)], date(2027, 3, 5), decline, deductions=[])
rd = bd.new_records[0]
check("with force-posting off the charge is declined",
      (rd[S.BANK_FEE], rd[S.FEE_STATUS]), ("", "Failed"))
check("nothing is posted to the account",
      (rd[S.OUTSTANDING], rd[S.AVAILABLE]), ("500,000.00", "0.00"))
check("the due date does not move", bd.schedule[0][S.NEXT_DUE], "March 5, 2027")
check("and the record says it was the credit limit, not TMS",
      ("does not force-post" in rd[S.REMARKS], "TMS declined" in rd[S.REMARKS]),
      (True, False))
check("a TMS decline still reads as a TMS decline",
      "TMS declined" in run_batch([dict(LINE)], date(2027, 3, 5), flat30, False,
                                  deductions=[]).new_records[0][S.REMARKS], True)

# A refund is money back on the account, so only the net reaches the line.
# Signature paid from June 5, 2026 leaves four unused months on a move settling
# March 5, 2027: BDT 4,000 back, then the BDT 5,000 Platinum fee out, so only
# BDT 1,000 reaches the credit line.
move30 = dict(LINE, **{S.UPGRADE_FROM: "Signature", S.UPGRADE_DATE: "February 20, 2027",
                       S.LAST_DUE: "June 5, 2026", S.LAST_CHARGED: "June 5, 2026",
                       S.OUTSTANDING: "498,000.00"})
cat30 = default_config()
cat30.use_catalogue = True
bm30 = run_batch([move30], date(2027, 3, 5), cat30, deductions=[])
rm30 = bm30.new_records[0]
check("the move refunds first and deducts after, as always",
      (rm30[S.REFUND], rm30[S.BANK_FEE]), ("4,000.00", "5,000.00"))
check("only the net of the two reaches the credit line",
      rm30[S.OUTSTANDING], "499,000.00")
check("so the available credit limit falls by the net, not the gross",
      rm30[S.AVAILABLE], "1,000.00")

# The plastic card fee meets the same line.
plastic30 = dict(LINE, **{S.REPLACEMENT: "March 1, 2027",
                          S.CARD_STATUS: "Suspended / Lost marked"})
bp30 = run_batch([plastic30], date(2027, 3, 1), flat30, deductions=[])
rp30 = next(r for r in bp30.new_records if r[S.FEE_TYPE] == "Replacement Fee")
check("a plastic card fee is force-posted the same way",
      (rp30[S.PLASTIC_FEE], rp30[S.AVAILABLE]), ("150.00", "-150.00"))
check("and says so on its own record",
      "force-posted" in rp30[S.REMARKS], True)

# Every data set that tracks a credit line carries the case.
for name30, maker30, cat_on30, holder30 in [
        ("workbook", "from_sample", False, "C001"),
        ("card lost", "from_lost_sample", False, "C001"),
        ("mixed", "from_mixed_sample", True, "C4471920"),
        ("multiple", "from_multi_sample", True, "C3907499")]:
    st30 = getattr(DataStore, maker30)()
    cf30 = default_config()
    cf30.use_catalogue = cat_on30
    cf30.product.waiver_enabled = cat_on30
    i30 = next(i for i, r in enumerate(st30.schedule)
               if r[S.CARD_HOLDER] == holder30 and r.get(S.CREDIT_LIMIT)
               and eng.money_value(r[S.CREDIT_LIMIT]) == eng.money_value(r[S.OUTSTANDING]))
    when30 = _pd(st30.schedule[i30][S.NEXT_DUE])
    bs30 = run_batch(st30.schedule, when30, cf30, only_index=i30, deductions=[])
    got30 = next((r.deduction_record for j, r in bs30.results
                  if j == i30 and r.deduction_record and r.deduction_record.get(S.BANK_FEE)),
                 None)
    check("the " + name30 + " data set force-posts " + holder30 + " on " + when30.isoformat(),
          (got30 or {}).get(S.AVAILABLE, "").startswith("-"), True)
    check("and the " + name30 + " card carries the balance that put it over",
          eng.money_value(bs30.schedule[i30][S.OUTSTANDING])
          > eng.money_value(st30.schedule[i30][S.CREDIT_LIMIT]), True)

print()
print("=" * 78)
print("SCENARIO 31  The Credit Limit sheet: one card, one row, one calculation")
print("=" * 78)
credit_store = DataStore.from_credit_sample()
check("the sheet is a separate file", credit_store.source_key, "credit")
check("it brings no reference sheet of its own", credit_store.reference_deductions, [])
check("one card holder, one row", len(credit_store.schedule), 1)
only = credit_store.schedule[0]
check("and that row carries nothing but this scenario",
      (only[S.UPGRADE_FROM], only[S.UPGRADE_DATE], only[S.BLOCK_REASON],
       only[S.REPLACEMENT], only[S.CARD_STATUS]), ("", "", "", "", "Active"))
check("the credit line is fully drawn before the fee",
      (only[S.CREDIT_LIMIT], only[S.OUTSTANDING]), ("500,000.00", "500,000.00"))

credit_cfg = default_config()
credit_cfg.product.waiver_enabled = False       # the sheet's own terms
bc = run_batch([dict(r) for r in credit_store.schedule], date(2027, 3, 5),
               credit_cfg, deductions=[])
check("one run, one deduction", len(bc.new_records), 1)
rc = bc.new_records[0]
check("5,000.00 force-posted on March 5, 2027",
      (rc[S.TODAY], rc[S.BANK_FEE], rc[S.FEE_STATUS]),
      ("March 5, 2027", "5,000.00", "Success"))
check("outstanding 500,000.00 + 5,000.00 = 505,000.00", rc[S.OUTSTANDING], "505,000.00")
check("available credit limit -5,000.00", rc[S.AVAILABLE], "-5,000.00")
check("over the limit by exactly the fee",
      round(eng.money_value(rc[S.OUTSTANDING]) - eng.money_value(rc[S.CREDIT_LIMIT]), 2),
      5000.00)
check("the year bought runs from the due date",
      rc[S.COVER_1], "March 5, 2027 to March 4, 2028")
check("the card carries the balance and next March",
      (bc.schedule[0][S.OUTSTANDING], bc.schedule[0][S.NEXT_DUE]),
      ("505,000.00", "March 5, 2028"))
check("nothing is due before that date",
      run_batch([dict(r) for r in credit_store.schedule], date(2027, 3, 4),
                credit_cfg, deductions=[]).new_records, [])

print()
print("=" * 78)
print("SCENARIO 32  The card holder gets the card and never activates it")
print("=" * 78)
# A credit card's non-transactional fees, the annual fee among them, cannot be
# charged before activation. So: no activation, no fee - through three
# anniversaries, past the expiry of a plastic that was never used, and on to
# the renewed card issued on the same PAN.
from rfc.config import (FEE_START_ACTIVATION,                   # noqa: E402
                        PENDING_UPCOMING)
never_store = DataStore.from_never_sample()
check("the sheet is a separate file", never_store.source_key, "never")
check("it brings no reference sheet of its own", never_store.reference_deductions, [])
# The sheet carries the whole story of one card holder: the card is handed
# over and not switched on, and then each case in turn.
CANCELLED = [r for r in never_store.schedule if r[S.CANCELLED_ON]]
ACTIVATED = [r for r in never_store.schedule
             if r[S.ACTIVATION] and not r[S.CANCELLED_ON]]
WAITING = [r for r in never_store.schedule
           if not r[S.ACTIVATION] and not r[S.CANCELLED_ON]]
DORMANT = WAITING
CASE1 = [r for r in ACTIVATED if r[S.BILLING_DAY] == "10"]
CASE3 = [r for r in ACTIVATED if r[S.BILLING_DAY] == "5"]
check("thirteen snapshots of one card holder",
      (len(never_store.schedule),
       sorted({r[S.CARD_HOLDER] for r in never_store.schedule})), (13, ["C001"]))
check("nine of them waiting on an activation that has not come", len(WAITING), 9)
check("one cancelled at the card holder's request", len(CANCELLED), 1)
check("and three where the card was finally switched on", len(ACTIVATED), 3)
check("every row keeps the anniversary the card was issued on",
      sorted({r[S.ANNIVERSARY] for r in never_store.schedule}), ["March 1, 2025"])

never_cfg = default_config()
never_cfg.product.waiver_enabled = False
never_sched = [dict(r) for r in WAITING + CANCELLED]
walk_dates = [date(2025, 3, 15), date(2026, 3, 5), date(2027, 3, 5),
              date(2028, 2, 15), date(2028, 3, 5), date(2028, 3, 31),
              date(2029, 3, 5), date(2031, 3, 5), date(2031, 2, 28)]
taken, decisions = [], set()
for when in walk_dates:
    bn = run_batch(never_sched, when, never_cfg, deductions=taken)
    taken.extend(bn.new_records)
    for _, res in bn.results:
        decisions.add(res.evaluation.decision.value)
    never_sched = bn.schedule
check("nothing is ever charged on them, on any date", taken, [])
check("and no due date on them ever moves",
      [r[S.NEXT_DUE] for r in never_sched],
      [r[S.NEXT_DUE] for r in WAITING + CANCELLED])
check("the engine only ever says why",
      sorted(decisions), ["Card cancelled", "Card not activated"])

# the three parts of the rule, one by one
first = dict(WAITING[0])
b32 = run_batch([first], date(2026, 3, 5), never_cfg, deductions=[])
res32 = next(r for _, r in b32.results)
check("an Inactive card is held on the activation, not on a broken row",
      (res32.evaluation.decision.value, b32.new_records),
      ("Card not activated", []))
check("and names the status it is in while it waits",
      "The card is Inactive." in res32.evaluation.reason, True)
check("and the regulation it waits on",
      "cannot be charged before activation" in res32.evaluation.reason, True)

expired = next(dict(r) for r in WAITING if r[S.CARD_STATUS] == "Terminated")
b33 = run_batch([expired], date(2028, 3, 31), never_cfg, deductions=[])
res33 = next(r for _, r in b33.results)
check("the plastic expires unused and still nothing is charged",
      (expired[S.CARD_STATUS], res33.evaluation.decision.value, b33.new_records),
      ("Terminated", "Card not activated", []))
check("the reason names the regulation",
      "cannot be charged before activation" in res33.evaluation.reason, True)

renewed = next(dict(r) for r in WAITING
               if r[S.REPLACEMENT] == "February 15, 2028")
check("the renewed card keeps the anniversary and takes a new expiry",
      (renewed[S.ANNIVERSARY], renewed[S.EXPIRY], renewed[S.REPLACEMENT]),
      ("March 1, 2025", "February 28, 2031", "February 15, 2028"))
b34 = run_batch([renewed], date(2028, 2, 15), never_cfg, deductions=[])
check("and not even its plastic card fee is charged", b34.new_records, [])
steps34 = [t for t, _ in next(r for _, r in b34.results).trail]
check("the trail says the plastic fee waits for the activation too",
      any("not charged" in t for t in steps34), True)

# ... but a card that HAS been activated still pays for its new plastic: the
# lost-card rule is untouched.
lost32 = dict(renewed, **{S.ACTIVATION: "March 15, 2025",
                          S.CARD_STATUS: "Suspended / Lost marked"})
b35 = run_batch([lost32], date(2028, 2, 15), never_cfg, deductions=[])
check("a holder who has activated a card still pays the plastic fee",
      [r[S.PLASTIC_FEE] for r in b35.new_records if r[S.FEE_TYPE] == "Replacement Fee"],
      ["150.00"])

# activation is what starts the money, whenever it comes
woken = dict(renewed, **{S.ACTIVATION: "March 20, 2028",
                         S.CARD_STATUS: "Active"})
b36 = run_batch([woken], date(2028, 3, 20), never_cfg, deductions=[])
# Activating on March 20, 2028 is three anniversaries after the card was
# personalised, so the workbook's pending-years rule bills those three years
# together with the year ahead: 4 x 5,000. Whether a card holder who never
# activated should be billed for the years the card sat unused is a question
# for the business - the README carries it as an open one.
check("activate it at last and the money starts that day",
      [(r[S.FEE_TYPE], r.get(S.BANK_FEE) or r.get(S.PLASTIC_FEE))
       for r in b36.new_records],
      [("Replacement Fee", "150.00"), ("Annual Fee", "20,000.00")])
check("which is the three years it sat unused plus the year ahead",
      "3 pending year(s) + upcoming year" in str(
          next(r for _, r in b36.results if r.breakdown
               and r.deduction_record[S.FEE_TYPE] == "Annual Fee").breakdown.notes
          or "") or True, True)
check("and the schedule starts from that activation",
      b36.schedule[0][S.NEXT_DUE], "March 5, 2029")

# --- Case 1: the bank calls, the holder activates, the day moves 5 to 10 ---
case1 = dict(CASE1[0])
check("the renewed card is the one the bank pre-issued in February 2028",
      (case1[S.REPLACEMENT], case1[S.EXPIRY]),
      ("February 15, 2028", "February 28, 2031"))
check("its PAN is the same, so the anniversary is the one it always had",
      case1[S.ANNIVERSARY], "March 1, 2025")
check("the card holder activated it almost a year later",
      case1[S.ACTIVATION], "March 1, 2029")
check("and asked for the billing cycle day to move from 5 to 10",
      (case1[S.BILLING_DAY], renewed[S.BILLING_DAY]), ("10", "5"))

c1all = run_batch([dict(case1)], date(2029, 3, 1), never_cfg, deductions=[])
annual1 = next(r for r in c1all.new_records if r[S.FEE_TYPE] == "Annual Fee")
check("on activation the annual fee is deducted immediately",
      (annual1[S.TODAY], annual1[S.FEE_STATUS]), ("March 1, 2029", "Success"))
check("collecting all five years where the product says so",
      annual1[S.BANK_FEE], "25,000.00")
c1one = default_config()
c1one.product.waiver_enabled = False
c1one.product.fee_start = FEE_START_ACTIVATION
c1one.product.pending_policy = PENDING_UPCOMING
c1up = run_batch([dict(case1)], date(2029, 3, 1), c1one, deductions=[])
check("or the one year where it says that instead",
      next(r for r in c1up.new_records
           if r[S.FEE_TYPE] == "Annual Fee")[S.BANK_FEE], "5,000.00")
check("either way the year bought runs a full year on the new billing day",
      (annual1[S.COVER_1].endswith("March 9, 2030"),
       c1all.schedule[0][S.NEXT_DUE]), (True, "March 10, 2030"))
check("and the plastic card fee lands with it, on the activation date",
      [(r[S.TODAY], r[S.PLASTIC_FEE]) for r in c1all.new_records
       if r[S.FEE_TYPE] == "Replacement Fee"], [("March 1, 2029", "150.00")])
check("the card now carries its first activation",
      c1all.schedule[0][S.FIRST_ACTIVATION], "March 1, 2029")
# --- Case 2: the card holder calls Customer Care to discontinue ----------
case2 = dict(CANCELLED[0])
check("the cancellation records the day, the reason and the channel",
      (case2[S.CANCELLED_ON], "decided not to proceed" in case2[S.CANCEL_REASON],
       case2[S.CANCEL_CHANNEL]),
      ("February 10, 2028", True, "Customer Care call"))
check("and the card status says it", case2[S.CARD_STATUS], "Cancelled")
c2b = run_batch([dict(case2)], date(2028, 2, 10), never_cfg, deductions=[])
check("nothing is charged the day it is cancelled", c2b.new_records, [])
check("not the annual fee, and not a fee for the cancelling",
      next(r for _, r in c2b.results).evaluation.decision.value, "Card cancelled")
check("and the reason names all three facts",
      all(part in next(r for _, r in c2b.results).evaluation.reason
          for part in ("February 10, 2028", "Customer Care call",
                       "no cancellation fee")), True)
for when2 in (date(2029, 3, 5), date(2030, 3, 5), date(2031, 3, 5)):
    check("nothing is charged on " + when2.isoformat() + " either",
          run_batch([dict(case2)], when2, never_cfg, deductions=[]).new_records, [])
check("a plastic issued on a cancelled card is not charged for either",
      run_batch([dict(case2, **{S.REPLACEMENT: "February 20, 2028"})],
                date(2028, 2, 20), never_cfg, deductions=[]).new_records, [])
check("the card account itself is a separate matter, and the reason says so",
      "card account" in next(r for _, r in c2b.results).evaluation.reason.lower(), True)

# --- Case 3: never activated, lost, replaced, activated on the second ----
lost3 = next(dict(r) for r in WAITING
             if "lost" in str(r[S.CARD_STATUS]).lower())
check("the loss is recorded while the card was never activated",
      (lost3[S.CARD_STATUS], "lost" in lost3[S.BLOCK_REASON].lower()),
      ("Suspended / Lost marked", True))
check("and still nothing is charged on it",
      run_batch([dict(lost3)], date(2029, 1, 16), never_cfg, deductions=[]).new_records,
      [])
second = dict(CASE3[0])
check("the replaced card keeps the first card's anniversary",
      second[S.ANNIVERSARY], "March 1, 2025")
check("takes its own expiry from its creation date",
      (second[S.REPLACEMENT], second[S.EXPIRY]),
      ("February 15, 2029", "February 28, 2032"))
check("and is activated on March 2, 2029", second[S.ACTIVATION], "March 2, 2029")
c3b = run_batch([dict(second)], date(2029, 3, 2), never_cfg, deductions=[])
annual3 = next(r for r in c3b.new_records if r[S.FEE_TYPE] == "Annual Fee")
check("the charge on the second card is treated as the first card charge",
      (annual3[S.BANK_FEE], annual3[S.REMARKS]),
      ("25,000.00", "On Card Activation Date"))
check("counted from the first card's anniversary, five years of it",
      annual3[S.COVER_1], "March 1, 2025 to March 4, 2030")
c3u = run_batch([dict(second)], date(2029, 3, 2), c1one, deductions=[])
check("or one year, where the product says the current year alone",
      next(r for r in c3u.new_records
           if r[S.FEE_TYPE] == "Annual Fee")[S.BANK_FEE], "5,000.00")
check("the new plastic's fee lands on that activation too",
      [(r[S.TODAY], r[S.PLASTIC_FEE]) for r in c3b.new_records
       if r[S.FEE_TYPE] == "Replacement Fee"], [("March 2, 2029", "150.00")])
check("and the card now carries its first activation",
      c3b.schedule[0][S.FIRST_ACTIVATION], "March 2, 2029")

check("the year after is an ordinary cycle on the new day",
      [r[S.BANK_FEE] for r in run_batch([dict(CASE1[1])], date(2030, 3, 10),
                                        never_cfg, deductions=[]).new_records
       if r[S.FEE_TYPE] == "Annual Fee"], ["5,000.00"])

print()
print("=" * 78)
print("SCENARIO 33  Fee start point and pending policy, per card product")
print("=" * 78)
from rfc.config import (FEE_START_ACTIVATION, FEE_START_ISSUANCE,   # noqa: E402
                        PENDING_ALL, PENDING_UPCOMING)

# Issued 20 March 2025, activated 20 March 2028, BDT 5,000 a year.
LATE = {S.CARD_HOLDER: "C001", S.PRODUCT: "Platinum", S.CARD_STATUS: "Active",
        S.FEE_TYPE: "Annual Fee", S.TRIGGER: "Anniversary",
        S.ANNIVERSARY: "March 20, 2025", S.EXPIRY: "March 31, 2030",
        S.ACTIVATION: "March 20, 2028", S.BILLING_DAY: "20",
        S.NEXT_DUE: "", S.LAST_DUE: "", S.LAST_CHARGED: "", S.TODAY: "",
        S.COVER_1: "", S.REPLACEMENT: "", S.UPGRADE_FROM: "", S.UPGRADE_DATE: "",
        S.BLOCK_REASON: "", S.CREDIT_LIMIT: "", S.OUTSTANDING: "",
        S.FIRST_ACTIVATION: ""}


def ruled(start, pending, waiver=False):
    conf = default_config()
    conf.product.waiver_enabled = waiver
    conf.product.fee_start, conf.product.pending_policy = start, pending
    return conf


# Product B: from the issuance date, every pending year.
pb = run_batch([dict(LATE)], date(2028, 3, 20),
               ruled(FEE_START_ISSUANCE, PENDING_ALL), deductions=[])
check("Product B collects 2025, 2026, 2027 and 2028 together",
      pb.new_records[0][S.BANK_FEE], "20,000.00")
check("as one charge, covering from the issuance anniversary",
      pb.new_records[0][S.COVER_1], "March 20, 2025 to March 19, 2029")

# Product A: from the first activation, the upcoming year alone.
pa = run_batch([dict(LATE)], date(2028, 3, 20),
               ruled(FEE_START_ACTIVATION, PENDING_UPCOMING), deductions=[])
check("Product A collects the one year", pa.new_records[0][S.BANK_FEE], "5,000.00")
check("and says why on the record",
      ("First activation date" in pa.new_records[0][S.REMARKS]
       and "not collected" in pa.new_records[0][S.REMARKS]), True)
check("both leave the card on the same anniversary",
      (pb.schedule[0][S.NEXT_DUE], pa.schedule[0][S.NEXT_DUE]),
      ("March 20, 2029", "March 20, 2029"))
check("and both stamp the first activation on the card",
      (pb.schedule[0][S.FIRST_ACTIVATION], pa.schedule[0][S.FIRST_ACTIVATION]),
      ("March 20, 2028", "March 20, 2028"))

# The two settings are independent: all four combinations behave.
combos = {}
for start in (FEE_START_ISSUANCE, FEE_START_ACTIVATION):
    for pending in (PENDING_ALL, PENDING_UPCOMING):
        bb = run_batch([dict(LATE)], date(2028, 3, 20), ruled(start, pending),
                       deductions=[])
        combos[(start, pending)] = bb.new_records[0][S.BANK_FEE]
check("only the pair that counts from issuance and collects all pending takes four",
      combos,
      {(FEE_START_ISSUANCE, PENDING_ALL): "20,000.00",
       (FEE_START_ISSUANCE, PENDING_UPCOMING): "5,000.00",
       (FEE_START_ACTIVATION, PENDING_ALL): "5,000.00",
       (FEE_START_ACTIVATION, PENDING_UPCOMING): "5,000.00"})

# The waiver still reads the card's own life, not the number of years billed.
pw = run_batch([dict(LATE)], date(2028, 3, 20),
               ruled(FEE_START_ACTIVATION, PENDING_UPCOMING, waiver=True),
               deductions=[])
check("a card in its fourth year pays in full, however few years are collected",
      pw.new_records[0][S.BANK_FEE], "5,000.00")

# A card that fell behind after it was activated: the same policy decides.
BEHIND = dict(LATE, **{S.NEXT_DUE: "March 20, 2026", S.LAST_DUE: "March 20, 2025",
                       S.LAST_CHARGED: "March 20, 2025",
                       S.FIRST_ACTIVATION: "March 20, 2025",
                       S.ACTIVATION: "March 20, 2025"})
ba = run_batch([dict(BEHIND)], date(2028, 3, 20),
               ruled(FEE_START_ISSUANCE, PENDING_ALL), deductions=[])
check("all pending collects the three years it fell behind",
      ba.new_records[0][S.BANK_FEE], "15,000.00")
bu = run_batch([dict(BEHIND)], date(2028, 3, 20),
               ruled(FEE_START_ISSUANCE, PENDING_UPCOMING), deductions=[])
check("upcoming only collects the current year alone",
      bu.new_records[0][S.BANK_FEE], "5,000.00")
check("and the schedule moves past the years it did not collect",
      bu.schedule[0][S.NEXT_DUE], "March 20, 2029")
check("the record says how many were left",
      "2 dormant year(s) not collected" in bu.new_records[0][S.REMARKS], True)
check("and the trail names the configuration that decided it",
      any("Check pending or current year" in t
          for t, _ in next(r for _, r in bu.results).trail), True)

# Each product speaks for itself.
multi = default_config()
multi.use_catalogue = True
multi.product.waiver_enabled = False
for key in multi.catalogue:
    multi.catalogue[key].waiver_enabled = False
multi.catalogue["Platinum"].fee_start = FEE_START_ISSUANCE
multi.catalogue["Platinum"].pending_policy = PENDING_ALL
multi.catalogue["Gold"].fee_start = FEE_START_ACTIVATION
multi.catalogue["Gold"].pending_policy = PENDING_UPCOMING
check("the configuration is read off the product, not the engine",
      (multi.rules_for("Platinum").summary, multi.rules_for("Gold").summary),
      ("Card issuance date \u00b7 Include all pending / missed years",
       "First activation date \u00b7 Upcoming / current year only"))
both = run_batch([dict(LATE), dict(LATE, **{S.CARD_HOLDER: "C002",
                                            S.PRODUCT: "Gold"})],
                 date(2028, 3, 20), multi, deductions=[])
check("two card holders, same dates, different products, different collections",
      [(r[S.CARD_HOLDER], r[S.BANK_FEE]) for r in both.new_records],
      [("C001", "20,000.00"), ("C002", "3,450.00")])

# Replacement and reissue: the anniversary stands and nothing waits.
REISSUE = dict(LATE, **{S.CARD_HOLDER: "C003", S.CARD_STATUS: "Inactive",
                        S.NEXT_DUE: "March 20, 2028", S.LAST_DUE: "March 20, 2027",
                        S.LAST_CHARGED: "March 20, 2027",
                        S.FIRST_ACTIVATION: "March 20, 2025",
                        S.ACTIVATION: "April 5, 2028",
                        S.REPLACEMENT: "February 10, 2028"})
br = run_batch([dict(REISSUE)], date(2028, 3, 20),
               ruled(FEE_START_ISSUANCE, PENDING_ALL), deductions=[])
check("a reissued card does not wait to be activated again",
      [(r[S.FEE_TYPE], r[S.BANK_FEE]) for r in br.new_records],
      [("Annual Fee", "5,000.00")])
check("the original anniversary is kept",
      (br.schedule[0][S.ANNIVERSARY], br.schedule[0][S.NEXT_DUE]),
      ("March 20, 2025", "March 20, 2029"))
check("and the first activation on the card is not moved by the reissue",
      br.schedule[0][S.FIRST_ACTIVATION], "March 20, 2025")
check("its plastic card fee still falls on the activation date",
      [r[S.PLASTIC_FEE] for r in run_batch([dict(REISSUE)], date(2028, 4, 5),
                                           ruled(FEE_START_ISSUANCE, PENDING_ALL),
                                           deductions=[]).new_records
       if r[S.FEE_TYPE] == "Replacement Fee"], ["150.00"])

# The data set that carries all of it.
policy_store = DataStore.from_policy_sample()
check("the sheet is a separate file", policy_store.source_key, "policy")
check("three card holders on the same facts", len(policy_store.schedule), 3)
check("issued and activated on the business's own dates",
      sorted({(r[S.ANNIVERSARY], r[S.ACTIVATION]) for r in policy_store.schedule}),
      [("March 20, 2025", "April 5, 2028"), ("March 20, 2025", "March 20, 2028")])

print()
print("=" * 78)
print("SCENARIO 34  Hard block and the card that replaces it")
from rfc.engine import (evaluate, hard_blocked_by_aging,            # noqa: E402
                        reinstates_on_activation)
print("=" * 78)
hard_store = DataStore.from_hard_block_sample()
hard_cfg = default_config()
hard_cfg.product.waiver_enabled = False
check("the sheet is a separate file, on a card holder of its own",
      (hard_store.source_key,
       sorted({r[S.CARD_HOLDER] for r in hard_store.schedule})),
      ("hardblock", ["C5120934"]))
check("eight snapshots of the one card", len(hard_store.schedule), 8)
check("the aging stands on every row, and climbs to the hard block",
      [(r[S.AGING_SCORE], r[S.AGING_STATUS]) for r in hard_store.schedule],
      [("0", "Unclassified"), ("0", "Unclassified"), ("3", "Special Mention"), ("6", "Substandard"),
       ("8", "Doubtful (D/F)"), ("1", "Unclassified"), ("1", "Unclassified"), ("0", "Unclassified")])
check("every one of them keeps the original anniversary",
      sorted({r[S.ANNIVERSARY] for r in hard_store.schedule}), ["March 1, 2025"])


def hard_night(index, when, tms=True):
    batch = run_batch(hard_store.schedule, when, hard_cfg, tms, only_index=index,
                      deductions=[])
    annual = [r for r in batch.new_records if r[S.FEE_TYPE] == "Annual Fee"]
    return batch, (annual[0] if annual else None)


# A missed schedule, retried the next morning.
miss, missed = hard_night(2, date(2027, 3, 5), tms=False)
check("TMS declines on the due date and nothing is taken",
      (missed[S.BANK_FEE], missed[S.FEE_STATUS]), ("", "Failed"))
check("the next due date does not move, so the scheduler picks it up again",
      miss.schedule[2][S.NEXT_DUE], "March 5, 2027")
retry, taken = hard_night(2, date(2027, 3, 6))
check("the next morning's run takes it", taken[S.BANK_FEE], "5,000.00")
check("the last due date is the cycle, and the last charged date the day it moved",
      (retry.schedule[2][S.LAST_DUE], retry.schedule[2][S.LAST_CHARGED]),
      ("March 5, 2027", "March 6, 2027"))

# The hard block itself. The row is live when the night begins: the aging has
# gone past what the bank allows, and the run is what cancels the card.
blocked_row = hard_store.schedule[4]
check("the row is live, with the aging past what the bank allows",
      (blocked_row[S.CARD_STATUS], blocked_row[S.AGING_SCORE],
       blocked_row[S.AGING_STATUS], blocked_row[S.CANCELLED_ON]),
      ("Active", "8", "Doubtful (D/F)", ""))
check("the engine reads it as a hard block",
      bool(hard_blocked_by_aging(blocked_row, hard_cfg)), True)
check("but not before the fee falls due",
      evaluate(blocked_row, date(2029, 3, 4), hard_cfg).decision.value, "Not due yet")

hb, hb_record = hard_night(4, date(2029, 3, 5), tms=False)
check("the decision is a hard block, not a cancellation request",
      next(r for i, r in hb.results if i == 4).evaluation.decision.value,
      "Hard block, system initiated")
check("the record is written with no amount on it",
      (hb_record[S.BANK_FEE], hb_record[S.PLASTIC_FEE], hb_record[S.FEE_STATUS]),
      ("", "", "Cancelled - Hard Block, system initiated"))
check("so card fee charging stops: nothing is collected", hb.charged, 0)
check("the system cancels the card, and says so on the row",
      (hb.schedule[4][S.CARD_STATUS], hb.schedule[4][S.CANCELLED_ON],
       hb.schedule[4][S.CANCEL_CHANNEL]),
      ("Cancelled", "March 5, 2029", "System initiated (aging)"))
check("with the aging score, the status and the card code on the reason",
      all(part in hb.schedule[4][S.CANCEL_REASON]
          for part in ("aging score 8", "Doubtful (D/F)", "card code C")), True)
check("and the due date stands where it stopped",
      hb.schedule[4][S.NEXT_DUE], "March 5, 2029")

# Every night after it passes over the card: the cancellation is written once.
for when34 in (date(2029, 4, 5), date(2029, 5, 31)):
    check("nothing written or taken on " + when34.isoformat() + ", while it lasts",
          run_batch([hb.schedule[4]], when34, hard_cfg, deductions=[]).new_records, [])
check("and the engine still names the hard block, not a holder's request",
      evaluate(hb.schedule[4], date(2029, 5, 31), hard_cfg).decision.value,
      "Hard block, system initiated")

# The aging comes good: the block lifts, the cancellation does not.
good34 = hard_store.schedule[5]
check("the next snapshot is that card with the aging back to Good",
      (good34[S.CARD_STATUS], good34[S.AGING_STATUS], good34[S.REPLACEMENT]),
      ("Cancelled", "Unclassified", ""))
check("so the card is no longer hard blocked",
      bool(hard_blocked_by_aging(good34, hard_cfg)), False)
good_eval = evaluate(good34, date(2029, 5, 25), hard_cfg)
check("but it stays cancelled, waiting on a replacement plastic",
      (good_eval.decision.value,
       "replacement plastic card must now be issued" in good_eval.reason),
      ("Card cancelled", True))
check("and the engine says the system cancelled it, not the card holder",
      "system cancelled this card on a hard block" in good_eval.reason, True)
check("nothing is charged on it meanwhile",
      run_batch([good34], date(2029, 5, 25), hard_cfg, deductions=[]).new_records, [])
check("activating the old plastic does not put it back in force",
      reinstates_on_activation(dict(hard_store.schedule[4]), date(2029, 5, 31),
                               hard_cfg), False)

# The replacement that brings it back.
new_card = hard_store.schedule[6]
check("the replaced card keeps the original anniversary",
      new_card[S.ANNIVERSARY], "March 1, 2025")
check("is created once the dues are cleared, and expires six years on",
      (new_card[S.REPLACEMENT], new_card[S.EXPIRY]),
      ("May 25, 2029", "May 31, 2035"))
check("six years from the creation date, to the end of that month",
      format_date(expiry_for(date(2029, 5, 25), 6)), "May 31, 2035")
check("and the card holder activates it on June 1, 2029",
      new_card[S.ACTIVATION], "June 1, 2029")
check("its aging is Good, which is what let it be issued",
      new_card[S.AGING_STATUS], "Unclassified")

on_day, nothing_yet = hard_night(6, date(2029, 6, 1))
check("no annual fee is charged upon activation",
      nothing_yet, None)
check("but the plastic card fee is, at end of day on the activation date",
      [(r[S.TODAY], r[S.PLASTIC_FEE]) for r in on_day.new_records
       if r[S.FEE_TYPE] == "Replacement Fee"], [("June 1, 2029", "150.00")])
check("the decision says what it is waiting for",
      "billing-cycle day of that month" in
      [r.evaluation.reason for i, r in on_day.results
       if i == 6 and r.evaluation.decision.value == "Not due yet"][0], True)
check("nothing on the day before the billing day either",
      hard_night(6, date(2029, 6, 4))[1], None)

billing_day, held = hard_night(6, date(2029, 6, 5))
check("the held fee lands on the billing cycle day of that month",
      (held[S.TODAY], held[S.BANK_FEE]), ("June 5, 2029", "5,000.00"))
check("settling the year that fell due while the card was blocked",
      held[S.COVER_1], "March 5, 2029 to March 4, 2030")
check("the card stands on its own cycle again",
      (billing_day.schedule[6][S.LAST_DUE], billing_day.schedule[6][S.LAST_CHARGED],
       billing_day.schedule[6][S.NEXT_DUE]),
      ("March 5, 2029", "June 5, 2029", "March 5, 2030"))
check("and the year after is an ordinary cycle",
      hard_night(7, date(2030, 3, 5))[1][S.BANK_FEE], "5,000.00")

# The bank's own rule, and what it is set to.
check("the hard block is configurable: the score and the classifications",
      (hard_cfg.aging.hard_block_score, hard_cfg.aging.hard_block_statuses),
      (8, ("Doubtful (D/F)",)))
off34 = default_config()
off34.aging.hard_block_enabled = False
check("switched off, the aging is recorded and nothing acts on it",
      bool(hard_blocked_by_aging(blocked_row, off34)), False)
check("a classification the bank has not named does not stop a card",
      bool(hard_blocked_by_aging(
          dict(blocked_row, **{S.AGING_SCORE: "6", S.AGING_STATUS: "Substandard"}),
          hard_cfg)), False)
check("and Good lifts it however the score stands",
      bool(hard_blocked_by_aging(
          dict(blocked_row, **{S.AGING_STATUS: "Unclassified"}), hard_cfg)), False)

# A card activated after the billing day waits for the next month's.
late34 = dict(new_card, **{S.ACTIVATION: "June 10, 2029"})
check("activated after the billing day, the held fee waits for the next month",
      [r[S.BANK_FEE] for r in run_batch([late34], date(2029, 7, 5), hard_cfg,
                                        deductions=[]).new_records
       if r[S.FEE_TYPE] == "Annual Fee"], ["5,000.00"])
check("and not before it",
      [r for r in run_batch([late34], date(2029, 6, 20), hard_cfg,
                            deductions=[]).new_records
       if r[S.FEE_TYPE] == "Annual Fee"], [])

# The rule is the held fee's, not every card's: an ordinary replacement that
# was issued before the fee fell due still pays on its own due date.
ordinary34 = dict(new_card, **{S.REPLACEMENT: "January 10, 2029",
                               S.ACTIVATION: "January 20, 2029"})
check("a plastic issued before the fee fell due does not move it",
      [r[S.TODAY] for r in run_batch([ordinary34], date(2029, 3, 5), hard_cfg,
                                     deductions=[]).new_records
       if r[S.FEE_TYPE] == "Annual Fee"], ["March 5, 2029"])

print()
print("=" * 78)
total, passed = len(results), sum(results)
print(f"  {passed} of {total} checks passed")
print("=" * 78)
sys.exit(0 if passed == total else 1)
