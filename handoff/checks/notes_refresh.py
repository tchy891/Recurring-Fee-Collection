# -*- coding: utf-8 -*-
"""Note blocks fold away until a data set is loaded; refresh stays put."""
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


def login(cl):
    cl.post("/login.html", data={"username": "admin", "password": "rfc@2025"},
            follow_redirects=True)


def blocks(html):
    """Every note block on the page, and whether it is drawn open."""
    return [("open" in tag) for tag in re.findall(r"<details class=\"notes\"[^>]*>", html)]


print()
print("== The note blocks fold away until a data set is loaded")
with web.app.test_client() as cl:
    login(cl)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("landing on the schedule, every block is folded",
          any(blocks(page)), False)
    check("but the blocks are there to open", len(blocks(page)) >= 1, True)
    check("and each says how many notes it holds",
          'class="notes__chip"' in page, True)

    for action in ("sample", "samplelost", "samplecredit", "samplenever",
                   "samplepolicy", "samplelostdormant", "samplehardblock",
                   "samplemixed", "sample12"):
        page = cl.post("/schedule.html", data={"action": action},
                       follow_redirects=True).get_data(as_text=True)
        check(action + ": loading it opens every block",
              blocks(page), [True] * len(blocks(page)))
        check(action + ": and there is at least one to see",
              len(blocks(page)) >= 1, True)
        again = cl.get("/schedule.html").get_data(as_text=True)
        check(action + ": coming back to the page folds them again",
              any(blocks(again)), False)

    # an uploaded sheet is a data set too
    csv_text = cl.get("/download/schedule.csv").get_data(as_text=True)
    import io as _io
    page = cl.post("/schedule.html", data={
        "action": "upload",
        "file": (_io.BytesIO(csv_text.encode("utf-8")), "again.csv")},
        follow_redirects=True, content_type="multipart/form-data").get_data(as_text=True)
    check("an uploaded sheet opens them too", blocks(page), [True] * len(blocks(page)))

print()
print("== Every page that carries notes does it the same way")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    cl.get("/schedule.html")                      # spend the one-shot flag
    for path in ("/schedule.html", "/graphs.html", "/validation.html"):
        page = cl.get(path).get_data(as_text=True)
        check(path + ": its notes are folded on landing", any(blocks(page)), False)
        check(path + ": and it uses the shared block",
              ("notes__head" in page) if blocks(page) else True, True)
    # the notes are still in the page, just folded: nothing is lost
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("a folded block still holds its notes",
          "carries a product upgrade" in page, True)

print()
print("== Every card's state is explained on the schedule, not only the moves")
with web.app.test_client() as cl:
    login(cl)

    def states(action):
        cl.post("/schedule.html", data={"action": action}, follow_redirects=True)
        with cl.session_transaction() as sess:
            sid = sess.get("sid")
        data = web.SESSIONS[sid]
        return {n["kind"] for n in
                web._state_notes(data["store"], data["config"])}

    check("a card never switched on says so",
          "never" in states("samplenever"), True)
    check("so does one cancelled at the card holder's request",
          "cancelled" in states("samplenever"), True)
    check("a card waiting on its activation says when",
          "awaiting" in states("samplepolicy"), True)
    check("a plastic card fee waiting on its day says which day",
          "plastic" in states("samplepolicy"), True)
    seen = states("samplelostdormant")
    check("a first annual fee waiting on an activation says what it will take",
          "firstfee" in seen, True)
    check("and a card that is off but charged all the same says that too",
          "offbutcharged" in seen, True)

    # the words a reader acts on
    cl.post("/schedule.html", data={"action": "samplenever"}, follow_redirects=True)
    page = cl.get("/schedule.html").get_data(as_text=True)
    for phrase in ("has never been activated", "Activate it with Update card status only",
                   "was cancelled", "Set it back to Active"):
        check("the schedule says: " + phrase, phrase in page, True)
    cl.post("/schedule.html", data={"action": "samplelostdormant"},
            follow_redirects=True)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("and for a dormant card, that the fee still goes out",
          ("is Dormant" in page
           and "still deducted on schedule" in page), True)
    check("every one of them offers the date to open the engine on",
          page.count("Open the engine on") >= 2, True)

    # a blocked card keeps its own note and does not get a second one
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    with cl.session_transaction() as sess:
        sid = sess.get("sid")
    data = web.SESSIONS[sid]
    blocked = {b["holder"] for b in web._blocked_cards(data["store"], data["config"])}
    others = {n["holder"] for n in web._state_notes(data["store"], data["config"])
              if n["kind"] == "offbutcharged"}
    check("a temporary block is explained once, by its own note",
          blocked & others, set())

print()
print("== Refresh reloads the page you are on, and only that")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplemixed"}, follow_redirects=True)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2026-12-05"},
            follow_redirects=True)
    with cl.session_transaction() as sess:
        sid = sess.get("sid")
    store = web.SESSIONS[sid]["store"]
    check("the run wrote records", len(store.deductions) > 0, True)

    for path in ("/graphs.html", "/dashboard.html", "/deduction.html", "/engine.html",
                 "/schedule.html", "/config.html", "/validation.html"):
        cl.post("/engine.html", data={"action": "run", "proc_date": "2026-12-05"},
                follow_redirects=True)
        landed = cl.post("/refresh", data={"next": path})
        check("refresh from " + path + " comes back to it",
              landed.headers.get("Location", "").endswith(path), True)

    # and it puts the page back to how it loaded
    cl.post("/engine.html", data={"action": "run", "proc_date": "2026-12-05"},
            follow_redirects=True)
    store = web.SESSIONS[sid]["store"]
    check("there is something to clear", len(store.deductions) > 0, True)
    page = cl.post("/refresh", data={"next": "/graphs.html"},
                   follow_redirects=True).get_data(as_text=True)
    store = web.SESSIONS[sid]["store"]
    check("the records are gone", store.deductions, [])
    check("the sheet is back as it was loaded",
          store.schedule, store.baseline)
    check("the charts page says so", "Page refreshed" in page, True)
    check("and is back to its empty state",
          "Nothing has been run yet" in page, True)
    check("it did not wander off to another page",
          "GRAPHICAL REPRESENTATION" in page, True)

print()
print("FAILURES: " + str(len(fails)))
for f in fails:
    print(" - " + f)
sys.exit(1 if fails else 0)
