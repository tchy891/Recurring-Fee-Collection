# 8. Verification — how this project is proved to work

Nothing in this project is documented as working because it looks right. Every
rule, screen and behaviour has a check that would fail if it broke, and the
checks are run **after a restart**, against the real application on port 8780.

The 24 suites are in [checks/](checks/). They were written alongside the
features and they are the fastest way to tell whether a rebuild is correct:
point them at the rebuilt project and they will say.

## Running them

```
cd handoff/checks
python web_test.py                 # one suite
```

Each prints `[PASS]` / `[FAIL]` lines and ends with either
`all checks passed` / `FAILURES: 0`, or a list of what failed and a non-zero
exit code.

**Before a run that touches the browser:**

1. The application must be running — `python web.py` — because the browser
   suites drive the real thing on `http://127.0.0.1:8780`.
2. The server must have been **restarted since the last Python or template
   change**. A stale process is the single most common cause of a confusing
   failure.
3. `playwright` and its Chromium build must be installed:
   `python -m pip install playwright && python -m playwright install chromium`.
   Suites that need it and cannot find it skip that section rather than fail.

**Run them in small batches.** Several of them stream the 68 MB demo film;
twenty at once on one machine starves it and produces timing failures that
pass again when run alone.

The suites resolve the project from their own location, so they work wherever
the pack is unpacked. Screenshots are written to `handoff/checks/shots/`.

## What each suite covers

### The engine and the rules — no browser needed

| Suite | What it proves |
| --- | --- |
| `rules_audit.py` | **The last look.** Takes each of the nine sheets, runs the engine over every row day by day for seven years, and asks of everything it wrote whether the rules hold - restated in that file from the business, not from the engine. Then the six rules a sweep cannot see (force-post, a refusal, a product move, a cancellation, the hard block stage by stage, the plastic fee), and the reference workbook replayed on the terms it was recorded under. |
| `coverage_audit.py` | **546 checks.** The business rules, exhaustively: due dates, coverage, waiver, VAT, activation branches, product moves, credit limit, hard block, replacement, fee-start policies, every sample sheet replayed. This is the one that says the engine is right. |
| `reco_facts.py` | Every business claim in RECO's answers driven against the engine. If an answer says a Signature plastic fee is 250, the engine is asked. |
| `reco_explains.py` | Scrapes the sentences the screens actually print and asks RECO about each one — 176 of them — and checks the outside scope never leaks an inside answer or a figure. |
| `lost_dormant.py` | The Lost-and-Dormant sheet, and the two conventions across **every** sheet that ships: no due date moves without something paying for it; a row never charged carries no last charged date. |
| `web_test.py` | Every route answers, the menu is right, redirects land where they should, CSV and Excel upload both work. |
| `hosting.py` | The serverless story: read-only deployment, a different instance answering the next request, the KV store standing in for the filesystem — with a fake Upstash server. Also who may sign in on a public URL. |
| `deployed.py` | **The only one that runs against a live deployment**, not this machine: `python deployed.py https://your-project.vercel.app [user] [pass]`. The sign-in page is served, the stylesheet answers as CSS (which is how you learn whether the host serves `/static`), the film plays from wherever it was put, the shipped logins are refused where the page says they are, and — with credentials — a sheet loads, the engine runs, the records are there, and the account is still there on a fresh connection. It creates nothing and deletes nothing. |

### The screens — Playwright

| Suite | What it proves |
| --- | --- |
| `home_page.py` | The sign-in page: layout (pitch, film under it, card level with the middle), the film's frame and controls, the caption, autoplay, range streaming, sign-in, and that nothing of it leaks into the application. |
| `shell_bits.py` | The shell: sidebar collapse, theme switch, the appearance round trip, the mascot following the accent. |
| `bot_ui.py` | RECO: the panel, the answers, the copying, the dragging, the flight and its jets, the shine, the card over its head on hover, and that it never flies inside the application. |
| `reading.py` | The reading position — an answer is scrolled to its **first** line, not the bottom of the thread — and the suggestions at the end. |
| `ink_theme.py` | Appearance: the font colour, the KONA Sky and Console night presets, the contrast rules in both themes, the glaze on RECO, and the whole look surviving the trip from the server to the sign-in page. |
| `list_ui.py` | The schedule and deduction tables: sorting, the notes panel, folded cells. |
| `cut_cells.py` | Long text folded to one line with the whole of it in the hover. |
| `scenario_lines.py` | Record notes written one fact to a line. |
| `set_names.py` | The scenario chips: names, equal widths, and each one loading its sheet. |
| `graphs_ui.py` | Graphical Representation: every figure drawn is a figure the records hold. |
| `notes_refresh.py` | The notes panel's state across a refresh. |

### The scenarios, end to end on the screens

| Suite | Scenario |
| --- | --- |
| `never_screens.py` | Never Activated, including the three follow-on cases |
| `block_screens.py` | Temporary blocks and hard blocks |
| `move_screens.py` | Product upgrade and downgrade, with the refund |
| `credit_screens.py` | The credit line that has run out, force-posted |
| `policy_screens.py` | Fee start policy: issuance vs first activation, all vs upcoming |

## The working protocol

This is how every change in this project was made:

```
change the code
  → restart the server            (python changes AND template changes)
  → run the suites that cover it
  → fix what failed
  → run the full set in batches
  → only then say it works, and say what was run
```

And when something is reported broken: **reproduce it first** with a script
that fails, then fix it, then keep the reproduction as a check. The
`ink_theme.py` end-to-end section exists because of exactly that — a reported
colour mismatch that turned out to be a stale server process.

## Writing a new check

The suites share one shape, which is worth keeping:

```python
fails = []

def check(label, got, want):
    ok = got == want
    print(("   [PASS] " if ok else "   [FAIL] ") + label)
    if not ok:
        print("          got  " + repr(got))
        print("          want " + repr(want))
        fails.append(label)
```

- The label reads as a sentence about the product — *"a card nobody ever
  activated is not charged it"* — not about the code.
- Compare tuples in one check when the facts belong together.
- Poll for a condition rather than sleeping a fixed time.
- Put the browser in `reduced_motion="reduce"` when the mascot's flight would
  interfere, and use `click(force=True)` for anything that moves.
- Leave no test account behind: delete anything a suite creates.
