# 6. RECO — the guide in the corner

**RECO** is short for **recurring collection**, which is what the application
does. It is a mascot, a dock in the corner of every screen, and a panel of
hand-written answers. It is **not** a language model and it never calls one:
the whole point is that the application can go on a public URL without a word
of card holder data, and without a key for an outside service, leaving the
machine.

---

## The drawing

`templates/_mascot.html` is one Jinja macro, `mascot(size, cls)`, drawing a
76 × 94 SVG. Two sizes are in use: **76** free-standing in the dock
(`mascot--big`) and **26** beside each answer.

The robot is built out of the application's own marks:

| Part | What it is |
| --- | --- |
| Head | the card from the brand badge, stripe and all |
| Antenna + coin | the fee it is there to collect |
| Chest | a calendar with the billing day ringed — the whole business in one mark |
| Ring behind it | the arrow that comes back round: the recurring cycle, off the engine's icon |
| Ears, arms, legs | rounded limbs in the shade colour |

### Its colours

The body is **never the colour of the page**. `appearance.mascot_hue()` turns
the hue at least 70° off the chosen accent (70, −70, 110 or −110, whichever
ends furthest from the gold it carries, the gentler turn preferred), then
draws it at a strength that is visible without humming: saturation 0.58 /
lightness 0.47 on a light page, 0.54 / 0.58 on a dark one. A violet
application gives a teal RECO; a cyan one gives violet.

**What it is glazed with is the button colour.** Over the body sit:

- a **sheen** down the top of the head and chest — white, fading out by 46%;
- a **glass edge** traced around both pieces in `--reco-gloss` (the button
  colour, lightened 22% in light, 34% in dark), at 62% opacity;
- a **reflection** rising from the bottom edge of each piece, same colour;
- a **halo** around the big one, `--reco-glow`, from the button colour.

Only the cycle takes the accent itself (`--reco-ring`), to tie it back to the
application.

### Its motion

| | |
| --- | --- |
| **The cycle turns** | 16s, always; 5s while the pointer is on the mascot; 2.6s in flight. |
| **It blinks** | every 7s. |
| **A shine runs down it** | a bar square to the diagonal, entering at the top corner of the head and leaving at the bottom corner of the feet, clipped to the robot's own outline. 5s cycle: parked off the corner for two thirds, then an eased glide. 2.6s on hover. Big mascot only. |
| **It flies** | on the sign-in page only, after **3 seconds** of stillness: a long figure of eight around the screen, banking ±9°, coming home the moment the visitor touches the mouse or the keyboard. |
| **Jets while flying** | a plume under each foot and a smaller one under each hand — a blurred haze, a plume in the button colour, a white core. Lit on take-off, still lit on the glide home, out the instant it lands. The foot jets flicker at 0.19s, the hand jets at 0.26s, so the four never pulse as one. |
| **Reduced motion** | a browser set to reduce motion gets none of it: no flight, no cycle, no shine, no jets. |

**A card over its head, while the pointer is on it.** *Need a hand?*, a line
saying what it can be asked (different outside and inside), **Ask RECO →**
which opens the panel, *or drag me anywhere*, and a cross. It is placed by
script because the mascot can be anywhere: above it by default, underneath
when there is no room above, never off the side, and the tail turns with it.
The card counts as part of the mascot - the pointer can travel onto it without
it vanishing - and the cross puts it away for the rest of the browser session.
It never shows while the panel is open, while the mascot is being dragged, or
while it is in the air.

It is **dragged anywhere** and stays where it is put, page after page. It
never flies inside the application, where it would be flying over somebody's
work. Caught in mid-air, it stays where it was caught.

### The traps that cost time, if you rebuild the drawing

- The panel is `display:flex`, so `[hidden]` needs `.bot__panel[hidden]{display:none}`.
- The `.bot` wrapper must be `pointer-events:none` with only the dock and hint
  taking events, or it swallows clicks across the screen.
- When positioning the dock, set the opposite edges to `auto` — leaving both
  `left` and `right` set stretches the wrapper.
- `land(true)` must read `dock.getBoundingClientRect()`, or catching it
  mid-flight teleports it.
- `.bot.is-homing .bot__dock{pointer-events:none}`, or the first click after a
  flight hits the mascot instead of the page.
- Each drawing carries **its own gradients and clip path**, with ids keyed to
  the size (`reco76-gloss`, `reco26-rim`, …), so the big one and the small ones
  never borrow each other's.

---

## The answers

`rfc/assistant.py`. **58 topics**, 12 of them answerable outside, each a
frozen `Topic`:

```python
Topic(key, question, answer: tuple, suggests: tuple, terms: str, outside: bool)
```

**Two scopes.** `SCOPE_OUTSIDE` — the sign-in page, open to anyone who finds
the address: what the application is and what it does. No sheet, no card
holder, no record, no account, no file. `SCOPE_INSIDE` — everything: the rules
with their figures, the sample sheets, the screens, how to test each case. The
outside scope is a subset, so a signed-in reader is never told less than a
visitor. The split is decided **server-side**; the outside page never receives
an inside answer.

**How a question is matched.** Deliberately simple — the chips are the main
way in and typing is the fallback.

- The question is split into words; digits and currency words (`bdt`, `usd`,
  `taka`, `tk`) do not count toward the fit.
- `CUES` maps **186 phrases** the application actually prints on screen to the
  36 topics that explain them. A pasted line from a screen is matched by cue.
- Score: `share + min(cues, 3) * (0.6 if share < 0.5 else 0.12)` — a cue is
  worth a lot when the words alone are not deciding, and little when they are,
  so a well-worded question is not overruled by an incidental phrase.
- Answer if a cue hit or the score clears **0.34**; otherwise say there is no
  written answer rather than guess.
- A line that is nothing but figures routes to the `record-figures` topic.

**The panel's behaviour**

- Each answer carries a *Thought for …* line, a **copy** button, and the
  suggestions that answer opens up, at the end.
- The scroll stops at the **top of the new answer**, never at the bottom of
  the thread — you read from the first line.
- A footer button copies the whole thread with who said what.
- The panel anchors above, below or beside the dock, wherever there is room,
  with a capped max height.

**Writing the answers.** Plain, friendly, answer first. Every business claim
in them was driven against the engine before it was written (see
`checks/reco_facts.py`), and every sentence the screens print is answerable
(`checks/reco_explains.py` scrapes the screens and asks RECO about each line).
