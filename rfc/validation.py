"""Compare what the engine produces against the reference deduction sheet.

This exists so the business rules can be checked rather than trusted: replay
the scenario from the opening record and line the output up, field by field,
with the deduction records supplied with the workbook.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from . import schema as S
from .config import EngineConfig
from .dateutils import parse_date
from .engine import process

# Fields the recurring fee engine owns and is therefore accountable for.
# S.REFUND is here too: a product upgrade or downgrade pays money back before it
# deducts, so a reference sheet that records one is checked on that amount too.
ENGINE_FIELDS = [S.NEXT_DUE, S.LAST_DUE, S.LAST_CHARGED,
                 S.COVER_1, S.BANK_FEE, S.REFUND, S.FEE_STATUS]

# Card-level fields come from CMS events (replacement, renewal, status change),
# not from the fee engine, so they are reported but never counted as failures.
CARD_FIELDS = [S.CARD_STATUS, S.EXPIRY, S.ACTIVATION]


def _as_amount(text) -> float | None:
    raw = str(text or "").replace(",", "").strip()
    if not raw:
        return None
    try:
        return round(float(raw), 2)
    except ValueError:
        return None


def _same(column: str, reference, produced) -> bool:
    a, b = (str(reference or "").strip(), str(produced or "").strip())
    if column in (S.BANK_FEE, S.REFUND, S.PLASTIC_FEE):
        return _as_amount(a) == _as_amount(b)
    return a == b


@dataclass
class RowCheck:
    processing_date: date | None
    produced: bool
    expected_fee: bool
    matches: list = field(default_factory=list)
    differences: list = field(default_factory=list)
    card_notes: list = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.differences and self.produced == self.expected_fee


@dataclass
class ValidationReport:
    checks: list = field(default_factory=list)
    timeline: list = field(default_factory=list)

    @property
    def passed(self) -> int:
        return sum(1 for c in self.checks if c.passed)

    @property
    def total(self) -> int:
        return len(self.checks)

    @property
    def open_questions(self) -> list:
        seen = {}
        for check in self.checks:
            for column, ref, got in check.differences:
                seen.setdefault(column, []).append((check.processing_date, ref, got))
        return sorted(seen.items())


def replay(schedule: list, reference: list, config: EngineConfig) -> ValidationReport:
    """Replay the scenario from the opening record and compare to the reference."""
    report = ValidationReport()
    if not schedule or not reference:
        return report

    dates = []
    for ref in reference:
        d = parse_date(ref.get(S.TODAY))
        if d and d not in dates:
            dates.append(d)
    dates.sort()

    row = dict(schedule[0])
    produced: dict = {}
    for when in dates:
        result = process(row, when, config)
        report.timeline.append((when, result))
        if result.updated_row:
            produced[when] = result.deduction_record
            row = result.updated_row

    for ref in reference:
        when = parse_date(ref.get(S.TODAY))
        got = produced.get(when)
        expected_fee = _as_amount(ref.get(S.BANK_FEE)) is not None
        check = RowCheck(when, produced=got is not None, expected_fee=expected_fee)

        if got is None:
            report.checks.append(check)
            continue

        for column in ENGINE_FIELDS:
            if _same(column, ref.get(column), got.get(column)):
                check.matches.append(column)
            else:
                check.differences.append((column, str(ref.get(column) or ""),
                                          str(got.get(column) or "")))
        for column in CARD_FIELDS:
            if not _same(column, ref.get(column), got.get(column)):
                check.card_notes.append((column, str(ref.get(column) or ""),
                                         str(got.get(column) or "")))
        report.checks.append(check)

    return report
