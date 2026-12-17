"""Annual Fee Recurring Engine — Flask front end with real .html URLs.

    python web.py          ->  http://127.0.0.1:8780/login.html

Presentation and routing only. Every business decision is taken in the rfc
package, which this module imports unchanged.
"""
from __future__ import annotations

import os
import secrets
import sys
from urllib.parse import quote
from datetime import date, datetime, timedelta

from flask import (Flask, abort, flash, g, get_flashed_messages, jsonify,
                   redirect, render_template, request, send_file, session,
                   url_for)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rfc import appearance                                    # noqa: E402
from rfc import assistant as assistant_mod                    # noqa: E402
from rfc import auth                                          # noqa: E402
from rfc import kv as kv_mod                                  # noqa: E402
from rfc import runtime                                       # noqa: E402
from rfc import scenario as scenario_mod                      # noqa: E402
from rfc import sessions as sessions_mod                      # noqa: E402
from rfc import schema as S                                   # noqa: E402
from rfc import store as store_mod                            # noqa: E402
from rfc.calculator import calculate, max_waiver_year         # noqa: E402
from rfc import config as config_mod                          # noqa: E402
from rfc.config import AGING_GOOD, AGING_STATUSES, default_config  # noqa: E402
from rfc.dateutils import (add_years, billing_on_or_after,  # noqa: E402
                          clamp_day, coverage_upcoming, expiry_for, format_date,
                          format_range, parse_date)
from rfc import engine as engine_mod                          # noqa: E402
from rfc.engine import run_batch                              # noqa: E402
from rfc.validation import replay                             # noqa: E402

import io                                                     # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("RFC_PORT", "8780"))

# The recorded walk through the application, played on the way in.
#
# It lives in public/, which is where a host serves files from without the
# application being involved: on Vercel every path under public/ is served
# straight from the CDN, so the film plays on a hosted copy without being
# carried inside the function, and nothing has to be configured for it. Served
# from a laptop, where there is no CDN, the route below hands out the same
# file. The old place - beside the code, under its recorded name - still works
# for a copy that has not been moved.
DEMO_PATH = "Recurring Fee Collection Demo.mp4"
DEMO_VIDEO = os.path.join(ROOT, "public", DEMO_PATH)
# Where the film used to be kept, so a copy that has not been brought along
# still plays rather than drawing the note.
DEMO_VIDEO_OLD = (os.path.join(ROOT, "public", "demo.mp4"),
                  os.path.join(ROOT, "Annual Fee Recurring Engine - Product Demo.mp4"))

# And a film kept somewhere else entirely - Blob, a bucket, another CDN - is
# named here. Set, it is what the page plays, whatever is on disk.
DEMO_VIDEO_URL = os.environ.get("RFC_DEMO_URL", "").strip()


def accounts_kept() -> str:
    """Where an account made on this copy actually lives.

    Three answers, and only one of them is a problem: a serverless host with
    no key/value store writes accounts to a folder that belongs to the
    instance that made them, so the next instance has never heard of them -
    somebody registers, signs out, and cannot sign back in.
    """
    if kv_mod.available():
        return "shared store"
    return "this instance only" if runtime.on_serverless() else "this machine"


def demo_video_file() -> str:
    """The film on disk, wherever this copy keeps it, or "" for nowhere."""
    for path in (DEMO_VIDEO,) + DEMO_VIDEO_OLD:
        try:
            if os.path.isfile(path):
                return path
        except OSError:
            pass
    return ""


def demo_video_here() -> bool:
    return bool(demo_video_file())


def demo_video_src() -> str:
    """Where the home page should play the film from, or "" for nowhere.

    A host that serves public/ itself keeps those files out of the function:
    the film is being served at /demo.mp4 and is still nowhere on this
    filesystem. Asking the disk would say there is no film and draw the note
    over a film that plays perfectly well, so on a host the page simply points
    at where the host serves it from.
    """
    if DEMO_VIDEO_URL:
        return DEMO_VIDEO_URL
    if demo_video_here() or runtime.on_serverless():
        # The name has spaces in it, and a src attribute is a URL.
        return "/" + quote(DEMO_PATH)
    return ""

def _secret_key() -> str:
    """A signing key that outlives a restart.

    A key generated per process invalidates every cookie the moment the server
    is restarted, which signs the user out each time the code changes. The key
    is kept in the data folder instead (gitignored, like the account file) and
    generated once on first run.
    """
    from_env = os.environ.get("RFC_SECRET_KEY")
    if from_env:
        return from_env

    path = runtime.state_path("secret.key")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            saved = fh.read().strip()
        if len(saved) >= 32:
            return saved
    except OSError:
        pass

    if runtime.on_serverless():
        # A serverless host runs the app in instances it starts and stops as
        # it pleases, each with a temporary folder of its own. A key generated
        # in one of them signs a cookie the next one cannot read, so everyone
        # would be signed out at random. The key is derived from the
        # deployment's own name instead, which every instance of it shares.
        # Set RFC_SECRET_KEY in the host's environment to replace it: this is
        # a fallback that keeps a demo usable, not a secret worth the name.
        import hashlib
        seed = (os.environ.get("VERCEL_PROJECT_PRODUCTION_URL")
                or os.environ.get("VERCEL_URL")
                or os.environ.get("VERCEL_PROJECT_ID") or "")
        if seed:
            print("RFC: RFC_SECRET_KEY is not set. Signing cookies with a key "
                  "derived from the deployment name - set one in the host's "
                  "environment.", flush=True)
            return hashlib.sha256(("rfc-session-signing:" + seed).encode()).hexdigest()

    fresh = secrets.token_hex(32)
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(fresh)
    except OSError:
        pass          # read-only folder: fall back to a per-process key
    return fresh


app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = _secret_key()

# The shipped accounts are created the first time the app runs, wherever it
# is running: a host imports this module instead of calling main(), and an app
# nobody can sign in to is no use at all. A folder that cannot be written to
# is not worth refusing to start over - the sign-up page still works.
try:
    auth.ensure_seed_accounts()
except OSError:
    pass
# Signed in for a working day, and the cookie survives closing the browser, so
# a reload never costs the session.
app.permanent_session_lifetime = timedelta(hours=12)

# Per-browser-session working state: the sheet a browser has loaded, the
# configuration it is running and the runs it has made. Served from one
# process it simply stays in this dict. On a serverless host, where the next
# request may be answered by another instance entirely, the same state is
# written to the store rfc.sessions picks - the temporary folder, or a
# key/value store where one is configured.
SESSIONS: dict = {}
SESSION_STORE = sessions_mod.default_store(SESSIONS)


# --------------------------------------------------------------------- state
def _sid() -> str:
    if "sid" not in session:
        session["sid"] = secrets.token_hex(16)
    return session["sid"]


def _fresh_state() -> dict:
    return {
        "store": store_mod.DataStore.from_sample(),
        "config": default_config(),
        "last_run": None,
        # the button whose highlight is currently held
        "last_action": None,
    }


def state() -> dict:
    """This browser's working state, loaded once per request.

    A state that cannot be found is not an error - a browser whose state has
    aged out, or whose instance is gone, is given a fresh desk, exactly as a
    browser arriving for the first time is.
    """
    sid = _sid()
    if getattr(g, "rfc_sid", None) == sid and getattr(g, "rfc_state", None) is not None:
        return g.rfc_state
    data = SESSION_STORE.get(sid)
    if data is None:
        data = _fresh_state()
        SESSION_STORE.set(sid, data)
    g.rfc_sid = sid
    g.rfc_state = data
    return data


def loaded_state() -> dict:
    """The state this request has already loaded, without starting one.

    Read by the page furniture, which runs on every render - including the
    login page, where there is no desk to open yet.
    """
    held = getattr(g, "rfc_state", None)
    if held is not None:
        return held
    sid = session.get("sid", "")
    if not sid or not current_user():
        return {}
    return SESSION_STORE.get(sid) or {}


def current_user() -> str | None:
    return session.get("user")


def login_required(view):
    def wrapper(*args, **kwargs):
        if not current_user():
            return redirect(url_for("login_page", next=request.path))
        return view(*args, **kwargs)
    wrapper.__name__ = view.__name__
    return wrapper


def _initials(name: str) -> str:
    parts = [p for p in str(name).replace(".", " ").split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


@app.after_request
def _keep_working_state(response):
    """Write this request's working state back to wherever it is kept.

    Held in this process there is nothing to do - the request has been
    changing the very dict the store holds. Kept in a file or a key/value
    store, this is the moment it is written, so the next request finds the
    sheet as this one left it whichever instance answers it.
    """
    held = getattr(g, "rfc_state", None)
    if held is not None and SESSION_STORE.name != "memory":
        SESSION_STORE.set(g.rfc_sid, held)
    return response


@app.after_request
def _never_cache_pages(response):
    """Every page is a view of data that changes under the user.

    Register a replacement on one screen and the next screen has to show it.
    Without this the browser is free to serve the copy it already has, and the
    engine would open on the schedule as it stood before the change. Static
    files are left alone - they carry their own versioning.
    """
    if response.mimetype == "text/html":
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


@app.context_processor
def inject_globals() -> dict:
    user = current_user()
    data = loaded_state()
    store = data.get("store")

    # The flashes are read once, here, and handed to the page in two lists: the
    # banners it draws in the content, and the ones that are said in the corner
    # and gone. Reading them in the template instead would consume the queue
    # before the other list could be built.
    messages = get_flashed_messages(with_categories=True)

    # The bot's scope is settled here, never by the browser: signed in it may
    # answer everything, and on the sign-in page only what the application is
    # and does.
    scope = assistant_mod.normalise_scope(assistant_mod.SCOPE_INSIDE, bool(user))

    return {
        # Columns that hold a sentence rather than a value. Every table cuts
        # them to one line and hands the whole of it to the hover note.
        "text_cols": (S.REMARKS, S.CANCEL_REASON, S.BLOCK_REASON, S.REPLACEMENT),
        "page_flashes": [(c, m) for c, m in messages if c != "toast"],
        "page_toasts": [(c, m) for c, m in messages if c == "toast"],
        "bot_scope": scope,
        "bot_name": assistant_mod.BOT_NAME,
        "bot_role": assistant_mod.BOT_ROLE,
        "current_user": user,
        "full_name": session.get("full_name", user),
        "nav_active": request.path.lstrip("/"),
        "schedule_count": len(store.schedule) if store else 0,
        "deduction_count": len(store.deductions) if store else 0,
        "public_mode": auth.is_public_mode(),
        "accounts_kept": accounts_kept(),
        "appearance_css": appearance.css(appearance.get(user)) if user else "",
        "initials": _initials(session.get("full_name") or user or ""),
        "last_action": data.get("last_action"),
    }


def _money(value) -> str:
    try:
        return f"{float(str(value).replace(',', '')):,.2f}"
    except (TypeError, ValueError):
        return str(value or "")


def _amount(row, column) -> float:
    raw = str(row.get(column, "")).replace(",", "").strip()
    try:
        return float(raw) if raw else 0.0
    except ValueError:
        return 0.0


def _total_collected(store) -> float:
    """Money actually taken: the annual fee plus any plastic card fee.

    A declined deduction carries no amount at all, so nothing to exclude; the
    plastic card fee sits in its own column and is counted the same way. A
    refund on a product upgrade went back to the card holder, so it comes off
    what was collected.
    """
    total = 0.0
    for row in store.deductions:
        if str(row.get(S.FEE_STATUS, "")).lower() == "failed":
            continue
        total += (_amount(row, S.BANK_FEE) + _amount(row, S.PLASTIC_FEE)
                  - _amount(row, S.REFUND))
    return round(total, 2)


def _pending_upgrades(store, cfg=None) -> list:
    """Every card carrying a product move - up or down - not settled yet.

    Each one carries the date it settles in both shapes: as the sheet writes it,
    and as the address needs it, so a screen can link straight to the night the
    engine takes it, and the words for its own direction so no screen has to
    call a downgrade an upgrade.
    """
    out = []
    for row in store.schedule:
        if not engine_mod.upgrade_pending(row):
            continue
        due = parse_date(row.get(S.NEXT_DUE))
        old = str(row.get(S.UPGRADE_FROM, "")).strip()
        new = str(row.get(S.PRODUCT, "")).strip()
        kind = cfg.move_kind(old, new) if cfg is not None else config_mod.MOVE_CHANGE
        out.append({
            "holder": str(row.get(S.CARD_HOLDER, "")),
            "from": old,
            "to": new,
            "requested": str(row.get(S.UPGRADE_DATE, "")).strip(),
            "due": format_date(due) if due else "",
            "due_iso": due.isoformat() if due else "",
            "kind": kind,
            "label": config_mod.move_label(kind),
            "noun": config_mod.move_noun(kind),
            "a": config_mod.move_a(kind),
        })
    return out



# --- the states the other notes do not cover --------------------------------
# A card holder reading the schedule should be able to tell, without running
# anything, what the engine will do with each card and what to press to change
# it. Product moves, temporary blocks and exhausted credit lines have notes of
# their own; this covers the rest - a card never switched on, one cancelled at
# the card holder's request, a plastic card fee waiting on its day, a first
# annual fee waiting on an activation, and a card that is off and charged all
# the same.
STATE_NOTE_LIMIT = 4            # per kind, before the rest are counted off


def _preview_charge(store, cfg, index, when):
    """What the engine would take from one row on one date, without taking it."""
    if when is None:
        return None
    batch = run_batch(store.schedule, when, cfg, True, only_index=index,
                      deductions=store.deductions)
    for pos, result in batch.results:
        record = result.deduction_record
        if pos == index and record and record.get(S.BANK_FEE):
            years = len(result.evaluation.cycles) or 1
            if result.breakdown is not None and result.breakdown.notes:
                pass
            return {"amount": record[S.BANK_FEE], "years": years}
    return None


def _state_notes(store, cfg) -> list:
    """Every card whose state the other notes do not explain, in plain words."""
    if cfg is None:
        return []
    out, seen = [], {}
    charged = engine_mod.charged_replacements(store.deductions)

    def add(kind, row, line, action="", due=None):
        seen[kind] = seen.get(kind, 0) + 1
        if seen[kind] > STATE_NOTE_LIMIT:
            return
        out.append({
            "kind": kind,
            "holder": str(row.get(S.CARD_HOLDER, "")),
            "product": str(row.get(S.PRODUCT, "")).strip(),
            "line": line, "action": action,
            "due": format_date(due) if due else "",
            "due_iso": due.isoformat() if due else "",
        })

    for index, row in enumerate(store.schedule):
        status = str(row.get(S.CARD_STATUS, "")).strip()
        activation = parse_date(row.get(S.ACTIVATION))
        due = parse_date(row.get(S.NEXT_DUE))

        if engine_mod.is_cancelled(row):
            when = parse_date(row.get(S.CANCELLED_ON))
            why = str(row.get(S.CANCEL_REASON, "")).strip()
            how = str(row.get(S.CANCEL_CHANNEL, "")).strip()
            system = engine_mod.cancelled_by_hard_block(row)
            # The aging coming good lifts the block, not the cancellation: the
            # card waits on a replacement plastic, and that is what to do next.
            waiting = engine_mod.awaits_replacement_plastic(row, cfg)
            still = bool(engine_mod.hard_blocked_by_aging(row, cfg))
            if system:
                todo = ("The aging status is " + AGING_GOOD + " again, so the hard block "
                        "is lifted: issue the replacement plastic with Record "
                        "replacement, then activate it. The held annual fee is collected "
                        "on the billing-cycle day of the month it is activated in - the "
                        "card does not come back on its own."
                        if waiting else
                        ("Nothing is collected while the aging stands here ("
                         + (engine_mod.aging_phrase(row) or "no aging on the record")
                         + "). Set the aging status back to " + AGING_GOOD
                         + " with Update aging, and a replacement plastic card must then "
                           "be issued." if still else
                         "Once the aging status is " + AGING_GOOD + " again, issue a "
                         "replacement with Record replacement and activate it: the held "
                         "fee is then collected on the billing-cycle day of the month it "
                         "is activated in."))
            else:
                todo = ("Set it back to Active with Update card status only to undo the "
                        "cancellation.")
            add("cancelled", row,
                (("is hard blocked" if system else "was cancelled")
                 + ((" on " + format_date(when)) if when else "")
                 + ((". Reason for action: " + why) if why else "")
                 + (((". Raised by " if system else ". Requested through ") + how)
                    if how else "")
                 + ". Nothing is charged while it lasts - no annual fee, and no fee "
                   "for the blocking. The card account itself may still be live."),
                todo)
            continue

        # Aging past what the bank allows, and the run has yet to reach it: the
        # card is still live, and the next run on or after its due date is what
        # cancels it.
        hard = engine_mod.hard_blocked_by_aging(row, cfg)
        if hard:
            add("hardblock", row,
                ("is hard blocked by the aging rule (" + hard + "), so card fee charging "
                 "stops. On the next run on or after "
                 + (format_date(due) if due else "its due date")
                 + " the system cancels the card - primary basic / plastic card code "
                 + engine_mod.HARD_BLOCK_CODE + " (Cancelled) - and takes nothing: no "
                   "annual fee, and no fee for the blocking."),
                "Run the engine on that date to see it recorded, or set the aging status "
                "back to " + AGING_GOOD + " with Update aging to lift the block before "
                "it lands.", due)
            continue

        if not engine_mod.ever_activated(row):
            if activation is not None:
                add("awaiting", row,
                    ("has not been switched on yet: the card activates on "
                     + format_date(activation) + ", and the first annual fee is "
                     "triggered by that activation."),
                    "Nothing is collected before it.", activation)
            else:
                add("never", row,
                    ("has never been activated, so nothing is charged on it: a card "
                     "holder's non-transactional fees, the annual fee among them, "
                     "cannot be charged before activation."),
                    "Activate it with Update card status only \u2192 Active, giving "
                    "the activation date; the first annual fee is taken that day.")
            continue

        if due is None and activation is not None:
            taken = _preview_charge(store, cfg, index, activation)
            rules = cfg.rules_for(row.get(S.PRODUCT))
            add("firstfee", row,
                ("has never been charged: its first annual fee is triggered by the "
                 "activation on " + format_date(activation)
                 + ((" - " + cfg.fee.currency + " " + taken["amount"] + ", "
                     + str(taken["years"]) + " year(s) at once")
                    if taken and taken["years"] > 1 else
                    ((" - " + cfg.fee.currency + " " + taken["amount"])
                     if taken else ""))
                 + ". This product counts from the " + rules.start_label.lower()
                 + " and collects " + rules.collects_phrase + "."),
                "", activation)
        elif (due and status and status.lower() != "active"
                and not engine_mod.is_temporarily_blocked(row)):
            # a temporary block has a note of its own; this is every other way
            # a card can be off while its fee carries on
            waiting = (", with a new plastic in the post,"
                       if engine_mod.is_inactive(status) else ",")
            add("offbutcharged", row,
                ("is " + status + waiting + " and the annual fee is still deducted on "
                 "schedule on " + format_date(due) + ": once a card has been activated "
                 "the schedule rules, whatever the status says, and the card does not "
                 "wait to be activated again."),
                "Switch “a card’s status holds its annual fee” on in "
                "Configuration to hold it instead.", due)

        created = parse_date(row.get(S.REPLACEMENT))
        if created and engine_mod.replacement_key(
                row.get(S.CARD_HOLDER, ""), created) not in charged:
            plastic_due = (activation if activation and activation >= created
                           else created)
            profile = cfg.profile_for(row.get(S.PRODUCT))
            fee = float(profile.replacement_fee if profile
                        else cfg.fee.replacement_fee)
            add("plastic", row,
                ("has a new plastic created " + format_date(created) + ": the "
                 + cfg.fee.currency + " {0:,.2f}".format(fee) + " plastic card fee "
                 "falls due at end of day on " + format_date(plastic_due)
                 + (" - the activation date, because the holder had it by then."
                    if plastic_due != created else
                    ", whether or not the card has been activated.")),
                "", plastic_due)

    # what the ones past the limit are, so a count still says something
    MORE = {"cancelled": "cancelled at the card holder's request",
            "never": "never activated, and charged nothing",
            "awaiting": "waiting on an activation",
            "firstfee": "waiting on a first annual fee",
            "offbutcharged": "off, and charged on schedule all the same",
            "plastic": "with a plastic card fee waiting on its day"}
    return out + [{"kind": "more", "holder": "", "product": "", "due": "",
                   "due_iso": "", "action": "",
                   "line": "and " + str(count - STATE_NOTE_LIMIT) + " more card(s) "
                           + MORE.get(kind, "in the same state") + " on this sheet."}
                  for kind, count in sorted(seen.items())
                  if count > STATE_NOTE_LIMIT]


def _blocked_cards(store, cfg=None) -> list:
    """Every card off on a temporary block, with the case that put it there."""
    out = []
    for row in store.schedule:
        if not engine_mod.is_temporarily_blocked(row):
            continue
        due = parse_date(row.get(S.NEXT_DUE))
        out.append({
            "holder": str(row.get(S.CARD_HOLDER, "")),
            "product": str(row.get(S.PRODUCT, "")).strip(),
            "status": str(row.get(S.CARD_STATUS, "")).strip(),
            "reason": engine_mod.block_reason(row),
            "due": format_date(due) if due else "",
            "due_iso": due.isoformat() if due else "",
            # whether the bank's rule lets the fee through while it lasts
            "halts": bool(cfg is not None and cfg.aging.status_stops_fee),
        })
    return out


# --- the graphical representation -------------------------------------------
# Everything on that page is read off the deduction records the engine has
# actually written: how many of each scenario, and what each of them collected
# in annual fees and in plastic card fees. The bars are drawn in user units on
# a 1000-wide viewBox, so the geometry is worked out here and the template only
# places what it is given.
GRAPH_BAR_SPAN = 560.0          # how wide the longest bar may be, leaving room
                                # for its value label beside it on the 1000 grid


def _graph_data(store, cfg):
    """Counts and money per scenario, with the bar geometry already worked out."""
    buckets, order = {}, []
    for rec in store.deductions:
        sc = scenario_mod.from_row(rec, cfg)
        if sc.label not in buckets:
            buckets[sc.label] = {"label": sc.label, "kind": sc.kind, "count": 0,
                                 "bank": 0.0, "plastic": 0.0, "refund": 0.0,
                                 "failed": 0}
            order.append(sc.label)
        bucket = buckets[sc.label]
        bucket["count"] += 1
        if str(rec.get(S.FEE_STATUS, "")).strip().lower() == "failed":
            bucket["failed"] += 1
            continue
        bucket["bank"] += _amount(rec, S.BANK_FEE)
        bucket["plastic"] += _amount(rec, S.PLASTIC_FEE)
        bucket["refund"] += _amount(rec, S.REFUND)

    for bucket in buckets.values():
        for key in ("bank", "plastic", "refund"):
            bucket[key] = round(bucket[key], 2)
        bucket["total"] = round(bucket["bank"] + bucket["plastic"], 2)

    counts = sorted(buckets.values(), key=lambda b: (-b["count"], b["label"]))
    money = sorted((b for b in buckets.values() if b["total"]),
                   key=lambda b: -b["total"])

    top_count = max([b["count"] for b in counts], default=0)
    for bucket in counts:
        bucket["count_w"] = (round(GRAPH_BAR_SPAN * bucket["count"] / top_count, 1)
                             if top_count else 0.0)
    top_money = max([b["total"] for b in money], default=0.0)
    for bucket in money:
        bucket["bank_w"] = (round(GRAPH_BAR_SPAN * bucket["bank"] / top_money, 1)
                            if top_money else 0.0)
        bucket["plastic_w"] = (round(GRAPH_BAR_SPAN * bucket["plastic"] / top_money, 1)
                               if top_money else 0.0)

    bank = round(sum(b["bank"] for b in buckets.values()), 2)
    plastic = round(sum(b["plastic"] for b in buckets.values()), 2)
    refund = round(sum(b["refund"] for b in buckets.values()), 2)
    whole = round(bank + plastic, 2)

    # the one whole, split into its two kinds of fee
    split = []
    for name, value, slot in (("Annual fee", bank, 1), ("Replacement fee", plastic, 2)):
        if value <= 0:
            continue
        split.append({"name": name, "value": value, "slot": slot,
                      "pct": round(100.0 * value / whole, 1) if whole else 0.0,
                      "w": round(1000.0 * value / whole, 1) if whole else 0.0})

    return {
        "counts": counts,
        "money": money,
        "split": split,
        "records": len(store.deductions),
        "failed": sum(b["failed"] for b in buckets.values()),
        "bank": bank,
        "plastic": plastic,
        "refund": refund,
        "whole": whole,
        "net": round(whole - refund, 2),
        "top_count": top_count,
        "top_money": top_money,
    }


def _over_limit_cards(store, cfg=None) -> list:
    """Cards whose credit line will not cover the next annual fee.

    Worked out the way the engine will on the night: the fee this card would be
    charged, against the credit limit it has left.
    """
    out = []
    for row in store.schedule:
        limit = engine_mod.money_value(row.get(S.CREDIT_LIMIT))
        if limit is None or cfg is None:
            continue
        due = parse_date(row.get(S.NEXT_DUE))
        anniversary = parse_date(row.get(S.ANNIVERSARY))
        if due is None or anniversary is None:
            continue
        # Priced the way the engine will price it on the night: a card on a
        # product move is charged in full and pays its unused months back
        # first, so only the net of the two reaches the credit line.
        product = row.get(S.PRODUCT)
        moving = engine_mod.upgrade_pending(row)
        force = max_waiver_year(cfg, product) if moving else None
        fee = calculate(cfg, anniversary, due, product, force).amount
        reversal = engine_mod.upgrade_reversal(row, cfg, due) if moving else None
        refund = round(reversal["amount"], 2) if reversal else 0.0
        posted = round(fee - refund, 2)
        credit = engine_mod.credit_state(row, posted, cfg)
        if credit is None or not credit["forced"]:
            continue
        out.append({
            "holder": str(row.get(S.CARD_HOLDER, "")),
            "product": str(product or "").strip(),
            "limit": credit["limit"],
            "outstanding": credit["outstanding"],
            "available": credit["available"],
            "fee": fee,
            "refund": refund,
            "posted": posted,
            "after": credit["after_available"],
            "over_by": round(posted - credit["available"], 2),
            "forced": bool(cfg.fee.force_post_over_limit),
            "due": format_date(due),
            "due_iso": due.isoformat(),
        })
    return out


def _total_refunded(store) -> float:
    """Money paid back: the unused months reversed on a product move."""
    total = 0.0
    for row in store.deductions:
        if str(row.get(S.FEE_STATUS, "")).lower() == "failed":
            continue
        total += _amount(row, S.REFUND)
    return round(total, 2)


# --- what each sample sheet actually holds ----------------------------------
# One row per data set, in the order the buttons appear. The bullets are the
# scenarios on that sheet, short enough to read on a hover: a reader should be
# able to tell which sheet carries which business case without loading it.
DATA_SETS = [
    {"action": "sample", "key": "workbook",
     "label": "Single Card Holder Data",
     "title": "One card holder's whole journey - the supplied workbook",
     "bullets": ["First fee on activation", "Routine annual cycles",
                 "Damaged card replaced", "Renewal after expiry",
                 "Product upgrade and downgrade", "Temporary block",
                 "Credit limit finished"]},
    {"action": "samplelost", "key": "lost",
     "label": "Report Card Lost",
     "title": "The same card holder, through a reported loss",
     "bullets": ["Card reported lost, suspended", "Plastic card fee on the new card",
                 "Back in force on activation", "Product upgrade and downgrade",
                 "Temporary block", "Credit limit finished"]},
    {"action": "samplecredit", "key": "credit",
     "label": "Credit Limit",
     "title": "One card, one row, one calculation",
     "bullets": ["Available credit limit nil", "Annual fee force-posted",
                 "Balance goes over the limit (CR)"]},
    {"action": "samplehardblock", "key": "hardblock",
     "label": "Hard Block Replacement",
     "title": "A missed schedule, a hard block, and the card that replaces it",
     "bullets": ["TMS declines, retried next morning",
                 "Aging score 8, Doubtful (D/F) — hard block",
                 "System cancels it, plastic card code C",
                 "Aging back to Unclassified, replacement owed",
                 "Held fee on the billing day, not activation"]},
    {"action": "samplelostdormant", "key": "lostdormant",
     "label": "Card Lost and Dormant",
     "title": "Two cases on one card, after it was activated",
     "bullets": ["First fee on activation", "Card lost, never reported",
                 "Charged on schedule regardless", "Dormant card, fee continues"]},
    {"action": "samplepolicy", "key": "policy",
     "label": "Fee Start Policy",
     "title": "The product-level fee rules, side by side",
     "bullets": ["Fee from card issuance date", "Fee from first activation date",
                 "All pending years collected", "Upcoming year only",
                 "Reissued card does not wait"]},
    {"action": "samplenever", "key": "never",
     "label": "Never Activated",
     "title": "The card is handed over and never switched on",
     "bullets": ["Never activated, nothing charged", "Expires unused, renewed same PAN",
                 "Activated years later, billing day changed",
                 "Cancelled by the card holder", "Lost before it was ever activated",
                 "Second card charged as the first"]},
    {"action": "samplemixed", "key": "mixed",
     "label": "Mixed 12 Card Holders",
     "title": "Twelve card holders in every state at once",
     "bullets": ["Five products, own pricing", "Running, lost, terminated",
                 "Awaiting a first fee", "Temporary blocks",
                 "Product upgrade and downgrade", "Credit limit finished"]},
    {"action": "sample12", "key": "multi",
     "label": "Multiple Card Holder Data",
     "title": "Fifteen card holders, for a full scheduler run",
     "bullets": ["Five products, own pricing", "First fees on activation",
                 "Product upgrade and downgrade", "Temporary blocks",
                 "Credit limit finished"]},
]


# The card states the CMS can put a card in. The sheet holds free text, so this
# is the list the form offers, not a rule the engine enforces - a status that
# arrives in a file and is not listed here is still shown and still honoured.
CARD_STATUSES = ("Active", "Inactive", "Dormant", "Suspended",
                 "Suspended / Lost marked", "Cancelled", "Terminated", "Blocked",
                 "Closed")

# How a card holder's request to be done with the card reached the bank. Free
# text either way - this is the list the form offers, not a rule.
CANCEL_CHANNELS = ("Customer Care call", "Branch visit", "Internet banking",
                   "Mobile app", "Email", "Written request")


def _validity_for(cfg, product) -> int:
    """How many years a card of this product runs for."""
    profile = cfg.profile_for(product)
    return int(profile.validity_years if profile else cfg.product.card_validity_years)


def _actionable_dates(store, after=None) -> list:
    """Every date the engine could do something on, earliest first.

    A registered replacement puts its creation date in here too, until the
    plastic card fee for it has actually been taken - otherwise a card whose
    next annual fee is years away would hide a fee that falls due tomorrow.
    """
    dates = set()
    charged = engine_mod.charged_replacements(store.deductions)
    for row in store.schedule:
        when = parse_date(row.get(S.NEXT_DUE)) or parse_date(row.get(S.ACTIVATION))
        if when:
            dates.add(when)
        # A plastic card fee falls due at EOD on the day the card is issued -
        # or on the activation date where the holder already had it by then.
        created = parse_date(row.get(S.REPLACEMENT))
        activated = parse_date(row.get(S.ACTIVATION))
        if created and engine_mod.replacement_key(
                row.get(S.CARD_HOLDER, ""), created) not in charged:
            dates.add(activated if activated and activated >= created else created)
    if after is not None:
        dates = {d for d in dates if d > after}
    return sorted(dates)


def _earliest_actionable(store) -> date:
    dates = _actionable_dates(store)
    return dates[0] if dates else date.today()


def _opening_proc_date(store, cfg):
    """The date to open the engine on: the first one where it actually charges.

    The earliest due date on its own is not enough. A record can be due and
    still collect nothing - halted awaiting activation, or stopped by the aging
    rule - which would open the page on a date where nothing is shown.
    """
    candidates = []
    for row in store.schedule:
        for value in (row.get(S.NEXT_DUE), row.get(S.ACTIVATION), row.get(S.REPLACEMENT)):
            when = parse_date(value)
            if when:
                candidates.append(when)
    if not candidates:
        return date.today()

    for when in sorted(set(candidates)):
        if run_batch(store.schedule, when, cfg, True, deductions=store.deductions).charged:
            return when
    return min(candidates)


def _default_horizon(store) -> date:
    dates = [parse_date(r.get(S.TODAY)) for r in store.reference_deductions]
    dates = [d for d in dates if d]
    horizon = max(dates) if dates else date.today()
    # A product upgrade settles on the billing-cycle day of its new anniversary,
    # which can sit past the default horizon. A scenario run should reach it, or
    # the move the sheet carries would never be seen.
    for row in store.schedule:
        if engine_mod.upgrade_pending(row):
            when = parse_date(row.get(S.NEXT_DUE))
            if when and when > horizon:
                horizon = when
    return horizon


def _both_treatments(cfg, product, year):
    """The same card priced under each VAT treatment, so they sit side by side.

    The waiver schedule for the card year is applied as well, so these figures
    agree with the waiver schedule printed further down the same page. A
    catalogue product states its own waiver rule and keeps it: a product that
    genuinely has no waiver must not be shown with one.
    """
    from copy import deepcopy
    out = {}
    for mode in ("exclusive", "inclusive"):
        probe = deepcopy(cfg)
        profile = probe.profile_for(product)
        if profile is not None:
            profile.vat_enabled = True
            profile.vat_mode = mode
        else:
            probe.fee.vat_enabled = True
            probe.fee.vat_mode = mode
            probe.product.waiver_enabled = True
        out[mode] = calculate(probe, None, date(2000, 1, 1), product, force_year=year)
    return out


def _waiver_rule(pct: int) -> str:
    """The fee / charge rule for a card year, in the waiver schedule's words."""
    if pct <= 0:
        return "Free"
    if pct >= 100:
        return "100% - no waiver at all"
    return f"{pct}% of fee / charge"


def _waiver_cell(currency, year, payable_pct, net, waived, enabled=True) -> dict:
    """The waiver column: how much is waived, not how much is payable.

    Stating the share the customer pays reads as the opposite of a waiver -
    "pays 0%" in a free year looks like nothing was waived. The column gives
    the waived share, with the schedule rule and both amounts in the tooltip.
    """
    waived_pct = max(0, min(100, 100 - int(payable_pct)))
    if not enabled:
        return {"pct": 0, "label": "No waiver — rule is off",
                "rule": "the waiver rule is not in force",
                "tip": (f"Year {year} · No waiver rule applies to this card, so the full "
                        f"charge is taken — pays {currency} {_money(net)}")}
    if waived_pct >= 100:
        label = "100% waived — free"
    elif waived_pct <= 0:
        label = "No waiver — 0% waived"
    else:
        label = f"{waived_pct}% waived"
    rule = _waiver_rule(payable_pct)
    tip = (f"Year {year} · {rule} — pays {currency} {_money(net)}, "
           f"{currency} {_money(waived)} waived")
    return {"pct": waived_pct, "label": label, "rule": rule, "tip": tip}


def _showcase(cfg, rows, demo: bool = True):
    """The record the flow diagram puts on screen before anything is played.

    With demo on (How the Engine Works) the record is priced with VAT and the
    waiver schedule in force, so the waiver step has something to show. With it
    off (the engine's run preview) the figures are the ones the engine will
    actually put through, so the strip can never disagree with the run total."""
    chargeable = [r for r in rows if r.get("breakdown")]
    if not chargeable:
        return None
    # Prefer a record that actually carries a waiver, so the panel shows the
    # waiver doing something. Next best is one whose product has a waiver rule
    # at all - showing a Classic card, which has none, would teach the opposite.
    def _has_rule(entry):
        profile = cfg.profile_for(entry["row"].get(S.PRODUCT))
        return profile.waiver_enabled if profile else True

    pick = (next((r for r in chargeable if r["breakdown"].waived > 0), None)
            or next((r for r in chargeable if _has_rule(r)), None)
            or chargeable[0])
    row, b = pick["row"], pick["breakdown"]
    product = row.get(S.PRODUCT)
    pair = _both_treatments(cfg, product, b.card_year)
    # The strip quotes the exclusive figure, which is what the waiver schedule
    # table quotes too, unless this card is priced inclusive.
    profile = cfg.profile_for(product)
    live_mode = profile.vat_mode if profile else cfg.fee.vat_mode
    shown = (pair["inclusive"] if live_mode == "inclusive" else pair["exclusive"]) if demo else b
    # In demo mode the single configuration's schedule is forced on; a product
    # profile keeps whatever rule it states.
    rule_on = (profile.waiver_enabled if profile else True) if demo else (
        profile.waiver_enabled if profile else cfg.product.waiver_enabled)
    waiver = _waiver_cell(shown.currency, shown.card_year, shown.payable_pct,
                          shown.net_charge, shown.waived, enabled=rule_on)
    return {
        "holder": row.get(S.CARD_HOLDER, ""),
        "product": row.get(S.PRODUCT, ""),
        "status": row.get(S.CARD_STATUS, ""),
        "anniversary": row.get(S.ANNIVERSARY, ""),
        "next_due": row.get(S.NEXT_DUE, "") or "first fee on activation",
        "decision": pick["evaluation"].decision.value,
        "year": b.card_year,
        "pct": shown.payable_pct,
        "waiver": waiver,
        "gross": shown.gross_charge,
        "waived": shown.waived,
        "charged": shown.amount,
        "mode": shown.vat_mode,
        "vat": (("inclusive" if live_mode == "inclusive" else "exclusive").capitalize()
                + f" · {int(round(float(cfg.fee.vat_rate) * 100))}%") if demo
               else _vat_words(cfg, product),
        "demo": demo,
        # what the settings actually saved would take, so the two never get
        # mistaken for one another
        "engine_amount": b.amount,
        # A product upgrade pays the unused months back before this charge is
        # taken, so the strip states both legs rather than the deduction alone.
        "refund": pick.get("refund", 0.0),
        "net_taken": pick.get("net", b.amount),
        "upgraded_from": pick.get("upgraded_from", ""),
        "live_vat": profile.vat_enabled if profile else cfg.fee.vat_enabled,
        "live_waiver": profile.waiver_enabled if profile else cfg.product.waiver_enabled,
        # whether those two come from the product's own profile or from the
        # single configuration, so the note can name the right one
        "basis": "product" if profile else "config",
        "differs": demo and round(shown.amount, 2) != round(b.amount, 2),
        "currency": b.currency,
        "exclusive": pair["exclusive"],
        "inclusive": pair["inclusive"],
        "rate": cfg.fee.vat_rate,
    }


def _worked_example(cfg):
    """Both VAT treatments across the waiver years, priced by the real calculator."""
    from copy import deepcopy
    base = float(cfg.fee.annual_fee)
    rate = float(cfg.fee.vat_rate)
    years = sorted(cfg.product.waiver_schedule) or [1, 2, 3, 4]

    rows = []
    for year in years:
        entry = {"year": year,
                 "pct": int(cfg.product.waiver_schedule.get(year, 100))}
        for mode in ("exclusive", "inclusive"):
            probe = deepcopy(cfg)
            probe.use_catalogue = False
            probe.fee.annual_fee = base
            probe.fee.vat_rate = rate
            probe.fee.vat_enabled = True
            probe.fee.vat_mode = mode
            probe.product.waiver_enabled = True
            b = calculate(probe, None, date(2000, 1, 1), None, force_year=year)
            entry[mode] = b
        rows.append(entry)
    return {"base": base, "rate": rate, "rows": rows,
            "gross_exclusive": round(base * (1 + rate), 2),
            "gross_inclusive": round(base, 2)}


def _vat_words(cfg, product=None) -> str:
    """The VAT treatment in plain words, for whatever prices this card."""
    profile = cfg.profile_for(product)
    enabled = profile.vat_enabled if profile else cfg.fee.vat_enabled
    if not enabled:
        return "No VAT"
    mode = profile.vat_mode if profile else cfg.fee.vat_mode
    rate = int(round(float(cfg.fee.vat_rate) * 100))
    return f"{rate}% VAT {mode}"


def _workbook_terms(cfg):
    """The terms the reference deduction sheet was recorded under.

    The sheet shows a flat fee with no VAT and no waiver. Replaying it under
    whatever is switched on today would compare two different things, so the
    replay pins those three and leaves the amount alone - change the fee on
    Configuration and the comparison still, rightly, fails.
    """
    from copy import deepcopy
    terms = deepcopy(cfg)
    terms.use_catalogue = False
    terms.fee.vat_enabled = False
    terms.product.waiver_enabled = False
    return terms


def _repeated_card(store):
    seen: dict = {}
    for row in store.schedule:
        key = (row.get(S.CARD_HOLDER, ""), row.get(S.FEE_TYPE, ""))
        seen[key] = seen.get(key, 0) + 1
    for key, count in seen.items():
        if count > 1:
            return {"holder": key[0], "fee_type": key[1], "count": count}
    return None


# --------------------------------------------------------------------- auth
@app.route("/")
def index():
    return redirect(url_for("schedule_page") if current_user() else url_for("login_page"))


@app.route("/login.html", methods=["GET", "POST"])
def login_page():
    if request.method == "POST":
        result = auth.authenticate(request.form.get("username", ""),
                                   request.form.get("password", ""))
        if result.ok:
            session.permanent = True
            session["user"] = result.username
            session["full_name"] = result.full_name or result.username
            target = request.args.get("next") or url_for("schedule_page")
            return redirect(target)
        flash(result.message, "error")
    guest_user, guest_pass = auth.guest_login()
    return render_template("login.html", tab="signin",
                           demo_src=demo_video_src(),
                           guest_user=guest_user, guest_pass=guest_pass,
                           stale_accounts=auth.seeded_accounts() if auth.is_public_mode() else [])


@app.route("/signup.html", methods=["GET", "POST"])
def signup_page():
    if request.method == "POST":
        result = auth.create_account(request.form.get("username", ""),
                                     request.form.get("full_name", ""),
                                     request.form.get("password", ""),
                                     request.form.get("confirm", ""))
        if result.ok:
            session.permanent = True
            session["user"] = result.username
            session["full_name"] = result.full_name
            # A toast rather than a banner: the news is what the press just
            # did, not something about the screen it lands on. The part before
            # the bar is the heading.
            flash(f"Account created|Welcome, {result.full_name}. "
                  f"You are signed in and ready to run the engine.", "toast")
            return redirect(url_for("schedule_page"))
        flash(result.message, "error")
    return render_template("login.html", tab="signup",
                           demo_src=demo_video_src(),
                           min_password=auth.MIN_PASSWORD,
                           stale_accounts=auth.seeded_accounts() if auth.is_public_mode() else [])


@app.route("/" + DEMO_PATH)
@app.route("/demo.mp4")                # where it used to be asked for
@app.route("/media/demo.mp4")          # and before that
def demo_video():
    """The demo film, streamed.

    conditional=True is what lets the browser ask for a piece at a time, so a
    seventy megabyte file starts playing straight away instead of being
    downloaded first.

    A host that serves public/ itself never reaches this: its CDN answers
    /demo.mp4 before the application is asked. This is the laptop's copy of
    that arrangement.
    """
    film = demo_video_file()
    if not film:
        abort(404)
    return send_file(film, mimetype="video/mp4", conditional=True)


@app.route("/health.json")
def health():
    """What a deployment is, in one request, without signing in.

    No account data and no card holder data: where this copy keeps accounts
    and sessions, whether it is serverless, and whether the film is playing.
    It is what tells somebody why an account they made has disappeared.
    """
    return jsonify({
        "ok": True,
        "serverless": runtime.on_serverless(),
        "accounts": accounts_kept(),
        "sessions": SESSION_STORE.name,
        "film": bool(demo_video_src()),
    })


@app.route("/assistant/ask", methods=["POST"])
def assistant_ask():
    """What RECO says back.

    Open to a visitor on purpose - the panel sits on the sign-in page - but the
    scope is decided here from the session, so asking for the inside one
    without being signed in gets the outside answers.
    """
    body = request.get_json(silent=True) or {}
    scope = assistant_mod.normalise_scope(str(body.get("scope", "")),
                                          bool(current_user()))
    seen = body.get("seen") or []
    if not isinstance(seen, list):
        seen = []
    # Long enough for a line copied off a record, which is how most of the
    # real questions arrive.
    answer = assistant_mod.ask(text=str(body.get("q", ""))[:600],
                               key=str(body.get("key", ""))[:60],
                               scope=scope,
                               seen=[str(s)[:60] for s in seen[:60]])
    return jsonify(answer)


@app.route("/logout")
def logout():
    SESSION_STORE.drop(session.get("sid", ""))
    SESSIONS.pop(session.get("sid", ""), None)
    session.clear()
    return redirect(url_for("login_page"))


# --------------------------------------------------------------------- pages
# Where the Refresh button is allowed to send the user back to. Anything else
# falls through to the schedule, so a crafted "next" cannot bounce them away.
REFRESHABLE = {
    "/dashboard.html", "/graphs.html", "/schedule.html", "/engine.html",
    "/deduction.html", "/howitworks.html", "/validation.html", "/config.html",
    "/appearance.html", "/account.html",
}


def _take_notes_open(data) -> bool:
    """Should the note blocks open on this render?

    True once, on the first page drawn after a data set is loaded: that is when
    the notes are the news. Every other landing opens with them folded away.
    """
    return bool(data.pop("notes_open", False))


@app.route("/refresh", methods=["POST"])
@login_required
def refresh():
    """Come back to a page clean: every engine run undone, every record dropped.

    The schedule itself stays loaded. Refreshing clears what the engine
    produced, it does not unload the file the user just chose.
    """
    data = state()
    dropped = data["store"].reset_working_state()
    data["last_run"] = None
    data["last_action"] = None
    data.pop("focus_date", None)
    target = request.form.get("next", "")
    if target not in REFRESHABLE:
        target = "/schedule.html"
    if dropped:
        flash(f"Page refreshed: {dropped} deduction record(s) cleared and the schedule "
              "put back as it was loaded.", "ok")
    else:
        flash("Page refreshed. Nothing had been run, so there was nothing to clear.", "ok")
    return redirect(target)


@app.route("/dashboard.html", methods=["GET", "POST"])
@app.route("/graphs.html", methods=["GET", "POST"])
@login_required
def dashboard_page():
    data = state()
    store = data["store"]
    cfg = data["config"]

    if request.method == "POST" and request.form.get("action") == "draw":
        # Nothing to draw until the engine has run, so the page can run it: the
        # whole scenario, from the first date anything happens to the last date
        # the sheet reaches, exactly as the engine's own Run whole scenario does.
        horizon = _default_horizon(store)
        total, done = 0, None
        for _ in range(200):
            upcoming = _actionable_dates(store, after=done)
            if not upcoming or upcoming[0] > horizon:
                break
            when = upcoming[0]
            batch = run_batch(store.schedule, when, cfg, True,
                              deductions=store.deductions)
            done = when
            if batch.charged == 0:
                continue
            store.schedule = batch.schedule
            store.deductions.extend(batch.new_records)
            store.history.append((when, batch.charged, batch.skipped))
            total += batch.charged
        if total:
            flash("Ran the whole scenario to " + format_date(horizon) + ": "
                  + str(total) + " deduction(s). The charts below are those records.",
                  "ok")
        else:
            flash("The engine found nothing to collect on this sheet, so there is "
                  "still nothing to draw. Load another data set on Card Holders Fee "
                  "Schedule.", "warn")
        return redirect(url_for("dashboard_page"))

    return render_template("dashboard.html",
                           graph=_graph_data(store, data["config"]),
                           notes_open=_take_notes_open(data),
                           store=store,
                           collected=_total_collected(store),
                           refunded=_total_refunded(store),
                           upgrades=_pending_upgrades(store, data["config"]),
                           blocked=_blocked_cards(store, data["config"]),
                           over_limit=_over_limit_cards(store, data["config"]),
                           states=_state_notes(store, data["config"]),
                           currency=data["config"].fee.currency,
                           next_action=format_date(_earliest_actionable(store)))


@app.route("/schedule.html", methods=["GET", "POST"])
@login_required
def schedule_page():
    data = state()
    store, cfg = data["store"], data["config"]

    if request.method == "POST":
        action = request.form.get("action", "")
        data["last_action"] = action
        if action == "sample":
            data["store"] = store_mod.DataStore.from_sample()
            data.pop("focus_date", None)
            data["notes_open"] = True
            data["config"].use_catalogue = False
            flash("Single card holder data loaded, and per-product pricing switched off "
                  "so the flat configured fee applies, as that workbook expects. The sheet "
                  "ends on the two product moves of December 2028, both settling at EOD "
                  "January 5, 2029 from a new anniversary of January 2, 2029: the upgrade "
                  "Platinum → Signature, and the downgrade Signature → Platinum. Switch "
                  "per-product pricing on in Configuration to see them at the business "
                  "figures - 1,250 then 12,000 up, 3,000 then 5,000 down.", "ok")
        elif action == "samplelost":
            data["store"] = store_mod.DataStore.from_lost_sample()
            data.pop("focus_date", None)
            data["notes_open"] = True
            data["config"].use_catalogue = False
            data["config"].product.waiver_enabled = False
            flash("Card lost scenario loaded: one card holder through a reported loss and "
                  "then a product upgrade and a downgrade, priced at the flat configured "
                  "fee with no waiver, as that sheet expects. Both moves settle at EOD "
                  "January 5, 2029.", "ok")
        elif action == "samplecredit":
            data["store"] = store_mod.DataStore.from_credit_sample()
            data.pop("focus_date", None)
            data["notes_open"] = True
            data["config"].use_catalogue = False
            data["config"].product.waiver_enabled = False
            flash("Credit limit scenario loaded: one card holder, one scenario, and "
                  "nothing else on the sheet. Priced at the flat configured fee with no "
                  "VAT and no waiver, so every year is BDT 5,000.00. Run the three dates "
                  "in order - March 15, 2025, then March 5, 2026, then March 5, 2027, "
                  "where the credit line is fully drawn and the fee is force-posted.",
                  "ok")
        elif action == "samplehardblock":
            data["store"] = store_mod.DataStore.from_hard_block_sample()
            data.pop("focus_date", None)
            data["notes_open"] = True
            data["config"].use_catalogue = False
            data["config"].product.waiver_enabled = False
            flash("Hard block and replacement loaded, on a card holder of its own. "
                  "Run March 5, 2027 with Simulate TMS failure ticked and the "
                  "deduction is declined; run March 6, 2027 without it and the "
                  "scheduler takes it the next morning. Row 5 then carries aging score 8 "
                  "and aging status Doubtful (D/F): run March 5, 2029 and the system "
                  "hard blocks it - the card is Cancelled, primary basic / plastic card "
                  "code C, the record is written with no amount, and card fee charging "
                  "stops. Row 6 is that card once the aging is Unclassified again, waiting on a "
                  "replacement plastic. The replaced card, created May 25, 2029 and "
                  "activated June 1, 2029, collects the held fee on June 5, 2029: the "
                  "billing cycle day of that month, not the activation day.", "ok")
        elif action == "samplelostdormant":
            data["store"] = store_mod.DataStore.from_lost_dormant_sample()
            data.pop("focus_date", None)
            data["notes_open"] = True
            data["config"].use_catalogue = False
            data["config"].product.waiver_enabled = False
            flash("Lost and dormant loaded: two cases on one card holder, sharing the "
                  "same opening. C001 activates on April 12, 2025 and the first fee is "
                  "taken that day. Case 4 - the card is lost two days later and the "
                  "loss is never reported, so nothing in CMS changes. Case 5 - no "
                  "transaction for three months, so the status goes Dormant. Run April "
                  "12, 2025 and then March 5, 2026: the annual fee is deducted on the "
                  "configured schedule either way. Dormancy is a CASA state the CBS "
                  "decides, not a credit card one; the engine reads the status and "
                  "collects regardless.", "ok")
        elif action == "samplepolicy":
            data["store"] = store_mod.DataStore.from_policy_sample()
            data.pop("focus_date", None)
            data["notes_open"] = True
            cfg.use_catalogue = True
            cfg.product.waiver_enabled = False
            # The two worked examples, set on the products themselves: nothing
            # here is hardcoded, and either combination can go on any product.
            cfg.catalogue["Platinum"].fee_start = config_mod.FEE_START_ISSUANCE
            cfg.catalogue["Platinum"].pending_policy = config_mod.PENDING_ALL
            cfg.catalogue["Platinum"].waiver_enabled = False
            cfg.catalogue["Gold"].fee_start = config_mod.FEE_START_ACTIVATION
            cfg.catalogue["Gold"].pending_policy = config_mod.PENDING_UPCOMING
            cfg.catalogue["Gold"].waiver_enabled = False
            flash("Fee start and pending policy loaded, with the two worked examples "
                  "set on the products: Platinum counts from the card issuance date and "
                  "collects every pending year (Product B), Gold counts from the first "
                  "activation date and collects the upcoming year alone (Product A). "
                  "Run March 20, 2028 - C001 pays four years at once, C002 pays one, and "
                  "C003 shows that a replacement in the post holds nothing up. Change "
                  "either setting on Configuration and run it again.", "ok")
        elif action == "samplenever":
            data["store"] = store_mod.DataStore.from_never_sample()
            data.pop("focus_date", None)
            data["notes_open"] = True
            data["config"].use_catalogue = False
            data["config"].product.waiver_enabled = False
            flash("Card holder gets the card and never activates it: one card holder, "
                  "six snapshots, and nothing is ever charged. A card's "
                  "non-transactional fees, the annual fee among them, cannot be charged "
                  "before activation - so no anniversary collects, the plastic expires "
                  "unused, and the renewed card on the same PAN keeps the March 1, 2025 "
                  "anniversary. Run any date you like: the engine takes nothing.", "ok")
        elif action == "samplemixed":
            data["store"] = store_mod.DataStore.from_mixed_sample()
            data.pop("focus_date", None)
            data["notes_open"] = True
            data["config"].use_catalogue = True
            data["config"].product.waiver_enabled = True
            flash("Mixed scenario data loaded: card holders running normally, reported "
                  "lost, terminated, and two moving product - C2210045 up from Platinum to "
                  "Signature on December 5, and C4471920 down from Signature to Platinum on "
                  "December 12, where 3 unused months give 3,000 back before the 5,000 "
                  "Platinum fee is taken. Each card is priced from its own product "
                  "profile.", "ok")
        elif action == "sample12":
            data["store"] = store_mod.DataStore.from_multi_sample()
            data.pop("focus_date", None)
            data["notes_open"] = True
            data["config"].use_catalogue = True
            flash("Multiple card holder data loaded, and per-product pricing switched on "
                  "so each product uses its own fee, VAT and waiver. Two card holders are "
                  "moving product: C3729714 up to Signature on December 5 with seven unused "
                  "months to come back, and C8353752 down to Platinum on December 20 with "
                  "three - 3,000 refunded, then the 5,000 Platinum fee deducted.", "ok")
        elif action == "reset":
            store.first_cycle_only()
            flash("Schedule reset to the opening record.", "ok")
        elif action == "replacement":
            # The CMS event: a new plastic is created, keeping the anniversary.
            try:
                index = int(request.form.get("row", "0"))
            except ValueError:
                index = -1
            created = parse_date(request.form.get("created"))
            activated = parse_date(request.form.get("activated"))
            expiry = parse_date(request.form.get("new_expiry"))
            if not (0 <= index < len(store.schedule)) or created is None:
                flash("Choose a card and a creation date for the new plastic.", "error")
            else:
                target = store.schedule[index]
                holder = str(target.get(S.CARD_HOLDER, ""))
                was = str(target.get(S.CARD_STATUS, "")).strip()
                now = (request.form.get("status") or was).strip()
                # The new plastic runs for the product's validity and expires at
                # the end of that month. A date typed in by hand still wins.
                if expiry is None:
                    expiry = expiry_for(created, _validity_for(cfg, target.get(S.PRODUCT)))
                changes = {S.REPLACEMENT: format_date(created),
                           S.CARD_STATUS: now,
                           S.EXPIRY: format_date(expiry)}
                # An inactive card has not been activated, so none is written:
                # that date arrives with the move to Active, and until then the
                # activation on the row belongs to the card being replaced.
                inactive = engine_mod.is_inactive(now)
                if activated and not inactive:
                    changes[S.ACTIVATION] = format_date(activated)
                on_hand = parse_date(changes.get(S.ACTIVATION) or target.get(S.ACTIVATION))
                when = on_hand if (on_hand and on_hand >= created) else created
                store.record_card_event(
                    index, changes,
                    "{0}: new plastic issued {1}, expires {2}, status {3}. "
                    "Replacement fee falls due at EOD {4}; next due date unchanged.".format(
                        holder, format_date(created), format_date(expiry),
                        now if now == was else "{0} → {1}".format(was or "none", now),
                        format_date(when)))
                # The engine should open on the day this new plastic falls due,
                # not on whatever the next annual fee was before.
                data["focus_date"] = when
                tail = (" The card is " + now + ", so no annual fee is deducted and the "
                        "next due date does not move; move it to Active when the holder "
                        "activates it and the missed years are collected then."
                        if now.lower() != engine_mod.ACTIVE_STATUS.lower() else
                        " The next due date is unchanged - only a collected annual fee "
                        "moves it.")
                flash("Replacement recorded for " + holder + ". The anniversary date is "
                      "unchanged; the plastic card fee falls due at end of day on the "
                      + ("activation date, " if on_hand and on_hand >= created
                         else "card issue date, ")
                      + format_date(when) + "." + tail, "ok")
        elif action == "status":
            # A card state change on its own: lost marked, reinstated, closed.
            # No new plastic, no new dates - just what the CMS now says the card
            # is, which the engine reads on its next run.
            try:
                index = int(request.form.get("row", "0"))
            except ValueError:
                index = -1
            now = (request.form.get("status") or "").strip()
            activated = parse_date(request.form.get("activated"))
            if not (0 <= index < len(store.schedule)) or not now:
                flash("Choose a card and the status it is moving to.", "error")
            else:
                target = store.schedule[index]
                holder = str(target.get(S.CARD_HOLDER, ""))
                was = str(target.get(S.CARD_STATUS, "")).strip()
                changes = {S.CARD_STATUS: now}
                note = ""
                # Why the card is going off, where the bank can name it: the
                # card holder asked, the activity looked fraudulent, or the PIN
                # was entered wrongly past the configured limit. The reason
                # travels on the row and is cleared the moment it comes back.
                was_blocked = engine_mod.block_reason(target)
                reason = (request.form.get("block_reason") or "").strip()
                # A card holder who asks to be done with the card: the day, the
                # reason and the channel are recorded on the card, and nothing
                # is ever charged on it again - no annual fee, and no fee for
                # the cancelling.
                cancelling = engine_mod.is_cancelled(now)
                cancel_on = parse_date(request.form.get("cancelled_on"))
                cancel_why = (request.form.get("cancel_reason") or "").strip()
                cancel_how = (request.form.get("cancel_channel") or "").strip()
                if reason == "pin":
                    reason = engine_mod.pin_block_reason(cfg.aging.pin_retry_limit)
                elif reason == "other":
                    reason = (request.form.get("block_other") or "").strip()
                goes_off = now.lower() in engine_mod.BLOCK_STATUSES
                if goes_off and reason:
                    changes[S.BLOCK_REASON] = reason
                elif not goes_off:
                    changes[S.BLOCK_REASON] = ""
                if cancelling:
                    changes[S.CANCELLED_ON] = format_date(cancel_on or date.today())
                    changes[S.CANCEL_REASON] = (
                        cancel_why or "Closed by card holder")
                    changes[S.CANCEL_CHANNEL] = cancel_how or "Customer Care call"
                elif now.lower() == engine_mod.ACTIVE_STATUS.lower():
                    # brought back to life: the cancellation is undone with it
                    changes[S.CANCELLED_ON] = ""
                    changes[S.CANCEL_REASON] = ""
                    changes[S.CANCEL_CHANNEL] = ""
                # Reinstating a card is the moment the holder activated it, so
                # an activation date given with it is part of the same event.
                if (now.lower() == engine_mod.ACTIVE_STATUS.lower() and activated
                        and format_date(activated) != str(target.get(S.ACTIVATION, ""))):
                    changes[S.ACTIVATION] = format_date(activated)
                    note = " Activated on " + format_date(activated) + "."
                # A hard block is the bank's, not the operator's: while the
                # aging still stands where it does, the card cannot be put back
                # in force by hand.
                blocks_return = (now.lower() == engine_mod.ACTIVE_STATUS.lower()
                                 and engine_mod.is_cancelled(target)
                                 and engine_mod.cancelled_by_hard_block(target)
                                 and engine_mod.hard_blocked_by_aging(target, cfg))
                if now == was:
                    flash(holder + " is already " + was + ". Nothing changed.", "warn")
                elif blocks_return:
                    flash(holder + " is hard blocked by the aging rule ("
                          + engine_mod.hard_blocked_by_aging(target, cfg) + "), so the "
                          "card cannot be put back in force by hand. Bring the aging "
                          "status back to " + AGING_GOOD + " with Update aging first; a "
                          "replacement plastic card must then be issued and activated, "
                          "and the held annual fee is collected on the billing-cycle day "
                          "of that month.", "error")
                else:
                    store.record_card_event(
                        index, changes,
                        "{0}: status {1} → {2}.{3}".format(
                            holder, was or "none", now, note))
                    if changes.get(S.ACTIVATION):
                        data["focus_date"] = activated
                    tail = ""
                    if cancelling:
                        tail = (" Cancelled on " + changes[S.CANCELLED_ON] + ". Reason: "
                                + changes[S.CANCEL_REASON] + ". Requested through "
                                + changes[S.CANCEL_CHANNEL] + ". No annual fee is "
                                "charged on it again and no cancellation fee is charged "
                                "for the asking; the next due date stands where it "
                                "stopped. The card account itself may still be live. "
                                "Notify the card holder that the card is closed.")
                    elif now.lower() == engine_mod.ACTIVE_STATUS.lower():
                        lifted = (" The temporary block is lifted (" + was_blocked
                                  + "), so the reason is cleared off the row."
                                  if was_blocked else "")
                        tail = (lifted + " Collection resumes on the next run: any plastic "
                                "card fee owed is taken at end of day on its own date, and "
                                "every annual year that fell due while the card was off is "
                                "collected together.")
                    elif cfg.aging.status_stops_fee:
                        lead = ((" Temporary block: " + reason + ".") if reason else "")
                        tail = (lead + " This bank's rule holds the annual fee while a "
                                "card is " + now + ", so it is not deducted and the next "
                                "due date stays where it is; the years that fall due "
                                "meanwhile are collected together when the card is back in "
                                "force. A plastic card fee is still charged - the bank "
                                "charges for the card it issued.")
                    elif now.lower() == engine_mod.INACTIVE_STATUS.lower():
                        tail = (" An inactive card has been issued and not switched on, "
                                "and the first annual fee is triggered by the activation "
                                "itself, so nothing is deducted and the next due date "
                                "stays where it is.")
                    else:
                        lead = ((" Temporary block: " + reason + ". The card cannot "
                                 "transact, but no new plastic is owed and the card holder "
                                 "relationship stands.") if reason else "")
                        tail = (lead + " The annual fee is still deducted on the "
                                "predefined schedule while a card is " + now + ": once a "
                                "card has been activated the schedule rules, whatever the "
                                "status says. Switch “a card’s status holds "
                                "its annual fee” on in Configuration for the other "
                                "rule. A plastic card fee is charged either way.")
                    flash("Card status updated for " + holder + ": " + (was or "none") +
                          " → " + now + "." + note + tail, "ok")
        elif action == "aging":
            # What the collections side says about the card holder. Past the
            # configured score, or in a classification the bank has named, the
            # card is hard blocked: the next run cancels it - primary basic /
            # plastic card code C - and card fee charging stops. Unclassified again and
            # the block is lifted, but the card is not: a replacement plastic
            # has to be issued and activated.
            try:
                index = int(request.form.get("row", "0"))
            except ValueError:
                index = -1
            target = store.schedule[index] if 0 <= index < len(store.schedule) else None
            raw = (request.form.get("aging_score") or "").strip()
            status = (request.form.get("aging_status") or "").strip()
            score = None
            if raw:
                try:
                    score = int(float(raw))
                except (TypeError, ValueError):
                    score = None
            if target is None or (not raw and not status):
                flash("Choose a card and give it an aging score, an aging status, or "
                      "both.", "error")
            elif raw and score is None:
                flash("The aging score is a number - 0 for a card holder in order, 8 "
                      "for one the bank's rule hard blocks.", "error")
            else:
                holder = str(target.get(S.CARD_HOLDER, ""))
                was_score = str(target.get(S.AGING_SCORE, "") or "").strip()
                was_status = str(target.get(S.AGING_STATUS, "") or "").strip()
                was_hard = bool(engine_mod.hard_blocked_by_aging(target, cfg))
                changes = {}
                if raw:
                    changes[S.AGING_SCORE] = str(score)
                if status:
                    changes[S.AGING_STATUS] = status
                after = dict(target)
                after.update(changes)
                now_hard = bool(engine_mod.hard_blocked_by_aging(after, cfg))
                if (changes.get(S.AGING_SCORE, was_score) == was_score
                        and changes.get(S.AGING_STATUS, was_status) == was_status):
                    flash(holder + " already stands at " + (engine_mod.aging_phrase(target)
                          or "no aging on the record") + ". Nothing changed.", "warn")
                else:
                    store.record_card_event(
                        index, changes,
                        "{0}: aging {1} → {2}.".format(
                            holder, engine_mod.aging_phrase(target) or "none",
                            engine_mod.aging_phrase(after) or "none"))
                    due = parse_date(target.get(S.NEXT_DUE))
                    if now_hard and not was_hard:
                        tail = (" That is a hard block: on the next run on or after "
                                + (format_date(due) if due else "the due date")
                                + " the system cancels the card - primary basic / "
                                  "plastic card code " + engine_mod.HARD_BLOCK_CODE
                                + " (Cancelled) - and card fee charging stops. Nothing is "
                                  "charged while it lasts: no annual fee, and no fee for "
                                  "the blocking. The due date stands where it stopped.")
                        kind = "warn"
                    elif was_hard and not now_hard:
                        tail = (" The hard block is lifted."
                                + (" The card stays Cancelled until a replacement plastic "
                                   "card is issued: record the replacement, activate it, "
                                   "and the held annual fee is collected on the billing "
                                   "cycle day of that month. The aging coming good does "
                                   "not switch a cancelled card back on by itself."
                                   if engine_mod.is_cancelled(target) else
                                   " The card was never cancelled on it, so collection "
                                   "carries on as scheduled."))
                        kind = "ok"
                    else:
                        tail = (" Nothing stops the fee at this aging: the hard block "
                                "wants a score of " + str(cfg.aging.hard_block_score)
                                + " or one of " + ", ".join(cfg.aging.hard_block_statuses)
                                + ".")
                        kind = "ok"
                    flash("Aging updated for " + holder + ": "
                          + (engine_mod.aging_phrase(target) or "none") + " → "
                          + (engine_mod.aging_phrase(after) or "none") + "." + tail, kind)
        elif action == "billing":
            # The card holder asks for a different billing cycle day. It is the
            # day of the anniversary month the fee falls on; the anniversary
            # itself, and everything counted from it, is untouched.
            try:
                index = int(request.form.get("row", "0"))
            except ValueError:
                index = -1
            try:
                day = int(float(request.form.get("billing_day", "")))
            except (TypeError, ValueError):
                day = 0
            target = store.schedule[index] if 0 <= index < len(store.schedule) else None
            if target is None or not 1 <= day <= 31:
                flash("Choose a card and a billing cycle day between 1 and 31.", "error")
            elif day == engine_mod._billing_day(target):
                flash(str(target.get(S.CARD_HOLDER, "")) + " already bills on day "
                      + str(day) + ". Nothing changed.", "warn")
            else:
                holder = str(target.get(S.CARD_HOLDER, ""))
                was = engine_mod._billing_day(target)
                anniversary = parse_date(target.get(S.ANNIVERSARY))
                changes = {S.BILLING_DAY: str(day)}
                moved = ""
                due = parse_date(target.get(S.NEXT_DUE))
                if due is not None:
                    new_due = clamp_day(due.year, due.month, day)
                    changes[S.NEXT_DUE] = format_date(new_due)
                    if anniversary is not None:
                        changes[S.COVER_1] = format_range(
                            coverage_upcoming(new_due, anniversary.month, day))
                    moved = (" The fee already due on " + format_date(due)
                             + " moves to " + format_date(new_due) + ".")
                store.record_card_event(
                    index, changes,
                    "{0}: billing cycle day {1} → {2}, at the card holder's request.{3}"
                    .format(holder, was, day, moved))
                flash("Billing cycle day changed for " + holder + ": " + str(was)
                      + " → " + str(day) + "." + moved + " The anniversary stays "
                      + (format_date(anniversary) if anniversary else "where it is")
                      + ": a billing cycle day says which day of the anniversary month "
                        "the fee falls on, and nothing else.", "ok")
        elif action == "upgrade":
            # The CMS event behind a product upgrade or downgrade: the card
            # holder moves to a different product, so the card is re-issued
            # against a new anniversary and the fee changes with it. The move
            # settles on the first billing-cycle day of the new anniversary
            # month: the unused part of the old product's year is refunded
            # there, and only then is the new product's annual fee deducted.
            try:
                index = int(request.form.get("row", "0"))
            except ValueError:
                index = -1
            new_product = (request.form.get("product") or "").strip()
            anniversary = parse_date(request.form.get("anniversary"))
            activated = parse_date(request.form.get("activated"))
            expiry = parse_date(request.form.get("new_expiry"))
            requested = parse_date(request.form.get("requested"))
            target = store.schedule[index] if 0 <= index < len(store.schedule) else None
            if target is None or not new_product or anniversary is None:
                flash("Choose a card, the product it moves to, and the new anniversary "
                      "date the re-issued card runs from.", "error")
            elif new_product.lower() == str(target.get(S.PRODUCT, "")).strip().lower():
                flash(str(target.get(S.CARD_HOLDER, "")) + " is already on " + new_product
                      + ". A product move has to name a different product.", "warn")
            else:
                holder = str(target.get(S.CARD_HOLDER, ""))
                old_product = str(target.get(S.PRODUCT, "")).strip()
                billing = engine_mod._billing_day(target)
                # The new product's first annual fee falls on the billing-cycle
                # day of its own anniversary month - 2 January with a cycle day
                # of 5 bills on 5 January, as the business states it.
                effective = billing_on_or_after(anniversary, billing)
                if expiry is None:
                    expiry = expiry_for(anniversary, _validity_for(cfg, new_product))
                changes = {
                    S.PRODUCT: new_product,
                    S.ANNIVERSARY: format_date(anniversary),
                    S.EXPIRY: format_date(expiry),
                    S.NEXT_DUE: format_date(effective),
                    S.COVER_1: format_range(
                        coverage_upcoming(effective, anniversary.month, billing)),
                    S.UPGRADE_FROM: old_product,
                    S.UPGRADE_DATE: format_date(requested or effective),
                }
                # The holder's own card: an activation date given with the move
                # belongs to the upgraded plastic. The annual fee does not wait
                # on it - the card is in force and the product is billed from
                # its new anniversary - but the date is the card's all the same.
                if activated:
                    changes[S.ACTIVATION] = format_date(activated)
                # What the refund will come to, worked out on the same terms the
                # engine will use on the night, so the message cannot drift from
                # what is actually paid back.
                merged = dict(target)
                merged.update(changes)
                paid = engine_mod.last_annual_amount(
                    store.deductions, holder, engine_mod.paid_year_start(target))
                reversal = engine_mod.upgrade_reversal(merged, cfg, effective, paid)
                refund = reversal["amount"] if reversal else 0.0
                months = reversal["months"] if reversal else 0
                money = "{0} {1:,.2f}".format(cfg.fee.currency, refund)
                # Up or down: the move settles identically either way, and only
                # the words change, so the direction is read once here.
                kind = cfg.move_kind(old_product, new_product)
                label = config_mod.move_label(kind)
                verb = config_mod.move_verb(kind)
                noun = config_mod.move_noun(kind)
                store.record_card_event(
                    index, changes,
                    "{0}: product {9} {1} → {2}, requested {3}. New anniversary {4}, "
                    "expires {5}. At EOD {6} the unused {1} fee {7} ({8} month(s)) is "
                    "refunded first, then the {2} annual fee is deducted.".format(
                        holder, old_product, new_product,
                        format_date(requested or effective), format_date(anniversary),
                        format_date(expiry), format_date(effective), money, months, verb))
                data["focus_date"] = effective
                flash(label + " recorded for " + holder + ": " + old_product
                      + " → " + new_product + ". The anniversary moves to "
                      + format_date(anniversary) + " and the card expires "
                      + format_date(expiry) + ". On " + format_date(effective)
                      + " at end of day the unused " + old_product + " fee " + money
                      + " (" + str(months) + " month(s)) is refunded first, and the "
                      + new_product + " annual fee is deducted after it. The " + noun
                      + " is billed from its new anniversary whether or not the new "
                      "plastic has been activated.", "ok")
        elif action == "upload":
            file = request.files.get("file")
            if not file or not file.filename:
                flash("Choose a CSV or Excel file first.", "error")
            else:
                try:
                    rows, notes = store_mod.load_any(file.filename, file.read(),
                                                     S.SCHEDULE_COLUMNS)
                    if not rows:
                        flash("No schedule rows found. Check the header row.", "error")
                    else:
                        store.seed_schedule(rows, notes, file.filename)
                        data["notes_open"] = True
                        flash(f"Loaded {len(rows)} rows from {file.filename}.", "ok")
                except Exception as exc:
                    flash(f"Could not read that file: {exc}", "error")
        return redirect(url_for("schedule_page"))

    sort = request.args.get("sort", "")
    listed = _due_sorted(store.schedule, sort, S.NEXT_DUE)

    def _iso(value):
        when = parse_date(value)
        return when.isoformat() if when else ""

    # Each card offers its own dates to the replacement form, so registering one
    # never means retyping a date the sheet already holds - and never quietly
    # replaces a current replacement date with an older one.
    cards = [{
        "index": index,
        "label": "{0} · {1} · anniversary {2}".format(
            row.get(S.CARD_HOLDER, ""), row.get(S.PRODUCT, ""), row.get(S.ANNIVERSARY, "")),
        "created": _iso(row.get(S.REPLACEMENT)),
        "activated": _iso(row.get(S.ACTIVATION)),
        "expiry": _iso(row.get(S.EXPIRY)),
        "validity": _validity_for(cfg, row.get(S.PRODUCT)),
        "status": str(row.get(S.CARD_STATUS, "")).strip(),
        # what the upgrade form needs: the product the card is on now, the year
        # it last paid for, and the upgrade it is already carrying, if any
        "product": str(row.get(S.PRODUCT, "")).strip(),
        "anniversary": _iso(row.get(S.ANNIVERSARY)),
        "billing": engine_mod._billing_day(row),
        "aging_score": str(row.get(S.AGING_SCORE, "") or "").strip(),
        "aging_status": str(row.get(S.AGING_STATUS, "") or "").strip(),
        "paid_from": (engine_mod.paid_year_start(row).isoformat()
                      if engine_mod.paid_year_start(row) else ""),
        "paid_through": (
            (add_years(engine_mod.paid_year_start(row), 1) - timedelta(days=1)).isoformat()
            if engine_mod.paid_year_start(row) else ""),
        "upgraded_from": str(row.get(S.UPGRADE_FROM, "")).strip(),
    } for index, row in listed]

    # Every product the upgrade form may move a card to: the catalogue, plus
    # anything the loaded sheet happens to carry, so a file is never offered a
    # product it cannot price.
    products = sorted({str(name).strip() for name in cfg.catalogue}
                      | {str(r.get(S.PRODUCT, "")).strip() for r in store.schedule
                         if str(r.get(S.PRODUCT, "")).strip()})

    # Every status the form may offer: the standard set, plus any the loaded
    # sheet happens to carry, so a file is never shown a status it cannot keep.
    statuses = list(CARD_STATUSES)
    for row in store.schedule:
        current = str(row.get(S.CARD_STATUS, "")).strip()
        if current and current not in statuses:
            statuses.append(current)

    return render_template("schedule.html", store=store,
                           data_sets=DATA_SETS,
                           notes_open=_take_notes_open(data),
                           cards=cards,
                           products=products,
                           upgrades=_pending_upgrades(store, cfg),
                           blocked=_blocked_cards(store, cfg),
                           over_limit=_over_limit_cards(store, cfg),
                           states=_state_notes(store, cfg),
                           block_reasons=[engine_mod.BLOCK_HOLDER_REQUEST,
                                          engine_mod.BLOCK_SUSPECTED_FRAUD],
                           pin_reason=engine_mod.pin_block_reason(cfg.aging.pin_retry_limit),
                           block_statuses=list(engine_mod.BLOCK_STATUSES),
                           cancel_channels=list(CANCEL_CHANNELS),
                           cancelled_statuses=[c for c in CARD_STATUSES
                                               if engine_mod.is_cancelled(c)],
                           upgrade_from_col=S.UPGRADE_FROM,
                           upgrade_date_col=S.UPGRADE_DATE,
                           holder_col=S.CARD_HOLDER,
                           product_col=S.PRODUCT,
                           validity_years={name: _validity_for(cfg, name)
                                           for name in products},
                           # what a year of each product is worth, so the form
                           # can say upgrade or downgrade as the engine would
                           product_ranks={name: (cfg.product_rank(name) or 0)
                                          for name in products},
                           statuses=statuses,
                           active_status=engine_mod.ACTIVE_STATUS,
                           aging_statuses=list(AGING_STATUSES),
                           aging_good=AGING_GOOD,
                           hard_block_score=cfg.aging.hard_block_score,
                           hard_block_statuses=list(cfg.aging.hard_block_statuses),
                           hard_block_on=cfg.aging.hard_block_enabled,
                           aging_on=cfg.aging.stop_on_status_enabled,
                           stop_statuses=list(cfg.aging.stop_statuses),
                           columns=S.SCHEDULE_COLUMNS,
                           rows=store.schedule,
                           listed=listed,
                           sort=sort,
                           due_col=S.NEXT_DUE,
                           replacement_fee=data["config"].fee.replacement_fee,
                           catalogue=data["config"].catalogue,
                           catalogue_on=data["config"].use_catalogue,
                           currency=data["config"].fee.currency)


def _due_sorted(rows: list, mode: str, column: str) -> list:
    """Rows paired with their position in the store, ordered by a due date.

    The position travels with the row because the replacement form addresses a
    card by its index in the schedule: sorting what is shown must not change
    which record that form points at. Rows with no date sort last either way.
    """
    pairs = list(enumerate(rows))
    if mode not in ("due_asc", "due_desc"):
        return pairs
    far = date(9999, 12, 31)

    def key(pair):
        when = parse_date(pair[1].get(column))
        return (when is None, when or far)

    ordered = sorted(pairs, key=key)
    if mode == "due_desc":
        dated = [p for p in ordered if parse_date(p[1].get(column)) is not None]
        blank = [p for p in ordered if parse_date(p[1].get(column)) is None]
        ordered = list(reversed(dated)) + blank
    return ordered


def _calc_tip(calc) -> str:
    """How the charged amount breaks down, for the tooltip on the amount."""
    if not calc:
        return ""
    cur = calc.get("currency", "")
    payable = int(calc.get("payable_pct", 100))
    waived_pct = max(0, min(100, 100 - payable))
    if waived_pct >= 100:
        rule = "free, the whole charge is waived"
    elif waived_pct <= 0:
        rule = "no waiver, the full charge stands"
    else:
        rule = f"pays {payable}%, {waived_pct}% waived"
    mode = calc.get("vat_mode", "no VAT")
    vat_line = ("VAT part: {0} {1}".format(cur, _money(calc.get("vat", 0)))
                if mode != "no VAT" else "VAT part: none, this card carries no VAT")
    return chr(10).join([
        f"Year {calc.get('year', 1)} · {rule}",
        f"Gross charge: {cur} {_money(calc.get('gross', 0))}",
        f"Waiver taken off: − {cur} {_money(calc.get('waived', 0))}",
        f"Net charged: {cur} {_money(calc.get('net', 0))}",
        f"— Fee part: {cur} {_money(calc.get('fee', 0))}",
        f"— {vat_line}" + (f" ({mode})" if mode != "no VAT" else ""),
    ])


def _with_scenario(rows: list, cfg=None) -> list:
    """Pair each deduction row with the scenario its remarks describe."""
    return [{"row": r, "sc": scenario_mod.from_row(r, cfg),
             "calc": _calc_tip(r.get(engine_mod.CALC_KEY))} for r in rows]


@app.route("/deduction.html")
@login_required
def deduction_page():
    data = state()
    store = data["store"]
    success = sum(1 for r in store.deductions
                  if str(r.get(S.FEE_STATUS, "")).lower() == "success")

    # The reference sheet shows the scenario instead of the two long text
    # columns; their content moves into the tooltip on the amount.
    # The upgrade columns are only shown on the reference sheet if that sheet
    # actually carries an upgrade, so the supplied workbook reads as supplied.
    upgrade_cols = (S.UPGRADE_FROM, S.UPGRADE_DATE, S.REFUND)
    reference_columns = [
        c for c in S.DEDUCTION_COLUMNS
        if c not in (S.REMARKS, S.REPLACEMENT)
        and not (c in upgrade_cols
                 and not any(str(r.get(c, "")).strip()
                             for r in store.reference_deductions))]

    sort = request.args.get("sort", "")
    return render_template("deduction.html", store=store,
                           columns=S.DEDUCTION_COLUMNS,
                           sort=sort,
                           due_col=S.NEXT_DUE,
                           reference_columns=reference_columns,
                           items=_with_scenario([r for _, r in
                                                 _due_sorted(store.deductions, sort, S.NEXT_DUE)],
                                                 data["config"]),
                           reference_items=_with_scenario(store.reference_deductions,
                                                          data["config"]),
                           amount_col=S.BANK_FEE,
                           activation_col=S.ACTIVATION,
                           replacement_col=S.REPLACEMENT,
                           # the three card-level dates a replacement or a
                           # renewal turns on, called out in those rows
                           card_cols=[S.ANNIVERSARY, S.EXPIRY, S.ACTIVATION],
                           # every scenario where the card itself changed hands
                           # or state: the three card-level dates are called out
                           # in red on those rows
                           card_event_kinds=["replacement", "lost", "renewal",
                                             "upgrade", "downgrade", "change",
                                             "blocked"],
                           collected=_total_collected(store),
                           refunded=_total_refunded(store),
                           refund_col=S.REFUND,
                           available_col=S.AVAILABLE,
                           currency=data["config"].fee.currency,
                           success=success)


@app.route("/engine.html", methods=["GET", "POST"])
@login_required
def engine_page():
    data = state()
    store, cfg = data["store"], data["config"]

    # A submitted form speaks for itself; only a plain visit reads the address.
    # request.values would let a stale proc_date in the URL silently override
    # the date the user just typed, so the engine would re-run the old one.
    chosen = request.form if request.method == "POST" else request.args

    # Failing an explicit date, the engine opens on the change just made on
    # another screen, and failing that on the first date it can charge.
    proc_date = (parse_date(chosen.get("proc_date"))
                 or data.pop("focus_date", None)
                 or _opening_proc_date(store, cfg))
    horizon = parse_date(chosen.get("horizon")) or _default_horizon(store)
    tms_ok = chosen.get("tms_fail") != "on"

    if request.method == "POST":
        action = request.form.get("action", "run")
        data["last_action"] = action
        if action == "preview":
            # Look at a date without charging it. The page reads the date off
            # the address, so a typed date shows nothing until it is submitted;
            # this is the button that submits it and takes no money.
            return redirect(url_for("engine_page",
                                    proc_date=proc_date.isoformat(),
                                    horizon=horizon.isoformat()))
        if action == "run":
            batch = run_batch(store.schedule, proc_date, cfg, tms_ok,
                              deductions=store.deductions)
            store.schedule = batch.schedule
            store.deductions.extend(batch.new_records)
            store.history.append((proc_date, batch.charged, batch.skipped))
            flash(f"{batch.charged} deduction(s) processed, {batch.skipped} skipped "
                  f"on {format_date(proc_date)}.", "ok")
        elif action == "scenario":
            total = 0
            done = None
            for _ in range(200):
                upcoming = _actionable_dates(store, after=done)
                if not upcoming or upcoming[0] > horizon:
                    break
                when = upcoming[0]
                batch = run_batch(store.schedule, when, cfg, tms_ok,
                                  deductions=store.deductions)
                done = when
                if batch.charged == 0:
                    continue
                store.schedule = batch.schedule
                store.deductions.extend(batch.new_records)
                store.history.append((when, batch.charged, batch.skipped))
                total += batch.charged
            flash(f"Scenario run to {format_date(horizon)}: {total} deduction(s).", "ok")
        elif action == "reset":
            store.first_cycle_only()
            flash("Schedule reset to the opening record.", "ok")
        return redirect(url_for("engine_page",
                                proc_date=_earliest_actionable(store).isoformat(),
                                horizon=horizon.isoformat()))

    preview = run_batch(store.schedule, proc_date, cfg, tms_ok,
                        deductions=store.deductions)
    rows = []
    for index, result in preview.results:
        row = store.schedule[index] if index < len(store.schedule) else {}
        rec = result.deduction_record or {}
        refund = _amount(rec, S.REFUND)
        rows.append({"row": row, "result": result, "evaluation": result.evaluation,
                     "breakdown": result.breakdown,
                     # what a product upgrade pays back on this record, and what
                     # is left once it has, so the panel can state both legs
                     "refund": refund,
                     "net": round(_amount(rec, S.BANK_FEE)
                                  + _amount(rec, S.PLASTIC_FEE) - refund, 2),
                     "upgraded_from": str(row.get(S.UPGRADE_FROM, "")).strip(),
                     # the credit line after this posting: negative means the
                     # fee was force-posted over a limit already used up
                     "available": (_amount(rec, S.AVAILABLE)
                                   if str(rec.get(S.AVAILABLE, "")).strip() else None),
                     "forced": _amount(rec, S.AVAILABLE) < 0,
                     "credit_limit": _amount(rec, S.CREDIT_LIMIT),
                     "outstanding": _amount(rec, S.OUTSTANDING),
                     "sc": scenario_mod.from_record(row, result.evaluation.decision.value,
                                                    cfg)})

    # What this run would do, so the page can say it before anything is pressed.
    # Count the deduction records, not the breakdowns: a replacement fee is a
    # real charge but carries no annual-fee calculation.
    to_charge = [r for r in rows
                 if r["result"].deduction_record and r["result"].updated_row]
    run_total = 0.0
    for item in to_charge:
        rec = item["result"].deduction_record
        run_total += (_amount(rec, S.BANK_FEE) + _amount(rec, S.PLASTIC_FEE)
                      - _amount(rec, S.REFUND))
    run_total = round(run_total, 2)

    return render_template("engine.html", store=store, results=rows,
                           proc_date=proc_date, horizon=horizon, tms_ok=tms_ok,
                           repeated=_repeated_card(store),
                           history=list(reversed(store.history)),
                           cfg=cfg,
                           # the run preview must agree with the run total,
                           # so no demonstration pricing here
                           showcase=_showcase(cfg, rows, demo=False),
                           will_charge=len(to_charge),
                           will_skip=len(rows) - len(to_charge),
                           run_total=run_total,
                           products=[(name, _vat_words(cfg, name), cfg.rules_for(name))
                                     for name in
                                     sorted({r.get(S.PRODUCT, "") for r in store.schedule
                                             if r.get(S.PRODUCT)})])


@app.route("/howitworks.html")
@login_required
def howitworks_page():
    data = state()
    store, cfg = data["store"], data["config"]
    proc_date = parse_date(request.values.get("proc_date")) or _opening_proc_date(store, cfg)
    preview = run_batch(store.schedule, proc_date, cfg, True, deductions=store.deductions)
    rows = []
    for index, result in preview.results:
        row = store.schedule[index] if index < len(store.schedule) else {}
        rows.append({"row": row, "result": result, "evaluation": result.evaluation,
                     "breakdown": result.breakdown})
    return render_template("howitworks.html",
                           worked=_worked_example(cfg),
                           showcase=_showcase(cfg, rows, demo=True))


@app.route("/config.html", methods=["GET", "POST"])
@login_required
def config_page():
    data = state()
    cfg = data["config"]

    if request.method == "POST":
        form = request.form

        def number(name, fallback):
            try:
                return float(form.get(name, fallback))
            except (TypeError, ValueError):
                return float(fallback)

        cfg.fee.annual_fee = number("annual_fee", cfg.fee.annual_fee)
        cfg.fee.replacement_fee = number("replacement_fee", cfg.fee.replacement_fee)
        cfg.fee.currency = (form.get("currency") or cfg.fee.currency).strip() or "BDT"
        cfg.fee.vat_enabled = form.get("vat_enabled") == "on"
        cfg.fee.vat_rate = number("vat_rate", cfg.fee.vat_rate * 100) / 100.0
        cfg.fee.vat_mode = form.get("vat_mode", cfg.fee.vat_mode)
        cfg.fee.force_post_over_limit = form.get("force_post_over_limit") == "on"

        cfg.product.product = (form.get("product") or cfg.product.product).strip()
        cfg.product.card_validity_years = int(number("validity", cfg.product.card_validity_years))
        cfg.product.waiver_enabled = form.get("waiver_enabled") == "on"
        cfg.product.fee_start = config_mod.clean_start(form.get("fee_start"),
                                                       cfg.product.fee_start)
        cfg.product.pending_policy = config_mod.clean_pending(
            form.get("pending_policy"), cfg.product.pending_policy)
        for year in list(cfg.product.waiver_schedule):
            cfg.product.waiver_schedule[year] = int(number(f"waiver_{year}",
                                                           cfg.product.waiver_schedule[year]))
        cfg.aging.stop_on_status_enabled = form.get("aging_enabled") == "on"
        cfg.aging.status_stops_fee = form.get("status_stops_fee") == "on"
        cfg.aging.pin_retry_limit = max(1, int(number("pin_retry_limit",
                                                      cfg.aging.pin_retry_limit)))
        # The hard block: the score that stops a card, and the classifications
        # that stop one whatever the score says. Unclassified is never one of them -
        # it is the status that lets a card live.
        cfg.aging.hard_block_enabled = form.get("hard_block_enabled") == "on"
        cfg.aging.hard_block_score = max(1, int(number("hard_block_score",
                                                       cfg.aging.hard_block_score)))
        picked = tuple(name for name in form.getlist("hard_block_statuses")
                       if name in AGING_STATUSES and name != AGING_GOOD)
        if picked:
            cfg.aging.hard_block_statuses = picked
        cfg.use_catalogue = form.get("use_catalogue") == "on"

        # Each product's own fee, plastic fee, VAT treatment and waiver rule.
        # The VAT rate stays one figure for everyone, on the left.
        for key, profile in cfg.catalogue.items():
            profile.annual_fee = number(f"p_{key}_fee", profile.annual_fee)
            profile.replacement_fee = number(f"p_{key}_plastic", profile.replacement_fee)
            profile.validity_years = max(1, int(number(f"p_{key}_validity",
                                                       profile.validity_years)))
            profile.vat_enabled = form.get(f"p_{key}_vat") == "on"
            mode = form.get(f"p_{key}_mode", profile.vat_mode)
            profile.vat_mode = mode if mode in ("exclusive", "inclusive") else profile.vat_mode
            profile.waiver_enabled = form.get(f"p_{key}_waiver") == "on"
            profile.fee_start = config_mod.clean_start(form.get(f"p_{key}_start"),
                                                       profile.fee_start)
            profile.pending_policy = config_mod.clean_pending(
                form.get(f"p_{key}_pending"), profile.pending_policy)
            for year in (1, 2, 3, 4):
                share = int(number(f"p_{key}_y{year}", profile.waiver_schedule.get(year, 100)))
                profile.waiver_schedule[year] = max(0, min(100, share))

        flash("Configuration saved.", "ok")
        return redirect(url_for("config_page"))

    sample = calculate(cfg, date(2025, 3, 1), date(2025, 3, 15))
    return render_template("config.html", cfg=cfg, sample=sample,
                           years=sorted(cfg.product.waiver_schedule),
                           catalogue=cfg.catalogue,
                           fee_starts=config_mod.FEE_START_LABELS,
                           pendings=config_mod.PENDING_LABELS,
                           rules_for=cfg.rules_for,
                           aging_statuses=list(AGING_STATUSES),
                           aging_good=AGING_GOOD,
                           vat_rate_pct=int(round(cfg.fee.vat_rate * 100)))


@app.route("/validation.html")
@login_required
def validation_page():
    data = state()
    store, cfg = data["store"], data["config"]
    terms = _workbook_terms(cfg)
    report = replay(store.schedule, store.reference_deductions, terms)
    return render_template(
        "validation.html", report=report, cfg=cfg,
        notes_open=_take_notes_open(data),
        fee=terms.fee.annual_fee, currency=terms.fee.currency,
        fee_changed=round(terms.fee.annual_fee, 2) != 5000.00)


@app.route("/appearance.html", methods=["GET", "POST"])
@login_required
def appearance_page():
    user = current_user()
    if request.method == "POST":
        if request.form.get("action") == "reset":
            appearance.reset(user)
            flash("Appearance reset to the defaults.", "ok")
        else:
            appearance.save(user, {
                "accent": request.form.get("accent", ""),
                "button_color": ("" if request.form.get("button_follows") == "on"
                                 else request.form.get("button_color", "")),
                "background": ("" if request.form.get("background_default") == "on"
                               else request.form.get("background", "")),
                "font_color": ("" if request.form.get("font_color_default") == "on"
                               else request.form.get("font_color", "")),
                "font": request.form.get("font", ""),
                "shape": request.form.get("shape", ""),
            })
            flash("Appearance saved.", "ok")
        return redirect(url_for("appearance_page"))

    prefs = appearance.get(user)
    return render_template("appearance.html", prefs=prefs,
                           summary=appearance.summary(prefs),
                           presets=appearance.ACCENT_PRESETS,
                           backgrounds=appearance.BACKGROUND_PRESETS,
                           font_colours=appearance.FONT_COLOUR_PRESETS,
                           fonts=appearance.FONTS,
                           shapes=appearance.SHAPES)


@app.route("/account.html", methods=["GET", "POST"])
@login_required
def account_page():
    if request.method == "POST":
        result = auth.change_password(current_user(),
                                      request.form.get("current", ""),
                                      request.form.get("new", ""),
                                      request.form.get("confirm", ""))
        flash(result.message, "ok" if result.ok else "error")
        return redirect(url_for("account_page"))
    return render_template("account.html", account_count=auth.account_count(),
                           min_password=auth.MIN_PASSWORD)


# --------------------------------------------------------------------- files
@app.route("/download/<kind>.csv")
@login_required
def download(kind: str):
    store = state()["store"]
    if kind == "schedule":
        text = store_mod.rows_to_csv(store.schedule, S.SCHEDULE_COLUMNS)
        name = "card_holders_fee_schedule.csv"
    elif kind == "deduction":
        text = store_mod.rows_to_csv(store.deductions, S.DEDUCTION_COLUMNS)
        name = "card_holder_fee_deduction.csv"
    else:
        abort(404)
    buffer = io.BytesIO(text.encode("utf-8-sig"))
    return send_file(buffer, mimetype="text/csv", as_attachment=True, download_name=name)


@app.template_filter("pct")
def pct_filter(value):
    """A rate as a percentage: 15, or 7.5 when it really is fractional."""
    n = round(float(value) * 100, 2)
    return str(int(n)) if n == int(n) else ("%g" % n)


@app.template_filter("dshort")
def deduction_short_filter(column):
    return S.short_deduction(column)


@app.template_filter("short")
def short_filter(column):
    """Table headings use the trimmed name; the full one stays in the tooltip."""
    return S.short(column)


@app.template_filter("money")
def money_filter(value):
    return _money(value)


@app.template_filter("nice_date")
def nice_date_filter(value):
    return format_date(value)


def main() -> None:
    auth.ensure_seed_accounts()
    banner = "=" * 62
    print(banner)
    print("  Annual Fee Recurring Engine")
    print(banner)
    print(f"  Open:  http://127.0.0.1:{PORT}/login.html")
    guest_user, guest_pass = auth.guest_login()
    if guest_user:
        print(f"  Guest: {guest_user} / {guest_pass}   - the sample login, on the page")
    if auth.demo_accounts_allowed():
        print("  Demo:  admin / rfc@2025   or   operator / fee@2025")
    print("  Stop:  Ctrl+C")
    print(banner, flush=True)
    app.run(host="127.0.0.1", port=PORT, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
