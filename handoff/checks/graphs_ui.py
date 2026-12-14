# -*- coding: utf-8 -*-
"""Graphical Representation: the charts are the records, drawn."""
import re
import sys

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
from datetime import date                                        # noqa: E402

import web                                                       # noqa: E402
from rfc import scenario as scenario_mod                         # noqa: E402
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
print("== The page, its name and its place in the menu")
with web.app.test_client() as cl:
    login(cl)
    page = cl.get("/graphs.html").get_data(as_text=True)
    check("it is served at /graphs.html", "GRAPHICAL REPRESENTATION" in page, True)
    check("and still at the old address",
          "GRAPHICAL REPRESENTATION" in cl.get("/dashboard.html").get_data(as_text=True),
          True)
    nav = page.split('<nav class="nav">', 1)[1].split("</nav>", 1)[0]
    check("the sidebar carries it", "Graphical Representation" in nav, True)
    check("and never calls it a dashboard", "Dashboard" in nav, False)
    check("it is the entry that is lit while you are on it",
          nav.count("is-active"), 1)
    check("nothing run yet, so it says so",
          "Nothing has been run yet" in page, True)
    check("and offers to run it from here",
          ('value="draw"' in page and "Run the whole scenario and draw it" in page), True)
    # the page carries more than one of these, so pick the empty state's own
    tips = re.findall(r'<p class="page-sub oneline tip--full"[^>]*data-tip="([^"]+)"',
                      page, re.S)
    check("the empty state's note is kept to one line too", len(tips) >= 2, True)
    mine = [t for t in tips if t.startswith("The charts are the deduction records")]
    check("and the hover carries the whole of it",
          bool(mine and mine[0].endswith("then draws it.")), True)
    check("naming the sheet and its row count in the hover",
          bool(mine and "schedule row" in mine[0] and ".csv" in mine[0]), True)
    check("and draws no chart at all", "viz__svg" in page, False)

print()
print("== The page can fill itself: run the scenario from here")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    check("it opens with nothing drawn",
          "Nothing has been run yet" in cl.get("/graphs.html").get_data(as_text=True), True)
    page = cl.post("/graphs.html", data={"action": "draw"},
                   follow_redirects=True).get_data(as_text=True)
    check("pressing the button runs the whole scenario",
          "Ran the whole scenario" in page, True)
    check("and the charts are there", page.count('class="viz__svg'), 3)
    check("drawn from records that now exist",
          len(store_of(cl).deductions) > 0, True)
    check("and the empty state is gone", "Nothing has been run yet" in page, False)

print()
print("== The long notes are one line, with the whole note on the hover")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    for path, opening in (("/graphs.html", "Every figure here is read off"),
                          ("/deduction.html", "Annual fees the engine has processed"),
                          ("/config.html", "The year figures are the share")):
        page = cl.get(path).get_data(as_text=True)
        note = re.search(r'<p class="page-sub oneline tip--full"[^>]*>', page)
        check(path + ": the note is kept to one line", bool(note), True)
        if note:
            tip = re.search(r'data-tip="([^"]+)"', note.group(0))
            check(path + ": and carries the whole text on the hover",
                  bool(tip and len(tip.group(1)) > 140 and opening[:24] in tip.group(1)),
                  True)
    css = cl.get("/static/css/app.css").get_data(as_text=True)
    check("the one-line class truncates with an ellipsis",
          ("text-overflow:ellipsis" in css and "white-space:nowrap" in css.split(".oneline{")[1][:200]),
          True)
    base = cl.get("/graphs.html").get_data(as_text=True)
    check("and the hover layer has room for a long note", 'tip--full' in base, True)

print()
print("== The charts are the deduction records, drawn")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    cl.post("/engine.html", data={"action": "scenario", "proc_date": "2026-11-02",
                                  "horizon": "2027-06-30"}, follow_redirects=True)
    store, cfg = store_of(cl), cfg_of(cl)
    page = cl.get("/graphs.html").get_data(as_text=True)
    graph = web._graph_data(store, cfg)

    check("the page draws three charts", page.count('class="viz__svg'), 3)
    check("every record is counted once",
          sum(b["count"] for b in graph["counts"]), len(store.deductions))
    flat = re.sub(r"\s+", " ", page)
    check("and the headline says the same number",
          (str(len(store.deductions)) + " records") in flat, True)

    # the counts must agree with the deduction list, scenario by scenario
    tally = {}
    for rec in store.deductions:
        label = scenario_mod.from_row(rec, cfg).label
        tally[label] = tally.get(label, 0) + 1
    check("each bar is the number of records with that scenario",
          {b["label"]: b["count"] for b in graph["counts"]}, tally)
    check("drawn most first",
          [b["count"] for b in graph["counts"]],
          sorted((b["count"] for b in graph["counts"]), reverse=True))

    # the money must agree with the records too
    bank = round(sum(web._amount(r, S.BANK_FEE) for r in store.deductions
                     if str(r.get(S.FEE_STATUS, "")).lower() != "failed"), 2)
    plastic = round(sum(web._amount(r, S.PLASTIC_FEE) for r in store.deductions
                        if str(r.get(S.FEE_STATUS, "")).lower() != "failed"), 2)
    refund = round(sum(web._amount(r, S.REFUND) for r in store.deductions
                       if str(r.get(S.FEE_STATUS, "")).lower() != "failed"), 2)
    check("the annual fee total is what the records hold", graph["bank"], bank)
    check("so is the replacement fee total", graph["plastic"], plastic)
    check("and the refund total", graph["refund"], refund)
    check("net is the two fees less what went back",
          graph["net"], round(bank + plastic - refund, 2))
    check("which is exactly what the deduction page collects",
          graph["net"], web._total_collected(store))
    check("the split is the whole, to the taka",
          round(sum(p["value"] for p in graph["split"]), 2), graph["whole"])
    check("and its shares come to a hundred per cent",
          round(sum(p["pct"] for p in graph["split"])), 100)

    # the drawing itself
    bars = re.findall(r'<rect class="viz__bar[^"]*"', page)
    titles = re.findall(r"<title>", page)
    check("every bar drawn carries a hover title", len(titles) >= len(bars), True)
    check("the charts name themselves to a screen reader",
          page.count('role="img"'), 3)
    check("each has an aria-label of its own figures",
          page.count('aria-label="') >= 3, True)
    check("the two-series chart carries a legend",
          ("viz__legend" in page and "Annual fee" in page
           and "Replacement fee" in page), True)
    check("every chart offers a table view", page.count("Read it as a table"), 2)
    check("the segmented bar prints its figures beside it",
          "98.3%" in page or "%)" in page, True)
    check("no bar is drawn wider than its track",
          all(b["count_w"] <= 560.0 for b in graph["counts"])
          and all(b["bank_w"] + b["plastic_w"] <= 562.0 for b in graph["money"]), True)

    # a declined record is counted but collects nothing
    cl.post("/config.html", data={"use_catalogue": "on", "waiver_enabled": "on"},
            follow_redirects=True)
    before = len(store_of(cl).deductions)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2027-07-10",
                                  "tms_fail": "on"}, follow_redirects=True)
    store = store_of(cl)
    graph = web._graph_data(store, cfg_of(cl))
    check("a declined deduction is counted as a record",
          sum(b["count"] for b in graph["counts"]), len(store.deductions))
    check("and reported as declined, not as money",
          graph["failed"] >= (len(store.deductions) - before), True)

print()
print("== The page stands up on every data set")
for action in ("sample", "samplelost", "samplecredit", "samplenever",
               "samplepolicy", "samplelostdormant", "samplehardblock",
               "samplemixed", "sample12"):
    with web.app.test_client() as cl:
        login(cl)
        cl.post("/schedule.html", data={"action": action}, follow_redirects=True)
        empty = cl.get("/graphs.html")
        check(action + ": the page opens before anything is run",
              empty.status_code, 200)
        store = store_of(cl)
        # a sheet where nothing has ever been activated carries no due date at
        # all, so there is no date to run: the page still has to stand up
        when = web.parse_date(next((r.get(S.NEXT_DUE) for r in store.schedule
                                    if r.get(S.NEXT_DUE)), "")) or date(2028, 3, 31)
        cl.post("/engine.html", data={"action": "run", "proc_date": when.isoformat()},
                follow_redirects=True)
        page = cl.get("/graphs.html").get_data(as_text=True)
        check(action + ": and again once it has",
              ("GRAPHICAL REPRESENTATION" in page
               and "Traceback" not in page and "jinja2" not in page), True)
        graph = web._graph_data(store_of(cl), cfg_of(cl))
        check(action + ": every record it drew is a record that exists",
              sum(b["count"] for b in graph["counts"]), len(store_of(cl).deductions))

print()
print("FAILURES: " + str(len(fails)))
for f in fails:
    print(" - " + f)
sys.exit(1 if fails else 0)
