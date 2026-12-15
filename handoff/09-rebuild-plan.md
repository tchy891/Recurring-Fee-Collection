# 9. Rebuilding it from this pack

Build order, with the acceptance check for each step. Each step leaves the
project runnable; nothing here needs the next step to be useful.

Where a step says *"check"*, the named suite in [checks/](checks/) is the
acceptance test — copy it in early and run it as you go, rather than at the end.

---

## Step 0 — the empty folder

```
mkdir annual-fee-recurring-engine && cd $_
copy this pack into handoff/
python -m pip install flask openpyxl
```

Create `.gitignore` first, with `data/users.json`, `data/appearance.json`,
`data/secret.key`, `__pycache__/` in it. The repository must never hold a
password hash or a signing key.

---

## Step 1 — the data model

**Build:** `rfc/schema.py` — the 26 schedule columns and the 32 deduction
columns, in the source workbook's order, with `SHORT_LABELS`, `DATE_COLUMNS`
and `normalise_header()`.
Then `rfc/store.py` — CSV and Excel loading, date normalisation, the narrative
rows kept out of the grid, and `DataStore`.
Then put the ten sample sheets under `data/`, CSV and XLSX both.

**Reference:** [07-data-and-sheets.md](07-data-and-sheets.md).

**Check:** a sheet loads, round-trips to CSV, and `lost_dormant.py` passes its
"every sheet that ships" section.

---

## Step 2 — dates and money

**Build:** `rfc/dateutils.py` (`next_due_date`, `coverage_*`, `add_years`,
`clamp_day`, `expiry_for`, `billing_on_or_after`), `rfc/config.py` (every
default in [04-business-rules.md](04-business-rules.md)), `rfc/calculator.py`
(waiver then VAT) and `rfc/activation.py` (the first fee).

**Check:** the arithmetic sections of `coverage_audit.py`.

> Get the defaults exactly right — 5,000 / 150 / BDT, VAT **off**, waiver
> `{1:0, 2:20, 3:50, 4:100}`, hard block at score **8** and `Doubtful (D/F)`
> only, `AGING_GOOD = "Unclassified"`. The Validation screen's result depends
> on them.

---

## Step 3 — the engine

**Build:** `rfc/engine.py` — `evaluate()`, `process()`, `run_batch()`, plus
the scenario helpers (lost marks, cancellation, temporary and hard blocks,
upgrade reversal, credit state, first activation). Then `rfc/scenario.py`,
which names what happened and writes the notes **one fact to a line**. Then
`rfc/validation.py`, which replays the reference workbook field by field.

**Reference:** [04-business-rules.md](04-business-rules.md) and
`reference/README.md`'s seventeen rules with their worked examples.

**Check:** `coverage_audit.py` — **546 of 546** — and `reco_facts.py` once the
answer base exists. This is the step that decides whether the rebuild is the
same product.

---

## Step 4 — accounts, state and runtime

**Build:** `rfc/runtime.py` (where it may write), `rfc/kv.py` (a KV store over
HTTP where a host gives one), `rfc/sessions.py` (memory / file / KV working
state, 12-hour lifetime), `rfc/auth.py` (PBKDF2-HMAC-SHA256, 200,000
iterations, per-account salt, seeded demo accounts, public mode).

**Check:** `hosting.py`.

---

## Step 5 — the Flask application

**Build:** `web.py` with the routes in [05-ui-and-appearance.md](05-ui-and-appearance.md),
`templates/base.html` as the shell, and `static/css/app.css` starting with the
token block. Run with `debug=False, use_reloader=False` on port **8780**
(`RFC_PORT`), and read the signing key from `data/secret.key`.

Then the screens, in this order — each is useful on its own:

1. `schedule.html` — upload, the scenario chips, the grid, the notes panel
2. `engine.html` — processing date, preview, decisions, flow steps
3. `deduction.html` — the 32 columns
4. `config.html` — the four stores
5. `validation.html` — the replay
6. `dashboard.html` — the charts, read off the records
7. `howitworks.html` — the flow diagrams
8. `account.html`

**Check:** `web_test.py`, then `list_ui.py`, `graphs_ui.py`, `notes_refresh.py`,
`cut_cells.py`, `set_names.py`, `scenario_lines.py`, and the five scenario
screen suites.

---

## Step 6 — the sign-in page

**Build:** `login.html` and the gate section of the stylesheet. The layout,
the film sizing and the colour pattern are specified in
[05-ui-and-appearance.md](05-ui-and-appearance.md); follow it exactly,
including that only the second headline line and the point icons take the
button colour.

Put the demo film at `public/Recurring Fee Collection Demo.mp4` and serve it
from that path with
`send_file(..., conditional=True)` so ranges work - on a host that serves
`public/` itself, that route is never reached and the file comes from the CDN.
`RFC_DEMO_URL` overrides it with an address elsewhere, and a copy with neither
must say so instead of breaking.

**Check:** `home_page.py`.

---

## Step 7 — appearance

**Build:** `rfc/appearance.py` and `appearance.html`: the six preferences, the
presets, `legible()`, the ink adaptation against the ground in use, and
`readable_on()` for a filled button's label. Write the CSS into every
application page **and** into `localStorage['rfcAppearance']`.

**Check:** `ink_theme.py` and `shell_bits.py`.

---

## Step 8 — RECO

**Build:** `templates/_mascot.html` (the drawing, the glaze, the shine, the
jets), `templates/_bot.html` (the dock, the panel, the dragging, the flight),
and `rfc/assistant.py` (the topics, the cues, the scoring, the two scopes).

**Reference:** [06-reco.md](06-reco.md), including the list of traps.

**Check:** `bot_ui.py` and `reading.py`, then `reco_explains.py` once the
screens are all in.

---

## Step 9 — hosting and the documentation

**Build:** `wsgi.py`, `Procfile`, `Dockerfile`, `render.yaml`, `vercel.json`,
`.vercelignore`, `run_web.bat`, and the project's own `README.md` and
`DEPLOY.md` (start from `reference/`).

**Check:** `hosting.py` again, and a deploy to whichever host you use.

---

## When is the rebuild done?

All 22 suites green, run in batches after a restart:

```
all checks passed      web_test (ALL ROUTES OK), coverage_audit (546 of 546),
                       reco_facts, reco_explains, lost_dormant, home_page,
                       shell_bits, bot_ui, reading, ink_theme,
                       scenario_lines, set_names, cut_cells
FAILURES: 0            list_ui, graphs_ui, never_screens, block_screens,
                       move_screens, credit_screens, policy_screens,
                       notes_refresh, hosting
```

and the Validation screen reporting the same result as
`reference/README.md`'s "Validation result" section.
