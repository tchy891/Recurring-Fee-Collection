# 3. Architecture, state, and the house style

## How a request flows

```
browser
  → web.py route
      → rfc.sessions   the browser's working state (sheet, config, runs)
      → rfc.store      the two tables
      → rfc.engine     evaluate / process / run_batch
          → rfc.config, rfc.calculator, rfc.activation, rfc.dateutils
          → rfc.scenario  names the row and writes its notes
      → render_template with everything already decided
  ← HTML
```

`web.py` holds a `inject_globals()` context processor that puts the shell's
needs into every template: the signed-in user and initials, the nav state,
counts for the sidebar, flashes split into banners and toasts, the assistant's
scope and name, `appearance_css`, `public_mode`, and the text columns that get
folded to one line.

## State: three things that are often confused

| | Where it lives | Lifetime |
| --- | --- | --- |
| **Account** | `data/users.json` (or the KV store) | Forever, until deleted |
| **Appearance** | `data/appearance.json`, keyed by username | Forever |
| **Working state** | `rfc/sessions.py` store, keyed by a session id in the cookie | 12 hours (`LIFETIME_SECONDS`) |

The working state is the desk somebody is working at: the sheet they loaded,
the configuration they are running, the runs they have made, the notes panel's
state. It is **not** the account, and it is **not** the data the app ships.

`rfc/sessions.py` offers three stores and picks one at import time:

- `MemoryStore` — one process, nothing on disk.
- `FileStore` — a file per session under the state directory. The local default.
- `RedisRestStore` — an Upstash-style REST store, for a serverless host where
  the filesystem does not survive. Falls back to the file store on failure.

`rfc/runtime.py` decides **where the app may write**: the folder beside the
code when that is writable, the system temp folder when it is not (serverless),
and `RFC_DATA_DIR` when one is given.

## The appearance pipeline, end to end

This is worth understanding before changing anything about colour, because a
mismatch here shows up as "the sign-in page does not match my theme".

```
Appearance screen (form)
  → appearance.save(user, prefs)        data/appearance.json
  → appearance.css(prefs)               a block of CSS custom properties
      ├→ inject_globals -> appearance_css -> <style> in base.html   (every app page)
      └→ base.html also writes it to localStorage['rfcAppearance']
             → login.html reads that on load and injects it
```

The sign-in page has no account to read from, so it wears the **last look the
browser was shown**. Two consequences a rebuild must get right:

1. Every application page must rewrite `localStorage['rfcAppearance']` on load,
   so the copy can never go stale.
2. A property added to `appearance.css()` only reaches the sign-in page after
   the server has been restarted and one application page has been loaded.
   (This exact trap cost a debugging session: the running server predated a new
   property, so the sign-in page kept falling back to the stylesheet default.)

## Flask settings that matter

```python
app.run(host="127.0.0.1", port=PORT, debug=False, use_reloader=False)
```

- No debugger and no reloader: a prototype people click through should not
  show a stack trace, and the reloader doubles the process on Windows.
- Because the reloader is off, **Jinja does not auto-reload templates**. A
  template change needs a restart, exactly like a Python change.
- The signing key is read from `data/secret.key` or `RFC_SECRET_KEY`, never
  generated per process, so a restart does not sign everybody out.

## House style — code

- **One decision, one place.** If two screens need the same phrase, it comes
  from the module that decided it, not from two templates.
- **Comments say why, never what.** The code says what. A comment earns its
  place by recording a business reason or a trap.
- **No cleverness in templates.** No arithmetic, no business branching beyond
  "is there anything to show".
- **Names are the business's names.** `next_due_date`, `aging_status`,
  `hard_block`, `plastic card`. Not `ndd`, `status2`, `flagB`.
- **Dataclasses for anything with more than two fields**, frozen where it is a
  value (`Topic`, `Scenario`, `FeeBreakdown`).
- **No new dependency** unless the standard library genuinely cannot do it.
  `openpyxl` is there because Excel is a real input; everything else is stdlib.

## House style — prose on the screen

The writing is part of the product, and it is consistent to the point of being
a rule:

- **Answer first.** The first sentence says the thing; the detail follows.
- **Plain words.** "the fee falls due", not "the fee becomes applicable".
- **One fact to a line.** Record notes are written as separate lines, never as
  a paragraph, so each can be read on its own. (`rfc/scenario.py` builds them
  that way; the screens render them as lines.)
- **No shouting, no exclamation marks, no marketing.**
- **A long cell is folded, never truncated in the data.** The `cut()` macro
  shows one line and carries the whole of it in the hover.
- **The em dash is written `&mdash;` in templates**, and a hyphen in Python
  strings, because the sheets are read in Excel too.
- Panel notes on settings screens are **one line each** — if it needs two
  lines, it is too long.

## House style — commits

Short imperative subject lines describing the business change, not the files
touched: `Implement 'Hard Block-Replacement'`, `Get Card-But never Activate -
business implemented`.
