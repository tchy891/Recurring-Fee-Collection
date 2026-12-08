"""The first annual fee, triggered by the card activation event.

This is the Annual Fee Business Flow: on activation, compare the card
activation date with the card's first anniversary date.

    activation <= first anniversary   ->  charge the upcoming one year
    activation >  first anniversary   ->  charge every pending year that has
                                          already elapsed, and the upcoming one

Both branches then go to the waiver check and on to the deduction, which is
why this returns the cycles to bill rather than billing them itself.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .config import FeeRules
from .dateutils import add_years, due_after_activation


@dataclass
class Cycle:
    """One year of cover that the first charge has to pay for."""
    kind: str          # "pending" or "upcoming"
    start: date
    end: date
    card_year: int     # which year of the card's life, for the waiver rule

    @property
    def is_pending(self) -> bool:
        return self.kind == "pending"


@dataclass
class ActivationPlan:
    over_a_year: bool
    first_anniversary: date
    cycles: list
    next_due: date
    # Years that elapsed before the charge but which the product does not
    # collect: either they fall before the first activation and this product
    # counts from there, or the product collects the upcoming year alone.
    dropped: int = 0
    reason: str = ""

    @property
    def pending(self) -> list:
        return [c for c in self.cycles if c.is_pending]

    @property
    def upcoming(self) -> Cycle:
        return self.cycles[-1]

    @property
    def covers(self) -> tuple:
        return self.cycles[0].start, self.cycles[-1].end

    @property
    def branch(self) -> str:
        return "More than 1 year" if self.over_a_year else "Less or equal to 1 year"


def plan(anniversary: date, activation: date, billing_day: int,
         max_year: int = 4, rules: FeeRules = None) -> ActivationPlan:
    """Work out what the first charge has to cover.

    The product says how much of the past is chargeable. A product that counts
    from the first activation owes nothing for the years before it, and a
    product that collects the upcoming year alone owes nothing for the years
    that went by either - in both cases the first charge is one year, and the
    anniversary the card was issued on is kept all the same.
    """
    rules = rules or FeeRules()
    first_anniversary = add_years(anniversary, 1)
    over = activation > first_anniversary

    cycles: list = []
    if over and not (rules.from_activation or rules.upcoming_only):
        # Every anniversary year that finished before the card was activated.
        step = 0
        while True:
            start = add_years(anniversary, step)
            end = add_years(anniversary, step + 1)
            if end > activation:
                break
            cycles.append(Cycle("pending", start, end - timedelta(days=1),
                                min(step + 1, max_year)))
            step += 1
            if step > 40:                      # a guard, never reached in practice
                break

    due = due_after_activation(anniversary, activation, billing_day)
    # The card year the upcoming cycle belongs to is the life the card has had,
    # not the number of cycles being billed: a product that forgives the
    # dormant years still has a card in its fourth year once four have passed.
    elapsed = 0
    step = 0
    while add_years(anniversary, step + 1) <= activation:
        elapsed += 1
        step += 1
        if step > 40:
            break
    cycles.append(Cycle("upcoming", activation, due - timedelta(days=1),
                        min(elapsed + 1, max_year)))

    dropped, reason = 0, ""
    if over and rules.from_activation:
        dropped = elapsed
        reason = ("The " + str(elapsed) + " year(s) before the first activation are "
                  "not chargeable, so they are not collected: no annual fee is owed "
                  "for a card that was never switched on.")
    elif over and rules.upcoming_only:
        dropped = elapsed
        reason = ("The " + str(elapsed) + " year(s) that went by while the card was "
                  "dormant are not added to this collection.")

    return ActivationPlan(over, first_anniversary, cycles, due, dropped, reason)
