# Annual Fee Recurring Engine — handoff pack

Everything needed to stand this project up again in an empty folder: what it
is, what it must do, how it is built, how it is run and how it is proved to
work.

Read this page first. It says which of the two reproduction routes you want,
and in what order to read the rest.

---

## Two ways to reproduce this project

**1. An identical copy — use this if you have the project folder.**

Copy the folder, or clone the repository. A specification cannot reproduce
~12,000 lines of code byte for byte; the files themselves can.

```
copy the whole project folder, minus these, which are rebuilt on first run:
    __pycache__/              compiled Python
    data/users.json           accounts (password hashes) - private
    data/appearance.json      per-account look - private
    data/secret.key           cookie signing key - private
```

Then follow [01-environment-and-run.md](01-environment-and-run.md) and the
application is up on the same port, with the same screens and the same data.

**2. A rebuild from the specification — use this if all you have is this pack.**

This pack describes the product completely enough to build it again: every
business rule, every screen, every column, every default, and the checks that
say whether the rebuild is correct. The result will behave the same; the code
will not be character-identical, and it does not need to be.

Work through [09-rebuild-plan.md](09-rebuild-plan.md), which puts the other
documents in build order and gives the acceptance check for each step.

---

## What is in the pack

| File | What it covers |
| --- | --- |
| [01-environment-and-run.md](01-environment-and-run.md) | Python version, dependencies, how to run locally, the port, first-run state, hosting |
| [02-project-structure.md](02-project-structure.md) | Every file and folder, with its purpose and size |
| [03-architecture-and-conventions.md](03-architecture-and-conventions.md) | The layering rule, how a request flows, state and sessions, and the house style the code and prose follow |
| [04-business-rules.md](04-business-rules.md) | The engine: fees, waiver, VAT, due dates, every scenario, every default |
| [05-ui-and-appearance.md](05-ui-and-appearance.md) | The screens, the shared components, the theme tokens and the Appearance system |
| [06-reco.md](06-reco.md) | RECO: the mascot drawing and its motion, and the answer base behind it |
| [07-data-and-sheets.md](07-data-and-sheets.md) | The 26-column schedule, the 32-column deduction table, and the ten sample sheets |
| [08-verification.md](08-verification.md) | How the project is proved to work: the suites, what each covers, and the protocol |
| [09-rebuild-plan.md](09-rebuild-plan.md) | Ordered build steps, each with its acceptance check |
| [reference/](reference/) | Verbatim copies of the project's own `README.md` and `DEPLOY.md` — the fullest statement of the business rules and of hosting |
| [checks/](checks/) | The 22 verification suites, ready to run against a rebuild |

`reference/README.md` is the single most valuable document in the pack: its
**Business rules the engine applies** section is the authority on behaviour,
worked example by worked example. [04-business-rules.md](04-business-rules.md)
is the map of it, not a replacement for it.

---

## What this project is, in six lines

A prototype **Annual Fee Recurring Engine** for a card issuer. It holds a
*Card Holders Fee Schedule* (one row per card holder per fee type), decides on
a given processing date which rows are due, prices each one (waiver, VAT,
product rules), asks a stand-in TMS to deduct it, writes a *Card Holder Fee
Deduction* record, and moves the schedule on to the next cycle. Around that
sit the scenarios a real portfolio throws at it: lost cards, dormancy,
temporary and hard blocks, replacements, product upgrades and downgrades,
cards that are never activated, and credit lines that have run out.

It is a **prototype for agreeing rules**, not a production system: no real
TMS, no card network, file-backed state, and a sign-in meant for a small
internal audience.

---

## The rules this project is built under

These shaped every decision in it. A rebuild that ignores them will drift.

1. **The business logic lives in `rfc/`, and nothing in `rfc/` imports a web
   framework.** The Flask layer presents; it never decides.
2. **Nothing is documented as implemented until it has been driven against the
   engine.** Claims in the README, in RECO's answers and in this pack were all
   checked by running the code, not by reading it.
3. **No new dependency without a reason that cannot be met otherwise.** The
   web application installs exactly two packages: `flask` and `openpyxl`.
4. **No card holder data and no secrets leave the machine.** RECO is a
   hand-written answer base, not a model call. There is no telemetry.
5. **Every behaviour has a check that would fail if it broke.** See
   [08-verification.md](08-verification.md).
6. **The prose is part of the product.** Screens, notes and answers are
   written in plain words, answer first, one fact to a line. See the house
   style in [03-architecture-and-conventions.md](03-architecture-and-conventions.md).
