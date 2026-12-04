"""Annual Fee / Charge Calculation — the calculation box of the RFC flow.

Reads Fee/Charge Configuration and Product Configuration, applies the waiver
rule, then the VAT treatment, and returns a full breakdown of what the
customer is charged.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .config import EngineConfig


@dataclass
class FeeBreakdown:
    currency: str
    configured_fee: float      # the fee held in Fee/Charge Configuration
    card_year: int             # which year of the card's life this charge is for
    payable_pct: int           # share of the fee the customer pays after the waiver
    gross_charge: float        # full customer charge before any waiver
    net_charge: float          # what the customer is actually charged
    waived: float              # gross - net
    fee_component: float       # the fee part of net_charge, excluding VAT
    vat_component: float       # the VAT part of net_charge
    vat_mode: str
    notes: list = field(default_factory=list)

    @property
    def amount(self) -> float:
        return round(self.net_charge, 2)


def card_year_for(anniversary: date | None, charge_date: date, max_year: int = 4) -> int:
    """Year of the card's life the charge belongs to. Year 1 is the first."""
    if anniversary is None:
        return 1
    year = (charge_date.year - anniversary.year) + 1
    return max(1, min(year, max_year))


def _split(total: float, rate: float) -> tuple[float, float]:
    """Split a customer charge that already contains VAT into fee and VAT."""
    fee = total / (1 + rate)
    return round(fee, 2), round(total - fee, 2)


def max_waiver_year(config: EngineConfig, product: str | None = None) -> int:
    profile = config.profile_for(product)
    schedule = profile.waiver_schedule if profile else config.product.waiver_schedule
    return max(schedule) if schedule else 4


def combine(parts: list, label: str) -> FeeBreakdown:
    """Roll several cycles up into the single charge TMS is asked for."""
    first = parts[0]
    total = round(sum(p.net_charge for p in parts), 2)
    gross = round(sum(p.gross_charge for p in parts), 2)
    return FeeBreakdown(
        currency=first.currency,
        configured_fee=first.configured_fee,
        card_year=parts[-1].card_year,
        payable_pct=int(round(total / gross * 100)) if gross else 100,
        gross_charge=gross,
        net_charge=total,
        waived=round(gross - total, 2),
        fee_component=round(sum(p.fee_component for p in parts), 2),
        vat_component=round(sum(p.vat_component for p in parts), 2),
        vat_mode=first.vat_mode,
        notes=[label],
    )


def calculate(config: EngineConfig, anniversary: date | None, charge_date: date,
              product: str | None = None, force_year: int | None = None) -> FeeBreakdown:
    """Price one charge.

    With the product catalogue switched on, the card's own product supplies the
    fee, the VAT treatment and the waiver rule. Otherwise the single Fee/Charge
    and Product configuration prices every card the same way.
    """
    fee_cfg, prod_cfg = config.fee, config.product
    notes: list[str] = []

    profile = config.profile_for(product)
    if profile is not None:
        base = float(profile.annual_fee)
        rate = float(fee_cfg.vat_rate) if profile.vat_enabled else 0.0
        vat_enabled, vat_mode = profile.vat_enabled, profile.vat_mode
        waiver_enabled, waiver_schedule = profile.waiver_enabled, profile.waiver_schedule
        notes.append(profile.name + " product profile")
    else:
        base = float(fee_cfg.annual_fee)
        rate = float(fee_cfg.vat_rate) if fee_cfg.vat_enabled else 0.0
        vat_enabled, vat_mode = fee_cfg.vat_enabled, fee_cfg.vat_mode
        waiver_enabled, waiver_schedule = prod_cfg.waiver_enabled, prod_cfg.waiver_schedule

    # Full charge before any waiver, per the VAT treatment.
    if vat_enabled and vat_mode == "exclusive":
        gross = round(base * (1 + rate), 2)
        notes.append(f"VAT exclusive: {base:,.2f} + {rate:.0%} VAT")
    else:
        gross = round(base, 2)
        if vat_enabled:
            notes.append(f"VAT inclusive: {base:,.2f} already contains {rate:.0%} VAT")

    # Waiver held in Product Configuration.
    max_year = max(waiver_schedule) if waiver_schedule else 4
    year = force_year if force_year is not None else card_year_for(anniversary, charge_date, max_year)
    year = max(1, min(year, max_year))
    if waiver_enabled:
        payable = int(waiver_schedule.get(year, 100))
        notes.append(f"Waiver rule, year {year}: customer pays {payable}%")
    else:
        payable = 100

    net = round(gross * payable / 100.0, 2)
    fee_part, vat_part = _split(net, rate) if rate else (net, 0.0)

    return FeeBreakdown(
        currency=fee_cfg.currency,
        configured_fee=base,
        card_year=year,
        payable_pct=payable,
        gross_charge=gross,
        net_charge=net,
        waived=round(gross - net, 2),
        fee_component=fee_part,
        vat_component=vat_part,
        vat_mode=vat_mode if vat_enabled else "no VAT",
        notes=notes,
    )
