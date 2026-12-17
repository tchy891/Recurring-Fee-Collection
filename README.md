# Annual Fee Recurring Engine

A Python application for managing card holder annual fee schedules and processing
recurring fee deductions, built to the two RFC flow diagrams and the sample
workbook for card holder C001.

## Running it

Two double-click launchers, both in the project folder.

### `run_app.bat` — local

Serves on **http://localhost:8501**, bound to the loopback interface, so nothing
outside this machine can reach it. Installs dependencies on first run and opens
your browser. Sample sign-in `reco` / `reco@123` — the sign-in card prints it, with a
button that fills the form in, so anyone can look round without registering.
Also `admin` / `rfc@2025` or `operator` / `fee@2025`, or register your own
account.

### `run_live.bat` — live public URL

Publishes the app through a Cloudflare quick tunnel and prints an address like
`https://<random>.trycloudflare.com` that anyone can open. It asks you to type
**YES** before anything is published, and downloads Cloudflare's `cloudflared`
into `tools/` the first time (about 80 MB, from the official GitHub release).
Press Ctrl+C to take it offline.

Live mode changes two things for safety:

- The shared demo logins are **switched off** (`RFC_NO_DEMO_ACCOUNTS=1`), so the
  first visitor must register an account.
- The sign-in page warns that the instance is public, and names any account
  still sitting on its shipped demo password.

The tunnel URL changes each time you start it, and the app is only reachable
while that window stays open and this PC is on. For a permanent address, deploy
with the `Dockerfile`, `Procfile` or `render.yaml` that are included.

### From a terminal

```
pip install -r requirements.txt
streamlit run app.py          # local
python serve_live.py          # live
```

## The way in

`/login.html` is the home page. The pitch is on the left with the **product
demo** directly under it, at the same width and edges, playing by itself, muted
and looping, with the sound and a pause one press away. The sign-in card is on
the right where it has always been - nothing to press first, the cursor is in
the username field on arrival - standing level with the middle of the two.

The frame is sized to the window: as wide as the pitch above it, 620px at most,
and never taller than what is left under it, so the whole page - film, name and
all - fits without scrolling on an ordinary screen. The **Create account** tab
is the same page with a taller card, and still fits.

The frame and the controls inside it are the **KONA WebView API Console's**,
copied rule for rule from that stylesheet so the two tools read as one set: a
16:9 picture with a 14px radius, the theme's own rule and shadow, the
**browser's own control bar** for play, sound, position and full screen, and
the name underneath - *Annual Fee Recurring Engine - a two-minute tour*. The
film lives in `public/Recurring Fee Collection Demo.mp4` and is served from
that path, a piece at a time, so it starts playing rather than downloading first, and it stops pulling
data the moment the tab goes to the background. Everything under `public/` is
served by the host itself rather than by the application, so a hosted copy
plays the film without carrying 68 MB inside the function. `RFC_DEMO_URL`
plays it from somewhere else instead, and a copy with neither draws a note
where the player would be rather than breaking.

## Accounts

The sign-in page has **Sign in** and **Create account** tabs. Accounts live in
`data/users.json` as PBKDF2-HMAC-SHA256 hashes, 200,000 iterations, with a
per-account salt; the file is in `.gitignore` and never holds a readable
password. Change your own password under **My Account**.

This is enough for an internal tool. A bank deployment should authenticate
against the corporate directory rather than this file, and should sit behind the
company's own TLS and access controls rather than a public tunnel.

## Layout

| Path | What it holds |
|---|---|
| `web.py` | The application: login, session state, routing, every screen |
| `wsgi.py` | The same application as a host imports it — `wsgi:app` |
| `templates/`, `static/` | The pages and the stylesheet |
| `app.py`, `ui/` | The older Streamlit front end, kept for local use only |
| `rfc/schema.py` | The column structure of both tables |
| `rfc/dateutils.py` | Date parsing and the schedule arithmetic |
| `rfc/config.py` | Fee/Charge, Product, VAT and Aging configuration |
| `rfc/calculator.py` | The fee calculation, waiver and VAT |
| `rfc/engine.py` | The recurring fee engine |
| `rfc/validation.py` | Replays the scenario and compares with the reference sheet |
| `rfc/store.py` | CSV/Excel loading, saving and the in-session store |
| `rfc/runtime.py` | Where the app may write, here or on a host that is read only |
| `rfc/sessions.py` | Where a signed-in browser's working state is kept |
| `rfc/kv.py` | A key/value store over HTTP, where the host provides one |
| `rfc/assistant.py` | Everything RECO can answer, and which half a visitor may ask |
| `data/` | The sample sheets, each as both `.csv` and `.xlsx` |

UI, fee calculation, the engine and the deduction records are kept in separate
modules; nothing in `rfc/` imports Streamlit or Flask.

## Appearance

**Appearance**, under Tools, is saved against the account in
`data/appearance.json` and worn by every screen, the sign-in page included.

- **Theme colour** - seven named choices or any colour at all. Two of them are
  the KONA WebView API Console's: **KONA Blue** `#0A6FB8` and **KONA Sky**
  `#26A7FF`, the blue its banner is drawn in.
- **Font** - seven typefaces, sans, serif and mono.
- **Font colour** - the ink the whole application is written in. Headings and
  the quieter lines are faded from it towards the page, so one choice carries
  the lot. Five named inks, or any colour.
- **Button shape**, **button colour** and **background colour** - as before,
  with a **Console night** `#0A1620` ground to match the same console.

Nothing chosen can make the application unreadable. A colour is moved only as
far as it has to be, and only in the role where it would not work:

- an **ink** is darkened on a light page and lifted on a dark one, against the
  ground actually in use - a near-black background chosen for the light theme
  counts as a dark page;
- a **bright accent** keeps exactly its colour as a button fill and takes a
  darker version of itself for links and headings;
- the **label on a filled button** is white or near-black, whichever reads on
  the colour underneath it.

The sign-in page follows the **KONA WebView API Console's** own pattern: the
second line of the headline and the three point icons take the **button
colour**, and everything written - the first line, the points, the paragraph
and the film's name - stays the theme's own ink. Where the button colour is
too pale to be read on the page - a bright cyan on a white ground - those two
take the nearest version of it that can be, and the button itself is left
exactly as chosen (`--fill-ink`).

Every pairing clears 4.5:1 against what it sits on, whatever is chosen.

## Handing it on

[`handoff/`](handoff/) is a pack for standing this project up again somewhere
else: the environment and how to run it, the project structure, the
architecture and house style, the business rules, the screens and the
appearance system, RECO, the data and the sample sheets, the 22 verification
suites, and a step-by-step rebuild plan with an acceptance check per step.
Start at [handoff/README.md](handoff/README.md).

## Hosting it

`run_web.bat` is the local way in and nothing about it has changed. To put the
same application on the web — Vercel, Render, Docker or anything that reads a
`Procfile` — [DEPLOY.md](DEPLOY.md) is the step-by-step, including the one
environment variable to set and what a serverless host does to a working state
that was written for a single long-running process.

## RECO, the guide in the corner

**RECO** is short for **recurring collection**, which is what the application
does and what the mascot is drawn from: a card for a head, the billing calendar
on its chest with the due day ringed, the fee as a coin on its antenna, and the
year coming round again as the arrow sweeping over it.

**It is never the colour of the page.** Its own colours (`--reco-*`) are
worked out from whatever accent is chosen on the Appearance screen: the hue is
turned at least sixty degrees off the accent, and as far as it can get from the
gold it carries on its antenna and calendar, then drawn at full saturation. A
violet application gives a teal mascot, a rose one gives blue, a teal one gives
violet. Only the cycle around it takes the accent itself, to tie it back to the
application.

**What it is glazed with is the button colour.** The body keeps its own hue,
and over it sit a light sheen down the top of each piece, a glass edge and a
soft reflection along the bottom in the **button colour** (`--reco-gloss`),
and a halo in the same colour around the big one. Change the buttons and the
shine on RECO changes with them, while the robot itself stays the colour that
keeps it visible.

When it takes off it **flies on its jets**: a plume under each foot and a
smaller one under each hand, lit the moment it leaves the corner and out again
the moment it lands. They are the button colour with a white core, each burning
at its own rate so the four never pulse as one.

And every few seconds a **shine runs down it**: a bar square to the diagonal
that enters at the top corner of its head and leaves at the bottom corner of
its feet, cut to the robot's own outline so none of it shows on the page. Only
the free-standing one runs it - the small ones beside each answer keep theirs
parked out of sight - it quickens while the pointer is on the mascot, and a
browser set to reduce motion does not run it at all.

A mascot stands in the corner of every screen and of the sign-in page. **Drag it
anywhere** and it stays there, page after page. The cycle behind it turns the
whole time, slowly; and where the **sign-in page** has been still for five
seconds it takes off and flies a long figure of eight round the screen, coming
home the moment the visitor touches the mouse or the keyboard. It never does
that inside the application, where it would be flying over somebody's work, and
it does not do it at all for a browser set to reduce motion. Press it and a panel opens
beside it - above, below or to the side, wherever there is room - with a few
questions to start; each answer offers the questions that answer opens up, and
anything can be typed instead. Every answer carries a *Thought for 12ms - 3
steps* line that unfolds into what it actually did to find it.

It is **not a language model and it calls none** - every answer is written into
`rfc/assistant.py`, so nothing a user types leaves the machine, there is no key
to leak and no bill to run up.

It also knows the application's **own wording**. Copy any line off a screen -
a step in a record's trail, a credit-limit line, a scenario note, a figure with
a date beside it - paste it in, and it answers that. The phrases the screens
print are registered against the answers that explain them, and a line that is
mostly amounts is weighed on the few words that carry the question rather than
on the figures around them.

Because the answers are written rather than generated, they can be checked:
every business claim RECO makes - each default, figure, date and rule - is
driven against the engine itself and must pass before it may be said. Nothing
is described as implemented on the strength of a document.

It answers in two scopes, and the scope is decided on the server from the
session, never from the browser:

- **Outside**, on the sign-in page: what the application is, how a fee is worked
  out, what happens to a card. No sheet, no card holder, no record, no account,
  no figure off a sample. A question it only answers inside is named and held -
  *sign in and ask me again*.
- **Inside**, once signed in: all of the above plus the business rules with
  their figures, the ten sample sheets, every screen, and how to test a case
  step by step - the aging hard block among them.

The thread is kept in the browser's session storage, so walking from screen to
screen does not lose the conversation, and every turn carries a **copy button** -
with **Copy chat** in the footer for the whole thread, named turn by turn.

An answer never scrolls past itself: the thread stops with **the question at the
top of the window and the answer beginning under it**, so it reads from its
first line. The questions it suggests sit at the end of it, for whoever scrolls
down - not in the way of the reading.

The **menu folds away**: the button at the left of the top bar puts the sidebar
aside and gives its width to the content, which on the 32-column deduction
table is the difference between reading it and scrolling it. The choice is
remembered, and applied before the first paint so no page flashes a sidebar it
is about to fold.

## Screens

- **Graphical Representation** — what the engine has actually collected, drawn:
  records by scenario, collected by scenario split into the annual fee and the
  plastic card fee, and the whole split by fee type. Every figure is read off
  the deduction records; nothing is modelled. Each chart carries a table view
  and hover figures, and the two-series chart a legend.
- **Card Holders Fee Schedule** — upload CSV or Excel, or work from one of the
  ten sample sheets. All 26 source columns, in the source order. Download, or
  reset to the opening record so the engine can replay the timeline.
- **Card Holder Fee Deduction** — the 32-column deduction table, populated
  automatically after each successful deduction. The reference sheet shipped with
  the workbook is viewable alongside it.

The columns that hold a sentence rather than a value — **Reason/Remarks**,
**Cancellation Reason**, **Block/Suspension Reason** and **Card Replacement
date** — are cut to one line in both tables and show the whole of it on a hover,
so a long reason neither drags the table off the screen nor stands its row three
lines tall.

### The sample sheets

| Scenario | What is on it |
| --- | --- |
| **Single Card Holder** | The supplied workbook: one card through activation, a damaged card replaced, a renewal after expiry, a product upgrade and a downgrade, a temporary block, and a credit line that has run out. The Validation page compares against this one. |
| **Report Card Lost** | The same card holder through a reported loss, then the same later scenarios. |
| **Credit Limit** | One card holder, one row, one calculation: the available credit limit has finished and the annual fee is force-posted. Nothing else is on the sheet. |
| **Never Activated** | One card holder who is given a card and never activates it: three anniversaries, an expiry on an unused plastic, and a renewed card on the same PAN. Nothing is charged on any of it — and then the cases that follow: Case 1, the bank's calls bring the holder in on 1 Mar 2029 and the billing cycle day moves 5 → 10; Case 2, the holder calls Customer Care on 10 Feb 2028 to discontinue; Case 3, the card is lost before it is ever activated, replaced on a new PAN, and the second card's activation is charged as the first card's fee. |
| **Hard Block Replacement** | A card holder of its own (C5120934): a declined deduction retried the next morning, the aging climbing row by row to score 8 / Doubtful (D/F) so the engine itself hard blocks the card, that card again with the aging back to Unclassified and a replacement plastic owed, and the replacement that brings the card back — same anniversary, six years' validity, and the held fee collected on the billing-cycle day of the month it is activated in. |
| **Card Lost and Dormant** | Two cases on one card holder, sharing an opening: C001 activates 12 Apr 2025 and pays that day. Case 4 — the card is lost two days later and never reported. Case 5 — no transaction for three months, so the card is dormanted. The annual fee runs on the configured schedule through both. |
| **Fee Start Policy** | The two product-level rules side by side on the same facts: a card issued 20 Mar 2025 and activated 20 Mar 2028, read through a product that counts from issuance and collects every pending year, one that counts from the first activation and collects the upcoming year alone, and a reissued card whose fee is not held up by the plastic in the post. |
| **Mixed 12 Card Holders** | Twelve cards in every state at once - running, lost, terminated, blocked, moving product - each priced from its own product profile. |
| **Multiple Card Holders** | Fifteen cards across all five products, for a full scheduler run. |
- **Recurring Fee Engine** — pick a processing date and run. Every record shows
  its decision and the flow steps it went through.
- **Configuration** — the stores the calculation reads.
- **Validation** — replays the scenario and compares field by field.

Every note a record carries - a temporary block, the status it put the card in,
a product move, a hard block - is written **one fact to a line** rather than as
a paragraph, so each can be read on its own.

## Business rules the engine applies

Each of these is taken from the sample workbook or the flow diagrams. Nothing
else is assumed.

1. **First fee on activation.** A record with no next due date is charged on its
   activation date. *(Row 1: activated 15 Mar 2025, charged that day.)*
2. **Thereafter, filter by due date.** A record is charged when its next due date
   is on or before the processing date — the filter step of the RFC flow.
3. **Next due date** is the billing-cycle day inside the card's anniversary month,
   in the first such month falling after the charge date. *(Billing day 5,
   anniversary March → 5 March each year.)*
4. **Coverage** runs from the charge date to the day before the next due date.
   *(15 Mar 2025 → 4 Mar 2026.)*
5. **After a successful deduction**, last due date takes the due date just
   charged, last fee charged date takes the charge date, and the next due date
   moves on a year.
6. **A replacement or renewed card does not re-trigger the first fee.** The
   schedule already has a next due date, so activation alone charges nothing —
   which is why nothing is charged on 1 Dec 2026.
7. **A product upgrade or downgrade refunds before it deducts.** A card holder
   who moves to a different product keeps the card holder relationship but not
   the card: the plastic is re-issued, so the anniversary, the expiry and the
   activation date all move, and the fee becomes the new product's. The move
   settles on the billing-cycle day of the new anniversary month. At end of day
   on that date the unused months of the old product's paid year are refunded
   **first**, and only then is the new product's annual fee deducted for the
   year ahead.
   *(Upgrade: Platinum paid 5 Mar 2028 to 4 Mar 2029; moved to Signature from an
   anniversary of 2 Jan 2029, so on 5 Jan 2029 three unused months - January,
   February and March - come back at 5,000 / 12 a month = BDT 1,250.00, and the
   Signature fee for 5 Jan 2029 to 4 Jan 2030 is deducted after it.)*
   *(Downgrade: the same card holder having paid Signature 12,000 for the same
   year and moving to Platinum instead - the same three unused months come back
   at 12,000 / 12 a month = BDT 3,000.00, and the Platinum fee of BDT 5,000.00
   for 5 Jan 2029 to 4 Jan 2030 is deducted after it.)*
   **Direction changes nothing but the name.** Up or down, the refund is first
   and the deduction second, on the same date. Which way a move went is read
   from what a year of each product is worth in the product catalogue, so a
   downgrade is still named one when per-product pricing is off and both
   products are charged the same flat fee.
   The unused months are counted from the month the move settles through the
   month the paid year runs out, inclusive, and never exceed twelve. The refund
   is a share of what was actually taken where the run knows that amount, and of
   the old product's configured fee otherwise. A product move is not a card in
   its first year, so the waiver schedule does not start again: the new
   product's first year is charged in full. The move is also not held back by
   the activation date - the card is already in force. The refund alone never
   moves the next due date; the annual fee deducted alongside it does.
8. **The first fee is triggered by activation; after that the schedule rules,
   whatever the card's status says.** The first annual fee is deducted on the
   card activation date. For every year after it, when the fee-triggering month
   comes round the fee is deducted as configured - **regardless of the card's
   current status**, and regardless of the card having been reported lost,
   damaged, or put on a temporary block. None of those states ends the card
   holder relationship the annual fee is charged on, and it is how the workbook
   records them: a row whose status reads Terminated, or Suspended, still
   carries its charge and a Success.
   Three cases put a card on a **temporary block** - the card holder asks for
   one, the activity on the card is suspected to be suspicious or fraudulent,
   or the PIN is entered wrongly more times than the configured limit
   (Configuration -> Card status and the annual fee). The status goes to
   **Suspended**, the reason is written onto the row in **Block/Suspension
   Reason**, and it travels onto the deduction record; lifting the block clears
   it. The fee is untouched throughout.
   *(C001 asks for a block on 2 Jan 2027; the fee due 5 Mar 2027 still goes out,
   and the next due date still moves to 5 Mar 2028.)*
   Whatever state the charge was taken in is named on its own record, so a fee
   taken from a card that was off can always be accounted for.
   Two things still hold a fee. **A card that has never been activated** pays
   nothing, because the first fee is triggered by the activation itself. And
   where the bank's rule is the older one, **a card's status holds its annual
   fee** (Configuration) stops the charge while a card is not Active: the next
   due date stands still, and every year that falls due meanwhile is collected
   together on the first run after it is back in force. The Aging System does
   the same for named statuses only.
9. **When the available credit limit has finished, the fee is force-posted.**
   The annual fee is posted to the card account like any other charge, so it
   meets the credit line: **Total Credit Limit** less **Purchase Outstanding**
   is what is available. Where the fee does not fit, the system charges it
   anyway - the outstanding balance goes past the limit and the available
   credit limit turns negative by exactly the amount the account is now over by.
   *(Limit BDT 500,000, outstanding BDT 500,000, available BDT 0. On 5 Mar 2027
   the BDT 5,000 annual fee falls due; it is force-posted, so the outstanding
   becomes BDT 505,000 against a limit of BDT 500,000 and the available credit
   limit reads BDT -5,000.00 - shown on a statement as BDT CR 5,000.00.)*
   What reaches the account is the **net** of the night: a product move pays its
   unused months back first, so only the difference is posted. A plastic card
   fee meets the same line and is force-posted the same way. The deduction
   record carries **Available Credit Limit** as it stands after the posting, and
   a negative figure is shown in red.
   A sheet that carries no credit limit is untouched by any of this.
   Switch **force-post the fee when the available credit limit is finished** off
   in Configuration and the charge is declined instead: nothing is posted, the
   next due date does not move, and the fee falls due again on the next run -
   the same road a TMS decline takes, and the record says which of the two it
   was.
10. **No activation, no fee.** A credit card's non-transactional fees, the annual
    fee among them, cannot be charged before activation
    ([Bangladesh Bank, via The Daily Star](https://www.thedailystar.net/business/banking/news/no-charge-credit-card-activation-bangladesh-bank-2962746)).
    A card that carries no activation date at all has been issued and never
    switched on: no anniversary collects anything, however many go by, and the
    plastic card fee on a replacement waits with it - an issuance fee is a
    non-transactional fee too. The card can expire unused and be renewed on the
    same PAN, which keeps the anniversary it always had and takes a new expiry,
    and still nothing is owed. The money starts on the day the card holder
    activates a card, and not before.
    *(Issued on a 1 March 2025 anniversary, never activated: nothing on 5 March
    2026, 2027 or 2028; the plastic expires 31 March 2028 unused; the renewed
    card created 15 February 2028 expires 28 February 2031 and is not charged
    for either.)*
    A card that **has** been activated is a different matter: the replacement
    after a loss still carries its plastic card fee, because that holder has
    switched a card on - and its annual fee is not held up by the new plastic
    being in the post either (see rule 11).
11. **Where the fee starts, and what it collects, are the card product's own
    rules.** Two settings, each independently configurable per product
    (Configuration -> per-product pricing, or the single Product configuration
    for a flat-priced sheet). Nothing here is hardcoded to a product; any future
    product may use either combination.

    **A. Annual fee calculation start point**
    - *Card issuance date* - the fee accrues from the anniversary the card was
      issued on, whether or not the card was ever switched on. When it is
      activated, the pending years may be collected according to B.
    - *First activation date* - the fee counts from the day the card holder
      first activated a card on this account. The years before it are never
      chargeable.

    **B. Pending annual fee collection policy**
    - *Include all pending / missed years* - every unpaid year from the start
      point, collected together with the year ahead, each priced on its own
      year's configuration.
    - *Upcoming / current year only* - the current year alone. The dormant years
      are not added to the collection, and the schedule moves past them.

    *(Issued 20 Mar 2025, activated 20 Mar 2028, BDT 5,000 a year. Issuance +
    all pending: 2025, 2026, 2027 and 2028 together, BDT 20,000. First
    activation + upcoming only: BDT 5,000. The same two settings govern a card
    that fell behind after it was activated.)*

    The anniversary never moves for either: the start point decides which years
    are chargeable, not where the cycle sits, and the card's own year - which
    the waiver reads - is still counted from the anniversary, so a card in its
    fourth year pays in full however few years are collected.

    **First-ever activation and a later reissue are different events.** The
    first-ever activation is what the start point refers to, and the engine
    records it on the card as **First Activation Date**, which never moves
    again. After it, a replacement or reissued card does **not** wait to be
    activated before its annual fee is processed: the fee is on the card holder
    relationship and the original anniversary, not on the plastic in the post.
    The engine reads the product's pending/current-year configuration and
    collects accordingly. Only a card holder who has **never** activated
    anything waits (rule 10).
12. **The billing cycle day is the card holder's to change.** It says which day
    of the anniversary month the annual fee falls on, and nothing else. A change
    moves a fee already scheduled to the new day of the same month; the
    anniversary, the card's year, the waiver and the amount are untouched.
    *(Activated 1 Mar 2029 with the day moved 5 → 10: the fee is taken on the
    activation date and the next one falls on 10 Mar 2030.)*
    The year an activation buys always runs a full year from it, so the next due
    date is the billing-cycle day of the anniversary month in the anniversary
    year **after** the activation - never a few days later because the billing
    day happens to fall later in the month than the activation.
13. **A cancelled card is the end of that card.** A card holder who receives a
    card and decides not to proceed with it may call Customer Care and ask for
    it to be discontinued. The card status goes to **Cancelled**, and three
    facts are recorded on it: **Cancellation Date**, **Cancellation Reason** and
    **Cancellation Request Channel**. From then on nothing is charged on that
    card - no annual fee, and no fee for the cancelling - and its next due date
    stands where it stopped. A plastic issued against it is not charged for
    either. The card *account* is a separate matter and may well still be live.
    *(Never activated, cancelled by phone on 10 Feb 2028: nothing is owed for
    2025 to 2028, nothing on the cancellation, and nothing after it.)*
    Bringing the card back to **Active** clears the cancellation off the row.
14. **Every other status leaves the annual fee alone** (rule 10). A card lost
    and never reported stays Active as far as the bank knows, and its fee is
    deducted on the configured schedule when the month comes round. A card with
    no activity for three or six months goes **Dormant**, and a dormant card's
    annual fee collection does not stop either. *(Dormancy belongs to CASA
    accounts and is managed by the CBS rather than by a card system; the engine
    treats the status the way it treats every other one.)*
15. **A declined deduction is retried, not lost.** TMS declining leaves a record
    with no amount and a Failed status, and the next due date does not move - so
    the scheduler's next run takes it. **Last Fee/Charged Date** is the day the
    money actually moved, which is not always the day it fell due: a fee that
    fell due 5 Mar 2027 and was taken the next morning reads *last due date
    5 Mar 2027, last fee charged date 6 Mar 2027*.
16. **A hard block stops charging; the replacement that lifts it collects on the
    billing day.** The card carries two facts from the collections side: an
    **Aging Score** and an **Aging Status**. Where the score reaches the
    configured number - 8 by default - or the status lands in one of the
    classifications the bank has named - *Doubtful (D/F)* out of the box, the one
    that score lands in, with *Bad / Loss* there to be ticked beside it - TMS
    cannot collect and the card is finished: the system **cancels** it, primary
    basic / plastic card code **C**, and card fee charging stops (rule 13).
    The block is found at collection time, so it lands on the first run on or
    after the due date: a record is written **with no amount** and a *Cancelled -
    Hard Block, system initiated* status, the next due date **stands where it
    stopped**, and the cancellation is written once, not again every night.
    Nothing is taken while it lasts - no annual fee, and no fee for the blocking.
    The score is read only while the status is not Unclassified: **Unclassified is the bank's own
    word that the card holder is in order again**, so it lifts the block whatever
    the score says. It does not lift the cancellation - a card is never quietly
    switched back on, and activating the old plastic will not do it either. When
    the aging status returns to Unclassified a replacement plastic
    must be issued; it keeps the **original anniversary**, and its expiry is its
    own validity from its creation date.
    On activation, **no annual fee is charged upon activation**: the fee that was
    held falls on the **billing-cycle day of the month the card is activated in**,
    and where that day has already passed, on the next month's.
    *(Held fee due 5 Mar 2029, card replaced 25 May 2029 and activated 1 Jun 2029:
    nothing on the 1st, BDT 5,000.00 on 5 Jun 2029 covering 5 Mar 2029 to 4 Mar
    2030, and the card back on its own cycle for 5 Mar 2030.)*
    The rule is the held fee's alone: a plastic issued **before** the fee fell due
    is an ordinary card that pays on its own due date, and a card re-issued on a
    product move is never held at all.
17. **Fee amount** comes from Fee/Charge Configuration and Product Configuration.
   Defaults: Platinum annual fee BDT 5,000.00, VAT off, and the waiver schedule
   on - year 1 free, year 2 pays 20%, year 3 50%, year 4 the full amount.

Switching VAT on applies the exclusive or inclusive treatment from the RFC flow
artifact. The waiver is taken off the gross, so under exclusive VAT a waived
year gives up the VAT as well.

Per-product pricing (Configuration -> product catalogue) carries its own VAT
treatment: Platinum and Classic are **VAT inclusive**, Titanium and Gold are
**VAT exclusive**, and **Signature carries no VAT at all**. Gold and Classic
carry no waiver.

| Product | Annual fee | Validity | VAT | Waiver | Plastic card fee |
|---|---|---|---|---|---|
| Platinum | 5,000 | 3 years | inclusive | on | 150 |
| Signature | 12,000 | 5 years | none | on | 250 |
| Titanium | 6,000 | 4 years | exclusive | on | 200 |
| Gold | 3,000 | 3 years | exclusive | off | 120 |
| Classic | 1,500 | 3 years | inclusive | off | 100 |

The Validation page replays the sample workbook on the terms it was recorded
under - the flat configured fee, no VAT, no waiver - so turning VAT, the waiver
or per-product pricing on for the engine never disturbs that comparison.

## Validation result

Replaying from the opening record reproduces **every engine-owned field of all
seven reference rows**, exactly.

Card Status, Expiry date and Activation Date differ on later rows because those
change through CMS events (damage replacement, renewal), not through the fee
engine. The Validation screen reports them separately for that reason.

The schedule is 26 columns and the deduction table 32. A sheet that carries extra
columns loads fine; anything outside those sets is ignored. The last two schedule
columns - **Upgraded from Product** and **Product Upgrade date** - are blank on an
ordinary row and carry a product move - upgrade or downgrade - until the night it
settles; the deduction table adds **Refund/Reversal** for the money that goes back
on it. **Block/Suspension Reason** is blank on an ordinary row too, and names the
case that put a card on a temporary block until it is lifted. **Total Credit
Limit** and **Purchase Outstanding** carry the card account's credit line, and
the deduction table adds **Available Credit Limit** for what is left of it once
the fee has been posted. **First Activation Date** is the day the card holder
first switched a card on for the account; unlike Activation Date it belongs to
the account rather than to the plastic, and it never moves. **Aging Score** and
**Aging Status** are what the collections side says about the card holder: the
score is a number, 0 for a holder in order, and the status is the classification
it lands in - Unclassified, Special Mention, Substandard, Doubtful (D/F) or Bad / Loss.
Past the configured score, or in a classification the bank has named, they hard
block the card (rule 16). **Cancellation
Date**, **Cancellation Reason** and **Cancellation Request Channel** are the
three facts recorded when a card is cancelled - by the card holder asking, or by
the system on a hard block, which is what the request channel says.

## Known gaps, needing a rule before they are built

- **Later years of a card that moved product.** The first year after a move is
  charged in full. The years after it are priced from the new anniversary like
  any other card, so the waiver schedule counts the re-issued card's years from
  the move. Whether a long-standing card holder should keep the waiver year it
  had reached needs a rule.
- **Pricing a move with per-product pricing off.** The fee always comes from
  Configuration. With the product catalogue off there is one fee for every
  product, so a move between products refunds the unused months of that one flat
  fee and deducts the same flat fee again - the two single card holder data sets
  load on those terms, which is why the downgrade on those sheets shows 1,250
  and 5,000 rather than the business's 3,000 and 5,000. Switch per-product
  pricing on for each product's own fee.

- **Charging past card expiry.** The engine flags a charge dated after the expiry
  date as a warning rather than blocking it, because the workbook states no rule.
- **Card status.** The schedule rules: a card that has been activated is charged
  when its fee-triggering month comes round, whatever its status says. Two
  switches hold it instead - the Aging System, for named statuses, and **a
  card's status holds its annual fee**, for any status that is not Active. Both
  are off by default.
- **Scenario horizon.** "Run whole scenario" stops at the run-to date, which
  defaults to the last date in the reference sheet. Without it the engine would
  keep charging anniversaries indefinitely.

## Note on the sample sheet

The seven rows are successive snapshots of one card over time, not seven separate
cards. Running the engine over all seven at once charges each snapshot. Use
**Reset to opening record** to replay the timeline properly; the engine screen
warns when it detects repeated rows for one card holder and fee type.
