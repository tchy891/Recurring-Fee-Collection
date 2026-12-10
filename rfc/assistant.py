"""The guide that answers questions about this application.

It is not a language model and it does not call one. Every answer was written
by hand and lives in this file, so the application can be put on a public URL
without a word of card holder data, and without a key for an outside service,
ever leaving the machine it runs on.

Two scopes, because the sign-in page is open to anyone who finds the address:

* ``SCOPE_OUTSIDE`` - what the application is and what it does. No sheet, no
  card holder, no record, no account, no file.
* ``SCOPE_INSIDE``  - everything: the business rules with their figures, the
  sample sheets, the screens, and how to test each case.

The outside scope is a subset of the inside one, so a signed-in reader is never
told less than a visitor.

Matching is deliberately simple - the chips are the main way in, and typing is
the fallback. A question scores against each topic's wording and its extra
terms; the best scorer answers, and when nothing scores the bot says so rather
than guessing.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
import re

BOT_NAME = "RECO"
# What the name is short for. It is shown wherever the name is, because a
# mascot called RECO means nothing until you are told once.
BOT_ROLE = "Recurring collection"

SCOPE_OUTSIDE = "outside"
SCOPE_INSIDE = "inside"


@dataclass(frozen=True)
class Topic:
    """One thing the bot can be asked, and what it says back."""

    key: str
    question: str
    answer: tuple
    suggests: tuple = ()
    terms: str = ""
    outside: bool = False


# --------------------------------------------------------------- the answers
# Keep each answer short: a line or two of prose, then the specifics. A reader
# who wants more follows a suggestion.
TOPICS: tuple = (

    # ---------------------------------------------------------- outside scope
    Topic(
        key="what",
        question="What is this application?",
        outside=True,
        terms="about purpose overview rfc annual fee recurring engine does "
              "introduction summary collect collection app application tool system "
              "software program",
        answer=(
            "The **Annual Fee Recurring Engine** collects the fees a card carries "
            "year after year - the annual fee, and the fee for the plastic itself.",
            "You give it a schedule: one row per card holder and fee type. Name a "
            "processing date and it works out who is due, what each one owes, asks "
            "the card side to deduct it, and writes a record of every deduction it "
            "made.",
            "It follows a bank's recurring fee flow end to end: filter the cards due, "
            "calculate the fee, apply the waiver, request the deduction, record it, "
            "update the card.",
        ),
        suggests=("modules", "when-first", "privacy", "account"),
    ),
    Topic(
        key="modules",
        question="What can it do?",
        outside=True,
        terms="features screens modules capabilities functions parts sections menu",
        answer=(
            "Six things, each on its own screen:",
            "- **Card holders fee schedule** - upload a schedule, or work from a sample one.",
            "- **Recurring fee engine** - run any processing date and see every decision.",
            "- **Card holder fee deduction** - every deduction it made, recorded in full.",
            "- **Graphical representation** - what was actually collected, drawn.",
            "- **Configuration** - the fee, the products, VAT, the waiver, the aging rules.",
            "- **Validation** - the engine replayed against a reference sheet, field by field.",
            "Sign in and I can walk you through any of them.",
        ),
        suggests=("what", "how-fee", "account"),
    ),
    Topic(
        key="when-first",
        question="When is the first fee charged?",
        outside=True,
        terms="first fee activation activated start when charged begin trigger",
        answer=(
            "On the day the card holder **activates** the card. Not before it.",
            "A credit card's non-transactional fees cannot be charged before "
            "activation, so a card that was issued and never switched on pays "
            "nothing however many anniversaries go by - and the fee for a "
            "replacement plastic waits with it.",
            "After that first one the schedule rules: the fee falls on the billing "
            "cycle day inside the card's anniversary month, once a year.",
        ),
        suggests=("how-fee", "status-public", "aging-public"),
    ),
    Topic(
        key="how-fee",
        question="How is a fee worked out?",
        outside=True,
        terms="amount calculation calculate how much price pricing waiver vat cost figure",
        answer=(
            "From what is configured, never from anything hardcoded:",
            "- the **annual fee** for the card's product,",
            "- a **waiver schedule** that discounts a card's early years,",
            "- **VAT**, exclusive or inclusive, where it is switched on.",
            "Each product can carry its own fee and its own VAT treatment, or one "
            "flat fee can cover them all. The figures are whatever the bank sets on "
            "the Configuration screen.",
        ),
        suggests=("when-first", "move-public", "credit-public"),
    ),
    Topic(
        key="status-public",
        question="Does a blocked or lost card still pay?",
        outside=True,
        terms="blocked block lost stolen suspended dormant terminated status still charged",
        answer=(
            "Yes, by default. The fee is charged on the **card holder relationship**, "
            "not on the state of the plastic, so a card reported lost, damaged or on "
            "a temporary block still pays when its month comes round.",
            "Two settings can hold it instead - one for cards that are not active, "
            "one for named collections classifications. Both are off unless the bank "
            "switches them on.",
        ),
        suggests=("aging-public", "when-first", "decline-public"),
    ),
    Topic(
        key="aging-public",
        question="What if the card holder falls behind?",
        outside=True,
        terms="aging ageing score classification doubtful bad loss hard block collections "
              "default overdue cancel",
        answer=(
            "The card carries an **aging score** and an **aging status** from the "
            "collections side. Where the score reaches the configured number, or the "
            "status lands in a classification the bank has named, the deduction "
            "cannot be collected and the system **hard blocks** the card: it is "
            "cancelled, and fee charging stops.",
            "Nothing is taken while that lasts, and the due date stands where it "
            "stopped. When the status comes back to **Good** a replacement plastic has "
            "to be issued - a card is never quietly switched back on.",
            "The replacement keeps the original anniversary, and the fee that was held "
            "is collected on the billing cycle day of the month it is activated in.",
        ),
        suggests=("status-public", "when-first", "privacy"),
    ),
    Topic(
        key="move-public",
        question="What if the card holder changes product?",
        outside=True,
        terms="upgrade downgrade product move change switch refund unused months",
        answer=(
            "The card holder keeps the relationship but not the plastic, so the card "
            "is re-issued and the fee becomes the new product's.",
            "It settles on one date, in one order: the **unused months** of the year "
            "already paid come back **first**, and only then is the new product's "
            "annual fee deducted for the year ahead. Up or down, the order is the "
            "same - which way the move went only changes what it is called.",
        ),
        suggests=("how-fee", "credit-public", "modules"),
    ),
    Topic(
        key="credit-public",
        question="What if the credit limit is used up?",
        outside=True,
        terms="credit limit outstanding available force post exceeded over negative",
        answer=(
            "The fee is posted to the card account like any other charge, so it meets "
            "the credit line: the limit less what is outstanding is what is available.",
            "Where the fee does not fit, the default is to **force-post** it anyway - "
            "the balance goes past the limit and the available credit turns negative "
            "by exactly the amount the account is over by.",
            "Switch that off and the charge is declined instead: nothing is posted, "
            "the due date does not move, and the fee falls due again on the next run.",
        ),
        suggests=("decline-public", "how-fee", "modules"),
    ),
    Topic(
        key="decline-public",
        question="What if a deduction is declined?",
        outside=True,
        terms="declined decline failed fail tms retry retried missed",
        answer=(
            "It is retried, not lost. A decline leaves a record with **no amount** and "
            "a Failed status, and the due date does not move - so the next run picks "
            "it up.",
            "When the money does move, the record keeps both days apart: the day the "
            "fee fell due, and the day it was actually taken.",
        ),
        suggests=("credit-public", "status-public", "what"),
    ),
    Topic(
        key="account",
        question="How do I get in?",
        outside=True,
        terms="login log in sign in signup register account password username credentials access",
        answer=(
            "Use **Create account** above the form: a name, a username and a password, "
            "and you are in.",
            "Passwords are never stored as text - each one is kept as a salted "
            "PBKDF2-HMAC-SHA256 hash. You can change your own under My Account once "
            "you are inside.",
            "Where this instance is on a public address, shared logins are switched "
            "off on purpose, so registering is the way in.",
        ),
        suggests=("privacy", "what", "modules"),
    ),
    Topic(
        key="privacy",
        question="What do you know, and what don't you?",
        outside=True,
        terms="privacy private safe security ai model llm confidential who are you "
              "bot sensitive trained",
        answer=(
            "I am a guide, not a language model. Every answer I have was written into "
            "the application, so nothing you type reaches an outside service - there "
            "is no key to leak and no request to make.",
            "Out here I answer about what the application **does**: the rules, the "
            "flow, the screens. I will not discuss any card holder, sheet, record or "
            "account - I am not given them.",
            "Sign in and the same bot sits in the corner of every screen, answering "
            "the business rules with their figures, the sample sheets, and how to test "
            "each case.",
        ),
        suggests=("what", "account", "built"),
    ),
    Topic(
        key="built",
        question="What is it built with?",
        outside=True,
        terms="built technology stack python flask language framework made code",
        answer=(
            "Python. The web layer is Flask with server-rendered pages; there is no "
            "front-end framework and no build step.",
            "The fee calculation, the engine and the records live in their own modules "
            "that know nothing about the web - which is why the same logic can be "
            "driven from a screen, a script or a test.",
            "It reads and writes both CSV and Excel, and runs on a laptop or on a host.",
        ),
        suggests=("what", "modules", "privacy"),
    ),

    # ----------------------------------------------------------- inside scope
    Topic(
        key="start",
        question="Where do I start?",
        terms="start begin first steps use getting started new here tour walkthrough",
        answer=(
            "Three screens, in order:",
            "- **Card holders fee schedule** - press one of the sample sheet buttons, or "
            "upload your own with **Upload file**.",
            "- **Recurring fee engine** - set a processing date and run it. Each record "
            "shows its decision and the flow steps behind it.",
            "- **Card holder fee deduction** - every deduction the run made, recorded.",
            "**Refresh** in the top bar puts a screen back to clean: every run undone, "
            "every record cleared.",
        ),
        suggests=("sheets", "engine-screen", "screens", "troubleshoot"),
    ),
    Topic(
        key="screens",
        question="What is on each screen?",
        terms="screens pages menu sidebar navigation sections",
        answer=(
            "- **Card holders fee schedule** - the schedule itself, all 26 columns in "
            "source order, with notes on what the engine will do with each card.",
            "- **Recurring fee engine** - the run: a date, a decision per record, and "
            "the flow steps each one went through.",
            "- **Card holder fee deduction** - the 32-column deduction table, and the "
            "workbook's own reference sheet beside it.",
            "- **Graphical representation** - records and amounts by scenario and by fee "
            "type, read straight off the records.",
            "- **Configuration** - every store the calculation reads.",
            "- **Validation** - the scenario replayed and compared field by field.",
            "- **Appearance** and **My Account** - the look, and your password.",
        ),
        suggests=("engine-screen", "deduction-screen", "config-screen", "graphs-screen"),
    ),
    Topic(
        key="sheets",
        question="What sample sheets are there?",
        terms="sample sheets data sets datasets buttons sheet example which load",
        answer=(
            "Ten, each one a business case you can run:",
            "- **Single card holder** - the supplied workbook: activation, a damaged card "
            "replaced, a renewal, an upgrade, a downgrade, a temporary block, a credit "
            "line that has run out. Validation compares against this one.",
            "- **Report card lost** - the same holder through a reported loss.",
            "- **Credit limit** - one row: the available credit is finished and the fee is "
            "force-posted.",
            "- **Never activated** - a card switched on by nobody, and the three cases that "
            "follow it.",
            "- **Hard block replacement** - the aging climbing to a hard block, and the "
            "replacement that brings the card back.",
            "- **Card lost and dormant** - a loss never reported, and a card gone dormant.",
            "- **Fee start policy** - the two product-level start rules on the same facts.",
            "- **Mixed 12 card holders** and **Multiple card holder data** - a full scheduler run.",
            "Hover any button to see what is on that sheet before you load it.",
        ),
        suggests=("upload", "engine-screen", "test-hardblock", "rule-never"),
    ),
    Topic(
        key="upload",
        question="What can I upload?",
        terms="upload file csv excel xlsx import own sheet download reset",
        answer=(
            "CSV, `.xlsx` or `.xlsm`. Pick the file and press **Upload file**.",
            "The 26 schedule columns are read in source order; a sheet carrying extra "
            "columns loads fine and anything outside the set is ignored.",
            "**Download CSV** takes the current schedule back out, and **Reset to opening "
            "record** keeps only the first row so the engine can replay the whole "
            "timeline from the start.",
        ),
        suggests=("columns", "sheets", "engine-screen"),
    ),
    Topic(
        key="engine-screen",
        question="How do I run the engine?",
        terms="run engine processing date scenario batch execute",
        answer=(
            "Set the **processing date** and run. The engine filters the cards due on or "
            "before that date, calculates each fee, applies the waiver, requests the "
            "deduction, records it and updates the card.",
            "**Run whole scenario** walks the dates in order to the run-to date, so a "
            "timeline plays out in one press.",
            "Every record names its decision and lists the flow steps it went through, "
            "including the ones it skipped and why.",
            "A sheet holding several snapshots of one card is flagged before you run it - "
            "reset to the opening record to replay it properly.",
        ),
        suggests=("deduction-screen", "troubleshoot", "rule-schedule", "refresh"),
    ),
    Topic(
        key="deduction-screen",
        question="Where are the deductions recorded?",
        terms="deduction record records table history collected receipt",
        answer=(
            "**Card holder fee deduction**. Each successful deduction writes one row of "
            "the 32-column table, automatically - nothing is retyped.",
            "A row carries the amount, the VAT and the waiver that made it, the status it "
            "was taken in, the refund where a product move paid months back, the available "
            "credit limit after the posting, and the reason where a card was blocked.",
            "The workbook's own reference sheet is viewable beside it, which is what "
            "Validation compares against.",
        ),
        suggests=("columns", "validation-screen", "graphs-screen"),
    ),
    Topic(
        key="graphs-screen",
        question="What do the charts show?",
        terms="graph graphs chart charts drawn visual representation totals",
        answer=(
            "Three views, every figure read off the deduction records - nothing is "
            "modelled:",
            "- records by scenario,",
            "- collected by scenario, split into the annual fee and the plastic card fee,",
            "- the whole collection split by fee type.",
            "Each chart carries a table view and hover figures, and the two-series chart "
            "a legend.",
        ),
        suggests=("deduction-screen", "engine-screen", "screens"),
    ),
    Topic(
        key="config-screen",
        question="What can I configure?",
        terms="configuration config settings switches options setup",
        answer=(
            "Everything the calculation reads:",
            "- **Fee/charge** - the annual fee, the plastic card fee, VAT and its treatment.",
            "- **Product** - the waiver schedule, the card's validity, the fee start point "
            "and what a late activation collects.",
            "- **Product catalogue** - per-product pricing, each with its own VAT treatment.",
            "- **Card status** - whether a card's status holds its fee, and the three cases "
            "that put a card on a temporary block.",
            "- **Aging** - the hard block: the score, the classifications, and whether it "
            "acts at all.",
            "- **Billing cycle day** - the day of the anniversary month a fee falls on.",
            "- **Force-post** - whether a fee that does not fit the credit line is posted "
            "anyway or declined.",
            "Hover any statement on that screen to read the whole of it.",
        ),
        suggests=("waiver", "vat", "catalogue", "rule-hardblock"),
    ),
    Topic(
        key="validation-screen",
        question="What does Validation check?",
        terms="validation validate compare reference proof accuracy verify",
        answer=(
            "It replays the sample scenario from the opening record and compares the "
            "result with the reference deduction sheet, field by field.",
            "The replay pins the terms the sheet was recorded under - the flat configured "
            "fee, no VAT, no waiver - so switching any of those on for the engine never "
            "disturbs the comparison.",
        ),
        suggests=("validation-result", "deduction-screen", "sheets"),
    ),
    Topic(
        key="validation-result",
        question="Does it match the reference sheet?",
        terms="result matches exactly pass passed fields differ difference mismatch",
        answer=(
            "Yes - replaying from the opening record reproduces **every engine-owned "
            "field of all seven reference rows**, exactly.",
            "Card status, expiry date and activation date differ on later rows, because "
            "those change through card management events - a damage replacement, a "
            "renewal - and not through the fee engine. Validation reports them separately "
            "for that reason.",
        ),
        suggests=("validation-screen", "gaps", "columns"),
    ),
    Topic(
        key="refresh",
        question="What does Refresh do?",
        terms="refresh reset clear over undo clean button top bar",
        answer=(
            "It puts the screen you are on back to clean: every engine run undone and "
            "every deduction record dropped. The schedule you loaded stays.",
            "**Reset to opening record**, on the schedule screen, is the other one - it "
            "throws away all but the first row so a timeline can be replayed from its "
            "start.",
        ),
        suggests=("engine-screen", "start", "sheets"),
    ),
    Topic(
        key="columns",
        question="What columns are there?",
        terms="columns fields schema 26 32 structure column mean",
        answer=(
            "The schedule is **26 columns** and the deduction table **32**.",
            "The ones worth knowing: **Upgraded from product** and **product upgrade date** "
            "carry a move until the night it settles; **block/suspension reason** names the "
            "case that put a card on a temporary block; **total credit limit** and "
            "**purchase outstanding** carry the credit line, and the deduction table adds "
            "**available credit limit** for what is left after the posting.",
            "**First activation date** is the day the holder first switched any card on for "
            "the account - unlike activation date it belongs to the account, not the "
            "plastic, and it never moves. **Aging score** and **aging status** are what "
            "collections says. **Cancellation date**, **reason** and **request channel** are "
            "the three facts written when a card is cancelled - by the holder asking, or by "
            "the system on a hard block, which is what the channel says.",
        ),
        suggests=("deduction-screen", "rule-hardblock", "rule-feestart"),
    ),
    Topic(
        key="rule-first",
        question="When is the very first fee taken?",
        terms="first fee activation date charged immediately rule one",
        answer=(
            "On the activation date. A record with no next due date is charged the day "
            "the card is activated - activated 15 Mar 2025, charged that day.",
            "After that the filter rules: a record is charged when its next due date is "
            "on or before the processing date.",
            "Nothing at all is charged before activation, and a card that has never been "
            "activated never pays.",
        ),
        suggests=("rule-schedule", "rule-never", "rule-replacement"),
    ),
    Topic(
        key="rule-schedule",
        question="How is the next due date worked out?",
        terms="next due date coverage anniversary period year moves",
        answer=(
            "The **billing cycle day** inside the card's anniversary month, in the first "
            "such month after the charge date. Billing day 5, anniversary March, so 5 "
            "March each year.",
            "**Coverage** runs from the charge date to the day before the next due date - "
            "15 Mar 2025 to 4 Mar 2026.",
            "After a successful deduction the last due date takes the date just charged, "
            "the last fee charged date takes the day the money moved, and the next due "
            "date moves on a year.",
        ),
        suggests=("rule-billing", "rule-first", "rule-decline"),
    ),
    Topic(
        key="rule-replacement",
        question="Does a replacement card trigger a fee?",
        terms="replacement replaced renewal renewed damaged reissue new plastic trigger post",
        answer=(
            "No. The schedule already has a next due date, so activating a replacement or "
            "a renewed card charges nothing on its own - which is why nothing is taken on "
            "1 Dec 2026 in the sample scenario.",
            "The annual fee is not held up by the new plastic being in the post either: "
            "the fee is on the card holder relationship and the original anniversary. Only "
            "a holder who has **never** activated anything waits.",
            "The plastic card fee is its own charge, and a replacement for an activated "
            "card does carry it.",
        ),
        suggests=("rule-never", "rule-first", "rule-hardblock"),
    ),
    Topic(
        key="rule-move",
        question="How is an upgrade or downgrade charged?",
        terms="upgrade downgrade product move refund unused months settles platinum signature "
              "direction",
        answer=(
            "On one date, in one order: the unused months of the paid year are refunded "
            "**first**, then the new product's annual fee is deducted for the year ahead. "
            "The move settles on the billing cycle day of the new anniversary month.",
            "Platinum paid 5 Mar 2028 to 4 Mar 2029, moved to Signature from a 2 Jan 2029 "
            "anniversary: on 5 Jan 2029 three unused months come back at 5,000 / 12 = **BDT "
            "1,250.00**, and the Signature year is deducted after it. The same move the "
            "other way - Signature 12,000 to Platinum - refunds 3 x 12,000 / 12 = **BDT "
            "3,000.00** and deducts 5,000.",
            "Direction changes nothing but the name, and which way it went is read from "
            "what a year of each product is worth. A move is not a card in its first year, "
            "so the waiver does not start again, and the refund alone never moves the due "
            "date - the fee deducted beside it does.",
        ),
        suggests=("catalogue", "rule-credit", "gaps"),
    ),
    Topic(
        key="rule-status",
        question="Does a card's status stop the fee?",
        terms="status suspended blocked temporary block lost terminated dormant pin fraud "
              "suspicious holds",
        answer=(
            "By default, no. After the first fee the schedule rules, whatever the status "
            "says: a card reported lost, damaged or on a temporary block still pays when "
            "its month comes round, and the workbook records it that way.",
            "Three cases put a card on a **temporary block** - the holder asks, the "
            "activity looks suspicious or fraudulent, or the PIN is entered wrongly more "
            "times than the limit. The status goes to Suspended, the reason is written on "
            "the row and travels onto the record, and lifting the block clears it. The fee "
            "is untouched throughout: a block asked for on 2 Jan 2027 does not stop the fee "
            "due 5 Mar 2027.",
            "Two switches hold a fee instead - **a card's status holds its annual fee**, "
            "for anything not Active, and the aging system for named classifications. Both "
            "are off by default. With the first on, the due date stands still and every "
            "year that fell due meanwhile is collected together on the first run after the "
            "card is back in force.",
        ),
        suggests=("rule-hardblock", "config-screen", "rule-cancel"),
    ),
    Topic(
        key="rule-never",
        question="What about a card that is never activated?",
        terms="never activated unused issued switched nothing charged case discontinue "
              "customer care",
        answer=(
            "Nothing is ever owed. No anniversary collects anything, however many go by, "
            "and the plastic card fee on a replacement waits with it - an issuance fee is a "
            "non-transactional fee too. The card can expire unused and be renewed on the "
            "same PAN, keeping the anniversary it always had, and still nothing is due.",
            "Issued on a 1 Mar 2025 anniversary and never activated: nothing on 5 Mar 2026, "
            "2027 or 2028; the plastic expires unused 31 Mar 2028; the renewal expires 28 "
            "Feb 2031 and is not charged either.",
            "Then the three cases on that sheet - the bank's calls bring the holder in on 1 "
            "Mar 2029 and the billing day moves 5 to 10; the holder calls Customer Care on "
            "10 Feb 2028 to discontinue; the card is lost before it is ever activated, "
            "replaced on a new PAN, and the second card's activation is charged as the "
            "first card's fee.",
        ),
        suggests=("rule-cancel", "rule-billing", "rule-first"),
    ),
    Topic(
        key="rule-cancel",
        question="What happens when a card is cancelled?",
        terms="cancelled cancel discontinue closed stop charging cancellation reason channel",
        answer=(
            "That is the end of that card. The status goes to **Cancelled** and three facts "
            "are written on it: the cancellation date, the reason, and the request channel.",
            "From then on nothing is charged - no annual fee, and no fee for the cancelling "
            "- and the next due date stands where it stopped. A plastic issued against it is "
            "not charged for either. The card *account* is a separate matter and may well "
            "still be live.",
            "Never activated and cancelled by phone on 10 Feb 2028: nothing is owed for 2025 "
            "to 2028, nothing on the cancellation, nothing after it. Bringing the card back "
            "to Active clears the cancellation off the row.",
        ),
        suggests=("rule-hardblock", "rule-never", "rule-status"),
    ),
    Topic(
        key="rule-credit",
        question="What happens when the credit limit is finished?",
        terms="credit limit outstanding available force post negative over statement",
        answer=(
            "The fee is force-posted. Total credit limit less purchase outstanding is what "
            "is available; where the fee does not fit it is charged anyway, the outstanding "
            "goes past the limit, and the available credit turns negative by exactly the "
            "amount the account is over by.",
            "Limit 500,000, outstanding 500,000, available 0. On 5 Mar 2027 the 5,000 annual "
            "fee falls due: posted anyway, so the outstanding reads 505,000 against a limit "
            "of 500,000 and the available credit limit reads **BDT -5,000.00** - shown on a "
            "statement as BDT CR 5,000.00.",
            "What reaches the account is the **net** of the night, so a product move pays its "
            "unused months back first and only the difference is posted. Switch force-post "
            "off and the charge is declined instead - the same road a decline takes, and the "
            "record says which of the two it was. A sheet with no credit limit is untouched "
            "by any of this.",
        ),
        suggests=("rule-decline", "rule-move", "config-screen"),
    ),
    Topic(
        key="rule-decline",
        question="What happens when TMS declines?",
        terms="declined decline failed tms retry no amount last charged date next run",
        answer=(
            "The record is written with **no amount** and a Failed status, and the next due "
            "date does not move - so the scheduler's next run takes it.",
            "**Last fee/charged date** is the day the money actually moved, which is not "
            "always the day it fell due: a fee that fell due 5 Mar 2027 and was taken the "
            "next morning reads last due date 5 Mar 2027, last fee charged date 6 Mar 2027.",
        ),
        suggests=("rule-credit", "rule-hardblock", "troubleshoot"),
    ),
    Topic(
        key="rule-hardblock",
        question="What is the aging hard block?",
        terms="hard block aging ageing score eight doubtful bad loss cancelled code "
              "replacement plastic good collections held",
        answer=(
            "The card carries an **aging score** and an **aging status**. Where the score "
            "reaches the configured number - 8 by default - or the status lands in a named "
            "classification - *Doubtful (D/F)* or *Bad / Loss* - TMS cannot collect and the "
            "card is finished: the system **cancels** it, primary basic / plastic card code "
            "**C**, and fee charging stops.",
            "The block is found at collection time, so it lands on the first run on or after "
            "the due date: a record with **no amount** and a *Cancelled - Hard Block, system "
            "initiated* status, the next due date **standing where it stopped**, and the "
            "cancellation written once rather than again every night.",
            "The score is read only while the status is not Good - **Good is the bank's own "
            "word that the holder is in order again**, so it lifts the block whatever the "
            "score says. It does not lift the cancellation: a replacement plastic must be "
            "issued, keeping the **original anniversary**, with its own validity from its "
            "creation date.",
            "On activation **no annual fee is charged upon activation**: the held fee falls "
            "on the **billing cycle day of the month the card is activated in**, or the next "
            "month's where that day has passed. Held fee due 5 Mar 2029, replaced 25 May "
            "2029, activated 1 Jun 2029: nothing on the 1st, **BDT 5,000.00 on 5 Jun 2029** "
            "covering 5 Mar 2029 to 4 Mar 2030, and the card back on its own cycle for 5 Mar "
            "2030.",
        ),
        suggests=("test-hardblock", "rule-cancel", "config-screen", "rule-status"),
    ),
    Topic(
        key="test-hardblock",
        question="How do I test the hard block?",
        terms="test hard block try drive steps walkthrough example replacement aging update "
              "prove",
        answer=(
            "The **Hard block replacement** sheet carries a card holder of its own for "
            "exactly this. Load it, then:",
            "- **1.** On the schedule screen pick the row whose aging reads score 8, "
            "*Doubtful (D/F)*. It is live, not a recorded note - the aging fields are "
            "yours to change with **Update aging**.",
            "- **2.** Run the engine on or after that row's next due date. The record comes "
            "back with no amount and *Cancelled - Hard Block, system initiated*; the due "
            "date has not moved and the card now reads Cancelled, code C.",
            "- **3.** Run it again on a later date. Nothing more is written - the "
            "cancellation happens once.",
            "- **4.** Set the aging status back to **Good** and run again. Still nothing: the "
            "cancellation is not lifted by the aging, and activating the old plastic will "
            "not do it.",
            "- **5.** Take the row that carries the replacement plastic and run the engine on "
            "the billing cycle day of the month it was activated in. That is where the held "
            "fee lands, covering the year from the date it originally fell due.",
            "Hover the aging fields on the schedule screen and they tell you what the engine "
            "will make of the pair as you change them.",
        ),
        suggests=("rule-hardblock", "sheets", "engine-screen"),
    ),
    Topic(
        key="rule-billing",
        question="What is the billing cycle day?",
        terms="billing cycle day holder changes day month anniversary moved",
        answer=(
            "The day of the anniversary month the annual fee falls on, and nothing else. It "
            "is the card holder's to change.",
            "A change moves a fee already scheduled to the new day of the same month; the "
            "anniversary, the card's year, the waiver and the amount are untouched. "
            "Activated 1 Mar 2029 with the day moved 5 to 10: the fee is taken on the "
            "activation date and the next falls 10 Mar 2030.",
            "The year an activation buys always runs a full year from it, so the next due "
            "date is the billing day of the anniversary month in the year **after** the "
            "activation - never a few days later because the billing day sits later in the "
            "month.",
        ),
        suggests=("rule-schedule", "rule-never", "config-screen"),
    ),
    Topic(
        key="rule-feestart",
        question="Where does the fee start counting from?",
        terms="fee start policy issuance pending missed years upcoming current only product "
              "accrues",
        answer=(
            "Two product-level settings, each configurable per product. Nothing is "
            "hardcoded to a product.",
            "**Start point** - *card issuance date*, so the fee accrues from the anniversary "
            "the card was issued on whether or not it was ever switched on; or *first "
            "activation date*, so the years before the holder first activated are never "
            "chargeable.",
            "**Pending collection** - *include all pending years*, each priced on its own "
            "year's configuration; or *upcoming year only*, which leaves the dormant years "
            "behind and moves the schedule past them.",
            "Issued 20 Mar 2025, activated 20 Mar 2028 at 5,000 a year: issuance + all "
            "pending collects 2025 to 2028 together, **BDT 20,000**; first activation + "
            "upcoming only collects **BDT 5,000**. The anniversary never moves for either, "
            "and the card's own year - which the waiver reads - is still counted from it.",
        ),
        suggests=("waiver", "rule-replacement", "catalogue"),
    ),
    Topic(
        key="waiver",
        question="How does the waiver work?",
        terms="waiver discount free year percent schedule first years",
        answer=(
            "A schedule by the card's own year, counted from the anniversary. The default: "
            "**year 1 free, year 2 pays 20%, year 3 50%, year 4 the full amount**.",
            "It is taken off the gross, so under exclusive VAT a waived year gives up the "
            "VAT with it. Gold and Classic carry no waiver at all.",
            "A product move is not a card in its first year, so the waiver does not start "
            "again - the new product's first year is charged in full.",
        ),
        suggests=("vat", "catalogue", "config-screen"),
    ),
    Topic(
        key="vat",
        question="How does VAT work?",
        terms="vat tax inclusive exclusive treatment gross",
        answer=(
            "Off by default. Switched on, the exclusive or inclusive treatment comes "
            "straight from the fee flow: exclusive adds it on top of the fee, inclusive "
            "takes it out of the fee already quoted.",
            "With per-product pricing on, each product carries its own treatment - Platinum "
            "and Classic are **VAT inclusive**; Signature, Titanium and Gold are **VAT "
            "exclusive**.",
            "Validation replays the reference sheet with VAT off whatever the engine is set "
            "to, so turning it on never disturbs that comparison.",
        ),
        suggests=("waiver", "catalogue", "validation-screen"),
    ),
    Topic(
        key="catalogue",
        question="What do the products cost?",
        terms="product catalogue pricing platinum signature titanium gold classic amount "
              "flat per",
        answer=(
            "With per-product pricing off there is **one** configured fee for every product "
            "- the default is **BDT 5,000.00**, the Platinum annual fee, with VAT off and "
            "the waiver on.",
            "Switch the product catalogue on and each product carries its own fee, its own "
            "VAT treatment and its own waiver - Signature at 12,000, Platinum at 5,000, and "
            "Titanium, Gold and Classic beside them.",
            "It matters most on a product move: with the catalogue off, a move refunds the "
            "unused months of the one flat fee and deducts the same flat fee again, which "
            "is why the downgrade on the single card holder sheets shows 1,250 and 5,000 "
            "rather than the business's 3,000 and 5,000.",
        ),
        suggests=("rule-move", "waiver", "vat", "gaps"),
    ),
    Topic(
        key="gaps",
        question="What is not built yet?",
        terms="gaps missing limitations known unfinished rule needed assumed",
        answer=(
            "Five things, each waiting on a rule rather than on code:",
            "- **Later years of a card that moved product** - whether a long-standing holder "
            "should keep the waiver year they had reached.",
            "- **Pricing a move with per-product pricing off** - one flat fee refunds and "
            "deducts itself.",
            "- **Charging past card expiry** - flagged as a warning rather than blocked, "
            "because the workbook states no rule.",
            "- **Card status** - the two switches that hold a fee are off by default.",
            "- **Scenario horizon** - a whole-scenario run stops at the run-to date, or the "
            "engine would charge anniversaries indefinitely.",
        ),
        suggests=("validation-result", "catalogue", "rule-status"),
    ),
    Topic(
        key="hosting",
        question="How do I host it?",
        terms="host hosting deploy vercel render docker procfile server public url online "
              "production",
        answer=(
            "`run_web.bat` is the local way in and nothing about it changed. For the web, "
            "the project ships what a host needs: a Vercel entry point and config, a "
            "`Procfile`, a `render.yaml` and a `Dockerfile`.",
            "**DEPLOY.md** is the step-by-step, including the one environment variable to "
            "set and what a serverless host does to a working state that was written for a "
            "single long-running process.",
            "One thing to know: on a serverless host a browser's loaded sheet survives an "
            "instance being reused, but a fresh instance starts it back at the opening "
            "sample sheet - unless a key/value store is configured, which removes that "
            "entirely.",
        ),
        suggests=("built", "start", "account-inside"),
    ),
    Topic(
        key="account-inside",
        question="How do I change my password?",
        terms="password change my account profile sign out logout",
        answer=(
            "**My Account**, in the sidebar under Tools. Your current password, then the new "
            "one twice.",
            "Passwords are kept as salted PBKDF2-HMAC-SHA256 hashes, 200,000 iterations - "
            "the file never holds a readable one. Sign out from the arrow beside your name "
            "in the top bar.",
        ),
        suggests=("appearance", "hosting", "screens"),
    ),
    Topic(
        key="appearance",
        question="Can I change how it looks?",
        terms="appearance look theme dark light colour color font button shape style",
        answer=(
            "**Appearance**, under Tools: the accent colour, the font and the button shape. "
            "The choice is remembered in your browser, so the sign-in page wears it too.",
            "**Dark** and **Light** are the toggle in the top bar, and it follows your "
            "system setting until you touch it.",
        ),
        suggests=("account-inside", "screens", "refresh"),
    ),
    Topic(
        key="troubleshoot",
        question="Nothing was charged - why?",
        terms="nothing charged skipped record missing problem wrong empty zero",
        answer=(
            "Walk the reasons in this order - the engine names the one it used on every "
            "record it skipped:",
            "- **The date.** A record is only charged when its next due date is on or before "
            "the processing date.",
            "- **No activation.** A card that has never been activated pays nothing, ever.",
            "- **Cancelled.** A cancelled card - by the holder, or by the system on a hard "
            "block - is the end of that card.",
            "- **A held fee.** After a hard block the fee waits for the replacement's "
            "billing day, not for its activation.",
            "- **Already charged.** The due date moved on a year when the deduction "
            "succeeded, so the same run will not take it twice.",
            "- **A switch.** *A card's status holds its annual fee*, or the aging system, "
            "can hold a charge that would otherwise go out.",
            "Open the record on the engine screen and read its flow steps - the skipped "
            "steps say why they were skipped.",
        ),
        suggests=("engine-screen", "rule-hardblock", "rule-status", "rule-first"),
    ),
)

BY_KEY = {t.key: t for t in TOPICS}

# What the bot offers before it has been asked anything.
OPENERS = {
    SCOPE_OUTSIDE: ("what", "modules", "when-first", "account"),
    SCOPE_INSIDE: ("start", "screens", "sheets", "troubleshoot"),
}

GREETING = {
    SCOPE_OUTSIDE: (
        "Hello. I am {name} - short for **recurring collection** - and I know this "
        "application: what it collects, how a fee is worked out, and what happens "
        "to a card along the way.",
        "Out here I keep to how it works: no card holder, no sheet, no record. Pick "
        "a question, or type your own.",
    ),
    SCOPE_INSIDE: (
        "Hello. I am {name} - short for **recurring collection**. Ask me about the "
        "business rules, the screens, the sample sheets or how to test a case, and "
        "I will point you at the screen that shows it.",
        "Pick a question, or type your own.",
    ),
}

UNKNOWN = (
    "I do not have an answer written for that one - I only know this application, and "
    "only what was written into me.",
    "Try one of these, or ask it in other words.",
)

# Out on the sign-in page, a question that only the inside scope answers is not
# a failure: it is a door. Saying which question it was costs nothing - the
# answer itself stays inside.
INSIDE_ONLY = (
    "That one I answer inside the application - **{question}** is about the sheets, "
    "the figures or the testing, and none of that belongs on a page anyone can open.",
    "Sign in and ask me again. Meanwhile:",
)

# Words that carry no signal, so they never decide which topic answers.
STOP = frozenset("""
a an and are as at be been but by can could did do does doing for from had has have
how i if in into is it its me my of on or our so than that the their them then there
these they this to upon us was were what when where which who why will with would you
your please tell show explain give about
""".split())


# Short words that do carry meaning, so the length rule below lets them past.
SHORT = frozenset(("ai", "8"))


def _words(text: str) -> list:
    """The words of a question that are allowed to decide which topic answers.

    Stop words go, and so does anything shorter than three letters: "up" in
    "how do I sign up" would otherwise match the credit limit being *used up*.
    A number stays whatever its length - a score of 8 is a real question - and
    so does anything in SHORT.
    """
    out = []
    for word in re.findall(r"[a-z0-9]+", (text or "").lower()):
        if word in STOP:
            continue
        if len(word) < 3 and not (word.isdigit() or word in SHORT):
            continue
        out.append(word)
    return out


_INDEX = {t.key: (frozenset(_words(t.question)), frozenset(_words(t.terms)))
          for t in TOPICS}


def topics_for(scope: str) -> tuple:
    """Every topic this scope may be told about."""
    if scope == SCOPE_INSIDE:
        return TOPICS
    return tuple(t for t in TOPICS if t.outside)


def normalise_scope(scope: str, signed_in: bool) -> str:
    """The scope actually allowed, whatever was asked for.

    A visitor cannot reach the inside scope by asking for it: only being signed
    in opens it.
    """
    return SCOPE_INSIDE if (signed_in and scope != SCOPE_OUTSIDE) else SCOPE_OUTSIDE


GREET_WORDS = frozenset("hi hello hey yo salam assalamu hallo howdy greetings namaste "
                        "help options menu topics anything".split())


def _score(topic: Topic, asked: list) -> float:
    """How well a typed question fits a topic.

    A word of the question itself counts for more than one of the extra terms,
    and a long question is not rewarded for being long - the score is a share
    of what was asked, so two topics are compared fairly.
    """
    question_words, term_words = _INDEX[topic.key]
    hit = 0.0
    for word in asked:
        if word in question_words:
            hit += 1.0
        elif word in term_words:
            hit += 0.75
        elif len(word) > 4:
            # a near miss: "activating" against "activation"
            stem = word[:5]
            if any(w.startswith(stem) for w in question_words):
                hit += 0.6
            elif any(w.startswith(stem) for w in term_words):
                hit += 0.45
    return hit / max(len(asked), 1)


def suggestions(topic, scope: str, seen=()) -> list:
    """What to offer next: the topic's own follow-ons, then anything unseen.

    Nothing already answered is offered again while there is something new to
    ask, which is what keeps a conversation moving forward.
    """
    allowed = {t.key for t in topics_for(scope)}
    seen = set(seen or ())
    out: list = []

    def add(keys):
        for key in keys:
            if key in allowed and key not in seen and key not in out:
                out.append(key)

    if topic is not None:
        add(topic.suggests)
        seen.add(topic.key)
    add(OPENERS.get(scope, ()))
    add(t.key for t in topics_for(scope))
    return [{"key": k, "question": BY_KEY[k].question} for k in out[:4]]


def _html(blocks) -> str:
    """The answer as safe HTML: paragraphs, bullets, and **bold**."""
    out: list = []
    items: list = []

    def flush():
        if items:
            out.append("<ul>" + "".join("<li>%s</li>" % i for i in items) + "</ul>")
            del items[:]

    for block in blocks:
        text = escape(str(block).strip())
        bullet = text.startswith("- ")
        if bullet:
            text = text[2:].strip()
        text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
        text = re.sub(r"`(.+?)`", r"<code>\1</code>", text)
        text = re.sub(r"\*(.+?)\*", r"<i>\1</i>", text)
        if bullet:
            items.append(text)
        else:
            flush()
            out.append("<p>%s</p>" % text)
    flush()
    return "".join(out)


def opening(scope: str) -> dict:
    """What the bot says when the panel is first opened."""
    blocks = tuple(b.format(name=BOT_NAME) for b in GREETING[scope])
    pool = topics_for(scope)
    return {"key": "", "question": "", "html": _html(blocks), "found": True,
            "opening": True,
            "trace": ["Opened the %s scope" % scope,
                      "%d answers are in reach from here" % len(pool),
                      "Put four of them forward to start with"],
            "suggestions": [{"key": k, "question": BY_KEY[k].question}
                            for k in OPENERS[scope] if k in BY_KEY]}


def ask(text: str = "", key: str = "", scope: str = SCOPE_OUTSIDE, seen=()) -> dict:
    """Answer a chip press (``key``) or a typed question (``text``).

    The answer carries a short trace of how it was arrived at. It is not
    decoration: the bot has no reasoning to hide, and saying plainly that it
    matched a written answer out of a list of so many is the honest version of
    a model telling you what it thought about.
    """
    allowed = {t.key for t in topics_for(scope)}
    pool = topics_for(scope)

    if key and key in allowed:
        topic = BY_KEY[key]
        onward = suggestions(topic, scope, seen)
        return {"key": topic.key, "question": topic.question, "found": True,
                "html": _html(topic.answer),
                "trace": ["You picked a question I had ready",
                          "Opened the answer written for %r" % topic.question,
                          "Lined up %d question%s it leads to"
                          % (len(onward), "" if len(onward) == 1 else "s")],
                "suggestions": onward}

    if key in BY_KEY:
        # An answer this scope does not reach, named outright. Say where it is
        # answered rather than falling through to a greeting.
        blocks = tuple(b.format(question=BY_KEY[key].question) for b in INSIDE_ONLY)
        return {"key": "", "question": "", "found": False,
                "html": _html(blocks),
                "trace": ["You picked %r" % BY_KEY[key].question,
                          "That answer is not in the %s scope" % scope,
                          "Held it, and said where it is answered"],
                "suggestions": suggestions(None, scope, seen)}

    asked = _words(text)
    raw = frozenset(re.findall(r"[a-z]+", (text or "").lower()))
    if not asked or (len(asked) == 1 and asked[0] in GREET_WORDS):
        # A greeting, or nothing but small words: open the conversation rather
        # than guess at it.
        out = opening(scope)
        out["suggestions"] = suggestions(None, scope, seen) or out["suggestions"]
        out["trace"] = out["trace"][:2] + [
            "Put %d question%s forward to start with" % (
                len(out["suggestions"]), "" if len(out["suggestions"]) == 1 else "s")]
        return out

    def best_of(pool):
        best, score = None, 0.0
        for topic in pool:
            got = _score(topic, asked)
            if got > score:
                best, score = topic, got
        # A third of the words landing somewhere is enough to answer; below
        # that a guess would be worse than saying so.
        return best if score >= 0.34 else None

    read = ["Read your question: %d word%s carried any meaning"
            % (len(asked), "" if len(asked) == 1 else "s"),
            "Scored it against %d written answers" % len(pool)]

    best = best_of(pool)
    if best is not None:
        onward = suggestions(best, scope, seen)
        return {"key": best.key, "question": best.question, "found": True,
                "html": _html(best.answer),
                "trace": read + ["Closest was %r" % best.question,
                                 "Lined up %d question%s it leads to"
                                 % (len(onward), "" if len(onward) == 1 else "s")],
                "suggestions": onward}

    if scope != SCOPE_INSIDE:
        held = best_of(t for t in TOPICS if not t.outside)
        if held is not None:
            blocks = tuple(b.format(question=held.question) for b in INSIDE_ONLY)
            return {"key": "", "question": "", "found": False,
                    "html": _html(blocks),
                    "trace": read + ["Nothing out here fitted it",
                                     "It is %r, which is answered inside"
                                     % held.question,
                                     "Held the answer and said so"],
                    "suggestions": suggestions(None, scope, seen)}

    offered = suggestions(None, scope, seen)
    return {"key": "", "question": "", "found": False,
            "html": _html(UNKNOWN),
            "trace": read + ["Nothing scored well enough to answer with",
                             "Offered %d question%s I do know instead"
                             % (len(offered), "" if len(offered) == 1 else "s")],
            "suggestions": offered}
