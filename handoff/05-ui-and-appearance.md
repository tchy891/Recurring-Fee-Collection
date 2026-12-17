# 5. The screens, the look, and the Appearance system

## The screens

| Route | Screen | What it is |
| --- | --- | --- |
| `/login.html`, `/signup.html` | **Sign in / Create account** | The home page. Also plays the product demo. |
| `/schedule.html` | **Card Holders Fee Schedule** | Upload a CSV or Excel sheet, or load one of the ten samples. All 26 source columns in source order. Download, or reset to the opening record so the engine can replay the timeline. |
| `/engine.html` | **Recurring Fee Engine** | Pick a processing date and run. A preview before, then every record with its decision and the flow steps it went through. |
| `/deduction.html` | **Card Holder Fee Deduction** | The 32-column records the engine wrote, with the reference sheet alongside. |
| `/dashboard.html`, `/graphs.html` | **Graphical Representation** | What was actually collected, drawn: records by scenario, collected by scenario split into annual and plastic fee, and the whole split by fee type. Every figure read off the records; nothing modelled. Each chart has a table view. |
| `/config.html` | **Configuration** | The four stores the calculation reads: Fee/Charge, Product, Aging, and the product catalogue. |
| `/validation.html` | **Validation** | Replays the reference scenario from the opening record and compares field by field. |
| `/howitworks.html` | **How the Engine Works** | The flow, drawn. |
| `/appearance.html` | **Appearance** | Theme colour, font, font colour, button shape, background, button colour. |
| `/account.html` | **My Account** | Name, and a password change. |
| `/download/<kind>.csv` | — | Schedule or deduction records as CSV. |
| `/assistant/ask` | — | RECO's answer endpoint (POST, question capped at 600 characters). |
| `/health.json` | — | What this copy is, without signing in: serverless or not, where accounts are kept, which session store, whether the film is playing. No account or card holder data. |
| `/Recurring Fee Collection Demo.mp4` | — | The demo film, streamed with Range support so it starts playing rather than downloading. It lives in `public/`, so a host serves it from its CDN and the application is never asked. `/demo.mp4` and `/media/demo.mp4` still answer, for anything that remembers an older path. |

**Sidebar**, in this order: *MODULES* — Card Holders Fee Schedule, Recurring
Fee Engine, Card Holder Fee Deduction, Graphical Representation. *TOOLS* —
Configuration, Appearance, My Account. *FLOW* — How the Engine Works,
Validation. It collapses with the icon at the top left and the choice is
remembered (`localStorage['rfcNav']`).

## Shared components

| Component | File | Notes |
| --- | --- | --- |
| The shell | `templates/base.html` | Sidebar, top bar, theme switch, appearance injection, toasts, RECO. |
| Folded cell | `templates/_cut.html` | `cut(value, limit=34)` → one line, whole text in the hover. Used for Reason/Remarks, Cancellation Reason, Block/Suspension Reason, Card Replacement date. |
| Toasts | `templates/_toasts.html` | Flash category `toast`, with `Heading\|body` split on the bar. |
| Notes panel | `templates/_notes.html` | "What this sheet is carrying" — the narrative rows a sample sheet holds, kept out of the grid. |
| Flow diagrams | `_flow_chain.html`, `_calc_diagram.html`, `static/css/flowchart.css` | |
| RECO | `_bot.html`, `_mascot.html` | See [06-reco.md](06-reco.md). |

**The scenario section** on the schedule screen: the ten sample sheets as
equal-width chips (196px) grouped under a heading **SCENARIO**, each labelled
without the word "Scenario" in it — *Report Card Lost*, *Card Lost and
Dormant*, *Hard Block Replacement*, and so on. The upload button is **Upload
file**.

## The design tokens

`static/css/app.css` opens with a `:root` block and a `[data-theme="dark"]`
block holding the same names. Everything else in the stylesheet refers to
these; no screen hard-codes a colour.

```
grounds     --bg --surface --surface-2 --surface-3
rules       --line --line-soft --line-hover
accent      --accent --accent-fill --accent-fill-hover --accent-ink
            --on-accent --accent-glow --accent-ring --fill-ink
brand       --brand --teal --teal-bg --trace --trace-bg --chip --chip-bg
ink         --text --text-soft --muted
state       --ok --ok-bg --bad --bad-bg --bad-line
depth       --shadow --shadow-strong
type        --font --mono --btn-radius
tips        --tip-bg --tip-fg
RECO        --reco-skin --reco-shade --reco-visor --reco-ink --reco-gold
            --reco-ring --reco-gloss --reco-glow
```

Defaults: a violet accent `#5B3F94` carried over from the RFC flow diagrams,
on a violet-tinted light ground `#FAF9FD`, or `#141020` in dark. The token
structure and the sign-in page's layout follow the **KONA WebView API
Console**, so the two tools sit side by side.

Theme (light/dark) is a separate switch from appearance, kept in
`localStorage['rfcTheme']`, applied before first paint by a script in `<head>`
so there is no flash of the wrong theme.

## The sign-in page

```
┌──────────────────────────────┬───────────────┐
│ brand                        │               │
│ Collect Recurring Fees       │   Welcome     │
│ without the spreadsheet.     │   back        │
│ paragraph                    │   ┌────────┐  │
│ • Due dates tracked          │   │ form   │  │
│ • Waiver and VAT             │   └────────┘  │
│ • Every deduction recorded   │               │
│ ┌──────────────────────────┐ │   (centred    │
│ │   the demo film, 16:9    │ │    against    │
│ └──────────────────────────┘ │    the pair)  │
│ Annual Fee Recurring Engine  │               │
│ — a two-minute tour          │               │
└──────────────────────────────┴───────────────┘
```

- Grid: `minmax(0,1fr) 410px`, `width:min(1120px,100%)`, column gap only.
- The pitch is column 1 row 1; the film is column 1 row 2, the same width and
  the same left edge as the pitch; the card is column 2 spanning both rows,
  `align-self:center` so it stands level with the middle of the two.
- The film is `max(300px, min(620px, 100%, calc((100vh - 500px) * 1.78)))`
  wide at 16:9 — it takes what is left under the pitch, so the whole page
  fits an ordinary window without scrolling, on both tabs.
- Under 980px the three stack: pitch, card, film, all the same width.
- The player is the browser's own: `controls autoplay muted loop playsinline`,
  a 14px radius, a 1px rule and a shadow — the API Console's frame, rule for
  rule. Nothing custom is bolted on. It pauses when the tab is hidden.
- A copy without the film draws a note where the player would be.
- Under the **Sign in** button, and only there, `.gate__guest` prints the
  sample login: one line saying what it is, then the username and the
  password in the mono face with a **Fill in** button that puts them in the
  two fields and moves the focus to **Sign in**. Dashed border, so it reads
  as a note about the page rather than another field. It is drawn only when
  `auth.guest_login()` gives a username, so the page never advertises a
  login that is switched off. The border takes the **button** colour, the
  writing the theme's ink, as below.

**The colour pattern on this page follows the API Console exactly**, and this
is easy to get wrong: only the **second line of the headline** and the **three
point icons** take the colour (`--fill-ink`). The first line, the paragraph,
the point text and the film's name stay the theme's own ink.

## The Appearance system

`rfc/appearance.py` turns a per-account preference dictionary into a block of
CSS custom properties, written into every application page and copied into
`localStorage['rfcAppearance']` for the sign-in page.

| Preference | Choices |
| --- | --- |
| `accent` | Violet `#5B3F94`, KONA Blue `#0A6FB8`, KONA Sky `#26A7FF`, Teal `#0F766E`, Indigo `#4338CA`, Rose `#B91C5C`, Amber `#B45309`, Slate `#334155`, or any colour |
| `font` | Segoe UI, System UI, Trebuchet MS, Verdana, Georgia, Cambria, Consolas |
| `font_color` | blank (theme's ink), Ink black `#1B1B1F`, Deep navy `#243447`, Forest `#2C3A33`, Warm brown `#3A2B26`, Console ice `#E8F3F9`, or any colour |
| `shape` | Pill 999px, Rounded 10px, Soft 6px, Square 3px |
| `background` | blank (theme's), Plain white, Warm paper, Cool blue, Mint, Lilac, Slate, Console night `#0A1620`, or any colour |
| `button_color` | blank (follows the accent), or any colour |

**Nothing chosen can make the application unreadable.** Three rules, all in
`appearance.py`, all with checks behind them:

1. `legible(colour, ground, ratio=4.5)` moves a colour toward black on a light
   ground or toward white on a dark one, 12% at a time, and stops the moment it
   clears 4.5:1. It keeps the hue. Used for the text role of the accent, for
   the dark theme's accent, and for `--fill-ink`.
2. The **ink** (`font_color`) is darkened on a light page and lifted on a dark
   one, judged against **the ground actually in use** — a near-black background
   chosen for the light theme counts as a dark page. `--text-soft` and
   `--muted` are the same colour faded toward that ground, so one choice
   carries the whole page.
3. `readable_on(fill)` picks white or near-black for a **filled button's
   label**, crossing over at luminance 0.30 — a bright sky-blue button gets
   dark letters, which is what reads on it.

A **fill keeps exactly the colour chosen**; only the text roles move.

### The swatch/picker pattern

Each colour panel has preset swatches and an "Or pick any colour" box. The
swatch radios are named `*_pick` and only write into the colour box; the box
is the single field that posts. (When both shared a name, a stale swatch could
beat the picker.)
