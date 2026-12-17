# The checks

The 22 verification suites, exactly as they are run against the project.
[../08-verification.md](../08-verification.md) says what each one covers and
how to run them; this page is the short version.

```
python -m pip install flask openpyxl
python -m pip install playwright && python -m playwright install chromium   # browser suites only

# in another terminal, from the project root:
python web.py

cd handoff/checks
python coverage_audit.py        # the engine, 546 checks, no browser
python home_page.py             # the sign-in page, needs the browser
```

Each suite ends with `all checks passed` / `FAILURES: 0`, or lists what failed
and exits non-zero.

## Before you run them

- The application must be running on **8780**, and the server must have been
  **restarted since the last Python or template change** — it runs without the
  reloader, so a stale process is the usual cause of a puzzling failure.
- Run them in **small batches**. Several stream the 68 MB demo film; all of
  them at once starves the machine and produces timing failures that pass
  again on their own.
- A suite that needs Playwright and cannot find it skips that section rather
  than failing.

## Where things are written

Screenshots go to `handoff/checks/shots/`. The project root is resolved from
each file's own location, so the pack works wherever it is unpacked; nothing
here holds a machine-specific path.

## Against a live deployment

`deployed.py` is the odd one out: it drives a hosted copy over the wire rather
than this machine, and needs nothing installed but Python.

```
python deployed.py https://your-project.vercel.app
python deployed.py https://your-project.vercel.app <username> <password>
```

Without credentials it checks what anyone with the address can see; with them
it signs in, loads a sheet, runs the engine and confirms the account survives
a fresh connection. It creates nothing and deletes nothing.

## The 23 that run against this machine

| No browser | Browser |
| --- | --- |
| `rules_audit.py` — every rule, every sheet | `home_page.py` — the sign-in page |
| `coverage_audit.py` — the engine, 546 checks | `shell_bits.py` — sidebar, theme, appearance |
| `reco_facts.py` — RECO's claims vs the engine | `bot_ui.py` — RECO's panel, flight, jets, shine, card |
| `reco_explains.py` — every printed sentence answerable | `reading.py` — the reading position |
| `lost_dormant.py` — the sheet conventions | `ink_theme.py` — appearance and contrast |
| `web_test.py` — every route | `list_ui.py`, `cut_cells.py`, `scenario_lines.py`, `set_names.py`, `graphs_ui.py`, `notes_refresh.py` |
| `hosting.py` — the serverless story, and who may sign in publicly | `never_screens.py`, `block_screens.py`, `move_screens.py`, `credit_screens.py`, `policy_screens.py` |
