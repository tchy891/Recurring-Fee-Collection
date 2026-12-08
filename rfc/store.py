"""Loading, saving and holding the two tables.

The source sheet mixes data rows with narrative rows that explain a scenario.
Those notes are kept, but out of the table, so the grid stays clean.
"""
from __future__ import annotations

import csv
import io
import os
import re
from dataclasses import dataclass, field

from datetime import date

from . import schema as S
from .dateutils import format_date, parse_date

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
SAMPLE_SCHEDULE = os.path.join(DATA_DIR, "Card Holders Fee Schedule.csv")
SAMPLE_DEDUCTION = os.path.join(DATA_DIR, "Card Holder Fee Deduction.csv")
SAMPLE_MULTI = os.path.join(DATA_DIR, "Card Holders Fee Schedule - 15 Holders.csv")
SAMPLE_LOST = os.path.join(DATA_DIR, "Card Holders Fee Schedule - Card Lost.csv")
SAMPLE_CREDIT = os.path.join(DATA_DIR,
                             "Card Holders Fee Schedule - Credit Limit.csv")
SAMPLE_NEVER = os.path.join(DATA_DIR,
                            "Card Holders Fee Schedule - Never Activated.csv")
SAMPLE_POLICY = os.path.join(DATA_DIR,
                             "Card Holders Fee Schedule - Fee Start Policy.csv")
SAMPLE_LOSTDORMANT = os.path.join(
    DATA_DIR, "Card Holders Fee Schedule - Lost and Dormant.csv")
SAMPLE_HARDBLOCK = os.path.join(
    DATA_DIR, "Card Holders Fee Schedule - Hard Block Replacement.csv")
SAMPLE_MIXED = os.path.join(DATA_DIR,
                            "Card Holders Fee Schedule - Mixed 12 Holders.csv")


def _clean(value) -> str:
    if value is None:
        return ""
    text = str(value)
    if text.lower() in {"nan", "nat", "none"}:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def _normalise_dates(row: dict) -> dict:
    """Rewrite every date column the way the fee schedule writes dates.

    A sheet from someone's machine can carry 11/30/2026, 2026-11-30, a real
    Excel date cell or Excel's own day count. They all become
    "November 30, 2026" so the tables, the engine and the downloads agree.
    Anything that is not a date is left exactly as it came.
    """
    for column in S.DATE_COLUMNS:
        raw = row.get(column, "")
        if not raw:
            continue
        shown = format_date(raw)
        if shown:
            row[column] = shown
    return row


def stamp_today(rows: list) -> list:
    """Set every schedule row's Current Date / Today to the system date.

    The column says what day the scheduler is looking at, so a sheet loaded
    today reads today - whatever date was saved into the file. Nothing in the
    calculation reads it: the engine works from the next due date, the
    anniversary and the billing day, and writes this column itself when it
    charges. Reference deduction rows are never stamped, because their dates
    are the processing dates the Validation page replays.
    """
    today = format_date(date.today())
    for row in rows:
        row[S.TODAY] = today
    return rows


def _is_data_row(row: dict) -> bool:
    """A real schedule record has a product and a readable anniversary date."""
    return bool(_clean(row.get(S.PRODUCT))) and parse_date(row.get(S.ANNIVERSARY)) is not None


def _rows_from_matrix(header: list, body: list, columns: list) -> tuple:
    names = [S.normalise_header(h) for h in header]
    data_rows: list = []
    notes: list = []

    for raw in body:
        row = {}
        for i, name in enumerate(names):
            row[name] = _clean(raw[i]) if i < len(raw) else ""
        if _is_data_row(row):
            data_rows.append(_normalise_dates({c: row.get(c, "") for c in columns}))
        else:
            text = " ".join(v for v in row.values() if v).strip()
            if len(text) > 20:
                notes.append(text)
    return data_rows, notes


def load_csv(stream, columns: list) -> tuple:
    if isinstance(stream, (bytes, bytearray)):
        stream = io.StringIO(stream.decode("utf-8-sig", errors="replace"))
    elif isinstance(stream, str):
        stream = io.StringIO(stream)
    reader = list(csv.reader(stream))
    if not reader:
        return [], []
    return _rows_from_matrix(reader[0], reader[1:], columns)


def load_excel(data: bytes, columns: list) -> tuple:
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data), data_only=True)
    ws = wb[wb.sheetnames[0]]
    matrix = [[("" if c is None else c) for c in r] for r in ws.iter_rows(values_only=True)]
    if not matrix:
        return [], []
    return _rows_from_matrix(matrix[0], matrix[1:], columns)


def load_any(filename: str, data: bytes, columns: list) -> tuple:
    """Load an uploaded CSV, XLSX or XLS payload into canonical rows."""
    lower = (filename or "").lower()
    if lower.endswith((".xlsx", ".xlsm", ".xltx")):
        return load_excel(data, columns)
    if lower.endswith(".xls"):
        raise ValueError("Legacy .xls is not supported. Save the sheet as .xlsx or .csv.")
    return load_csv(data, columns)


def load_sample(path: str, columns: list) -> tuple:
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        return load_csv(fh, columns)


def rows_to_csv(rows: list, columns: list) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({c: row.get(c, "") for c in columns})
    return buf.getvalue()


def to_frame(rows: list, columns: list):
    import pandas as pd
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame([{c: r.get(c, "") for c in columns} for r in rows], columns=columns)


@dataclass
class DataStore:
    """Everything the app holds between interactions."""
    schedule: list = field(default_factory=list)
    deductions: list = field(default_factory=list)
    schedule_notes: list = field(default_factory=list)
    reference_deductions: list = field(default_factory=list)
    source_name: str = ""
    # which sample this came from: "workbook", "multi" or "upload". The name on
    # screen is built from the data, so nothing may key off its wording.
    source_key: str = ""
    history: list = field(default_factory=list)
    # CMS facts the user recorded by hand: a new plastic, a status change. Kept
    # apart from history because they are not engine output - a refresh clears
    # what the engine produced, it does not un-report a lost card.
    card_events: list = field(default_factory=list)
    # The schedule exactly as it arrived, so a reset can undo every engine run
    # without needing the original file again.
    baseline: list = field(default_factory=list)

    @classmethod
    def from_sample(cls) -> "DataStore":
        schedule, notes = load_sample(SAMPLE_SCHEDULE, S.SCHEDULE_COLUMNS)
        reference, _ = load_sample(SAMPLE_DEDUCTION, S.DEDUCTION_COLUMNS)
        stamp_today(schedule)
        return cls(schedule=schedule, deductions=[], schedule_notes=notes,
                   reference_deductions=reference,
                   source_name="Card Holders Fee Schedule.csv (sample)",
                   source_key="workbook",
                   baseline=[dict(r) for r in schedule])

    @classmethod
    def from_multi_sample(cls) -> "DataStore":
        """Several card holders across five products, for a full scheduler run.

        The name on screen counts the card holders actually in the file, so it
        can never claim a number the data does not hold.
        """
        schedule, notes = load_sample(SAMPLE_MULTI, S.SCHEDULE_COLUMNS)
        stamp_today(schedule)
        holders = len({r.get(S.CARD_HOLDER, "") for r in schedule if r.get(S.CARD_HOLDER)})
        return cls(schedule=schedule, deductions=[], schedule_notes=notes,
                   reference_deductions=[],
                   source_name=f"Card Holders Fee Schedule - {holders} Holders.csv (sample)",
                   source_key="multi",
                   baseline=[dict(r) for r in schedule])

    @classmethod
    def from_lost_sample(cls) -> "DataStore":
        """One card holder's journey through a reported loss.

        Separate from the workbook on purpose: the workbook is the reference
        the Validation page compares against, so it is left exactly as supplied.
        """
        schedule, notes = load_sample(SAMPLE_LOST, S.SCHEDULE_COLUMNS)
        stamp_today(schedule)
        return cls(schedule=schedule, deductions=[], schedule_notes=notes,
                   reference_deductions=[],
                   source_name="Card Holders Fee Schedule - Card Lost.csv (sample)",
                   source_key="lost",
                   baseline=[dict(r) for r in schedule])

    @classmethod
    def from_credit_sample(cls) -> "DataStore":
        """One card holder, one scenario: the available credit limit has finished.

        Three snapshots of the same card and nothing else - no replacement, no
        renewal, no temporary block, no product move - so the force-post can be
        followed on its own.
        """
        schedule, notes = load_sample(SAMPLE_CREDIT, S.SCHEDULE_COLUMNS)
        stamp_today(schedule)
        return cls(schedule=schedule, deductions=[], schedule_notes=notes,
                   reference_deductions=[],
                   source_name="Card Holders Fee Schedule - Credit Limit.csv (sample)",
                   source_key="credit",
                   baseline=[dict(r) for r in schedule])

    @classmethod
    def from_never_sample(cls) -> "DataStore":
        """One card holder who is given a card and never activates it.

        Six snapshots of the same card and nothing else: the first annual fee is
        triggered by an activation that never comes, so no anniversary charges
        anything, the plastic expires unused, and the renewed card on the same
        PAN keeps the anniversary it always had.
        """
        schedule, notes = load_sample(SAMPLE_NEVER, S.SCHEDULE_COLUMNS)
        stamp_today(schedule)
        return cls(schedule=schedule, deductions=[], schedule_notes=notes,
                   reference_deductions=[],
                   source_name="Card Holders Fee Schedule - Never Activated.csv (sample)",
                   source_key="never",
                   baseline=[dict(r) for r in schedule])

    @classmethod
    def from_policy_sample(cls) -> "DataStore":
        """The product-level fee rules, two configurations side by side.

        The same facts on every card - issued 20 March 2025, activated 20 March
        2028 - read through a product that counts from the issuance date and
        collects every pending year, and one that counts from the first
        activation and collects the upcoming year alone. The third card holder
        is the replacement rule: a new plastic in the post holds nothing up.
        """
        schedule, notes = load_sample(SAMPLE_POLICY, S.SCHEDULE_COLUMNS)
        stamp_today(schedule)
        return cls(schedule=schedule, deductions=[], schedule_notes=notes,
                   reference_deductions=[],
                   source_name="Card Holders Fee Schedule - Fee Start Policy.csv (sample)",
                   source_key="policy",
                   baseline=[dict(r) for r in schedule])

    @classmethod
    def from_lost_dormant_sample(cls) -> "DataStore":
        """Two card holders whose cards went wrong after they were activated.

        One lost the card two days in and never told the bank; one stopped
        using it until the status went Dormant. Neither stops the annual fee:
        the schedule is what it runs on.
        """
        schedule, notes = load_sample(SAMPLE_LOSTDORMANT, S.SCHEDULE_COLUMNS)
        stamp_today(schedule)
        return cls(schedule=schedule, deductions=[], schedule_notes=notes,
                   reference_deductions=[],
                   source_name="Card Holders Fee Schedule - Lost and Dormant.csv "
                               "(sample)",
                   source_key="lostdormant",
                   baseline=[dict(r) for r in schedule])

    @classmethod
    def from_hard_block_sample(cls) -> "DataStore":
        """One card holder through a missed schedule, a hard block and a new card.

        A declined deduction retried the next morning; TMS failing again until
        the aging score cancels the card and fee charging stops; and the
        replacement that brings it back, which keeps the original anniversary
        and collects the held fee on the billing-cycle day of the month it is
        activated in - never on the activation day itself.
        """
        schedule, notes = load_sample(SAMPLE_HARDBLOCK, S.SCHEDULE_COLUMNS)
        stamp_today(schedule)
        return cls(schedule=schedule, deductions=[], schedule_notes=notes,
                   reference_deductions=[],
                   source_name="Card Holders Fee Schedule - Hard Block "
                               "Replacement.csv (sample)",
                   source_key="hardblock",
                   baseline=[dict(r) for r in schedule])

    @classmethod
    def from_mixed_sample(cls) -> "DataStore":
        """Card holders in every state at once: running, lost, terminated.

        Five cards on a routine cycle, one waiting on its first fee, two
        reported lost and four terminated - damaged, expired, renewed but not
        yet activated, and one simply closed.
        """
        schedule, notes = load_sample(SAMPLE_MIXED, S.SCHEDULE_COLUMNS)
        stamp_today(schedule)
        holders = len({r.get(S.CARD_HOLDER, "") for r in schedule if r.get(S.CARD_HOLDER)})
        return cls(schedule=schedule, deductions=[], schedule_notes=notes,
                   reference_deductions=[],
                   source_name=f"Card Holders Fee Schedule - Mixed {holders} Holders.csv "
                               "(sample)",
                   source_key="mixed",
                   baseline=[dict(r) for r in schedule])

    def seed_schedule(self, rows: list, notes: list, source: str,
                      key: str = "upload") -> None:
        self.source_key = key
        self.schedule = stamp_today(rows)
        self.baseline = [dict(r) for r in rows]
        self.schedule_notes = notes
        self.source_name = source
        self.deductions = []
        self.history = []
        self.card_events = []

    def record_card_event(self, index: int, changes: dict, note: str = "") -> dict:
        """Write a CMS fact onto a card: on the working sheet and on the baseline.

        A replacement or a status change is something that happened to the card,
        not something the engine produced, so it has to outlive a refresh. The
        as-loaded copy is updated alongside the working row, which is what makes
        the change stick everywhere the schedule is read.
        """
        if not (0 <= index < len(self.schedule)):
            return {}
        row = self.schedule[index]
        row.update(changes)
        mirror = self._baseline_row(index, row)
        if mirror is not None:
            mirror.update(changes)
        if note:
            self.card_events.append(note)
        return row

    def _baseline_row(self, index: int, row: dict):
        """The same card in the as-loaded copy, matched on identity not position.

        Position alone is not safe: the opening-record reset keeps one row and
        leaves the baseline whole, so the card holder and anniversary decide it.
        """
        holder = str(row.get(S.CARD_HOLDER, "")).strip()
        anniversary = str(row.get(S.ANNIVERSARY, "")).strip()
        for candidate in self.baseline:
            if (str(candidate.get(S.CARD_HOLDER, "")).strip() == holder
                    and str(candidate.get(S.ANNIVERSARY, "")).strip() == anniversary):
                return candidate
        return self.baseline[index] if index < len(self.baseline) else None

    def reset_working_state(self) -> int:
        """Put the data back as it was loaded: undo every run, drop every record.

        Returns how many deduction records were discarded.
        """
        dropped = len(self.deductions)
        if self.baseline:
            self.schedule = [dict(r) for r in self.baseline]
        self.deductions = []
        self.history = []
        return dropped

    def first_cycle_only(self) -> None:
        """Keep just the opening record, so a run can replay the whole scenario."""
        if self.schedule:
            self.schedule = [dict(self.schedule[0])]
        self.deductions = []
        self.history = []
        self.card_events = []
