# 4. The business rules

> **The authority is [reference/README.md](reference/README.md), section
> "Business rules the engine applies"** — seventeen numbered rules, each with
> the worked example from the sample workbook that proves it, plus the
> "Validation result" and "Known gaps" sections after it. This page is the map
> of that section: what each rule is, where it is implemented, and what a
> rebuild must get right. Where the two disagree, the README is right.

Everything here came from the sample workbook and the flow diagrams supplied
with the project. Nothing in the engine is assumed; where a rule was never
stated it is listed under "Known gaps" in the README and is **not** built.

---

## The shape of the thing

One **Card Holders Fee Schedule** row = one card holder, one fee type. The
engine is run for a *processing date*. For each row it:

1. **filters** — is the next due date on or before the processing date?
2. **calculates** — waiver, then VAT, from the fee and product configuration;
3. **deducts** — asks the stand-in TMS, which can decline;
4. **records** — writes a Card Holder Fee Deduction row, 32 columns;
5. **moves the schedule on** — last due, last charged, next due.

`rfc/engine.py` holds this: `evaluate()` decides, `process()` posts and
records, `run_batch()` walks the sheet. Each record carries the **flow steps**
it went through, which the Recurring Fee Engine screen shows.

---

## The rules, and where they live

| # | Rule | Implemented in |
| --- | --- | --- |
| 1 | **First fee on activation.** A row with no next due date is charged on its activation date. | `rfc/activation.py`, `engine.evaluate()` |
| 2 | **Then filter by due date.** Charged when next due date ≤ processing date. | `engine.evaluate()` |
| 3 | **Next due date** = the billing-cycle day inside the anniversary month, in the first such month after the charge date. | `dateutils.next_due_date()` |
| 4 | **Coverage** runs from the charge date to the day before the next due date. | `dateutils.coverage_primary/upcoming()` |
| 5 | **After a successful deduction**: last due date ← the due date just charged; last fee charged date ← the charge date; next due date ← a year on. | `engine.process()` |
| 6 | **A replacement or renewed card does not re-trigger the first fee** — the schedule already has a next due date. | `engine.evaluate()` |
| 7 | **A product move refunds before it deducts.** The unused months of the year already paid come back, then the new product's fee is charged. Upgrade and downgrade use the same arithmetic; only the words differ. | `engine.upgrade_reversal()`, `config.move_kind()` |
| 8 | **The first fee is triggered by activation; after that the schedule rules** — the fee follows the card holder relationship, whatever the card's status says, unless the configuration is switched to hold it. | `engine.status_halts_fee()`, `AgingConfig.status_stops_fee` |
| 9 | **When the available credit limit has finished, the fee is force-posted** — the balance goes over the limit and the available credit limit goes negative. Switch `force_post_over_limit` off and it is declined instead. | `engine.credit_state()`, `FeeChargeConfig.force_post_over_limit` |
| 10 | **No activation, no fee.** A card never switched on is never charged, whatever else the row says. | `engine.ever_activated()` |
| 11 | **Where the fee starts, and what it collects, are the product's business** — `issuance` vs `first_activation`, and `all` pending years vs `upcoming` only. | `config.FeeRules`, `config.rules_for()` |
| 12 | **The billing cycle day is the card holder's to change**, and the change moves the due date without changing the anniversary. | `dateutils.clamp_day()`, schedule screen |
| 13 | **A cancelled card is the end of that card.** A new card is a new row, not a continuation. | `engine.is_cancelled()` |
| 14 | **Every other status leaves the annual fee alone** — lost, dormant, blocked, terminated: the charge still falls. | `engine.charged_while_off()` |
| 15 | **A declined deduction is retried, not lost.** The record is written with the decline; the next due date does not move. | `engine.process()` |
| 16 | **A hard block stops charging; the replacement that lifts it collects on the billing-cycle day of the month the new plastic is activated.** | `engine.hard_blocked_by_aging()`, `process_replacement()` |
| 17 | **Fee amount** comes from Fee/Charge Configuration and Product Configuration — or, with the catalogue on, from the product's own profile. | `rfc/calculator.py`, `config.default_catalogue()` |

---

## The defaults, exactly

From `rfc/config.py`. A rebuild that changes any of these changes what the
Validation screen reports.

**Fee/Charge Configuration**

| Setting | Default |
| --- | --- |
| `annual_fee` | 5000.00 |
| `replacement_fee` (plastic card fee) | 150.00 |
| `currency` | `BDT` |
| `vat_enabled` | **False** |
| `vat_rate` | 0.15 |
| `vat_mode` | `exclusive` |
| `force_post_over_limit` | **True** |

**Product Configuration**

| Setting | Default |
| --- | --- |
| `product` | Platinum |
| `card_validity_years` | 3 |
| `waiver_enabled` | True |
| `waiver_schedule` | `{1: 0, 2: 20, 3: 50, 4: 100}` — year 1 free, year 2 pays 20%, year 3 50%, year 4 onward in full |
| `fee_start` | `issuance` |
| `pending_policy` | `all` |

**Aging System**

| Setting | Default |
| --- | --- |
| `stop_on_status_enabled` | False |
| `stop_statuses` | Terminated, Blocked, Closed, Suspended / Lost marked |
| `status_stops_fee` | False |
| `pin_retry_limit` | 3 |
| `hard_block_score` | **8** |
| `hard_block_statuses` | **`("Doubtful (D/F)",)`** — only this one out of the box |
| `hard_block_enabled` | True |

**Aging classifications**, worst last, with the good one named
`AGING_GOOD = "Unclassified"`:

```
Unclassified · Special Mention · Substandard · Doubtful (D/F) · Bad / Loss
```

> "Unclassified" is the bank's term for the state in which nothing is wrong.
> The word "Good" was used early on and was replaced everywhere; a rebuild
> should not reintroduce it.

**The product catalogue** (`use_catalogue` is **False** by default, so every
card prices at the flat 5,000 unless it is switched on):

| Product | Annual fee | Validity | VAT | Waiver | Plastic fee |
| --- | --- | --- | --- | --- | --- |
| Platinum | 5,000 | 3 | inclusive | yes `{1:0, 2:20, 3:50, 4:100}` | 150 |
| Signature | 12,000 | 5 | **none** | yes `{1:0, 2:25, 3:50, 4:100}` | 250 |
| Titanium | 6,000 | 4 | exclusive | yes | 200 |
| Gold | 3,000 | 3 | exclusive | no | 120 |
| Classic | 1,500 | 3 | exclusive | no | 100 |

---

## The scenarios the engine knows

Each has a sample sheet behind it (see [07-data-and-sheets.md](07-data-and-sheets.md))
and is named by `rfc/scenario.py`, which reads the row's own words rather than
inventing a rule.

| Scenario | What it exercises |
| --- | --- |
| **Single Card Holder** | The reference workbook: activation, a damaged card replaced, renewal after expiry, a product upgrade and a downgrade, a temporary block, a credit line that runs out. The Validation screen replays this one. |
| **Report Card Lost** | The same holder through a reported loss and what follows it. |
| **Card Lost and Dormant** | Two cases on one holder: a card lost and never reported; and no transaction for three months, so the card is dormanted. The fee runs on the schedule through both. |
| **Hard Block Replacement** | A decline retried the next morning; the aging climbing row by row to score 8 / Doubtful (D/F) so the engine hard blocks the card; then the aging back to Unclassified with a replacement plastic owed; then the replacement that brings the card back — same anniversary, six years' validity, and the held fee collected on the billing-cycle day of the month it is activated in. |
| **Never Activated** | A card given and never switched on: three anniversaries, an expiry on an unused plastic, a renewed card on the same PAN — nothing charged on any of it. Then: the holder comes in on 1 Mar 2029 and the billing day moves 5 → 10; the holder calls to discontinue on 10 Feb 2028; and the card is lost before activation, replaced on a new PAN, the second card's activation charged as the first card's fee. |
| **Credit Limit** | One row, one calculation: the available credit limit has finished and the fee is force-posted. |
| **Fee Start Policy** | The two product-level rules side by side on the same facts. |
| **Mixed 12 Card Holders** | Twelve cards in every state at once, each priced from its own product profile. |
| **Multiple Card Holders** | Fifteen cards across all five products, for a full scheduler run. |

---

## The two conventions that hold the sheets together

Both are checked by the `lost_dormant.py` suite across **every** sheet that
ships, and a rebuild must keep them:

1. **No sheet moves a due date without saying what paid for it.** If a row's
   next due date has moved, a last due date and a last fee charged date say why.
2. **A row that was never charged carries no last charged date**, however many
   anniversaries have gone by.

---

## What is deliberately not built

The README's **"Known gaps, needing a rule before they are built"** section
lists them. They are not omissions to be filled in by guessing: each one needs
a business decision first. A rebuild that invents behaviour for any of them is
wrong, however reasonable the invention.
