"""What actually happened to a card on a given cycle.

The workbook carries the story in Reason/Remarks and Card Replacement date:
a first activation, a routine cycle, a damaged card replaced, or a card that
expired and was renewed. This module reads that text and names the scenario,
so the deduction table and the engine can both label a row the same way.

Nothing here invents a rule. It classifies what the sheet already says, and
the engine falls back to classifying from the record's own dates when a row
carries no remarks.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import schema as S
from .config import AGING_GOOD
from .dateutils import format_date, parse_date

# key -> (label, pill kind, what it means)
SCENARIOS = {
    "activation": ("First activation", "ok",
                   "The first annual fee, charged on the card activation date."),
    "scheduled": ("Scheduled", "ok",
                  "A routine annual cycle on the billing-cycle day."),
    "lost": ("Lost card replaced", "note",
             "The card was reported lost and suspended. A new plastic with a different PAN "
             "is issued; the anniversary date will be unchanged, so the paid period still "
             "stands."),
    "replacement": ("Card Replaced", "note",
                    "While card damaged, lost or replaced, a new PAN is issued; but "
                    "the anniversary date will be unchanged, so the paid period still "
                    "stands."),
    "upgrade": ("Product upgrade", "note",
                "The card holder moved up to a higher product. The card is re-issued "
                "against a new anniversary, the unused months of the old product's year "
                "are refunded first, and the new product's annual fee is deducted after "
                "it, at the same end of day."),
    "downgrade": ("Product downgrade", "note",
                  "The card holder moved down to a lower product. It settles exactly as "
                  "an upgrade does, and in the same order: the card is re-issued against "
                  "a new anniversary, the unused months of the old product's year are "
                  "refunded first, and the new product's annual fee is deducted after "
                  "it, at the same end of day."),
    "change": ("Product change", "note",
               "The card holder moved to a different product of the same standing. The "
               "unused months of the old product's year are refunded first, and the new "
               "product's annual fee is deducted after it, at the same end of day."),
    "cancelled": ("Card cancelled", "skip",
                  "The card holder asked for this card to be discontinued. The card is "
                  "cancelled: no annual fee is charged on it again, and no fee is "
                  "charged for the cancelling either. The day, the reason and the "
                  "channel the request came in on are recorded against the card. The "
                  "card account itself is a separate matter and may still be live."),
    "hard_block": ("Hard block", "fail",
                   "The card holder's aging went past what the bank allows - the aging "
                   "score reached the hard block number, or the aging status landed in a "
                   "classification that stops a card. The system cancels the card, "
                   "primary basic / plastic card code C, and card fee charging stops: "
                   "nothing is charged while it lasts, and no fee is charged for the "
                   "blocking. When the aging status returns to Unclassified a replacement "
                   "plastic card must be issued, and the held annual fee is collected on "
                   "the billing cycle day of the month it is activated in."),
    "blocked": ("Temporary block", "note",
                "The card is blocked for a while - the card holder asked for it, the "
                "activity looked fraudulent, or the PIN was entered wrongly more times "
                "than the configured limit. The card cannot transact and its status goes "
                "to Suspended, but no new plastic is owed and the card holder "
                "relationship stands, so the annual fee is still collected on its due "
                "date unless the bank's rule says a block stops that too."),
    "renewal": ("Renewal after expiry", "note",
                "While a card is expired, a renewed card will be issued. Annual Fee "
                "charging will be halted until the renewed card is activated."),
    "halted": ("Collection halted", "fail",
               "The due date has passed but the renewed card is not activated yet. "
               "The cycle is picked up on the first run after activation."),
    "no_charge": ("No annual fee", "skip",
                  "Nothing was charged on this cycle."),
    "unknown": ("Cycle", "skip", "No scenario text on this row."),
}

# The three keys a product move can land on, in the order the text names them:
# "downgrade" is tested first because "upgrade" is a word in its own right and
# would otherwise swallow a sheet that says "upgradation / downgradation".
MOVE_KEYS = ("upgrade", "downgrade", "change")


def move_key(row: dict, config=None, text: str = "") -> str:
    """Which way this row moved: up, down, or across.

    The configuration knows it outright - it holds what each product is worth -
    so it answers wherever a screen has one to hand. Where it has not, as on a
    deduction row read straight out of a sheet, the row's own words say it.
    """
    old = str(row.get(S.UPGRADE_FROM, "") or "").strip()
    new = str(row.get(S.PRODUCT, "") or "").strip()
    if config is not None and old and new:
        kind = config.move_kind(old, new)
        return kind if kind in MOVE_KEYS else "change"
    low = (text or "").lower()
    if "downgrad" in low:
        return "downgrade"
    if "upgrad" in low:
        return "upgrade"
    return "change"


_FEE_RE = re.compile(r"(?:BDT|Tk\.?|৳)\s*([\d,]+(?:\.\d{1,2})?)", re.I)
_DATE_RE = re.compile(r"([A-Z][a-z]+ \d{1,2},\s*\d{4})")


@dataclass
class Scenario:
    key: str = "unknown"
    label: str = "Cycle"
    kind: str = "skip"
    meaning: str = ""
    remarks: str = ""
    replacement_note: str = ""
    plastic_fee: str = ""        # e.g. "BDT 150"
    plastic_date: str = ""       # e.g. "November 20, 2026"
    extras: list = field(default_factory=list)

    @property
    def tooltip(self) -> str:
        """Everything the removed columns used to show, on one hover."""
        parts = []
        if self.meaning:
            parts.append(self.label + " - " + self.meaning)
        if self.remarks:
            parts.append("Reason / Remarks: " + self.remarks)
        if self.replacement_note:
            parts.append("Card replacement: " + self.replacement_note)
        return "\n\n".join(parts)

    @property
    def has_detail(self) -> bool:
        return bool(self.remarks or self.replacement_note)


def _classify(text: str, has_fee: bool) -> str:
    low = (text or "").lower()
    if not low.strip():
        return "scheduled" if has_fee else "unknown"
    # A hard block is read before an ordinary cancellation: the system cancelled
    # the card over aging, which is not the card holder asking to discontinue it.
    if "hard block" in low:
        return "hard_block"
    if "cancelled" in low or "discontinue" in low:
        return "cancelled"
    # A temporary block is read first: the row says so in its own words, and a
    # block is not a loss, a replacement or a renewal.
    if "temporarily blocked" in low or "temporary block" in low:
        return "blocked"
    # order matters: a lost or damaged card is a replacement even though the
    # renewal wording also mentions a replacement fee.
    # A product upgrade is read before a replacement: the plastic is re-issued
    # either way, but only an upgrade changes what the card costs.
    if "downgrad" in low:
        return "downgrade"
    if "upgrad" in low:
        return "upgrade"
    if "lost" in low or "stolen" in low:
        return "lost"
    if "damage" in low:
        return "replacement"
    if "expired" in low or "expiry date that falls" in low or "renew" in low:
        return "renewal"
    if "on card activation date" in low or "card activation date" in low:
        return "activation"
    if "scheduled" in low:
        return "scheduled"
    if "no fee will be charged" in low or "not activated" in low:
        return "scheduled" if has_fee else "no_charge"
    return "scheduled" if has_fee else "no_charge"


def from_row(row: dict, config=None) -> Scenario:
    """Read a deduction row's own words."""
    remarks = str(row.get(S.REMARKS, "") or "").strip()
    replacement = str(row.get(S.REPLACEMENT, "") or "").strip()
    amount = (str(row.get(S.BANK_FEE, "") or "").strip()
              or str(row.get(S.PLASTIC_FEE, "") or "").strip())
    has_fee = bool(amount)

    upgraded_from = str(row.get(S.UPGRADE_FROM, "") or "").strip()
    refund = str(row.get(S.REFUND, "") or "").strip()
    blocked = str(row.get(S.BLOCK_REASON, "") or "").strip()
    cancelled = str(row.get(S.CANCELLED_ON, "") or "").strip()

    # A plastic card fee says what it is in the Fee Type column.
    if str(row.get(S.FEE_TYPE, "")).strip().lower() == "replacement fee":
        blob = (remarks + " " + str(row.get(S.CARD_STATUS, ""))).lower()
        key = "lost" if ("lost" in blob or "stolen" in blob) else "replacement"
    elif cancelled:
        # The system cancelling a card over aging is not the card holder asking
        # to discontinue it: the reason and the channel say which happened.
        told = (remarks + " " + str(row.get(S.CANCEL_REASON, "") or "")
                + " " + str(row.get(S.CANCEL_CHANNEL, "") or "")).lower()
        key = ("hard_block" if ("hard block" in told
                                or "system initiated" in told) else "cancelled")
    elif upgraded_from or refund:
        # The row says it itself: a product it came from, or money paid back.
        key = move_key(row, config, remarks)
    elif blocked:
        key = "blocked"
    else:
        key = _classify(remarks + " " + replacement, has_fee)
        if not has_fee and key in ("scheduled", "unknown"):
            key = "no_charge"

    label, kind, meaning = SCENARIOS[key]
    sc = Scenario(key=key, label=label, kind=kind, meaning=meaning,
                  remarks=remarks, replacement_note=replacement)

    source = replacement or remarks
    fee = _FEE_RE.search(source)
    if fee:
        sc.plastic_fee = "BDT " + fee.group(1)
    when = _DATE_RE.search(replacement) or (_DATE_RE.search(remarks) if "EOD" in remarks else None)
    if when:
        sc.plastic_date = when.group(1)
    if key in MOVE_KEYS:
        line = SCENARIOS[key][0]
        if upgraded_from:
            line += " from " + upgraded_from + " to " + str(row.get(S.PRODUCT, "")).strip()
        sc.extras.append(line + ".")
        if refund:
            sc.extras.append("BDT " + refund + " of the unused "
                             + (upgraded_from or "old product")
                             + " year is refunded first.")
            sc.extras.append("The annual fee is deducted after it.")
    if cancelled:
        sc.extras.append("Cancelled " + str(row.get(S.CANCELLED_ON, "")).strip() + ".")
        if row.get(S.CANCEL_REASON):
            sc.extras.append("Reason: " + str(row.get(S.CANCEL_REASON, "")).strip() + ".")
        if row.get(S.CANCEL_CHANNEL):
            sc.extras.append("Requested through "
                             + str(row.get(S.CANCEL_CHANNEL, "")).strip() + ".")
        sc.extras.append("Nothing is charged on the card again - no annual fee, and "
                         "no fee for the cancelling.")
    available = str(row.get(S.AVAILABLE, "") or "").strip()
    if available.startswith("-"):
        sc.extras.append("Force-posted: the available credit limit was finished, so "
                         "the fee was charged over the limit.")
        sc.extras.append("Available credit limit now BDT " + available + ".")
        sc.extras.append("The account is over its limit by BDT "
                         + available.lstrip("-") + " (BDT CR "
                         + available.lstrip("-") + ").")
    if blocked:
        sc.extras.append("Temporary block: " + blocked + ".")
        sc.extras.append("Card status: "
                         + (str(row.get(S.CARD_STATUS, "")).strip() or "off") + ".")
        sc.extras.append("The annual fee is still collected, because it is charged on "
                         "the card holder relationship rather than on the plastic.")
    if sc.plastic_fee:
        # The rule, not this one row's date: the fee falls due at end of day on
        # the day the new plastic is issued, whether replaced or renewed.
        sc.extras.append("Plastic card fee " + sc.plastic_fee + ".")
        sc.extras.append("It is charged at end of day on the day the new plastic is "
                         "issued, for a replacement or a renewal.")
    return sc


def is_good(status) -> bool:
    """Is this the classification that lets a card live?"""
    return str(status or "").strip().lower() == AGING_GOOD.lower()


def from_record(row: dict, decision_value: str, config=None) -> Scenario:
    """Name the scenario for a schedule record the engine has just judged.

    Schedule rows carry no remarks, so this reads the record's own dates: a
    card activated after the last charge, with the period already paid, is a
    replacement or a renewal rather than a missed cycle.
    """
    decision = (decision_value or "").lower()

    # A card carrying an unsettled product move is on its move cycle, whatever
    # else the dates would say about it.
    if str(row.get(S.UPGRADE_FROM, "") or "").strip() and "not" not in decision:
        key = move_key(row, config)
        label, kind, meaning = SCENARIOS[key]
        sc = Scenario(key=key, label=label, kind=kind, meaning=meaning)
        old_product = str(row.get(S.UPGRADE_FROM, "")).strip()
        new_product = str(row.get(S.PRODUCT, "")).strip()
        sc.extras.append("Moving from " + old_product + " to " + new_product + ".")
        sc.extras.append("The unused months of the " + old_product
                         + " year are refunded at end of day on "
                         + format_date(row.get(S.NEXT_DUE)) + ".")
        sc.extras.append("The " + new_product + " annual fee is deducted after it.")
        return sc

    # A hard block is read before an ordinary cancellation. It is named on a
    # card the system has already cancelled over aging, and on one whose aging
    # has gone past what the bank allows and has yet to be run - the schedule
    # list says what is about to happen to it.
    told = (str(row.get(S.CANCEL_REASON, "") or "") + " "
            + str(row.get(S.CANCEL_CHANNEL, "") or "")).lower()
    hard = "hard block" in told or "system initiated" in told
    if not hard and config is not None:
        from . import engine as engine_mod
        hard = bool(engine_mod.hard_blocked_by_aging(row, config))
    if hard or "hard block" in decision:
        label, kind, meaning = SCENARIOS["hard_block"]
        sc = Scenario(key="hard_block", label=label, kind=kind, meaning=meaning)
        said = []
        if str(row.get(S.AGING_SCORE, "") or "").strip():
            said.append("aging score " + str(row.get(S.AGING_SCORE, "")).strip())
        if str(row.get(S.AGING_STATUS, "") or "").strip():
            said.append("aging status " + str(row.get(S.AGING_STATUS, "")).strip())
        when = str(row.get(S.CANCELLED_ON, "") or "").strip()
        if said:
            sc.extras.append(", ".join(said).capitalize() + ".")
        if when:
            sc.extras.append("Cancelled " + when + " by the system - primary basic / "
                             "plastic card code C.")
            sc.extras.append("Card fee charging has stopped, and nothing is charged "
                             "while it lasts.")
        else:
            sc.extras.append("The card is hard blocked, so the system cancels it: "
                             "primary basic / plastic card code C.")
            sc.extras.append("Card fee charging stops, and nothing is charged while "
                             "it lasts.")
        # The one status that lifts a block is the bank's own word for a holder
        # in order, whatever it is called - read it from the configuration
        # rather than spelling it out twice.
        if is_good(row.get(S.AGING_STATUS)):
            sc.extras.append("The aging status is " + AGING_GOOD + " again, so a "
                             "replacement plastic card must now be issued.")
        else:
            sc.extras.append("When the aging status returns to " + AGING_GOOD
                             + ", a replacement plastic card must be issued.")
        sc.extras.append("The held annual fee is then collected on the billing cycle "
                         "day of the month it is activated in.")
        return sc

    if str(row.get(S.CANCELLED_ON, "") or "").strip() or "cancel" in decision:
        label, kind, meaning = SCENARIOS["cancelled"]
        sc = Scenario(key="cancelled", label=label, kind=kind, meaning=meaning)
        sc.extras.append("Cancelled " + str(row.get(S.CANCELLED_ON, "")).strip() + ".")
        if row.get(S.CANCEL_REASON):
            sc.extras.append("Reason: " + str(row.get(S.CANCEL_REASON, "")).strip() + ".")
        if row.get(S.CANCEL_CHANNEL):
            sc.extras.append("Requested through "
                             + str(row.get(S.CANCEL_CHANNEL, "")).strip() + ".")
        sc.extras.append("Nothing is charged on the card again - no annual fee, and "
                         "no fee for the cancelling.")
        return sc

    blocked = str(row.get(S.BLOCK_REASON, "") or "").strip()
    if blocked:
        label, kind, meaning = SCENARIOS["blocked"]
        sc = Scenario(key="blocked", label=label, kind=kind, meaning=meaning)
        sc.extras.append("Temporary block: " + blocked + ".")
        sc.extras.append("Card status: "
                         + (str(row.get(S.CARD_STATUS, "")).strip() or "off") + ".")
        if "not" not in decision and "halted" not in decision:
            sc.extras.append("The annual fee is still collected on its due date.")
        else:
            sc.extras.append("The bank's rule halts the annual fee while the block "
                             "lasts.")
            sc.extras.append("Every year that falls due meanwhile is collected "
                             "together when the block is lifted.")
        return sc

    if "halted" in decision:
        key = "halted"
    elif "first fee" in decision:
        key = "activation"
    elif "due" in decision and "not" not in decision:
        key = "scheduled"
    else:
        key = "no_charge"
        activation = parse_date(row.get(S.ACTIVATION))
        last_charged = parse_date(row.get(S.LAST_CHARGED))
        expiry = parse_date(row.get(S.EXPIRY))
        status = str(row.get(S.CARD_STATUS, "")).strip().lower()
        if activation and last_charged and activation > last_charged:
            # the card on the record was issued after the last fee was taken
            key = "renewal" if (expiry and activation < expiry and status != "active") \
                else "replacement"

    label, kind, meaning = SCENARIOS[key]
    sc = Scenario(key=key, label=label, kind=kind, meaning=meaning)

    # A card that is off and is charged anyway says so on its own record: the
    # schedule rules once a card has been activated, whatever the status is.
    status_now = str(row.get(S.CARD_STATUS, "")).strip()
    if (status_now and status_now.lower() not in ("active", "inactive")
            and "not" not in decision and "halted" not in decision
            and "stopped" not in decision and "cancel" not in decision
            and not str(row.get(S.CANCELLED_ON, "") or "").strip()):
        sc.extras.append("Card status: " + status_now + ".")
        sc.extras.append("The first annual fee is triggered by activation.")
        sc.extras.append("Every year after it follows the schedule, so the fee is "
                         "deducted whatever the status says.")

    activation = parse_date(row.get(S.ACTIVATION))
    if key in ("replacement", "renewal") and activation:
        sc.extras.append("Card activated " + format_date(activation) + ".")
        sc.extras.append("The paid period still covers that date, so no annual fee.")
    return sc
