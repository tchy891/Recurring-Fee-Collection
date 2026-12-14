# -*- coding: utf-8 -*-
"""Fee start point and pending policy, through the real screens."""
import re
import sys

import os                                                       # noqa: E402
# the project root: this file lives in handoff/checks/
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
import web                                                       # noqa: E402
from rfc import config as config_mod                             # noqa: E402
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


def config_form(cl, **overrides):
    """The configuration page's own fields, with a few of them changed."""
    page = cl.get("/config.html").get_data(as_text=True)
    fields = dict(re.findall(r'name="(p_\w+)"[^>]*value="([^"]*)"', page))
    for key in re.findall(r'name="(p_\w+_(?:start|pending|mode))"', page):
        picked = re.search(r'name="' + key + r'"(.*?)</select>', page, re.S)
        if picked:
            sel = re.search(r'value="([^"]+)"[^>]*selected', picked.group(1))
            if sel:
                fields[key] = sel.group(1)
    for key in re.findall(r'name="(p_\w+_(?:vat|waiver))"[^>]*checked', page):
        fields[key] = "on"
    fields.update({"currency": "BDT", "vat_rate": "15.0", "vat_mode": "exclusive",
                   "annual_fee": "5000.00", "replacement_fee": "150.00",
                   "product": "Platinum", "validity": "3",
                   "pin_retry_limit": "3", "force_post_over_limit": "on"})
    if "use_catalogue" not in overrides:
        fields["use_catalogue"] = "on"
    fields.update(overrides)
    cl.post("/config.html", data=fields, follow_redirects=True)


print()
print("== The sheet loads with the two worked examples on the products")
with web.app.test_client() as cl:
    login(cl)
    page = cl.get("/schedule.html").get_data(as_text=True)
    check("the button is offered",
          ('value="samplepolicy"' in page
           and "Fee Start Policy" in page), True)
    page = cl.post("/schedule.html", data={"action": "samplepolicy"},
                   follow_redirects=True).get_data(as_text=True)
    cfg = cfg_of(cl)
    check("Platinum is Product B",
          (cfg.rules_for("Platinum").start, cfg.rules_for("Platinum").pending),
          (config_mod.FEE_START_ISSUANCE, config_mod.PENDING_ALL))
    check("Gold is Product A",
          (cfg.rules_for("Gold").start, cfg.rules_for("Gold").pending),
          (config_mod.FEE_START_ACTIVATION, config_mod.PENDING_UPCOMING))
    check("three card holders on the same facts", len(store_of(cl).schedule), 3)
    check("the sheet's notes explain both", "Configuration A" in page, True)
    check("and the first activation column is on the grid",
          "First Activation" in page, True)

print()
print("== The engine page names each product's rules")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplepolicy"}, follow_redirects=True)
    page = cl.get("/engine.html").get_data(as_text=True)
    check("the panel heads the two rules", "fee rules" in page, True)
    check("Platinum reads issuance and all pending",
          "issuance &middot;\n                all pending" in page
          or "issuance" in page and "all pending" in page, True)
    check("Gold reads activation and upcoming only",
          "activation" in page and "upcoming only" in page, True)

print()
print("== The two products collect differently on the same night")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplepolicy"}, follow_redirects=True)
    page = cl.post("/engine.html", data={"action": "preview",
                                         "proc_date": "2028-03-20",
                                         "horizon": "2028-03-20"},
                   follow_redirects=True).get_data(as_text=True)
    check("the night is previewed with every card holder on it",
          page.count("Card Activation Date") >= 2, True)
    check("and the configuration step is named",
          "Check pending or current year Fee / Charge Configuration" in page, True)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2028-03-20"},
            follow_redirects=True)
    taken = {r[S.CARD_HOLDER]: r.get(S.BANK_FEE) for r in store_of(cl).deductions
             if r[S.FEE_TYPE] == "Annual Fee"}
    check("C001 on Product B pays four years at once", taken.get("C001"), "20,000.00")
    check("C002 on Product A pays one year", taken.get("C002"), "3,450.00")
    check("C003's reissued plastic does not hold its fee up",
          taken.get("C003"), "5,000.00")
    after = {r[S.CARD_HOLDER]: r for r in store_of(cl).schedule}
    check("every anniversary is where it was",
          sorted({r[S.ANNIVERSARY] for r in after.values()}), ["March 20, 2025"])
    check("every card now carries its first activation",
          {h: r[S.FIRST_ACTIVATION] for h, r in after.items()},
          {"C001": "March 20, 2028", "C002": "March 20, 2028",
           "C003": "March 20, 2025"})
    ded = cl.get("/deduction.html").get_data(as_text=True)
    check("the deduction list says why the short one was short",
          "not collected" in ded, True)

print()
print("== Changing the configuration changes the collection")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplepolicy"}, follow_redirects=True)
    page = cl.get("/config.html").get_data(as_text=True)
    check("configuration offers the start point per product",
          'name="p_Platinum_start"' in page, True)
    check("and the collection policy per product",
          'name="p_Platinum_pending"' in page, True)
    check("and both for a sheet priced on the single configuration",
          ('name="fee_start"' in page and 'name="pending_policy"' in page), True)

    config_form(cl, p_Platinum_start=config_mod.FEE_START_ACTIVATION,
                p_Platinum_pending=config_mod.PENDING_UPCOMING)
    cfg = cfg_of(cl)
    check("Platinum is now Product A",
          cfg.rules_for("Platinum").summary,
          "First activation date \u00b7 Upcoming / current year only")
    cl.post("/engine.html", data={"action": "run", "proc_date": "2028-03-20"},
            follow_redirects=True)
    taken = {r[S.CARD_HOLDER]: r.get(S.BANK_FEE) for r in store_of(cl).deductions
             if r[S.FEE_TYPE] == "Annual Fee"}
    check("the same card holder now pays one year, not four",
          taken.get("C001"), "5,000.00")
    check("nothing in the engine was hardcoded to the product",
          taken.get("C003"), "5,000.00")

print()
print("== The single configuration carries the rules for a flat-priced sheet")
with web.app.test_client() as cl:
    login(cl)
    cl.post("/schedule.html", data={"action": "samplenever"}, follow_redirects=True)
    config_form(cl, use_catalogue="", fee_start=config_mod.FEE_START_ISSUANCE,
                pending_policy=config_mod.PENDING_ALL, waiver_enabled="")
    cfg = cfg_of(cl)
    check("the single configuration states them",
          (cfg.rules_for("Platinum").start, cfg.rules_for("Platinum").pending),
          (config_mod.FEE_START_ISSUANCE, config_mod.PENDING_ALL))
    store = store_of(cl)
    # the renewed card that is still waiting to be switched on
    index = next(i for i, r in enumerate(store.schedule)
                 if not r[S.ACTIVATION] and r[S.REPLACEMENT])
    cl.post("/schedule.html", data={"action": "status", "row": str(index),
                                    "status": "Active", "activated": "2028-03-20"},
            follow_redirects=True)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2028-03-20"},
            follow_redirects=True)
    annual = [r for r in store_of(cl).deductions if r[S.FEE_TYPE] == "Annual Fee"]
    check("a card activated three years late pays every year of them",
          annual[0][S.BANK_FEE], "20,000.00")

    cl.post("/refresh", data={"next": "/schedule.html"}, follow_redirects=True)
    config_form(cl, use_catalogue="",
                fee_start=config_mod.FEE_START_ACTIVATION,
                pending_policy=config_mod.PENDING_UPCOMING, waiver_enabled="")
    store = store_of(cl)
    cl.post("/schedule.html", data={"action": "status", "row": str(index),
                                    "status": "Active", "activated": "2028-03-20"},
            follow_redirects=True)
    cl.post("/engine.html", data={"action": "run", "proc_date": "2028-03-20"},
            follow_redirects=True)
    annual = [r for r in store_of(cl).deductions if r[S.FEE_TYPE] == "Annual Fee"]
    check("and the other way round, one year",
          sorted({r[S.BANK_FEE] for r in annual}), ["5,000.00"])

print()
print("FAILURES: " + str(len(fails)))
for f in fails:
    print(" - " + f)
sys.exit(1 if fails else 0)
