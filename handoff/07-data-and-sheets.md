# 7. The data: columns, sheets and files

## The two tables

Both are defined in `rfc/schema.py`, in the source workbook's own order. The
deduction table is the schedule's 26 columns **plus six**, so a record carries
the whole state of the row it came from.

### Card Holders Fee Schedule — 26 columns

```
 1  Card Holder                                   14  Due Date to Onwards
 2  Product                                       15  Card Replacement date
 3  Card Status                                   16  Upgraded from Product
 4  Fee Type                                      17  Product Upgrade date
 5  Trigger                                       18  Block/Suspension Reason
 6  Anniversary/Creation/Perso Date               19  Total Credit Limit
 7  Expiry date (Anniversary Date + Card Validity) 20  Purchase Outstanding
 8  Activation Date                               21  First Activation Date
 9  Billing Cycle/Day of the Month                22  Aging Score
10  Next Due Date                                 23  Aging Status
11  Last Due date                                 24  Cancellation Date
12  Last Fee/Charged Date                         25  Cancellation Reason
13  Current Date/ Today                           26  Cancellation Request Channel
```

### Card Holder Fee Deduction — 32 columns

The 26 above, then:

```
27  Bank Fees/Charge          the annual fee charged
28  Replacement fee           the plastic card fee, in its own column
29  Refund/Reversal           what came back on a product move
30  Available Credit Limit    after the posting
31  Fee/Charged Status        Success / Declined / …
32  Reason/Remarks            the story of the row, one fact to a line
```

`schema.py` also holds `SHORT_LABELS` (what the screens show), `DATE_COLUMNS`
(what is parsed as a date) and `normalise_header()` with its alias table, so a
sheet whose headers are spelled slightly differently still loads.

## The sheets that ship

Ten schedules and one deduction reference, each as **both `.csv` and `.xlsx`**
under `data/`. The CSV is the readable one; the XLSX is what a bank person
actually opens. **They must agree** — a change to one is a change to both.

| File | Scenario |
| --- | --- |
| `Card Holders Fee Schedule.csv/.xlsx` | Single Card Holder — the reference workbook (C001) |
| `… - Card Lost.csv/.xlsx` | Report Card Lost |
| `… - Lost and Dormant.csv/.xlsx` | Card Lost and Dormant |
| `… - Hard Block Replacement.csv/.xlsx` | Hard Block Replacement |
| `… - Never Activated.csv/.xlsx` | Never Activated |
| `… - Credit Limit.csv/.xlsx` | Credit Limit |
| `… - Fee Start Policy.csv/.xlsx` | Fee Start Policy |
| `… - Mixed 12 Holders.csv/.xlsx` | Mixed 12 Card Holders |
| `… - 15 Holders.csv/.xlsx` | Multiple Card Holders |
| `Card Holder Fee Deduction.csv/.xlsx` | The reference deduction records the Validation screen compares against |

The constants that name them are `SAMPLE_SCHEDULE`, `SAMPLE_LOST`,
`SAMPLE_LOSTDORMANT`, `SAMPLE_HARDBLOCK`, `SAMPLE_NEVER`, `SAMPLE_CREDIT`,
`SAMPLE_POLICY`, `SAMPLE_MIXED`, `SAMPLE_MULTI`, `SAMPLE_DEDUCTION` in
`rfc/store.py`.

## How a sheet is read

`rfc/store.py`:

- `load_csv()` / `load_excel()` / `load_any()` — a header row, then rows.
- **Narrative rows are kept, but out of the table.** A sample sheet carries
  lines that explain the scenario; `_is_data_row()` tells them from data, and
  the narrative becomes the *"What this sheet is carrying"* notes panel, so
  the grid stays clean.
- Dates are normalised on the way in (`_normalise_dates()`), including Excel's
  serial numbers.
- `stamp_today()` fills *Current Date/ Today* where a sheet left it blank.
- `DataStore` holds the schedule and the deduction records together, with a
  `from_*_sample()` constructor per sheet, `reset_working_state()` to go back
  to the opening record, and `record_card_event()` for things the screens do.

## Uploading

The schedule screen takes **CSV or Excel**. The file is read with the same
loader as a sample, so an uploaded sheet behaves exactly like one that ships —
including its narrative rows and its blocks.

## What must never be committed

`data/users.json`, `data/appearance.json` and `data/secret.key` are
gitignored and excluded from every deployment bundle. The repository has
never held a readable password.

The demo film is `public/Recurring Fee Collection Demo.mp4`. It is **not** excluded from the
deployment: everything under `public/` is served by the host itself rather
than from inside the function, so it costs a cold start nothing. The
screenshot folders are excluded by `.vercelignore`.
