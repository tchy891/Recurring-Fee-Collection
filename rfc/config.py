"""Fee/Charge configuration, Product configuration, VAT, waiver and aging rules.

These are the four stores the RFC Annual Fee Flow reads at its calculation step.
Defaults: a Platinum annual fee of BDT 5,000.00 with the waiver schedule in
force - year 1 free, year 2 pays 20%, year 3 50%, year 4 the full amount - and
VAT off until a treatment is chosen. The reference workbook was recorded with
no VAT and no waiver, so the Validation page replays it on those terms rather
than on whatever is set here.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict


@dataclass
class FeeChargeConfig:
    """Fee/Charge Configuration: the amount and the VAT treatment."""
    annual_fee: float = 5000.00
    replacement_fee: float = 150.00
    currency: str = "BDT"
    vat_enabled: bool = False
    vat_rate: float = 0.15
    vat_mode: str = "exclusive"      # "exclusive" | "inclusive"

    # What happens when the annual fee falls due on a card whose credit line is
    # already used up. The business force-posts it: the fee is charged even
    # though there is no available credit limit left, so the outstanding
    # balance goes past the limit and the available credit limit goes negative
    # by the amount the account is over by - BDT -5,000.00, shown on a
    # statement as BDT CR 5,000.00.
    #
    # Switch it off and the deduction is declined instead: nothing is posted,
    # the next due date does not move, and the charge falls due again on the
    # next run - the same path a TMS decline takes.
    force_post_over_limit: bool = True


# --- how a product reckons its annual fee -----------------------------------
# Two settings, each on its own, configurable per card product:
#
#   Where the fee starts counting
#     issuance         - from the card issuance date, the anniversary the sheet
#                        carries, whether or not the card was ever switched on
#     first_activation - from the day the card holder first activated a card on
#                        this account; the years before it are never chargeable
#
#   What is collected when more than one year has gone by
#     all      - every pending year, together with the year ahead
#     upcoming - the current/upcoming year alone; the dormant years are not
#                added to the collection
#
# Neither is a property of this engine: a product states them, and the engine
# does what the product says.
FEE_START_ISSUANCE = "issuance"
FEE_START_ACTIVATION = "first_activation"
PENDING_ALL = "all"
PENDING_UPCOMING = "upcoming"

FEE_START_LABELS = {
    FEE_START_ISSUANCE: "Card issuance date",
    FEE_START_ACTIVATION: "First activation date",
}
PENDING_LABELS = {
    PENDING_ALL: "Include all pending / missed years",
    PENDING_UPCOMING: "Upcoming / current year only",
}


@dataclass
class FeeRules:
    """What a product says about where its fee starts and what it collects."""
    start: str = FEE_START_ISSUANCE
    pending: str = PENDING_ALL
    product: str = ""

    @property
    def from_activation(self) -> bool:
        return self.start == FEE_START_ACTIVATION

    @property
    def upcoming_only(self) -> bool:
        return self.pending == PENDING_UPCOMING

    @property
    def start_label(self) -> str:
        return FEE_START_LABELS.get(self.start, FEE_START_LABELS[FEE_START_ISSUANCE])

    @property
    def pending_label(self) -> str:
        return PENDING_LABELS.get(self.pending, PENDING_LABELS[PENDING_ALL])

    @property
    def collects_phrase(self) -> str:
        """What it collects, in a form that reads inside a sentence."""
        return ("the upcoming/current year alone" if self.upcoming_only
                else "every pending year together with the year ahead")

    @property
    def summary(self) -> str:
        return self.start_label + " · " + self.pending_label


def clean_start(value, fallback=FEE_START_ISSUANCE) -> str:
    text = str(value or "").strip()
    return text if text in FEE_START_LABELS else fallback


def clean_pending(value, fallback=PENDING_ALL) -> str:
    text = str(value or "").strip()
    return text if text in PENDING_LABELS else fallback


@dataclass
class ProductConfig:
    """Product Configuration: the product and the waiver rule attached to it."""
    product: str = "Platinum"
    card_validity_years: int = 3
    waiver_enabled: bool = True
    # Year of the card's life -> percentage of the fee the customer pays.
    # Year 1 is free (the whole fee is waived), year 2 pays a fifth, year 3
    # half, and from year 4 the customer pays in full.
    waiver_schedule: dict = field(default_factory=lambda: {1: 0, 2: 20, 3: 50, 4: 100})

    # The two rules above, for every card priced from this single configuration.
    fee_start: str = FEE_START_ISSUANCE
    pending_policy: str = PENDING_ALL


# The classifications the collections side puts a card holder in, worst last.
# Unclassified is the one that lets a card live; the rest are degrees of
# trouble, and
# the configuration says which of them stop a card outright.
# The classification a card holder sits in while nothing is wrong. The bank
# calls it Unclassified; it is the one status that lets a card live, and the
# one that lifts a hard block.
AGING_GOOD = "Unclassified"
AGING_STATUSES = (AGING_GOOD, "Special Mention", "Substandard", "Doubtful (D/F)",
                  "Bad / Loss")


@dataclass
class AgingConfig:
    """Aging System: the rule that can stop a fee or charge.

    The sample schedule charges the fee whenever the next due date has arrived,
    including on rows whose status reads Terminated, so this is off by default.
    """
    stop_on_status_enabled: bool = False
    stop_statuses: tuple = ("Terminated", "Blocked", "Closed",
                            "Suspended / Lost marked")

    # The first annual fee is triggered by card activation. From then on the
    # schedule rules: when the fee-triggering month comes round the fee is
    # deducted as configured, whatever the card's status says - reported lost,
    # damaged, terminated, closed, or on a temporary block. The annual fee is
    # charged on the card holder relationship, and none of those states ends
    # it, which is how the workbook records them: a row whose status reads
    # Terminated or Suspended still carries its charge and a Success.
    #
    # Switch this on for the other rule - that a card which is not in force
    # holds its annual fee. Nothing is then collected while it is off, its next
    # due date stands still, and every year that falls due meanwhile is
    # collected together on the first run after it is Active again. The Aging
    # System above does the same for named statuses only.
    #
    # Neither covers a card that has never been activated: no activation, no
    # first fee, whatever else the row says.
    status_stops_fee: bool = False

    # Case 3 of a temporary block: the PIN entered wrongly more times than the
    # limit configured here. The number is what the block reason records.
    pin_retry_limit: int = 3

    # The hard block. A card whose aging score reaches this number, or whose
    # aging status is one of these classifications, is cancelled by the system:
    # plastic card code C, and card fee charging stops. Nothing is charged
    # while it lasts, and when the aging status is Unclassified again a
    # replacement plastic card has to be issued before the card can be used,
    # because the engine
    # never quietly un-cancels a card.
    hard_block_score: int = 8
    # Only the classification the configured score lands in is named here out
    # of the box. A bank that wants Bad / Loss to stop a card as well ticks
    # it on the Configuration screen.
    hard_block_statuses: tuple = ("Doubtful (D/F)",)
    hard_block_enabled: bool = True


@dataclass
class ProductProfile:
    """One product's own fee, VAT treatment and waiver rule.

    Used only when the catalogue is switched on. With it off, every card is
    priced from the single Fee/Charge and Product configuration above, which
    is what reproduces the original C001 workbook.
    """
    name: str
    annual_fee: float
    validity_years: int = 3
    vat_enabled: bool = False
    vat_mode: str = "exclusive"
    waiver_enabled: bool = False
    waiver_schedule: dict = field(default_factory=lambda: {1: 0, 2: 20, 3: 50, 4: 100})
    replacement_fee: float = 150.00   # the plastic card fee for this product
    # Where this product's fee starts counting, and what it collects when more
    # than a year has gone by. Both are the product's own business.
    fee_start: str = FEE_START_ISSUANCE
    pending_policy: str = PENDING_ALL


def default_catalogue() -> dict:
    """The products the multi-holder sample uses."""
    return {
        "Platinum": ProductProfile("Platinum", 5000.0, 3, True, "inclusive", True,
                                   {1: 0, 2: 20, 3: 50, 4: 100}, 150.0),
        # Signature is the product the upgrade scenario moves to, and the
        # business states its annual fee as 12,000 with no VAT on top. Titanium
        # and Gold still carry the VAT-exclusive treatment, so that case is
        # kept in view.
        "Signature": ProductProfile("Signature", 12000.0, 5, False, "exclusive", True,
                                    {1: 0, 2: 25, 3: 50, 4: 100}, 250.0),
        "Titanium": ProductProfile("Titanium", 6000.0, 4, True, "exclusive", True,
                                   {1: 0, 2: 20, 3: 50, 4: 100}, 200.0),
        "Gold": ProductProfile("Gold", 3000.0, 3, True, "exclusive", False,
                               {1: 0, 2: 20, 3: 50, 4: 100}, 120.0),
        "Classic": ProductProfile("Classic", 1500.0, 3, True, "inclusive", False,
                                  {1: 0, 2: 20, 3: 50, 4: 100}, 100.0),
    }


# --- which way the card holder moved ----------------------------------------
# A card holder who changes product moves either up or down: Platinum to
# Signature is an upgrade, Signature to Platinum a downgrade. The money moves
# the same way in both - the unused months of the year already paid come back
# first, and the new product's annual fee is deducted after them - so nothing
# in the arithmetic turns on the direction. Only the words do, and the screens
# have to use the right one.
MOVE_UPGRADE = "upgrade"
MOVE_DOWNGRADE = "downgrade"
MOVE_CHANGE = "change"

MOVE_LABELS = {MOVE_UPGRADE: "Product upgrade",
               MOVE_DOWNGRADE: "Product downgrade",
               MOVE_CHANGE: "Product change"}
MOVE_NOUNS = {MOVE_UPGRADE: "product upgrade", MOVE_DOWNGRADE: "product downgrade",
              MOVE_CHANGE: "product change"}
MOVE_VERBS = {MOVE_UPGRADE: "upgraded", MOVE_DOWNGRADE: "downgraded",
              MOVE_CHANGE: "moved"}


def move_label(kind: str) -> str:
    return MOVE_LABELS.get(kind, MOVE_LABELS[MOVE_CHANGE])


def move_noun(kind: str) -> str:
    return MOVE_NOUNS.get(kind, MOVE_NOUNS[MOVE_CHANGE])


def move_verb(kind: str) -> str:
    return MOVE_VERBS.get(kind, MOVE_VERBS[MOVE_CHANGE])


def move_a(kind: str) -> str:
    """The noun with its article in front: "an upgrade", "a downgrade"."""
    noun = move_noun(kind)
    return ("an " if noun[:1].lower() in "aeiou" else "a ") + noun


@dataclass
class EngineConfig:
    fee: FeeChargeConfig = field(default_factory=FeeChargeConfig)
    product: ProductConfig = field(default_factory=ProductConfig)
    aging: AgingConfig = field(default_factory=AgingConfig)

    # Off by default, so the original workbook still prices at a flat 5,000.00.
    use_catalogue: bool = False
    catalogue: dict = field(default_factory=default_catalogue)

    def product_rank(self, product: str):
        """What a year of this product is worth, for ranking one against another.

        Always read from the catalogue, even when per-product pricing is off.
        Which product is the higher one is a fact about the products; the
        pricing switch only decides what the card is charged, and with it off
        every product costs the same, which would leave every move directionless.
        """
        profile = self.catalogue.get(str(product or "").strip())
        return float(profile.annual_fee) if profile else None

    def move_kind(self, old_product: str, new_product: str) -> str:
        """Upgrade, downgrade, or a move between two products of equal standing."""
        old = self.product_rank(old_product)
        new = self.product_rank(new_product)
        if old is None or new is None or old == new:
            return MOVE_CHANGE
        return MOVE_UPGRADE if new > old else MOVE_DOWNGRADE

    def rules_for(self, product: str = None) -> FeeRules:
        """The fee rules the given product states, or the single configuration's.

        A product only speaks for itself while per-product pricing is on; with
        it off every card is reckoned on the one configuration, exactly as it is
        priced on it.
        """
        profile = self.profile_for(product)
        if profile is not None:
            return FeeRules(clean_start(profile.fee_start),
                            clean_pending(profile.pending_policy),
                            str(product or "").strip())
        return FeeRules(clean_start(self.product.fee_start),
                        clean_pending(self.product.pending_policy),
                        str(product or "").strip())

    def profile_for(self, product: str):
        """The profile to price a card with, or None to use the single config."""
        if not self.use_catalogue:
            return None
        return self.catalogue.get(str(product or "").strip())

    def to_dict(self) -> dict:
        return asdict(self)


def default_config() -> EngineConfig:
    return EngineConfig()
