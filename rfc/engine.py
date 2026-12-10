"""The recurring fee engine.

It walks the Card Holders Fee Schedule exactly as the RFC Annual Fee Flow
describes: filter the schedule for records whose next due date has arrived,
calculate the fee, apply any waiver, ask TMS to deduct, record the collection
in the deduction table, then move the schedule on to the next cycle.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum

from . import schema as S
from . import activation as activation_mod
from .calculator import FeeBreakdown, calculate, combine, max_waiver_year
from .config import (AGING_GOOD, EngineConfig, move_a, move_label, move_noun,
                     move_verb)
from .dateutils import (add_years, coverage_primary, coverage_upcoming, format_date,
                        format_range, months_inclusive, next_due_date, parse_date,
                        resume_on)

DASH = "—"


# Where a deduction record carries its own arithmetic. Not a schema column:
# nothing reads it but the screen, and the CSV writer drops unknown keys.
CALC_KEY = "_calc"

# A card reported lost or stolen is suspended while the new plastic is made.
# The status is free text in the sheet, so match on what it says. "Suspended"
# on its own is not one of these: a card can be suspended on a temporary block
# with no loss and no new plastic, and calling that a loss would put the wrong
# words on its record and charge a plastic fee nobody asked for.
LOST_MARKS = ("lost", "stolen")
ACTIVE_STATUS = "Active"
# The card holder asked to be done with the card. Unlike every other state a
# card can be in, this one is the end of it: no annual fee is charged on it
# again, and no cancellation fee is charged for the asking either. The card
# account may still be live - this is the card, and the fee that runs with it.
CANCELLED_MARKS = ("cancel", "closed by card holder", "closed by cardholder")
# A plastic that has been issued but is not yet in use. It is the state a
# replacement card is born in: the plastic fee is owed the day it is made, the
# annual fee is not owed at all until the holder activates it.
INACTIVE_STATUS = "Inactive"


def is_lost_marked(status) -> bool:
    """Is this card suspended because it was reported lost or stolen?"""
    text = str(status or "").lower()
    return any(mark in text for mark in LOST_MARKS)


def is_cancelled(row_or_status) -> bool:
    """Has this card been cancelled at the card holder's request?

    Either the status says so, or the card carries a cancellation date - the
    CMS records the day, the reason and the channel it came in on, and any of
    them standing means the card is done.
    """
    if isinstance(row_or_status, dict):
        status = str(row_or_status.get(S.CARD_STATUS, "") or "")
        if str(row_or_status.get(S.CANCELLED_ON, "") or "").strip():
            return True
    else:
        status = str(row_or_status or "")
    text = status.strip().lower()
    return any(mark in text for mark in CANCELLED_MARKS)


def is_inactive(status) -> bool:
    """Has this card been issued but not yet activated by the holder?"""
    return str(status or "").strip().lower() == INACTIVE_STATUS.lower()


# --- the temporary block ----------------------------------------------------
# Three things put a card in this state, and the bank can name which:
#   1. the card holder asked for the card to be blocked for a while;
#   2. the activity on it looked suspicious or fraudulent;
#   3. the PIN was entered wrongly more times than the configured limit.
# None of them ends the card holder relationship and none of them issues a new
# plastic. The card cannot transact, and the status goes to Suspended, but the
# annual fee is a fee on the relationship: it is still collected on its due
# date. So is the fee on a card reported lost, damaged or terminated: once a
# card has been activated the schedule rules, and the status column does not
# stop it. The bank can say otherwise with AgingConfig.status_stops_fee, or
# with the aging system for named statuses.
BLOCK_HOLDER_REQUEST = "Card holder requested a temporary block"
BLOCK_SUSPECTED_FRAUD = "Suspected suspicious or fraudulent activity"
BLOCK_PIN_RETRIES = "Incorrect PIN entered more than {0} time(s), the configured limit"

BLOCK_REASONS = (BLOCK_HOLDER_REQUEST, BLOCK_SUSPECTED_FRAUD, BLOCK_PIN_RETRIES)

# The statuses a temporary block puts a card in. A card that is Terminated,
# Closed or Inactive is not temporarily blocked whatever reason it carries:
# those are the end of the card, or a plastic that was never switched on.
BLOCK_STATUSES = ("suspended", "blocked", "temporarily blocked", "temporary block")


def block_reason(row: dict) -> str:
    """Why this card is off, where the bank named a reason."""
    return str(row.get(S.BLOCK_REASON, "") or "").strip()


def pin_block_reason(limit: int) -> str:
    """Case 3, written with the limit that was actually configured."""
    return BLOCK_PIN_RETRIES.format(int(limit))


def is_temporarily_blocked(row: dict) -> bool:
    """Is this card off on a temporary block rather than out of the bank's books?

    It takes both a reason and one of the block statuses. A card reported lost
    is excluded even when a reason was typed on it: that card is waiting on a
    new plastic, which is a different state with a different rule.
    """
    status = str(row.get(S.CARD_STATUS, "")).strip().lower()
    if not block_reason(row) or status not in BLOCK_STATUSES:
        return False
    return not is_lost_marked(row.get(S.CARD_STATUS))


# The hard block. The collections side keeps a score on the card holder and a
# classification to go with it. Past the configured score, or in one of the
# classifications that stop a card, the card is hard blocked: the system
# cancels it, the primary basic / plastic card code goes to C, and card fee
# charging stops. It is the bank acting, not the card holder asking.
HARD_BLOCK_CHANNEL = "System initiated (aging)"
HARD_BLOCK_CODE = "C"


def aging_score(row: dict):
    """The collections score on the card holder, where the CMS carries one."""
    raw = str(row.get(S.AGING_SCORE, "") or "").strip()
    if not raw:
        return None
    try:
        return int(float(raw))
    except (TypeError, ValueError):
        return None


def aging_status(row: dict) -> str:
    """The classification the holder is in: Unclassified, or a degree of trouble."""
    return str(row.get(S.AGING_STATUS, "") or "").strip()


def aging_is_good(row: dict) -> bool:
    """Has the card holder's aging status come back to Unclassified?"""
    return aging_status(row).lower() == AGING_GOOD.lower()


def hard_blocked_by_aging(row: dict, config: EngineConfig) -> str:
    """Why this card is hard blocked, or "" if it is not.

    Two things trigger it: an aging score that has reached the configured
    number, and an aging status the bank has named as one that stops a card.
    A status of Unclassified is the bank's own word that the holder is in order
    again, so it releases the block however the score stands - the score is
    read only while the status is not Unclassified.
    """
    aging = config.aging
    if not aging.hard_block_enabled:
        return ""
    status = aging_status(row)
    if aging_is_good(row):
        return ""
    score = aging_score(row)
    by_status = any(status.lower() == named.lower()
                    for named in aging.hard_block_statuses if named)
    by_score = score is not None and score >= aging.hard_block_score
    if not (by_status or by_score):
        return ""
    said = []
    if score is not None:
        said.append("aging score " + str(score)
                    + (" has reached the hard block score of " + str(aging.hard_block_score)
                       if by_score else ""))
    if status:
        said.append("aging status " + status
                    + (", a classification that stops a card" if by_status else ""))
    return "; ".join(said) if said else "the aging rule"


def cancelled_by_hard_block(row: dict) -> bool:
    """Was this card cancelled by the system over aging, not by its holder?"""
    how = str(row.get(S.CANCEL_CHANNEL, "") or "").strip().lower()
    why = str(row.get(S.CANCEL_REASON, "") or "").strip().lower()
    return how == HARD_BLOCK_CHANNEL.lower() or "hard block" in why


def awaits_replacement_plastic(row: dict, config: EngineConfig) -> bool:
    """Cancelled over aging, aging now Unclassified: a replacement plastic is owed.

    The engine never quietly un-cancels a card. The card holder clears what is
    owed, the aging status comes back to Unclassified, and a replacement plastic card
    has to be issued and activated before the card can be used again.
    """
    return (is_cancelled(row) and cancelled_by_hard_block(row)
            and aging_is_good(row)
            and not parse_date(row.get(S.REPLACEMENT)))


def status_halts_fee(row: dict, config: EngineConfig) -> bool:
    """Does this card's status stop the annual fee as well as the card?

    Only where the bank says so. The one state nothing can charge is a card
    that has never been activated: the first annual fee is triggered by the
    activation itself. An inactive plastic on an account that was switched on
    long ago is not that - the schedule runs on while it is in the post.
    """
    if is_inactive(row.get(S.CARD_STATUS)) and not ever_activated(row):
        return True
    return bool(config.aging.status_stops_fee)


def charged_while_off(row: dict, config: EngineConfig) -> bool:
    """Is this card charged on schedule while its status says it is off?"""
    status = str(row.get(S.CARD_STATUS, "")).strip()
    if not status or status.lower() == ACTIVE_STATUS.lower():
        return False
    return not status_halts_fee(row, config)


def first_activation(row: dict) -> date | None:
    """The day a card was first switched on for this account, where it is known."""
    return parse_date(row.get(S.FIRST_ACTIVATION))


def ever_activated(row: dict, on: date | None = None) -> bool:
    """Has the card holder ever switched a card on for this account?

    The answer decides two things: whether the annual fee may be charged at all
    (nothing is charged before a first activation), and whether a replacement
    plastic still in the post holds the fee up (it does not - the schedule runs
    on, because the card holder relationship was switched on long ago).

    Where the sheet states a First Activation Date, that is the answer. Where it
    does not, a card that has already *paid* an annual fee was plainly in use,
    and an activation date that has already passed says the same.

    A last due date is not evidence of any of it: a sheet may carry the cycle a
    card would have been on while it sat unactivated, and a fee that was never
    charged is not a fee that was paid.
    """
    first = first_activation(row)
    if first is not None and (on is None or first <= on):
        return True
    if parse_date(row.get(S.LAST_CHARGED)):
        return True
    activation = parse_date(row.get(S.ACTIVATION))
    return activation is not None and on is not None and activation <= on


def reinstates_on_activation(row: dict, processing_date: date,
                             config: EngineConfig | None = None) -> bool:
    """Should this card's status go back to Active today?

    A card is taken off when it is lost, damaged or expires. The replacement or
    renewal brings it back, but only once the holder activates it. The guard on
    the last charged date keeps a genuinely closed card closed: its activation
    date is old, from before the last fee it ever paid, so it never qualifies.
    """
    status = str(row.get(S.CARD_STATUS, "")).strip()
    if not status or status.lower() == ACTIVE_STATUS.lower():
        return False
    # An inactive card is waiting on the holder, not on the engine. Only the
    # CMS moves it to Active, which is the event that resumes the annual fee.
    if is_inactive(status):
        return False
    # A temporary block is lifted by the bank or the card holder, never by the
    # engine: the plastic in the holder's hand was activated long before the
    # block, and that old date must not quietly put the card back in force.
    if is_temporarily_blocked(row):
        return False
    # A hard block is not lifted by activating a plastic either. The aging
    # status has to come back to Unclassified first; only then is a replacement card
    # issued, and that activation is what puts the card back in force.
    if config is not None and hard_blocked_by_aging(row, config):
        return False
    activation = parse_date(row.get(S.ACTIVATION))
    if activation is None or activation > processing_date:
        return False
    last_charged = parse_date(row.get(S.LAST_CHARGED))
    return last_charged is None or activation > last_charged


# --- the product upgrade or downgrade ---------------------------------------
# A card holder who moves to a different product keeps the card: the plastic is
# re-issued against a new anniversary, and the fee changes. Two facts travel on
# the row until the move is settled - the product moved away from, and the day
# the move was requested - and they are what tells the engine to pay the unused
# part of the old fee back before it takes the new one.
# Up or down makes no difference to any of it. Platinum to Signature and
# Signature to Platinum settle the same way, in the same order: the unused
# months of the year already paid are refunded first, and the new product's
# annual fee is deducted after them, at the same end of day. The direction
# changes only what the move is called.
# A full year of an annual fee, in months. The unused share of a fee that was
# paid for a year is counted against this.
YEAR_MONTHS = 12


def upgraded_from(row: dict) -> str:
    """The product this card moved away from, if the move is unsettled.

    The column is named for the upgrade because that is what the sheet calls
    it; it carries a downgrade just the same.
    """
    return str(row.get(S.UPGRADE_FROM, "") or "").strip()


def upgrade_pending(row: dict) -> bool:
    return bool(upgraded_from(row))


def paid_year_start(row: dict) -> date | None:
    """The due date of the year the card holder last paid for."""
    return parse_date(row.get(S.LAST_CHARGED)) or parse_date(row.get(S.LAST_DUE))


def upgrade_reversal(row: dict, config: EngineConfig, charge_date: date,
                     paid_reference: float | None = None) -> dict | None:
    """The unused part of the old product's annual fee, paid back on the move.

    The card holder paid the old product for a year. The move to the new
    product happens part of the way through it, so the months from the move to
    the end of that paid year were never used: they are refunded at the same
    end of day, before the new product's fee is deducted.

    The months are counted the way the business states them - the month the
    move takes effect through the month the paid year runs out, inclusive. A
    move on 5 January against a year paid to 4 March is three months: January,
    February and March.

    What is paid back is a share of what was actually taken. Where the charge is
    in this session's own deduction history, that amount is used; otherwise the
    old product's configured annual fee is, priced in full.
    """
    old_product = upgraded_from(row)
    if not old_product:
        return None
    new_product = str(row.get(S.PRODUCT, "") or "").strip()
    kind = config.move_kind(old_product, new_product)
    naming = {"kind": kind, "label": move_label(kind), "noun": move_noun(kind),
              "verb": move_verb(kind), "a": move_a(kind), "to": new_product}
    currency = config.fee.currency
    paid_from = paid_year_start(row)
    if paid_from is None:
        # The card never paid the old product, so there is nothing unused to
        # give back. The move itself still stands, and still prices the card.
        return {"product": old_product, "months": 0, "amount": 0.0, "basis": 0.0,
                "monthly": 0.0, "currency": currency, "paid_from": None,
                "paid_through": None, **naming,
                "reason": "No annual fee had been paid on " + old_product
                          + ", so there is nothing unused to refund; only the new "
                            "product's annual fee is deducted."}
    paid_through = add_years(paid_from, 1) - timedelta(days=1)
    months = min(YEAR_MONTHS, months_inclusive(charge_date, paid_through))
    if months <= 0:
        return {"product": old_product, "months": 0, "amount": 0.0, "basis": 0.0,
                "monthly": 0.0, "currency": currency, "paid_from": paid_from,
                "paid_through": paid_through, **naming,
                "reason": "The year paid for on " + format_date(paid_from)
                          + " had already run out, so no part of it is unused."}

    if paid_reference is not None:
        basis = round(float(paid_reference), 2)
        source = "the " + currency + " {0:,.2f} actually taken on {1}".format(
            basis, format_date(paid_from))
    else:
        # No record of the charge in this session, so the configuration says
        # what a year of the old product costs. It is priced in full: the
        # waiver years belong to the card's own life, which the row no longer
        # carries once the anniversary has moved.
        basis = calculate(config, None, paid_from, old_product,
                          force_year=max_waiver_year(config, old_product)).net_charge
        source = ("a full year of " + old_product + " at " + currency
                  + " {0:,.2f}".format(basis))

    monthly = round(basis / YEAR_MONTHS, 2)
    amount = round(basis * months / YEAR_MONTHS, 2)
    return {
        "product": old_product, "months": months, "amount": amount, "basis": basis,
        "monthly": monthly, "currency": currency, "paid_from": paid_from,
        "paid_through": paid_through, "source": source, **naming,
        "reason": "{0} month(s) of the {1} year paid from {2} are unused ({3} to {4}): "
                  "{5} {6:,.2f} a month of {7}, so {5} {8:,.2f} is refunded first.".format(
                      months, old_product, format_date(paid_from),
                      format_date(charge_date), format_date(paid_through),
                      currency, monthly, source, amount),
    }


# --- the credit line --------------------------------------------------------
# A card account carries a credit limit and what has already been drawn against
# it. The annual fee is posted to that account like any other charge, so when
# the available credit limit is finished the fee has nowhere to go - and the
# business force-posts it anyway: the fee is charged, the outstanding balance
# goes past the limit, and the available credit limit goes negative by exactly
# the amount the account is now over by.
#
# A sheet that does not carry a credit limit is not touched by any of this.


def money_value(raw):
    """A money column as a number, or None where the sheet leaves it blank."""
    text = str(raw if raw is not None else "").replace(",", "").strip()
    if not text:
        return None
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()").replace("BDT", "").replace("CR", "").strip()
    try:
        value = float(text)
    except ValueError:
        return None
    return -value if negative else value


def credit_state(row: dict, posted: float, config: EngineConfig) -> dict | None:
    """What posting this amount does to the card account.

    posted is what actually reaches the account: the fee less anything refunded
    at the same end of day. None comes back when the row tracks no credit line.
    """
    limit = money_value(row.get(S.CREDIT_LIMIT))
    if limit is None:
        return None
    outstanding = money_value(row.get(S.OUTSTANDING)) or 0.0
    available = round(limit - outstanding, 2)
    posted = round(posted, 2)
    # A hair of tolerance: a fee that exactly fills the line is not over it.
    forced = posted > available + 0.005
    after_outstanding = round(outstanding + posted, 2)
    after_available = round(limit - after_outstanding, 2)
    currency = config.fee.currency
    return {
        "currency": currency,
        "limit": limit,
        "outstanding": outstanding,
        "available": available,
        "posted": posted,
        "forced": forced,
        "allowed": bool(config.fee.force_post_over_limit) or not forced,
        "after_outstanding": after_outstanding,
        "after_available": after_available,
        "over_by": round(-after_available, 2) if after_available < 0 else 0.0,
    }


def credit_story(credit: dict, what: str = "annual fee") -> str:
    """The before and after of a posting, in the order the business states it."""
    c = credit["currency"]
    before = ("Credit limit {0} {1:,.2f}, outstanding {0} {2:,.2f}, available credit "
              "limit {0} {3:,.2f}.".format(c, credit["limit"], credit["outstanding"],
                                           credit["available"]))
    if not credit["allowed"]:
        return (before + " The " + what + " of {0} {1:,.2f} does not fit, and this bank "
                "declines rather than force-posts, so nothing was posted.".format(
                    c, credit["posted"]))
    after = (" Posting the " + what + " of {0} {1:,.2f} takes the outstanding balance to "
             "{0} {2:,.2f} against a limit of {0} {3:,.2f}, so the available credit limit "
             "is {0} {4:,.2f}.".format(c, credit["posted"], credit["after_outstanding"],
                                       credit["limit"], credit["after_available"]))
    if credit["forced"]:
        return (before + " There is not enough left for the " + what + ", so it is "
                "force-posted: it is charged even though the credit limit is fully "
                "utilised." + after + " The account is over its limit by {0} {1:,.2f} "
                "(shown as {0} CR {1:,.2f}).".format(c, credit["over_by"]))
    return before + after


class Decision(str, Enum):
    FIRST_FEE = "First fee on activation"
    CANCELLED = "Card cancelled"
    HARD_BLOCK = "Hard block, system initiated"
    DUE = "Due"
    NOT_DUE = "Not due yet"
    NOT_ACTIVATED = "Card not activated"
    HALTED = "Collection halted"
    STOPPED = "Stopped by aging rule"
    REPLACEMENT_FEE = "Replacement card fee"
    INVALID = "Incomplete record"


@dataclass
class Evaluation:
    decision: Decision
    charge_date: date | None = None
    reason: str = ""
    # Every due date this charge settles, earliest first. One for an ordinary
    # cycle; more when a card was off and the years fell due behind it.
    cycles: list = field(default_factory=list)
    # Years that fell due and are not being collected, because the product
    # collects the upcoming year alone.
    dropped: int = 0
    policy_note: str = ""

    @property
    def chargeable(self) -> bool:
        return self.decision in (Decision.FIRST_FEE, Decision.DUE)


@dataclass
class ProcessResult:
    evaluation: Evaluation
    breakdown: FeeBreakdown | None = None
    deduction_record: dict | None = None
    updated_row: dict | None = None
    trail: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def collected(self) -> bool:
        """Did money actually move? A row can change without a fee being taken:
        a hard block writes the cancellation onto the card and takes nothing."""
        rec = self.deduction_record or {}
        return bool(str(rec.get(S.BANK_FEE, "") or "").strip()
                    or str(rec.get(S.PLASTIC_FEE, "") or "").strip())


def _billing_day(row: dict) -> int:
    raw = str(row.get(S.BILLING_DAY, "")).strip()
    try:
        return int(float(raw))
    except (TypeError, ValueError):
        return 1


def evaluate(row: dict, processing_date: date, config: EngineConfig) -> Evaluation:
    """Decide whether this schedule record owes a fee on the processing date."""
    anniversary = parse_date(row.get(S.ANNIVERSARY))
    activation = parse_date(row.get(S.ACTIVATION))
    next_due = parse_date(row.get(S.NEXT_DUE))

    if anniversary is None:
        return Evaluation(Decision.INVALID, reason="No anniversary date on the record.")

    status = str(row.get(S.CARD_STATUS, "")).strip()

    # The hard block. The card holder's aging has gone past what the bank
    # allows, so the card is cancelled by the system - primary basic / plastic
    # card code C - and card fee charging stops. This stands ahead of the rest
    # because nothing is charged while it lasts: no annual fee, and no fee for
    # the blocking itself.
    # The hard block is found at collection time: TMS is asked on the due date,
    # and that is when the aging stops the card. A card whose aging has gone
    # bad but whose fee is not due yet is left alone until the day it would
    # have been charged.
    hard = hard_blocked_by_aging(row, config)
    reached = ((next_due is not None and processing_date >= next_due)
               or (next_due is None and activation is not None
                   and processing_date >= activation))
    if hard and reached:
        if is_cancelled(row):
            return Evaluation(
                Decision.HARD_BLOCK,
                reason="The card is already hard blocked and cancelled (" + hard
                       + "). Primary basic / plastic card code " + HARD_BLOCK_CODE
                       + " (Cancelled), and card fee charging has stopped, so nothing is "
                         "charged and the due date stands where it stopped. When the "
                         "aging status returns to " + AGING_GOOD + ", a replacement "
                         "plastic card must be issued.")
        return Evaluation(
            Decision.HARD_BLOCK,
            reason="TMS cannot collect on this card: " + hard + ". The card is hard "
                   "blocked, so the system cancels it - primary basic / plastic card "
                   "code " + HARD_BLOCK_CODE + " (Cancelled) - and card fee charging "
                   "stops. No annual fee is taken today and no fee is charged for the "
                   "blocking; the due date stands where it stopped. When the aging "
                   "status returns to " + AGING_GOOD + ", a replacement plastic card "
                   "must be issued before the card can be used again.")

    # A cancelled card is finished. Nothing more is charged on it - not the
    # annual fee, and not a fee for the cancelling - and its due date stands
    # where it stopped.
    if is_cancelled(row):
        when = parse_date(row.get(S.CANCELLED_ON))
        why = str(row.get(S.CANCEL_REASON, "") or "").strip()
        how = str(row.get(S.CANCEL_CHANNEL, "") or "").strip()
        told = ((" Cancelled " + format_date(when) + ".") if when else "")
        told += ((" Reason: " + why + ".") if why else "")
        told += ((" Requested through " + how + ".") if how else "")
        if cancelled_by_hard_block(row):
            # The system cancelled this one over aging, and the aging has since
            # come back to Unclassified: the block is lifted, but the card is not. A
            # replacement plastic has to be issued and activated, and the
            # engine never un-cancels a card on its own.
            waiting = ("" if not awaits_replacement_plastic(row, config) else
                       " The aging status is " + AGING_GOOD + " again, so the hard block "
                       "is lifted and a replacement plastic card must now be issued: "
                       "record the replacement and activate it, and the held annual fee "
                       "is collected on the billing cycle day of the activation month. "
                       "Until then the card stays cancelled - the aging coming good does "
                       "not switch a cancelled card back on by itself.")
            return Evaluation(
                Decision.CANCELLED,
                reason="The system cancelled this card on a hard block, so it is "
                       "cancelled." + told + " Card fee charging has stopped: no annual "
                       "fee is charged while it lasts and no fee is charged for the "
                       "blocking, and the next due date stands where it stopped."
                       + waiting)
        return Evaluation(
            Decision.CANCELLED,
            reason="The card holder asked for this card to be discontinued, so it is "
                   "cancelled." + told + " No annual fee is charged on a cancelled card "
                   "and no cancellation fee is charged for the asking; the next due date "
                   "stands where it stopped. The card account itself is a separate "
                   "matter and may still be live.")

    # No activation, no fee - whatever else the row says. A card holder's
    # non-transactional fees, the annual fee among them, cannot be charged
    # before activation, so a card with no activation date on it at all owes
    # nothing and its schedule does not move. This stands ahead of every other
    # rule because no other rule can override a regulation.
    if activation is None and not ever_activated(row, processing_date):
        off = (" The card is " + status + "." if status
               and status.lower() != ACTIVE_STATUS.lower() else "")
        return Evaluation(
            Decision.NOT_ACTIVATED,
            reason="No card has ever been activated on this account: the row carries no "
                   "activation date and no first activation date." + off
                   + " A card holder's non-transactional fees, the annual fee among "
                     "them, cannot be charged before activation, so there is no fee to "
                     "take and no schedule to move.")

    if config.aging.stop_on_status_enabled and status in config.aging.stop_statuses:
        return Evaluation(
            Decision.STOPPED,
            reason="Aging system stops the charge while the card is " + status + ".")

    # Only a card in force pays an annual fee. Inactive, suspended after a
    # loss, terminated, blocked or closed - the annual fee cannot be deducted,
    # so the next due date stays exactly where it is. The plastic card fee is
    # not affected: the bank charges for the card it issued either way. No
    # cycle is lost; the years that fall due meanwhile are collected together
    # on the first run after the card is back in force.
    if status and status.lower() != ACTIVE_STATUS.lower():
        # The first annual fee is triggered by activation; from then on the
        # schedule rules. A card reported lost, damaged, terminated, closed or
        # temporarily blocked still owes its annual fee when the fee-triggering
        # month comes round, because none of those ends the card holder
        # relationship the fee is charged on. Two things still stop it: a card
        # that was never activated, and the bank's own rule.
        if config.aging.status_stops_fee:
            why = (" on a temporary block (" + block_reason(row) + ")"
                   if is_temporarily_blocked(row) else ", not in force")
            return Evaluation(
                Decision.HALTED,
                reason="The card is " + status + why + ". This bank's rule holds the "
                       "annual fee while a card is off, so it is not deducted and the next "
                       "due date does not move. The years that fall due meanwhile are "
                       "collected together on the first run after it is Active again.")

    if next_due is None:
        # No schedule yet, so the first annual fee is triggered by card activation.
        # A card with no activation date at all has been issued and never switched
        # on: that is a state of its own, not a broken row. Nothing is charged on
        # it - a card's non-transactional fees, the annual fee among them, cannot
        # be charged before activation - and nothing ever will be until the holder
        # activates it, however many anniversaries go by and whatever becomes of
        # the plastic in the meantime.
        if activation is None:                  # caught above; kept for safety
            return Evaluation(
                Decision.NOT_ACTIVATED,
                reason="The card has been issued and never activated: it carries no "
                       "activation date, so there is no first annual fee to charge and "
                       "no schedule to move. A card holder's non-transactional fees, the "
                       "annual fee among them, cannot be charged before activation.")
        if activation > processing_date:
            return Evaluation(
                Decision.NOT_ACTIVATED,
                reason="Card activates on " + format_date(activation)
                       + "; nothing is charged before that.")
        return Evaluation(
            Decision.FIRST_FEE, activation,
            reason="First annual fee, triggered on the activation date "
                   + format_date(activation) + ".")

    if next_due > processing_date:
        return Evaluation(
            Decision.NOT_DUE,
            reason="Next due date is " + format_date(next_due)
                   + "; that period is already paid.")

    # A replaced or renewed card does not collect until the new plastic is
    # activated, even once the due date has passed. The cycle is not lost: the
    # next run after activation picks it up.
    # A product upgrade or downgrade is the exception: the card holder is
    # already a customer and the card is in force, so the new product is billed
    # on the billing cycle day of its new anniversary, whatever day the new
    # plastic reaches the holder's hand.
    # A card holder who has never switched a card on owes nothing until they
    # do. One who has is a different matter: the replacement or renewed plastic
    # on its way to them does not hold the annual fee up, because the fee is on
    # the relationship and the anniversary it has always run on, not on the
    # piece of plastic in the post.
    if (activation is not None and activation > processing_date
            and not upgrade_pending(row)
            and not ever_activated(row, processing_date)):
        return Evaluation(
            Decision.HALTED,
            reason="Next due date " + format_date(next_due) + " has arrived, but no card "
                   "has ever been activated on this account; the one issued activates on "
                   + format_date(activation) + ". The first annual fee is triggered by "
                   "that first activation, so collection waits for it.")

    # Every year that fell due on or before today, not just the first. A card
    # that was off for three anniversaries owes three annual fees, and they are
    # collected in one charge on the run after it comes back.
    cycles = [next_due]
    following = next_due_date(next_due, anniversary.month, _billing_day(row))
    while following <= processing_date:
        cycles.append(following)
        following = next_due_date(following, anniversary.month, _billing_day(row))

    # A card that was off while a fee fell due, and was given a new plastic
    # after it, does not pay on the day the card holder switches that plastic
    # on: what was held falls on the billing-cycle day of the month it was
    # activated in. The new plastic has to be younger than the held fee - a
    # replacement issued before the fee fell due is an ordinary card that paid
    # on time, and a card re-issued on a product move is never held at all.
    replaced = parse_date(row.get(S.REPLACEMENT))
    if (activation is not None and activation > cycles[0]
            and processing_date >= activation
            and replaced is not None and replaced >= cycles[0]
            and not upgrade_pending(row)):
        resume = resume_on(activation, _billing_day(row))
        if processing_date < resume:
            return Evaluation(
                Decision.NOT_DUE,
                reason="The fee due " + format_date(cycles[0]) + " was held while the "
                       "card was off. The card was activated on " + format_date(activation)
                       + ", and no fee is charged upon activation: it falls on the "
                         "billing-cycle day of that month, " + format_date(resume) + ".")

    if len(cycles) == 1:
        return Evaluation(Decision.DUE, next_due, cycles=cycles,
                          reason="Next due date " + format_date(next_due) + " has arrived.")

    # More than one year has gone by, so the product's own rule decides what is
    # collected: every pending year, or the current one alone.
    rules = config.rules_for(row.get(S.PRODUCT))
    if rules.upcoming_only:
        dropped = len(cycles) - 1
        kept = cycles[-1:]
        note = ("This product collects the upcoming/current year alone, so the "
                + str(dropped) + " year(s) that fell due while the card was dormant ("
                + ", ".join(format_date(c) for c in cycles[:-1])
                + ") are not added to this collection. The schedule moves past them.")
        return Evaluation(
            Decision.DUE, kept[0], cycles=kept, dropped=dropped, policy_note=note,
            reason="Next due date " + format_date(next_due) + " has arrived, and "
                   + str(dropped) + " further year(s) fell due behind it. "
                   + rules.pending_label + ": only "
                   + format_date(kept[0]) + " is collected.")

    return Evaluation(
        Decision.DUE, next_due, cycles=cycles,
        reason="Next due date " + format_date(next_due) + " has arrived, and "
               + str(len(cycles) - 1) + " further year(s) fell due behind it ("
               + ", ".join(format_date(c) for c in cycles[1:]) + "). "
               + rules.pending_label + ": " + str(len(cycles))
               + " missed years are collected together.")


def _remark(evaluation: Evaluation, row: dict, config: EngineConfig,
            upgrade: dict | None = None, credit: dict | None = None) -> str:
    """The Reason / Remarks line, naming the state the charge was taken in."""
    base = _base_remark(evaluation, row, config, upgrade)
    # Only the exceptional posting is spelled out here. An ordinary one already
    # has its figures in the Available Credit Limit column beside it.
    if credit and credit["forced"]:
        base = ("No available credit limit, so the fee was force-posted. "
                + credit_story(credit) + " " + base)
    if not charged_while_off(row, config):
        return base
    status = str(row.get(S.CARD_STATUS, "")).strip()
    if is_temporarily_blocked(row):
        return ("Card temporarily blocked - " + block_reason(row)
                + ". Card status: " + status
                + ". The block stops the card, not the card holder relationship, so the "
                  "annual fee is still collected on its due date. " + base)
    return ("Card status: " + status + " at the time of the charge. The annual fee is "
            "deducted on the predefined schedule whatever the card's status, so it was "
            "collected as configured. " + base)


def _base_remark(evaluation: Evaluation, row: dict, config: EngineConfig,
                 upgrade: dict | None = None) -> str:
    """The Reason / Remarks line on a deduction record, kept to the point.

    The validity years used to be spelled out here; they are already in the
    row's own expiry date, so the remark only says what triggered the charge.
    """
    if upgrade:
        # The move says it in the order the money moves: back first, out second.
        line = ("Product " + upgrade["verb"] + " from " + upgrade["product"] + " to "
                + str(row.get(S.PRODUCT, "")).strip() + ". ")
        if upgrade["months"]:
            line += ("Unused {0} fee {1} {2:,.2f} ({3} month(s), {4} to {5}) is refunded "
                     "at EOD first, then the {6} annual fee is deducted from the new "
                     "anniversary {7}.".format(
                         upgrade["product"], upgrade["currency"], upgrade["amount"],
                         upgrade["months"], format_date(evaluation.charge_date),
                         format_date(upgrade["paid_through"]),
                         str(row.get(S.PRODUCT, "")).strip(),
                         format_date(row.get(S.ANNIVERSARY))))
        else:
            line += upgrade["reason"]
        return line
    if evaluation.decision is Decision.FIRST_FEE:
        line = "On Card Activation Date"
        rules = config.rules_for(row.get(S.PRODUCT))
        if rules.from_activation or rules.upcoming_only:
            line += (". " + rules.start_label + ", " + rules.pending_label.lower()
                     + ": the dormant years before it are not collected.")
        return line
    if evaluation.dropped:
        return ("{0} dormant year(s) not collected - this product collects the "
                "upcoming/current year alone".format(evaluation.dropped))
    if len(evaluation.cycles) > 1:
        return "{0} missed year(s) collected together on reactivation".format(
            len(evaluation.cycles))
    return "Scheduled"


CANCELLED_STATUS = "Cancelled"


def aging_phrase(row: dict) -> str:
    """The card holder's aging as the cancellation reason states it."""
    said = []
    score = aging_score(row)
    if score is not None:
        said.append("aging score " + str(score))
    if aging_status(row):
        said.append("aging status " + aging_status(row))
    return ", ".join(said)


def hard_block_reason(row: dict, tms_succeeds: bool = True) -> str:
    """What the CMS records as the reason the system cancelled this card."""
    tms = "" if tms_succeeds else "TMS failed, "
    said = aging_phrase(row)
    return ("Hard block, system initiated - " + tms + (said + "; " if said else "")
            + "primary basic / plastic card code " + HARD_BLOCK_CODE + " (Cancelled), "
            "so card fee charging stops until the aging status returns to " + AGING_GOOD)


def _hard_block(row: dict, processing_date: date, config: EngineConfig,
                evaluation: Evaluation, trail: list,
                tms_succeeds: bool = True) -> ProcessResult:
    """Cancel a hard blocked card and stop its fee charging.

    Nothing is charged: the record is written so the night is accounted for,
    but it carries no amount, and the next due date stands where it stopped.
    A card already hard blocked is left exactly as it is - the cancellation is
    written once, not again every night the run passes over it.
    """
    if is_cancelled(row):
        trail.append((
            "Card fee charging stopped",
            "Already cancelled on this hard block, so there is nothing to write: no fee "
            "is taken and the due date does not move. It takes a replacement plastic "
            "card to put the card back in use once the aging status is "
            + AGING_GOOD + " again."))
        return ProcessResult(evaluation, trail=trail)

    why = hard_block_reason(row, tms_succeeds)
    status = CANCELLED_STATUS + " - Hard Block, system initiated"

    trail.append((
        "Request TMS to deduct " + DASH + " " + status,
        "Not asked. " + (evaluation.reason or why)))

    record = dict(row)
    record[S.TODAY] = format_date(processing_date)
    record[S.CARD_STATUS] = CANCELLED_STATUS
    record[S.CANCELLED_ON] = format_date(processing_date)
    record[S.CANCEL_REASON] = why
    record[S.CANCEL_CHANNEL] = HARD_BLOCK_CHANNEL
    # No amount on the record: a hard block takes nothing, so nothing here can
    # be read as collected.
    record[S.BANK_FEE] = ""
    record[S.PLASTIC_FEE] = ""
    record[S.REFUND] = ""
    record[S.FEE_STATUS] = status
    record[S.REMARKS] = (
        "Card status: " + status + ". " + why[0].upper() + why[1:]
        + ". No annual fee was taken and no fee was charged for the blocking; the "
          "schedule was not advanced. When the aging status returns to " + AGING_GOOD
        + ", a replacement plastic card must be issued and activated, and the held "
          "annual fee is collected on the billing cycle day of that month.")
    record.setdefault(S.AVAILABLE, "")
    record.setdefault(S.REPLACEMENT, "")
    record.setdefault(S.BLOCK_REASON, "")

    updated = dict(row)
    updated[S.CARD_STATUS] = CANCELLED_STATUS
    updated[S.CANCELLED_ON] = format_date(processing_date)
    updated[S.CANCEL_REASON] = why
    updated[S.CANCEL_CHANNEL] = HARD_BLOCK_CHANNEL
    updated[S.TODAY] = format_date(processing_date)

    trail.append((
        "Record fee collection history",
        "Written with no amount " + DASH + " the card was cancelled on a hard block, so "
        "there is nothing to collect."))
    trail.append((
        "Update CMS table",
        "Card status " + CANCELLED_STATUS + ", cancelled " + format_date(processing_date)
        + ", primary basic / plastic card code " + HARD_BLOCK_CODE
        + ". Cancellation channel " + HARD_BLOCK_CHANNEL + ". The next due date stands "
          "at " + (format_date(parse_date(row.get(S.NEXT_DUE))) or DASH) + "."))
    trail.append(("Proceed to next record", ""))

    return ProcessResult(evaluation, None, record, updated, trail)


def process(row: dict, processing_date: date, config: EngineConfig,
            tms_succeeds: bool = True,
            paid_reference: float | None = None) -> ProcessResult:
    """Run one schedule record through the whole flow.

    paid_reference is what the card holder was actually charged for the year it
    last paid for, where the run knows it. Only a product upgrade or downgrade
    reads it: the unused months of that charge are what the refund is a share of.
    """
    trail: list = []
    evaluation = evaluate(row, processing_date, config)
    trail.append(("Filter data from CMS", evaluation.reason))

    if evaluation.decision is Decision.HARD_BLOCK:
        return _hard_block(row, processing_date, config, evaluation, trail, tms_succeeds)

    if not evaluation.chargeable:
        return ProcessResult(evaluation, trail=trail)

    anniversary = parse_date(row[S.ANNIVERSARY])
    charge_date = evaluation.charge_date
    billing_day = _billing_day(row)

    # Flagged, never blocked: the workbook states no rule for charging past expiry.
    warnings: list = []
    expiry = parse_date(row.get(S.EXPIRY))
    if expiry and charge_date > expiry:
        warnings.append(
            "Charge date " + format_date(charge_date) + " is after the card expiry date "
            + format_date(expiry) + ". No rule in the workbook covers this.")

    product = row.get(S.PRODUCT)
    plan = None

    # A product upgrade or downgrade is not a new card. Its anniversary has
    # just moved, so the waiver schedule would read it as a card in its first
    # year and give the new product away; the waiver years belong to the life
    # the card has already had, so the new product's fee is charged in full.
    if charged_while_off(row, config):
        off_status = str(row.get(S.CARD_STATUS, "")).strip()
        if is_temporarily_blocked(row):
            trail.append((
                "Temporary block " + DASH + " " + off_status,
                block_reason(row) + ". The card cannot transact, but no plastic is owed "
                "and the card holder relationship stands, so the annual fee is still "
                "collected on its due date. Switch \u201ca card\u2019s status holds its "
                "annual fee\u201d on in Configuration to halt it instead, and the years "
                "that fall due while the card is off are collected together when it is "
                "back in force."))
        else:
            trail.append((
                "Card status " + DASH + " " + off_status,
                "The card is " + off_status + " and the fee-triggering month has come "
                "round. The first annual fee is triggered by activation; after that the "
                "schedule rules, whatever the card's status says, so the fee is deducted "
                "as configured. Switch \u201ca card\u2019s status holds its annual "
                "fee\u201d on in Configuration to halt it instead."))

    rules = config.rules_for(product)
    if evaluation.policy_note:
        trail.append(("Check pending or current year " + DASH + " "
                      + rules.pending_label, evaluation.policy_note))

    upgrade = upgrade_reversal(row, config, charge_date, paid_reference)
    force = max_waiver_year(config, product) if upgrade_pending(row) else None
    if upgrade:
        trail.append((
            upgrade["label"] + " " + DASH + " " + upgrade["product"] + " to "
            + str(product or "").strip(),
            "The card holder moved product on "
            + (format_date(row.get(S.UPGRADE_DATE)) or "request")
            + ". The new anniversary is " + format_date(anniversary)
            + ", so the new product falls due on " + format_date(charge_date)
            + ". It is charged in full: " + upgrade["a"] + " is not a card in "
            "its first year."))

    if evaluation.decision is Decision.FIRST_FEE:
        # The Annual Fee Business Flow: compare the activation date with the
        # card's first anniversary, then bill the cycles that answer to.
        plan = activation_mod.plan(anniversary, charge_date, billing_day,
                                   max_waiver_year(config, product), rules)
        trail.append((
            "Card Activation Date " + DASH + " Card First Anniversary Date",
            "First anniversary " + format_date(plan.first_anniversary) + " " + DASH + " "
            + plan.branch + "."))
        if plan.over_a_year:
            trail.append((
                "Check pending or current year Fee / Charge Configuration",
                "This product counts from the " + rules.start_label.lower()
                + " and collects " + rules.collects_phrase + ". "
                + (plan.reason if plan.reason else
                   "Every year that elapsed before the activation is collected with the "
                   "year ahead.")))

        parts = [calculate(config, anniversary, charge_date, product,
                           force if force is not None else c.card_year)
                 for c in plan.cycles]

        if plan.pending:
            trail.append((
                "Calculate for pending",
                "{0} pending year(s): {1}.".format(
                    len(plan.pending),
                    "; ".join("year {0} {1} = {2} {3:,.2f}".format(
                        c.card_year, format_range((c.start, c.end)),
                        b.currency, b.amount)
                        for c, b in zip(plan.cycles, parts) if c.is_pending))))

        up_cycle, up_part = plan.upcoming, parts[-1]
        trail.append((
            "Calculate for upcoming",
            "Year {0} {1} = {2} {3:,.2f}.".format(
                up_cycle.card_year, format_range((up_cycle.start, up_cycle.end)),
                up_part.currency, up_part.amount)))

        label = ("{0} pending year(s) + upcoming year".format(len(plan.pending))
                 if plan.pending else "Upcoming 1 year fee")
        breakdown = combine(parts, label) if len(parts) > 1 else parts[0]
        trail.append((
            "Annual Fee / Charge Calculation",
            "{0} {1:,.2f} over {2} year(s).".format(
                breakdown.currency, breakdown.gross_charge, len(parts))))
    else:
        # One charge per year that fell due. Each year is priced on its own due
        # date, so each carries its own waiver percentage - a card that missed
        # year 2 and year 3 pays 20% then 50%, not twice the same year.
        cycles = evaluation.cycles or [charge_date]
        parts = [calculate(config, anniversary, when, product, force) for when in cycles]
        if len(parts) > 1:
            trail.append((
                "Count the missed years",
                "{0} annual fees fell due while the card was off: {1}.".format(
                    len(parts),
                    "; ".join("{0} (year {1}) = {2} {3:,.2f}".format(
                        format_date(when), part.card_year, part.currency, part.net_charge)
                        for when, part in zip(cycles, parts)))))
            breakdown = combine(parts, "{0} missed year(s)".format(len(parts)))
        else:
            breakdown = parts[0]
        detail = "{0} {1:,.2f} configured".format(breakdown.currency, breakdown.gross_charge)
        if breakdown.notes:
            detail += " " + DASH + " " + "; ".join(breakdown.notes)
        trail.append(("Annual Fee / Charge Calculation", detail))

    # Judge the waiver on what the calculation actually did, not on a flag:
    # a multi-cycle activation charge can be waived even when a single year is not.
    if breakdown.waived > 0:
        trail.append((
            "Check waiver " + DASH + " Yes",
            "Pays {0}% of {1} {2:,.2f}; {1} {3:,.2f} waived.".format(
                breakdown.payable_pct, breakdown.currency,
                breakdown.gross_charge, breakdown.waived)))
    else:
        trail.append(("Check waiver " + DASH + " No",
                      "No waiver applies; the full charge stands."))

    if plan is not None:
        new_next_due = plan.next_due
        cover_1 = format_range(plan.covers)
    else:
        # The schedule moves past the last year paid, not just the first, so a
        # catch-up charge leaves the card standing at the right due date.
        last_cycle = (evaluation.cycles or [charge_date])[-1]
        new_next_due = next_due_date(last_cycle, anniversary.month, billing_day)
        cover_1 = format_range(coverage_primary(charge_date, new_next_due))

    # The period just bought can run past the card's expiry date. The fee is
    # still correct; what it means is that a renewed card is needed before then,
    # and on its activation no annual fee is due, only the plastic card fee.
    if expiry and charge_date <= expiry < new_next_due:
        warnings.append(
            "Card expiry " + format_date(expiry) + " falls inside the period just paid ("
            + cover_1 + "). A renewed card is needed before then; on its activation no "
            "annual fee is due, only the plastic card fee.")

    refund = round(upgrade["amount"], 2) if upgrade else 0.0

    if upgrade:
        trail.append((
            ("Reverse the unused fee of " + upgrade["product"] + " " + DASH
             + " refunded first") if refund else
            ("Nothing unused on " + upgrade["product"] + " " + DASH + " no refund"),
            upgrade["reason"]))

    # What actually reaches the card account: the fee, less anything refunded
    # at the same end of day.
    posted = round(breakdown.amount - refund, 2)
    credit = credit_state(row, posted, config)
    if credit:
        if credit["forced"] and credit["allowed"]:
            title = ("Force-post the " + ("fee" if posted else "charge") + " " + DASH
                     + " no available credit limit")
        elif credit["forced"]:
            title = "Declined " + DASH + " no available credit limit"
        else:
            title = "Check the available credit limit " + DASH + " it covers the fee"
        trail.append((title, credit_story(credit)))

    # A card whose credit line will not take the fee is declined where the bank
    # does not force-post. It travels the same road as a TMS decline: nothing
    # posted, nothing advanced, due again on the next run.
    posted_ok = tms_succeeds and (credit is None or credit["allowed"])

    status = "Success" if posted_ok else "Failed"
    movement = "{0} {1:,.2f} on {2}.".format(breakdown.currency, breakdown.amount,
                                             format_date(charge_date))
    if refund:
        movement = ("{0} {1:,.2f} refunded first, then {0} {2:,.2f} deducted on {3} "
                    "{4} net {0} {5:,.2f} out of the account.".format(
                        breakdown.currency, refund, breakdown.amount,
                        format_date(charge_date), DASH, posted))
    trail.append(("Request TMS to deduct " + DASH + " " + status, movement))

    # The deduction record is the schedule row as it stood, plus the outcome.
    record = dict(row)
    record[S.TODAY] = format_date(processing_date)
    record[S.COVER_1] = cover_1
    # A declined deduction takes no money: the record is kept as history, but
    # it carries no amount, so nothing can be read as collected.
    record[S.BANK_FEE] = "{0:,.2f}".format(breakdown.amount) if posted_ok else ""
    record[S.PLASTIC_FEE] = ""
    record[S.REFUND] = "{0:,.2f}".format(refund) if (refund and posted_ok) else ""
    record[S.FEE_STATUS] = status
    if posted_ok:
        record[S.REMARKS] = _remark(evaluation, row, config, upgrade, credit)
    elif tms_succeeds:
        record[S.REMARKS] = (
            "No available credit limit and this bank does not force-post, so the "
            + "{0} {1:,.2f} annual fee was declined. ".format(credit["currency"], posted)
            + credit_story(credit)
            + " The schedule was not advanced; the charge falls due again on the next run.")
    else:
        record[S.REMARKS] = ("TMS declined the deduction. No fee was taken and the schedule "
                             "was not advanced; the charge falls due again on the next run.")
    # The credit line as it stands once the posting has been made: that is what
    # the fee did to the account. A declined charge leaves it exactly as it was.
    if credit:
        record[S.OUTSTANDING] = "{0:,.2f}".format(
            credit["after_outstanding"] if posted_ok else credit["outstanding"])
        record[S.AVAILABLE] = "{0:,.2f}".format(
            credit["after_available"] if posted_ok else credit["available"])
    else:
        record.setdefault(S.AVAILABLE, "")
    record.setdefault(S.REPLACEMENT, "")
    record.setdefault(S.BLOCK_REASON, "")
    # How the amount was arrived at, carried with the record so the deduction
    # table can show the split. Not a column: the CSV and the grid ignore it.
    record[CALC_KEY] = {
        "currency": breakdown.currency,
        "year": breakdown.card_year,
        "payable_pct": breakdown.payable_pct,
        "gross": breakdown.gross_charge,
        "waived": breakdown.waived,
        "net": breakdown.net_charge,
        "fee": breakdown.fee_component,
        "vat": breakdown.vat_component,
        "vat_mode": breakdown.vat_mode,
    }

    if not posted_ok:
        trail.append(("Record fee collection history",
                      "Not written " + DASH + " the deduction failed."))
        return ProcessResult(evaluation, breakdown, record, None, trail, warnings)

    trail.append(("Record fee collection history",
                  "Written to the Fee / Charge Deduction table, covering " + cover_1 + "."))

    previous_due = parse_date(row.get(S.NEXT_DUE))
    paid_to = (evaluation.cycles or [charge_date])[-1]
    updated = dict(row)
    # The latest year paid is the one the row now reports, which for an
    # ordinary single cycle is the due date that just came round.
    updated[S.LAST_DUE] = format_date(paid_to) if evaluation.cycles else (
        format_date(previous_due) if previous_due else "")
    # The day the fee was actually taken, which is not always the day it fell
    # due: a retry the next morning, or a cycle held while the card was off and
    # collected when it came back, is charged on the day the money moved.
    updated[S.LAST_CHARGED] = format_date(processing_date)
    updated[S.NEXT_DUE] = format_date(new_next_due)
    updated[S.TODAY] = format_date(processing_date)
    # The row now stands at the *next* due date, so its cover must read forward
    # from that date - not stay on the period this charge just bought.
    updated[S.COVER_1] = format_range(
        coverage_upcoming(new_next_due, anniversary.month, billing_day))

    if evaluation.decision is Decision.FIRST_FEE and not updated.get(S.FIRST_ACTIVATION):
        # The first annual fee is triggered by the first activation, so this is
        # the day the account was switched on. It is written once and never
        # moved again: a replacement activation is the plastic's, not the
        # account's.
        updated[S.FIRST_ACTIVATION] = format_date(charge_date)

    if upgrade:
        # The move is settled: the refund has been paid, so the row stops
        # carrying the old product and the day the move was asked for.
        updated[S.UPGRADE_FROM] = ""
        updated[S.UPGRADE_DATE] = ""

    if credit:
        # The fee is on the account now, so the card carries the new balance.
        updated[S.OUTSTANDING] = "{0:,.2f}".format(credit["after_outstanding"])

    trail.append((
        "Update CMS table",
        "Next due date {0}, last due date {1}, last fee charged date {2}.{3}".format(
            format_date(new_next_due), updated[S.LAST_DUE] or DASH, format_date(charge_date),
            (" The " + upgrade["noun"] + " is settled, so the card now stands on "
             + str(row.get(S.PRODUCT, "")).strip() + " alone.") if upgrade else "")))
    trail.append(("Proceed to next record", ""))

    return ProcessResult(evaluation, breakdown, record, updated, trail, warnings)


def replacement_key(holder: str, created: date) -> str:
    return str(holder).strip() + "|" + created.isoformat()


def charged_replacements(deductions: list) -> set:
    """Replacement fees already taken, so a nightly run never doubles up."""
    done = set()
    for rec in deductions or []:
        if str(rec.get(S.FEE_TYPE, "")).strip().lower() != "replacement fee":
            continue
        when = parse_date(rec.get(S.REPLACEMENT))
        if when:
            done.add(replacement_key(rec.get(S.CARD_HOLDER, ""), when))
    return done


def process_replacement(row: dict, processing_date: date, config: EngineConfig,
                        already: set, tms_succeeds: bool = True) -> ProcessResult | None:
    """The plastic card fee, charged at EOD on the day the new card is issued.

    Issuing the plastic is what the bank charges for, so the fee falls due at
    end of day on the issue date - the card is still Inactive, and the fee is
    owed all the same. Where the holder already had the card in hand on a later
    date, that activation day is the day it falls due instead. Either way it is
    a one-off on that plastic, not a recurring fee, so it never moves the
    annual fee's next due date.
    """
    created = parse_date(row.get(S.REPLACEMENT))
    if created is None:
        return None
    if is_cancelled(row):
        return None          # nothing is charged on a cancelled card
    activated = parse_date(row.get(S.ACTIVATION))

    # A card holder who has never activated a card on this account owes nothing
    # at all, the plastic card fee included: a card's non-transactional fees
    # cannot be charged before activation, and an issuance fee is one of them.
    # The card replaced after a loss is a different thing - that holder has
    # activated a card, and the row carries the date to say so - so the bank
    # still charges for the plastic it issues there.
    if activated is None:
        return ProcessResult(
            Evaluation(Decision.NOT_ACTIVATED, created,
                       reason="A new plastic was created on " + format_date(created)
                              + ", but this card has never been activated - the row "
                                "carries no activation date at all. A card's "
                                "non-transactional fees cannot be charged before "
                                "activation, so the plastic card fee waits with the "
                                "annual fee until the card holder switches a card on."),
            None, None, None,
            [("Filter data from CMS",
              "New plastic created " + format_date(created)
              + "; the card has never been activated."),
             ("Replacement / plastic card fee " + DASH + " not charged",
              "Nothing is charged on a card that has never been activated, the plastic "
              "card fee included. It falls due at end of day on the activation date, "
              "whenever that comes."),
             ("Proceed to next record", "")],
            [])

    # An activation date older than the plastic belongs to the card it replaced.
    on_activation = activated is not None and activated >= created
    due = activated if on_activation else created
    if due > processing_date:
        return None          # the plastic is not made yet
    if replacement_key(row.get(S.CARD_HOLDER, ""), created) in already:
        return None

    # A product that states its own plastic fee charges that; otherwise the
    # single Fee/Charge configuration supplies it.
    profile = config.profile_for(row.get(S.PRODUCT))
    amount = float(profile.replacement_fee if profile else config.fee.replacement_fee)
    currency = config.fee.currency
    day_name = "activation date" if on_activation else "card issue date"
    seen = ("; the holder activated it " + format_date(activated)) if on_activation else ""
    evaluation = Evaluation(
        Decision.REPLACEMENT_FEE, due,
        reason="Replacement card issued " + format_date(created) + seen
               + "; the plastic card fee falls due at end of day on the " + day_name
               + ", " + format_date(due) + ".")

    trail = [("Filter data from CMS", evaluation.reason),
             ("Replacement / plastic card fee",
              "{0} {1:,.2f} at EOD on the {2}, {3}.".format(
                  currency, amount, day_name, format_date(due))),
             ("Check waiver " + DASH + " No", "A plastic card fee carries no waiver.")]

    # The plastic fee is posted to the same card account as the annual fee, so
    # it meets the same credit line - and is force-posted the same way.
    credit = credit_state(row, amount, config)
    if credit:
        trail.append((
            ("Force-post the plastic card fee " + DASH + " no available credit limit")
            if (credit["forced"] and credit["allowed"]) else
            ("Declined " + DASH + " no available credit limit") if credit["forced"] else
            ("Check the available credit limit " + DASH + " it covers the fee"),
            credit_story(credit, "plastic card fee")))
    posted_ok = tms_succeeds and (credit is None or credit["allowed"])

    status = "Success" if posted_ok else "Failed"
    trail.append(("Request TMS to deduct " + DASH + " " + status,
                  "{0} {1:,.2f} on {2}.".format(currency, amount, format_date(due))))

    record = dict(row)
    record[S.FEE_TYPE] = "Replacement Fee"
    record[S.TODAY] = format_date(processing_date)
    record[S.COVER_1] = ""
    # The plastic card fee goes in its own column: Bank Fees/Charge and the
    # Fee/Charged Status belong to the annual fee, which is untouched here.
    record[S.BANK_FEE] = ""
    record[S.PLASTIC_FEE] = "{0:,.2f}".format(amount) if posted_ok else ""
    record[S.REFUND] = ""
    record[S.FEE_STATUS] = S.STATUS_PENDING if posted_ok else "Failed"
    if credit:
        record[S.OUTSTANDING] = "{0:,.2f}".format(
            credit["after_outstanding"] if posted_ok else credit["outstanding"])
        record[S.AVAILABLE] = "{0:,.2f}".format(
            credit["after_available"] if posted_ok else credit["available"])
    else:
        record.setdefault(S.AVAILABLE, "")
    record[S.REPLACEMENT] = format_date(created)
    lead = ("Card reported lost. " if is_lost_marked(row.get(S.CARD_STATUS)) else "")
    if posted_ok:
        record[S.REMARKS] = (
            lead + "Replacement card created " + format_date(created)
            + ". A replacement fee of " + currency + " {0:,.2f}".format(amount)
            + " is deducted at end of day of the " + day_name + ", " + format_date(due)
            + ((". No available credit limit, so it was force-posted. "
                + credit_story(credit, "plastic card fee"))
               if (credit and credit["forced"]) else ""))
    elif tms_succeeds:
        record[S.REMARKS] = (
            lead + "Replacement card created " + format_date(created)
            + ". No available credit limit and this bank does not force-post, so the "
            + currency + " {0:,.2f}".format(amount) + " plastic card fee was declined. "
            + credit_story(credit, "plastic card fee"))
    else:
        record[S.REMARKS] = (
            lead + "Replacement card created " + format_date(created) + ". TMS declined the "
            + currency + " {0:,.2f}".format(amount) + " plastic card fee; nothing was taken.")

    if not posted_ok:
        trail.append(("Record fee collection history",
                      "Not written " + DASH + " the deduction failed."))
        return ProcessResult(evaluation, None, record, None, trail, [])

    trail.append(("Record fee collection history",
                  "Written to the Fee / Charge Deduction table as a replacement fee."))
    trail.append(("Update CMS table",
                  "No change " + DASH + " a plastic fee does not move the annual due dates."))
    trail.append(("Proceed to next record", ""))

    # The schedule row is unchanged apart from the date the run happened - and
    # the balance, because the plastic fee is on the account now.
    updated = dict(row)
    updated[S.TODAY] = format_date(processing_date)
    if credit:
        updated[S.OUTSTANDING] = "{0:,.2f}".format(credit["after_outstanding"])
    return ProcessResult(evaluation, None, record, updated, trail, [])


def last_annual_amount(deductions: list, holder: str, cycle_date: date | None):
    """What this card holder was actually charged for the year due on cycle_date.

    Read off the session's own deduction history, so the refund on a product
    upgrade or downgrade pays back a share of the money that really left the
    account rather than a share of what the configuration says a year costs.
    """
    if cycle_date is None:
        return None
    for rec in reversed(deductions or []):
        if str(rec.get(S.CARD_HOLDER, "")).strip() != str(holder or "").strip():
            continue
        if str(rec.get(S.FEE_TYPE, "")).strip().lower() == "replacement fee":
            continue
        if str(rec.get(S.FEE_STATUS, "")).strip().lower() == "failed":
            continue
        if parse_date(rec.get(S.NEXT_DUE)) != cycle_date:
            continue
        raw = str(rec.get(S.BANK_FEE, "")).replace(",", "").strip()
        try:
            amount = float(raw) if raw else 0.0
        except ValueError:
            amount = 0.0
        if amount:
            return amount
    return None


@dataclass
class BatchResult:
    processing_date: date
    schedule: list
    new_records: list
    results: list
    charged: int = 0
    skipped: int = 0


def run_batch(schedule: list, processing_date: date, config: EngineConfig,
              tms_succeeds: bool = True, only_index: int | None = None,
              deductions: list | None = None) -> BatchResult:
    """Process every schedule record whose next due date has arrived."""
    out_schedule: list = []
    records: list = []
    results: list = []
    charged = skipped = 0
    already = charged_replacements(deductions)

    for i, row in enumerate(schedule):
        if only_index is not None and i != only_index:
            out_schedule.append(dict(row))
            continue

        # The plastic card fee is taken on the activation date, separately from
        # the recurring annual fee. It runs before the status is put back, so
        # the record can still say why the card was off - lost, or otherwise.
        plastic = process_replacement(row, processing_date, config, already, tms_succeeds)
        if plastic is not None:
            results.append((i, plastic))
            if plastic.updated_row:
                row = plastic.updated_row
                records.append(plastic.deduction_record)
                already.add(replacement_key(row.get(S.CARD_HOLDER, ""),
                                            parse_date(row.get(S.REPLACEMENT))))
                charged += 1
            elif plastic.deduction_record:
                records.append(plastic.deduction_record)

        # The card is judged as it stood when the day began. A card that is off
        # pays no annual fee today, however the day ends.
        paid_reference = (last_annual_amount(deductions, row.get(S.CARD_HOLDER, ""),
                                             paid_year_start(row))
                          if upgrade_pending(row) else None)
        result = process(row, processing_date, config, tms_succeeds, paid_reference)
        results.append((i, result))
        if result.updated_row:
            out_row = result.updated_row
            records.append(result.deduction_record)
            # A hard block writes the cancellation onto the card and takes
            # nothing, so the row changes without a fee being collected.
            if result.collected:
                charged += 1
            else:
                skipped += 1
        else:
            out_row = dict(row)
            if result.deduction_record:
                records.append(result.deduction_record)
            skipped += 1

        # A card that is off - suspended after a loss, or terminated because it
        # was damaged or expired - comes back into force at the close of the day
        # its new plastic is activated. It happens after the run, not before, so
        # the annual fee is never collected on the strength of a status the card
        # only reaches at the end of the day: collection resumes on the next run.
        if reinstates_on_activation(row, processing_date, config):
            out_row[S.CARD_STATUS] = ACTIVE_STATUS

        out_schedule.append(out_row)

    return BatchResult(processing_date, out_schedule, records, results, charged, skipped)
