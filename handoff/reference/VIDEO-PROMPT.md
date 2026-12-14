# Product demo video — Annual Fee Recurring Engine

Paste the brief below into Claude Desktop with this whole folder attached. The
fifteen PNGs are the shots the video is cut from; they are numbered in the
order they appear.

---

## The brief

I want a **1 minute 55 second product demo video**, in **dark mode throughout**,
for an internal banking tool called the **Annual Fee Recurring Engine** — a web
application that collects the fees a credit card carries year after year: the
annual fee, and the fee for the plastic itself.

Who it is for: card operations and product teams at a bank, and the people who
have to prove to them that the engine charges the right card the right amount on
the right day. The tone is calm, precise and confident — a working tool, not a
consumer app. No stock footage, no people, no hands on keyboards. The product
itself is the whole film.

**All fifteen screenshots are attached, numbered in running order.** Build the
video from them. Do not invent screens, numbers or features that are not in
them.

### What the product does, in one paragraph

You give it a schedule of card holders, one row per holder and fee type. You
name a processing date. It filters the cards that are due, calculates each fee,
applies the waiver and VAT, asks the card management side to deduct it, writes a
record, and moves the card's next due date on a year. Every decision it takes is
shown, including the ones where it decided to charge nothing. Nine business
cases ship with it as sample sheets — a reported loss, a dormant card, a product
upgrade, a credit limit that has run out, a card that was never activated, an
aging hard block and the replacement that lifts it.

### The mascot

**RECO** — short for **recurring collection** — is the guide that sits in the
corner of every screen. It is a small teal robot: a bank card for a head, a
billing calendar on its chest with the due day ringed, a gold coin on its
antenna, and a violet arrow sweeping round it, which is the year coming round
again. It glows. The cycle around it turns continuously. **You can drag it
anywhere on the screen** and it stays where you put it, and on the sign-in page,
if the page is left still for three seconds, it takes off and flies a long
figure of eight across the window, coming home the moment the visitor touches
the mouse.

The point to make about RECO in the film: **it is not a language model and it
calls none.** Every answer is written into the application itself, which is why
nothing a user types ever leaves the machine. It answers in two scopes, and the
scope is decided on the server, not by the browser:

* **Outside**, on the sign-in page: what the application is and does. No card
  holder, no sheet, no record, no figure. Ask it something it only answers
  inside and it names the question, holds the answer, and says *sign in and ask
  me again*.
* **Inside**: the business rules with their figures, the sample sheets, every
  screen, and how to test each case step by step.

Every answer it gives ends with the questions that answer opens up, so the
conversation keeps moving, and carries a *"Thought for 81ms · 3 steps"* line
that unfolds into what it actually did — it has no hidden reasoning to perform,
so it says plainly that it matched a written answer out of forty-five.

### Running order, with the line for each beat

Times are a guide; hold on a shot longer if the motion needs it.

| # | Shot | Time | On screen / voice |
|---|---|---|---|
| 01 | `01-sign-in-dark-mascot-parked` | 0:00–0:08 | Open on the dark sign-in page, push in slowly. **"Every card carries a fee that comes round once a year. Most banks still chase it with a spreadsheet."** Title card over it: *Annual Fee Recurring Engine*. |
| 02 | `02-mascot-in-flight-over-sign-in` | 0:08–0:15 | The mascot is out over the page, mid-flight. **"This one comes with RECO — short for recurring collection. Leave the page alone and it goes for a fly."** |
| 03 | `03-reco-outside-greeting-and-questions` | 0:15–0:24 | The panel open on the sign-in page. **"Before anyone signs in, it will tell you what the system does, and offer the questions worth asking."** |
| 04 | `04-reco-outside-holds-an-inside-question` | 0:24–0:33 | The held answer. **"And only that. Ask it about a sheet, a figure, a card holder, and it holds the answer at the door. It is not a language model — every answer is written into the application, so nothing you type ever leaves the machine."** |
| 05 | `05-account-created-toast` | 0:33–0:39 | The toast. **"Register, and you are in."** |
| 06 | `06-scenario-section-nine-sheets` | 0:39–0:47 | The Scenario section. **"Nine business cases ship with it. A reported loss. A dormant card. A credit line that has run out. A hard block, and the replacement that lifts it."** |
| 07 | `07-scenario-hover-what-is-on-the-sheet` | 0:47–0:54 | The hover note. **"Each one says what is on it before you load it."** |
| 08 | `08-what-this-sheet-is-carrying` | 0:54–1:01 | The sheet notes. **"And once it is loaded, the sheet tells you what the engine will do with every card on it."** |
| 09 | `09-engine-processing-date-and-preview` | 1:01–1:09 | The engine screen. **"Name a processing date, and it shows you what it is about to take — before it takes it."** |
| 10 | `10-engine-decision-and-flow-steps` | 1:09–1:19 | The flow trail. Reveal the steps one at a time if you can. **"Run it, and every record leaves a trail. Filter. Calculate. Waiver. Ask TMS to deduct. Record it. Move the card on a year."** |
| 11 | `11-deduction-records-32-columns` | 1:19–1:26 | The deduction table. **"Thirty-two columns, written automatically. Nothing is retyped, and nothing is lost."** |
| 12 | `12-long-reason-folded-and-hovered` | 1:26–1:33 | The hovered reason. **"Every reason is kept, in full, a hover away."** |
| 13 | `13-what-was-collected-drawn` | 1:33–1:40 | The charts. **"What was actually collected, drawn from the records themselves. Nothing modelled."** |
| 14 | `14-how-the-engine-works-flow` | 1:40–1:47 | The flow diagram. **"And the whole flow, end to end, for anyone who has to sign it off."** |
| 15 | `15-reco-inside-hard-block-walkthrough` | 1:47–1:55 | RECO inside, with its steps unfolded. **"Inside, RECO has the rules, the figures and the testing. Ask it how to prove a hard block, and it walks you through it — and shows its working."** End on the mascot; fade to a card reading **ANNUAL FEE · Recurring fee collection**. |

### Look and motion

* **Dark mode only.** The palette is deep violet (`#141020` background,
  `#7C5CC4` accent) with the mascot in teal (`#15AFD0`–`#2AC6E6`) and gold
  (`#FBBF24`) — the mascot is the only warm, bright thing on screen, so let it
  carry the eye.
* Slow push-ins and gentle pans across the screenshots. No whip pans, no
  glitch transitions, no neon grids.
* Where a shot has a hover note, a chip or a trail of steps, reveal those
  elements a beat after the rest of the frame, so the eye lands on them.
* Captions: short, lower third, the same sentences as the voice line. Keep the
  product's own words — *Scenario*, *Next Due Date*, *Reason/Remarks*, *hard
  block* — rather than inventing marketing terms.
* Music: quiet, minimal, one rising note at 1:47 for the last beat.
* Voice: unhurried, mid-pace, British or neutral English. The script above is
  the whole voiceover; do not add to it.

### Things to keep out

* No credentials, usernames or passwords on screen — the shots are clean, keep
  them that way.
* Do not describe the data as real: the sheets are sample business cases, not
  anyone's card holders.
* Do not call RECO an AI assistant, a chatbot powered by a model, or say it
  "learns". It answers from answers that were written into it. That claim is
  the point of the product, and it has to stay true.

---

## The fifteen shots

1. `01-sign-in-dark-mascot-parked` — the sign-in page in dark, the mascot
   parked and glowing in the corner.
2. `02-mascot-in-flight-over-sign-in` — the mascot mid-flight out over the page.
3. `03-reco-outside-greeting-and-questions` — RECO's panel open before sign-in:
   the greeting and the four opening questions.
4. `04-reco-outside-holds-an-inside-question` — an inside question held at the
   door, with the thinking steps unfolded.
5. `05-account-created-toast` — the account-created toast on the schedule
   screen.
6. `06-scenario-section-nine-sheets` — the Scenario section, nine sample
   sheets, one loaded and ticked.
7. `07-scenario-hover-what-is-on-the-sheet` — the hover note listing the cases
   on a sheet.
8. `08-what-this-sheet-is-carrying` — the notes the schedule screen writes
   about the loaded sheet.
9. `09-engine-processing-date-and-preview` — the processing date, and what the
   run is about to take.
10. `10-engine-decision-and-flow-steps` — one record's seven-step trail, and
    the records below it that were skipped and why.
11. `11-deduction-records-32-columns` — the deduction table.
12. `12-long-reason-folded-and-hovered` — a long reason folded to one line and
    opened on a hover.
13. `13-what-was-collected-drawn` — the charts.
14. `14-how-the-engine-works-flow` — the end-to-end flow diagram.
15. `15-reco-inside-hard-block-walkthrough` — RECO inside, walking through how
    to test the aging hard block, with its steps shown.

All shots are 3840 × 2160 (1080p at 2×), captured in dark mode.
