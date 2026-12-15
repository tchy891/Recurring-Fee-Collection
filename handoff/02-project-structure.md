# 2. Project structure

Line counts are from the working copy this pack was exported from. They are
there to say how much is in each file, not as a target to hit.

```
Recurring Fee Collection/
├─ web.py                     2276   the Flask application: every route, every screen
├─ wsgi.py                      15   WSGI entry point for hosts (wsgi:app)
├─ app.py                      147   the older Streamlit front end
├─ serve_live.py               205   Streamlit behind a Cloudflare quick tunnel
├─ rfc/                             the engine and the domain - no web framework in here
│  ├─ __init__.py                2
│  ├─ runtime.py               102   where the app may write (laptop vs serverless)
│  ├─ kv.py                     85   key/value store over HTTP (Upstash REST), when a host gives one
│  ├─ sessions.py              179   one browser's working state: memory, file or KV store
│  ├─ auth.py                  227   accounts, PBKDF2 hashes, seeding, public mode
│  ├─ appearance.py            494   per-account look -> CSS custom properties
│  ├─ assistant.py            1527   RECO's answer base and its matcher
│  ├─ schema.py                242   the 26 schedule columns and the 32 deduction columns
│  ├─ store.py                 385   loading/saving the two tables, the ten sample sheets
│  ├─ dateutils.py             204   date parsing and the schedule arithmetic
│  ├─ config.py                325   fee, product, catalogue, aging - every default
│  ├─ calculator.py            132   waiver then VAT: what the customer is charged
│  ├─ activation.py            118   the first annual fee, triggered by activation
│  ├─ engine.py               1495   the engine: evaluate, decide, post, record, move on
│  ├─ scenario.py              404   names what happened on a row, and writes the notes
│  └─ validation.py            125   replays the workbook and compares field by field
├─ templates/                       Jinja templates
│  ├─ base.html                475   the shell: sidebar, top bar, theme, appearance, toasts
│  ├─ login.html               212   the sign-in page: pitch, card, demo film
│  ├─ schedule.html            683   Card Holders Fee Schedule: upload, scenarios, the grid
│  ├─ engine.html              225   the run screen: processing date, preview, decisions
│  ├─ deduction.html           136   the 32-column deduction records
│  ├─ dashboard.html           259   Graphical Representation
│  ├─ config.html              340   Configuration: the four stores
│  ├─ validation.html           66   the replay result
│  ├─ howitworks.html           22   the flow, drawn
│  ├─ appearance.html          177   Appearance: colour, font, ink, shape, background
│  ├─ account.html              33   My Account
│  ├─ _bot.html                663   RECO: the dock, the panel, the flight, the copying
│  ├─ _mascot.html             142   RECO's drawing, as one macro
│  ├─ _flow_chain.html         319   the engine flow diagram
│  ├─ _calc_diagram.html       129   the calculation diagram
│  ├─ _notes.html               20   the notes panel a sheet carries
│  ├─ _toasts.html              60   the toast strip
│  └─ _cut.html                 19   the macro that folds a long cell to one line
├─ static/css/
│  ├─ app.css                 1342   the whole look: tokens, shell, tables, RECO
│  └─ flowchart.css            170   the flow diagrams
├─ ui/                              the Streamlit front end's own views
│  ├─ __init__.py                0
│  ├─ theme.py                  83
│  └─ views.py                 483
├─ data/                            the sheets that ship, and the private state
│  ├─ Card Holders Fee Schedule.csv/.xlsx          the reference workbook (C001)
│  ├─ Card Holders Fee Schedule - *.csv/.xlsx      the nine other sample sheets
│  ├─ Card Holder Fee Deduction.csv/.xlsx          the reference deduction records
│  ├─ users.json          (gitignored, first run)
│  ├─ appearance.json     (gitignored, first run)
│  └─ secret.key          (gitignored, first run)
├─ public/Recurring Fee Collection Demo.mp4   the film, served by the host, not by the app
├─ Demo Video Shots/            16 files: 15 4K stills + VIDEO-PROMPT.md
├─ Product Shots/               16 screenshots used in the README
├─ tools/cloudflared.exe        the tunnel binary run_live.bat uses
├─ README.md                   583   the product's own documentation - the business rules live here
├─ DEPLOY.md                   169   hosting, step by step
├─ requirements.txt / requirements-streamlit.txt
├─ run_web.bat / run_app.bat / run_live.bat
├─ Dockerfile / Procfile / render.yaml / vercel.json / pyproject.toml
├─ .python-version / .gitignore / .dockerignore / .vercelignore
└─ .streamlit/config.toml
```

## What each layer is allowed to do

```
            templates/ + static/        drawing only
                   ↑
                 web.py                 routing, forms, session, presentation
                   ↑
                  rfc/                  every business decision
                   ↑
                 data/                  sheets in, records out
```

- `rfc/` imports **no** web framework. Not Flask, not Streamlit. This is what
  lets the same engine serve both front ends and lets the suites drive it
  directly.
- `web.py` takes no business decision of its own. Where it looks like it does
  — a label, a phrase, a rounding for display — the decision itself came from
  `rfc/`.
- Templates hold no arithmetic. Anything computed arrives in the context.

## Reading order for someone new to the code

1. `rfc/schema.py` — the shape of the two tables. Everything else refers to it.
2. `rfc/config.py` — every default in one place, with the reasoning in comments.
3. `rfc/dateutils.py` — `next_due_date()` and friends; the whole cadence.
4. `rfc/calculator.py` and `rfc/activation.py` — what a card is charged, and the first charge.
5. `rfc/engine.py` — `evaluate()` then `process()` then `run_batch()`.
6. `rfc/scenario.py` — how a row is named and annotated.
7. `web.py` — the routes, top to bottom.
8. `templates/base.html` then the screen you care about.

## Files that are generated, not written

- `data/users.json`, `data/appearance.json`, `data/secret.key` — first run.
- `__pycache__/` — Python.
- Screenshots under `Product Shots/` and `Demo Video Shots/` — produced by
  Playwright scripts, kept because the README and the video brief point at them.
