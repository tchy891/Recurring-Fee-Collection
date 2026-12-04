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

from .dateutils import add_years, next_due_date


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
         max_year: int = 4) -> ActivationPlan:
    """Work out what the first charge has to cover."""
    first_anniversary = add_years(anniversary, 1)
    over = activation > first_anniversary

    cycles: list = []
    if over:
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

    due = next_due_date(activation, anniversary.month, billing_day)
    cycles.append(Cycle("upcoming", activation, due - timedelta(days=1),
                        min(len(cycles) + 1, max_year)))

    return ActivationPlan(over, first_anniversary, cycles, due)
