"""Exercise every Flask route end to end."""
import os as _os
# the project root: this file lives in handoff/checks/
PROJECT = _os.path.dirname(_os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__))))

import io
import sys

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
import web  # noqa: E402

web.app.config.update(TESTING=True)
fails = []


def ok(label, resp, expect=200, must=None, mustnot=None):
    bad = []
    if resp.status_code != expect:
        bad.append(f"status {resp.status_code} != {expect}")
    body = resp.get_data(as_text=True)
    for s in (must or []):
        if s not in body:
            bad.append(f"missing {s!r}")
    for s in (mustnot or []):
        if s in body:
            bad.append(f"unexpected {s!r}")
    if bad:
        fails.append(f"{label}: {'; '.join(bad)}")
        print(f"  FAIL {label}: {'; '.join(bad)}")
    else:
        print(f"  ok   {label}")
    return body


c = web.app.test_client()

print("1. Unauthenticated access")
ok("/ redirects", c.get("/"), 302)
ok("/login.html", c.get("/login.html"), 200,
   must=["Annual Fee Recurring Engine", "Sign in", "Create account"])
ok("/signup.html", c.get("/signup.html"), 200, must=["Full name", "Confirm password"])
r = c.get("/dashboard.html")
ok("/dashboard.html blocked when signed out", r, 302)
assert "/login.html" in r.headers.get("Location", ""), r.headers

print("2. Bad then good sign-in")
ok("bad password", c.post("/login.html", data={"username": "admin", "password": "no"}, follow_redirects=True),
   200, must=["not recognised"])
r = c.post("/login.html", data={"username": "admin", "password": "rfc@2025"})
ok("good password redirects", r, 302)
assert "/schedule.html" in r.headers.get("Location", "")

print("3. Every page")
pages = {
    "/dashboard.html": ["GRAPHICAL REPRESENTATION", "Records run"],
    "/graphs.html": ["GRAPHICAL REPRESENTATION", "Records run"],
    "/schedule.html": ["Card Holders Fee Schedule", "Card Holder", "Next Due Date"],
    "/deduction.html": ["Card Holder Fee Deduction"],
    "/engine.html": ["Recurring Fee Engine", "Processing date"],
    "/config.html": ["Configuration", "Annual fee", "Aging System",
                     "Hard block", "Aging score that hard blocks", "Doubtful (D/F)"],
    "/validation.html": ["Validation", "Reference rows checked"],
    "/account.html": ["My Account", "Change password"],
    "/howitworks.html": ["How", "Filter", "Waiver"],
}
for path, must in pages.items():
    ok(path, c.get(path), 200, must=must, mustnot=["Traceback", "jinja2"])

print("4. Reset to opening record, then run the engine")
ok("reset", c.post("/schedule.html", data={"action": "reset"}, follow_redirects=True), 200)
body = ok("engine page", c.get("/engine.html"), 200, must=["First fee on activation"])
ok("run engine", c.post("/engine.html", data={"action": "run", "proc_date": "2025-03-15"},
                        follow_redirects=True), 200, must=["1 deduction(s) processed"])
# year 1 is free under the waiver schedule, so the first cycle collects nothing
body = ok("deduction populated", c.get("/deduction.html"), 200,
          must=["0.00", "On Card Activation Date"])

print("4b. A stale date in the address must not beat the typed one")
ok("reset", c.post("/schedule.html", data={"action": "reset"}, follow_redirects=True), 200)
ok("typed date wins over the URL",
   c.post("/engine.html?proc_date=2030-01-01&horizon=2030-01-01",
          data={"action": "run", "proc_date": "2025-03-15", "horizon": "2030-03-05"},
          follow_redirects=True),
   200, must=["on March 15, 2025"], mustnot=["on January 1, 2030"])

print("5. Whole scenario")
ok("scenario", c.post("/engine.html", data={"action": "scenario", "horizon": "2030-03-05"},
                      follow_redirects=True), 200, must=["Scenario run to March 5, 2030"])
body = c.get("/deduction.html").get_data(as_text=True)
count = body.count("Success")
print(f"       deduction rows containing Success: {count}")

print("6. Downloads")
r = c.get("/download/schedule.csv")
ok("schedule csv", r, 200, must=["Card Holder"])
assert "attachment" in r.headers.get("Content-Disposition", "")
r = c.get("/download/deduction.csv")
ok("deduction csv", r, 200, must=["Bank Fees/Charge"])
ok("bad download 404", c.get("/download/nope.csv"), 404)

print("7. Upload CSV")
with open(PROJECT + r"\data\Card Holders Fee Schedule.csv", "rb") as fh:
    payload = fh.read()
ok("upload csv", c.post("/schedule.html",
                        data={"action": "upload",
                              "file": (io.BytesIO(payload), "sched.csv")},
                        content_type="multipart/form-data", follow_redirects=True),
   200, must=["Loaded 11 rows", "snapshots of the same card" if False else "Loaded 11 rows"])

print("8. Upload XLSX")
with open(PROJECT + r"\data\Card Holders Fee Schedule.xlsx", "rb") as fh:
    payload = fh.read()
ok("upload xlsx", c.post("/schedule.html",
                         data={"action": "upload",
                               "file": (io.BytesIO(payload), "sched.xlsx")},
                         content_type="multipart/form-data", follow_redirects=True),
   200, must=["Loaded 11 rows"])
ok("repeat-card warning", c.get("/engine.html"), 200, must=["snapshots of"])

print("9. Configuration save, VAT on")
ok("save config", c.post("/config.html", data={
    "annual_fee": "5000", "replacement_fee": "150", "currency": "BDT",
    "vat_enabled": "on", "vat_rate": "15", "vat_mode": "exclusive",
    "product": "Platinum", "validity": "3",
    "waiver_1": "0", "waiver_2": "20", "waiver_3": "50", "waiver_4": "100",
}, follow_redirects=True), 200, must=["Configuration saved", "5,750.00"])
ok("validation stays pinned to the workbook terms", c.get("/validation.html"), 200,
   must=["own terms", "no waiver", "7 of 7"])

print("10. Configuration back to defaults")
ok("save defaults", c.post("/config.html", data={
    "annual_fee": "5000", "replacement_fee": "150", "currency": "BDT",
    "vat_rate": "15", "vat_mode": "exclusive", "product": "Platinum", "validity": "3",
    "waiver_1": "0", "waiver_2": "20", "waiver_3": "50", "waiver_4": "100",
}, follow_redirects=True), 200, must=["5,000.00"])

print("10b. The hard block settings travel")
ok("a different score and classification", c.post("/config.html", data={
    "annual_fee": "5000", "replacement_fee": "150", "currency": "BDT",
    "vat_rate": "15", "vat_mode": "exclusive", "product": "Platinum", "validity": "3",
    "waiver_1": "0", "waiver_2": "20", "waiver_3": "50", "waiver_4": "100",
    "hard_block_enabled": "on", "hard_block_score": "6",
    "hard_block_statuses": ["Substandard", "Bad / Loss"],
}, follow_redirects=True), 200,
   must=['value="6"', 'value="Substandard"'])
ok("and back to the bank's own rule", c.post("/config.html", data={
    "annual_fee": "5000", "replacement_fee": "150", "currency": "BDT",
    "vat_rate": "15", "vat_mode": "exclusive", "product": "Platinum", "validity": "3",
    "waiver_1": "0", "waiver_2": "20", "waiver_3": "50", "waiver_4": "100",
    "hard_block_enabled": "on", "hard_block_score": "8",
    "hard_block_statuses": ["Doubtful (D/F)", "Bad / Loss"],
}, follow_redirects=True), 200, must=['value="8"'])

print("11. Sign out")
ok("logout", c.get("/logout"), 302)
ok("blocked again", c.get("/dashboard.html"), 302)

print()
if fails:
    print(f"{len(fails)} FAILURE(S)")
    for f in fails:
        print(" -", f)
    sys.exit(1)

print("12. The charts page is in the menu, under its own name")
c.post("/login.html", data={"username": "admin", "password": "rfc@2025"})
body = c.get("/schedule.html").get_data(as_text=True)
nav = body.split('<nav class="nav">', 1)[1].split("</nav>", 1)[0]
assert "/graphs.html" in nav, "the charts page is not linked in the sidebar"
assert "Graphical Representation" in nav, nav[:400]
assert "Dashboard" not in nav, "the old name is still in the sidebar"
print("  ok   Graphical Representation is in the sidebar, and Dashboard is not")
ok("/dashboard.html still reachable by URL", c.get("/dashboard.html"), 200,
   must=["Records by scenario"] if False else ["Records run"])
r = c.get("/")
ok("/ lands on the schedule", r, 302)
assert "/schedule.html" in r.headers.get("Location", ""), r.headers
print("  ok   / lands on the schedule")

print("ALL ROUTES OK")
