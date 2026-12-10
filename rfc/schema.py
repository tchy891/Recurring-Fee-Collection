"""Column structure of the two tables, exactly as the source workbook defines it."""
from __future__ import annotations

# --- Card Holders Fee Schedule: the 15 columns of the source sheet -----------
CARD_HOLDER = "Card Holder"
PRODUCT = "Product"
CARD_STATUS = "Card Status"
FEE_TYPE = "Fee Type"
TRIGGER = "Trigger"
ANNIVERSARY = "Anniversary/Creation/Perso Date"
EXPIRY = "Expiry date (Anniversary Date + Card Validity)"
ACTIVATION = "Activation Date"
BILLING_DAY = "Billing Cycle/Day of the Month"
NEXT_DUE = "Next Due Date"
LAST_DUE = "Last Due date"
LAST_CHARGED = "Last Fee/Charged Date"
TODAY = "Current Date/ Today"
COVER_1 = "Due Date to Onwards"
REPLACEMENT = "Card Replacement date"
# A product upgrade or downgrade: the product the card holder moved away from,
# and the day the move was requested. Both are blank on an ordinary row. While
# they are filled the card owes one more thing on its next annual charge - the
# unused part of the old product's fee is refunded first, and only then is the
# new product's annual fee deducted.
UPGRADE_FROM = "Upgraded from Product"
UPGRADE_DATE = "Product Upgrade date"

# Why a card is off, where it is off for a reason the bank can name: the card
# holder asked for a temporary block, the activity on it looked fraudulent, or
# the PIN was entered wrongly more times than the configured limit. It is blank
# on an ordinary row, and cleared the moment the block is lifted. The status
# column says the card is off; this says why, which is what decides whether the
# annual fee still goes out.
BLOCK_REASON = "Block/Suspension Reason"

# What the card account can carry, and what it is already carrying. Blank on a
# sheet that does not track the credit line, and then nothing here applies.
# On a deduction record these read as they stand *after* the posting: that is
# what the fee did to the account.
CREDIT_LIMIT = "Total Credit Limit"
OUTSTANDING = "Purchase Outstanding"

# The day the card holder first switched a card on for this account. Activation
# Date belongs to the plastic in the holder's hand and moves with every
# replacement; this one never moves. It is what a product that reckons its fee
# from the first activation counts from, and what tells a replacement apart
# from a card that has never been activated at all.
FIRST_ACTIVATION = "First Activation Date"

# A card the card holder asked to be done with. Three facts are recorded on the
# card when it is cancelled - the day, why, and how the request came in - and
# they stay on it: a cancelled card is the end of that card, and nothing is
# charged on it again. The card *account* may well still be live; this is the
# plastic and the fee that runs with it.
# What the collections side says about the card holder. The score is a number
# the bank keeps; the status is the classification it lands in. Together they
# are what hard blocks a card: past the configured score, or in one of the
# classifications that stop a card, the card is cancelled and fee charging
# stops until the aging status is Unclassified again.
AGING_SCORE = "Aging Score"
AGING_STATUS = "Aging Status"

CANCELLED_ON = "Cancellation Date"
CANCEL_REASON = "Cancellation Reason"
CANCEL_CHANNEL = "Cancellation Request Channel"

# REPLACEMENT carries the creation / personalisation date of a new plastic, so
# the scheduler knows when a replacement fee falls due. The anniversary date
# never moves when a card is replaced.
SCHEDULE_COLUMNS = [
    CARD_HOLDER, PRODUCT, CARD_STATUS, FEE_TYPE, TRIGGER, ANNIVERSARY, EXPIRY,
    ACTIVATION, BILLING_DAY, NEXT_DUE, LAST_DUE, LAST_CHARGED, TODAY, COVER_1,
    REPLACEMENT, UPGRADE_FROM, UPGRADE_DATE, BLOCK_REASON,
    CREDIT_LIMIT, OUTSTANDING, FIRST_ACTIVATION,
    AGING_SCORE, AGING_STATUS, CANCELLED_ON, CANCEL_REASON, CANCEL_CHANNEL,
]

# --- Card Holder Fee Deduction: the schedule columns plus the outcome --------
BANK_FEE = "Bank Fees/Charge"
# The plastic card fee is not a bank fee on the annual charge: it is an extra
# the bank takes for issuing a new card, so it has a column of its own and the
# annual fee's amount and status are left alone.
PLASTIC_FEE = "Replacement fee"
# What a product upgrade reverses: the unused share of the old product's fee,
# paid back at the same end of day, before the new product's fee is taken.
REFUND = "Refund/Reversal"
# The credit line left once the fee has been posted: the limit less everything
# outstanding against it. It goes negative when the fee was force-posted over a
# limit that was already used up - BDT -5,000.00, which the statement shows as
# BDT CR 5,000.00, the amount the account is over its limit by.
AVAILABLE = "Available Credit Limit"
FEE_STATUS = "Fee/Charged Status"
REMARKS = "Reason/Remarks"

# The status a row carries while its annual fee has not been charged.
STATUS_PENDING = "Pending"

DEDUCTION_COLUMNS = SCHEDULE_COLUMNS + [BANK_FEE, PLASTIC_FEE, REFUND, AVAILABLE,
                                       FEE_STATUS, REMARKS]

# What a table header shows. The stored key keeps the sheet's own wording, so
# exports and uploads are unaffected; only the heading is shortened.
SHORT_LABELS = {
    ANNIVERSARY: "Anniversary",
    EXPIRY: "Expiry",
    ACTIVATION: "Activation",
    BILLING_DAY: "Billing Day",
    LAST_CHARGED: "Last Charged",
    TODAY: "Today/Charged Date",
    REPLACEMENT: "Replacement Date",
    UPGRADE_FROM: "Upgraded from",
    UPGRADE_DATE: "Upgrade Date",
    BLOCK_REASON: "Block Reason",
    CREDIT_LIMIT: "Credit Limit",
    OUTSTANDING: "Outstanding",
    AVAILABLE: "Available Limit",
    FIRST_ACTIVATION: "First Activation",
    AGING_SCORE: "Aging Score",
    AGING_STATUS: "Aging Status",
    CANCELLED_ON: "Cancelled On",
    CANCEL_REASON: "Cancel Reason",
    CANCEL_CHANNEL: "Request Channel",
}


# Every column that holds a single date. Whatever shape these arrive in from a
# spreadsheet, they are rewritten as "November 30, 2026" on load.
# COVER_1 is deliberately absent: it holds a span, not a date, and keeps the
# wording the sheet gives it.
DATE_COLUMNS = (ANNIVERSARY, EXPIRY, ACTIVATION, NEXT_DUE, LAST_DUE,
                LAST_CHARGED, TODAY, REPLACEMENT, UPGRADE_DATE, FIRST_ACTIVATION,
                CANCELLED_ON)


# The deduction table is a record of one charge, not the card's current state,
# so the due date in the row is the one being charged, not the one coming next.
DEDUCTION_LABELS = dict(SHORT_LABELS, **{
    NEXT_DUE: "Due Date",
})


def short_deduction(column: str) -> str:
    """The column heading as the deduction table states it."""
    return DEDUCTION_LABELS.get(column, column)


def short(column: str) -> str:
    return SHORT_LABELS.get(column, column)


# Header text in the sheet carries line breaks and stray spaces; map it back.
_ALIASES = {
    "card holder": CARD_HOLDER,
    "product": PRODUCT,
    "card status": CARD_STATUS,
    "fee type": FEE_TYPE,
    "trigger": TRIGGER,
    "anniversary/creation/perso date": ANNIVERSARY,
    "anniversary date": ANNIVERSARY,
    "expiry date (anniversary date + card validity)": EXPIRY,
    "expiry date": EXPIRY,
    "activation date": ACTIVATION,
    "billing cycle/day of the month": BILLING_DAY,
    "billing cycle": BILLING_DAY,
    "next due date": NEXT_DUE,
    "last due date": LAST_DUE,
    "last fee/charged date": LAST_CHARGED,
    "current date/ today": TODAY,
    "current date/today": TODAY,
    "current date": TODAY,
    "due date to onwards": COVER_1,
    "personalization to expiry-1/ due date to expiry": COVER_1,
    "personalization to expiry-1/due date to expiry": COVER_1,
    "bank fees/charge": BANK_FEE,
    "bank fee": BANK_FEE,
    "fee/charged status": FEE_STATUS,
    "reason/remarks": REMARKS,
    "card replacement date": REPLACEMENT,
    "upgraded from product": UPGRADE_FROM,
    "upgraded from": UPGRADE_FROM,
    "old product": UPGRADE_FROM,
    # the same column, however a sheet names the direction
    "downgraded from product": UPGRADE_FROM,
    "downgraded from": UPGRADE_FROM,
    "moved from product": UPGRADE_FROM,
    "previous product": UPGRADE_FROM,
    "product upgrade date": UPGRADE_DATE,
    "upgrade date": UPGRADE_DATE,
    "card product upgrade date": UPGRADE_DATE,
    "product downgrade date": UPGRADE_DATE,
    "downgrade date": UPGRADE_DATE,
    "product change date": UPGRADE_DATE,
    "refund/reversal": REFUND,
    "refund": REFUND,
    "block/suspension reason": BLOCK_REASON,
    "block reason": BLOCK_REASON,
    "suspension reason": BLOCK_REASON,
    "reason for action": BLOCK_REASON,
    "card block reason": BLOCK_REASON,
    "total credit limit": CREDIT_LIMIT,
    "credit limit": CREDIT_LIMIT,
    "purchase outstanding": OUTSTANDING,
    "outstanding": OUTSTANDING,
    "total outstanding balance": OUTSTANDING,
    "available credit limit": AVAILABLE,
    "available limit": AVAILABLE,
    # the sheet's newer headings for columns that already exist
    "last collection date": LAST_CHARGED,
    "current due date/ simulate today": TODAY,
    "current due date/simulate today": TODAY,
    "simulate today": TODAY,
    "first activation date": FIRST_ACTIVATION,
    "first activation": FIRST_ACTIVATION,
    "first ever activation date": FIRST_ACTIVATION,
    "original activation date": FIRST_ACTIVATION,
    "aging score": AGING_SCORE,
    "ageing score": AGING_SCORE,
    "aging status": AGING_STATUS,
    "ageing status": AGING_STATUS,
    "classification": AGING_STATUS,
    "cancellation date": CANCELLED_ON,
    "cancelled on": CANCELLED_ON,
    "cancellation reason": CANCEL_REASON,
    "cancellation request channel": CANCEL_CHANNEL,
    "request channel": CANCEL_CHANNEL,
}


def normalise_header(raw: str) -> str:
    """Turn a header cell from the sheet into its canonical column name."""
    key = " ".join(str(raw).replace("\n", " ").split()).strip().lower()
    if key in _ALIASES:
        return _ALIASES[key]
    collapsed = key.replace(" ", "")
    for alias, canonical in _ALIASES.items():
        if alias.replace(" ", "") == collapsed:
            return canonical
    return " ".join(str(raw).replace("\n", " ").split()).strip()


def blank_schedule_row() -> dict:
    return {c: "" for c in SCHEDULE_COLUMNS}
