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
            "It collects the fees a card pays every year - the **annual fee**, and "
            "the fee for a new piece of plastic.",
            "You give it a list of card holders. You tell it what today is. It works "
            "out who owes something, takes it, and writes down exactly what it took.",
            "That is the whole job: the right card, the right amount, on the right "
            "day - with a record you can show someone afterwards.",
        ),
        suggests=("modules", "when-first", "privacy", "account"),
    ),
    Topic(
        key="modules",
        question="What can it do?",
        outside=True,
        terms="features screens modules capabilities functions parts sections menu",
        answer=(
            "Six screens, and each one does one thing:",
            "- **Card holders fee schedule** - load your list of cards.",
            "- **Recurring fee engine** - pick a date and run it.",
            "- **Card holder fee deduction** - every fee it took, written down.",
            "- **Graphical representation** - the same figures, drawn.",
            "- **Configuration** - the fee, the products, VAT, the waiver, the rules.",
            "- **Validation** - proof that the engine matches the bank's own workbook.",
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
            "On the day the card holder switches the card on. Not a day before.",
            "A card that is posted out and never activated pays **nothing**, however "
            "many years go by. That is the rule in Bangladesh: you cannot charge a "
            "non-transactional fee on a card nobody has used.",
            "After that first one, the fee comes round once a year - on the billing "
            "day, in the month the card was created in.",
        ),
        suggests=("how-fee", "status-public", "aging-public"),
    ),
    Topic(
        key="how-fee",
        question="How is a fee worked out?",
        outside=True,
        terms="amount calculation calculate how much price pricing waiver vat cost figure",
        answer=(
            "Three things decide the amount:",
            "- the **annual fee** set for that card's product,",
            "- the **waiver** - a discount in the card's early years,",
            "- **VAT**, if the bank has switched it on.",
            "All three are settings, not code. Each product can have its own fee and "
            "its own VAT treatment, or one flat fee can cover them all.",
        ),
        suggests=("when-first", "move-public", "credit-public"),
    ),
    Topic(
        key="status-public",
        question="Does a blocked or lost card still pay?",
        outside=True,
        terms="blocked block lost stolen suspended dormant terminated status still charged",
        answer=(
            "Yes - that is the default.",
            "The fee belongs to the **card holder**, not to the piece of plastic. So a "
            "card that is lost, damaged or temporarily blocked still pays when its "
            "month comes round.",
            "The bank can change that. There is a switch that holds the fee while a "
            "card is not active, and it is off unless somebody turns it on.",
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
            "Collections keeps two things on the card: a **score** and a "
            "**classification**.",
            "When either of them reaches the point the bank has set, the money cannot "
            "be collected and the card is finished. The system **cancels it by "
            "itself** and stops charging. No annual fee, and no charge for the "
            "blocking.",
            "If the card holder comes good again, the card does not simply switch back "
            "on. A new card has to be issued. It keeps the same anniversary, and the "
            "fee that was waiting is collected once it is activated.",
        ),
        suggests=("status-public", "when-first", "privacy"),
    ),
    Topic(
        key="move-public",
        question="What if the card holder changes product?",
        outside=True,
        terms="upgrade downgrade product move change switch refund unused months",
        answer=(
            "They get a new card, and the fee becomes the new product's.",
            "It all happens on one day, in this order: **the months they already paid "
            "for and will not use come back first**, and only then is the new "
            "product's year taken.",
            "Up or down makes no difference. Only the name changes.",
        ),
        suggests=("how-fee", "credit-public", "modules"),
    ),
    Topic(
        key="credit-public",
        question="What if the credit limit is used up?",
        outside=True,
        terms="credit limit outstanding available force post exceeded over negative",
        answer=(
            "The fee is charged anyway. That is the default.",
            "The balance goes past the limit, and the available credit shows as a "
            "minus - by exactly the amount the account is now over by.",
            "The bank can turn that off. Then the fee is simply declined, nothing is "
            "posted, and it comes round again on the next run.",
        ),
        suggests=("decline-public", "how-fee", "modules"),
    ),
    Topic(
        key="decline-public",
        question="What if a deduction is declined?",
        outside=True,
        terms="declined decline failed fail tms retry retried missed",
        answer=(
            "It is tried again. Nothing is lost.",
            "A decline leaves a record with **no amount** and a Failed status, and the "
            "due date does not move - so the next run picks it straight back up.",
            "When the money does move, the record keeps both days: the day it fell "
            "due, and the day it was actually taken.",
        ),
        suggests=("credit-public", "status-public", "what"),
    ),
    Topic(
        key="account",
        question="How do I get in?",
        outside=True,
        terms="login log in sign in signup register account password username credentials access",
        answer=(
            "Press **Create account** above the form. A name, a username, a password, "
            "and you are in.",
            "Your password is never stored as text - only as a scrambled version of "
            "it that cannot be turned back. You can change it under **My Account** "
            "once you are inside.",
            "If this copy is on a public address, the shared demo logins are switched "
            "off on purpose, so registering is the only way in.",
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
            "I am a guide, not an AI model. Every answer I have was written into this "
            "application by hand.",
            "So nothing you type here goes anywhere. There is no outside service to "
            "call, no key to leak, and no record of your question.",
            "Out here I only talk about **how the application works**. I will not "
            "discuss a card holder, a sheet, a record or an account - I am not given "
            "them.",
            "Sign in and the same guide sits in the corner of every screen, with the "
            "rules, the figures and how to test each one.",
        ),
        suggests=("what", "account", "built"),
    ),
    Topic(
        key="built",
        question="What is it built with?",
        outside=True,
        terms="built technology stack python flask language framework made code",
        answer=(
            "Python, with Flask serving the pages. No front-end framework, no build "
            "step.",
            "The fee working-out, the engine and the records sit in their own modules "
            "that know nothing about the web - so the same logic runs from a screen, "
            "a script or a test.",
            "It reads and writes both CSV and Excel, and runs on a laptop or on a "
            "server.",
        ),
        suggests=("what", "modules", "privacy"),
    ),

    # ----------------------------------------------------------- inside scope
    Topic(
        key="start",
        question="Where do I start?",
        terms="start begin first steps use getting started new here tour walkthrough",
        answer=(
            "Three screens, in this order:",
            "- **1. Card holders fee schedule** - press one of the nine scenario "
            "buttons, or upload your own file with **Upload file**.",
            "- **2. Recurring fee engine** - put in a date and press **Run engine for "
            "this date**. You will see what it took and why.",
            "- **3. Card holder fee deduction** - every fee that run collected.",
            "Gone too far? **Refresh** at the top of any screen undoes every run and "
            "clears every record. Your sheet stays.",
        ),
        suggests=("sheets", "engine-screen", "screens", "troubleshoot"),
    ),
    Topic(
        key="screens",
        question="What is on each screen?",
        terms="screens pages menu sidebar navigation sections",
        answer=(
            "- **Card holders fee schedule** - your cards, all 26 columns, plus notes "
            "telling you what the engine will do with each one.",
            "- **Recurring fee engine** - the run. A date, a decision for every card, "
            "and the steps behind each decision.",
            "- **Card holder fee deduction** - the 32-column record table, and the "
            "bank's own reference sheet beside it.",
            "- **Graphical representation** - how many records and how much money, by "
            "scenario and by fee type.",
            "- **Configuration** - every setting the calculation reads.",
            "- **Validation** - the engine replayed against the reference sheet.",
            "- **Appearance** and **My Account** - the look, and your password.",
        ),
        suggests=("engine-screen", "deduction-screen", "config-screen", "graphs-screen"),
    ),
    Topic(
        key="sheets",
        question="What sample sheets are there?",
        terms="sample sheets data sets datasets buttons sheet example which load scenario",
        answer=(
            "Nine, under **Scenario** on the schedule screen. Each one is a real case:",
            "- **Single card holder data** - the bank's own workbook: activation, a "
            "damaged card, a renewal, an upgrade, a downgrade, a block, a finished "
            "credit line.",
            "- **Report card lost** - the same holder, after a reported loss.",
            "- **Credit limit** - one row: no credit left, fee charged anyway.",
            "- **Hard block replacement** - the aging climbing until the system "
            "cancels the card, and the new card that brings it back.",
            "- **Card lost and dormant** - a loss nobody reported, and a dormant card.",
            "- **Fee start policy** - the two product rules side by side.",
            "- **Never activated** - a card nobody switched on, and what follows.",
            "- **Mixed 12 card holders** and **Multiple card holder data** - a full "
            "night's run.",
            "Hover any button to see what is on that sheet before you load it.",
        ),
        suggests=("upload", "engine-screen", "test-hardblock", "rule-never"),
    ),
    Topic(
        key="upload",
        question="Can I use my own file?",
        terms="upload file csv excel xlsx import own sheet download reset",
        answer=(
            "Yes. CSV, `.xlsx` or `.xlsm`. Choose the file and press **Upload file**.",
            "It reads the 26 schedule columns in the order your sheet has them. Extra "
            "columns are ignored, so a working file with more in it still loads.",
            "**Download CSV** takes the current sheet back out. **Reset to opening "
            "record** keeps only the first row, so you can replay a story from the "
            "beginning.",
        ),
        suggests=("columns", "sheets", "engine-screen"),
    ),
    Topic(
        key="engine-screen",
        question="How do I run the engine?",
        terms="run engine processing date scenario batch execute",
        answer=(
            "Put a date in **Processing date** and press **Run engine for this date**.",
            "Before you press it, the screen already shows what the run will take - "
            "which card, how much, and the total.",
            "**Run whole scenario** does the same thing over and over, date by date, "
            "up to the run-to date. A whole story in one press.",
            "Afterwards every card shows its decision and the steps behind it, "
            "including the ones it skipped and why it skipped them.",
            "If your sheet holds several snapshots of the same card, the screen warns "
            "you - press **Reset to opening record** first.",
        ),
        suggests=("deduction-screen", "troubleshoot", "rule-schedule", "refresh"),
    ),
    Topic(
        key="deduction-screen",
        question="Where are the deductions recorded?",
        terms="deduction record records table history collected receipt",
        answer=(
            "On **Card holder fee deduction**. Every successful deduction writes one "
            "row there, by itself. Nothing is typed twice.",
            "A row carries the amount, the VAT and the waiver behind it, the status "
            "the card was in, any money refunded on a product move, what was left of "
            "the credit limit, and the reason.",
            "The bank's own reference sheet sits below it - that is the sheet "
            "**Validation** compares against.",
        ),
        suggests=("columns", "validation-screen", "graphs-screen"),
    ),
    Topic(
        key="graphs-screen",
        question="What do the charts show?",
        terms="graph graphs chart charts drawn visual representation totals",
        answer=(
            "Three views, and every figure is read straight off the records. Nothing "
            "is estimated:",
            "- how many records belong to each scenario,",
            "- how much each scenario collected, split into the annual fee and the "
            "plastic card fee,",
            "- the whole collection split by fee type.",
            "Each chart has a table underneath it if you prefer the numbers.",
        ),
        suggests=("deduction-screen", "engine-screen", "screens"),
    ),
    Topic(
        key="config-screen",
        question="What can I change in Configuration?",
        terms="configuration config settings switches options setup change",
        answer=(
            "Everything the calculation reads:",
            "- **Fee/charge** - the annual fee, the plastic card fee, VAT.",
            "- **Product** - the waiver, how long a card lasts, where the fee starts "
            "and what a late activation collects.",
            "- **Product catalogue** - a separate price and VAT treatment per product.",
            "- **Card status** - whether a card's status holds its fee, and the three "
            "reasons a card goes on a temporary block.",
            "- **Aging** - the hard block: the score, the classifications, and whether "
            "it acts at all.",
            "- **Billing cycle day** - which day of the month the fee falls on.",
            "- **Force-post** - whether a fee goes through when the credit limit is "
            "finished, or is declined.",
            "Hover any line on that screen to read the whole of it.",
        ),
        suggests=("defaults", "waiver", "vat", "rule-hardblock"),
    ),
    Topic(
        key="defaults",
        question="What is it set to out of the box?",
        terms="default defaults shipped settings out of the box initial standard preset",
        answer=(
            "Straight out of the box:",
            "- Annual fee **BDT 5,000.00**, plastic card fee **BDT 150.00**.",
            "- **VAT off.** Switched on it is 15%, exclusive.",
            "- **Waiver on**: year 1 free, year 2 pays 20%, year 3 50%, year 4 the "
            "full amount.",
            "- **Per-product pricing off** - one fee covers every product.",
            "- **Force-post on** - a fee goes through even when the credit limit is "
            "finished.",
            "- **Hard block on**, at score **8**, for *Doubtful (D/F)* - the "
            "classification that score lands in. Tick *Bad / Loss* too if the bank "
            "wants it.",
            "- **A card's status holds its annual fee: off.** Status alone stops "
            "nothing.",
            "- A Platinum card runs **3 years**, the fee counts from the **issuance "
            "date**, and a late activation collects **every pending year**.",
            "- Three wrong PINs is the limit that blocks a card.",
            "Change any of it on **Configuration**.",
        ),
        suggests=("config-screen", "catalogue", "waiver", "rule-feestart"),
    ),
    Topic(
        key="validation-screen",
        question="What does Validation check?",
        terms="validation validate compare reference proof accuracy verify",
        answer=(
            "It replays the sample story from the first row and lines the result up "
            "with the bank's own deduction sheet, field by field.",
            "The replay pins the terms that sheet was recorded under - the flat fee, "
            "no VAT, no waiver - so turning any of those on for your own runs never "
            "breaks the comparison.",
        ),
        suggests=("validation-result", "deduction-screen", "sheets"),
    ),
    Topic(
        key="validation-result",
        question="Does it match the bank's sheet?",
        terms="result matches exactly pass passed fields differ difference mismatch",
        answer=(
            "Yes. **All seven rows, with nothing left open** on any field the engine "
            "is responsible for - the due dates, the cover, the amount, the refund "
            "and the status.",
            "Card status, expiry and activation date differ on later rows, and that is "
            "correct: those change through card events - a damaged card replaced, a "
            "renewal - not through the fee engine. Validation lists them separately "
            "for exactly that reason.",
        ),
        suggests=("validation-screen", "gaps", "columns"),
    ),
    Topic(
        key="refresh",
        question="What does Refresh do?",
        terms="refresh reset clear over undo clean button top bar",
        answer=(
            "It puts the screen back to clean: every run undone, every record "
            "cleared. The sheet you loaded stays where it is.",
            "**Reset to opening record** is the other one, on the schedule screen. "
            "That throws away all but the first row, so a story can be replayed from "
            "its beginning.",
        ),
        suggests=("engine-screen", "start", "sheets"),
    ),
    Topic(
        key="columns",
        question="What do the columns mean?",
        terms="columns fields schema 26 32 structure column mean",
        answer=(
            "The schedule has **26 columns** and the deduction table **32**.",
            "The ones people ask about:",
            "- **Next due date** - when the fee falls next. **Last due date** - the "
            "one just charged. **Last fee/charged date** - the day the money actually "
            "moved. They are not always the same day.",
            "- **Due date to onwards** - the stretch of time the next charge covers.",
            "- **First activation date** - the day this holder first switched *any* "
            "card on. Unlike activation date it never moves.",
            "- **Aging score** and **aging status** - what collections says. The "
            "status is one of **Unclassified**, Special Mention, Substandard, "
            "Doubtful (D/F) or Bad / Loss, and Unclassified is the one that lets a "
            "card live.",
            "- **Block/suspension reason** - why a card is off, while it is off.",
            "- **Total credit limit** and **purchase outstanding** - the credit line; "
            "the records add **available credit limit** for what was left afterwards.",
            "- **Cancellation date, reason and request channel** - the three facts "
            "written when a card is cancelled. The channel says whether the holder "
            "asked or the system did it.",
        ),
        suggests=("deduction-screen", "rule-hardblock", "rule-feestart"),
    ),
    Topic(
        key="rule-first",
        question="When is the very first fee taken?",
        terms="first fee activation date charged immediately rule one",
        answer=(
            "On the activation date.",
            "A card with no next due date yet is charged the day it is switched on - "
            "activated 15 March 2025, charged 15 March 2025, **BDT 5,000.00**, "
            "covering 15 March 2025 to 4 March 2026.",
            "After that the due date does the deciding: a card is charged when its "
            "next due date has arrived.",
            "Nothing at all is charged before activation, and a card nobody ever "
            "activates never pays.",
        ),
        suggests=("rule-schedule", "rule-never", "rule-replacement"),
    ),
    Topic(
        key="rule-schedule",
        question="How is the next due date worked out?",
        terms="next due date coverage anniversary period year moves",
        answer=(
            "It is the **billing cycle day**, in the card's **anniversary month**, the "
            "year after. Billing day 5 and a March anniversary gives 5 March, every "
            "year.",
            "The cover runs from the charge to the day before the next one: 15 March "
            "2025 to 4 March 2026.",
            "Once a deduction succeeds, three things move together: last due date "
            "takes the date just charged, last fee/charged date takes the day the "
            "money moved, and the next due date goes on a year.",
        ),
        suggests=("rule-billing", "rule-first", "rule-decline"),
    ),
    Topic(
        key="rule-replacement",
        question="Does a replacement card trigger a fee?",
        terms="replacement replaced renewal renewed damaged reissue new plastic trigger post",
        answer=(
            "No annual fee, no.",
            "The card already has a next due date, so activating a replacement or a "
            "renewed card charges nothing by itself - which is why nothing is taken on "
            "1 December 2026 in the sample story.",
            "It does not wait for the new card either. The fee belongs to the card "
            "holder and the original anniversary, not to the plastic in the post.",
            "The **plastic card fee** is a separate charge, and a replacement for a "
            "card that was activated does carry it.",
        ),
        suggests=("rule-never", "rule-first", "rule-hardblock"),
    ),
    Topic(
        key="rule-move",
        question="How is an upgrade or downgrade charged?",
        terms="upgrade downgrade product move refund unused months settles platinum signature "
              "direction",
        answer=(
            "On one day, in one order: **refund first, then charge**.",
            "The months of the old year the holder will not use come back, and then "
            "the new product's year is taken. It settles on the billing day of the new "
            "anniversary month.",
            "Platinum to Signature with three months unused: **BDT 1,250.00** comes "
            "back (5,000 / 12 x 3), then the Signature year goes out. The same move "
            "downwards - Signature to Platinum - gives **BDT 3,000.00** back "
            "(12,000 / 12 x 3) and then takes the Platinum year.",
            "Direction changes nothing but the name. The waiver does not start again "
            "either: a moved card is not a new card in its first year.",
        ),
        suggests=("catalogue", "rule-credit", "gaps"),
    ),
    Topic(
        key="rule-status",
        question="Does a card's status stop the fee?",
        terms="status suspended blocked temporary block lost terminated dormant pin fraud "
              "suspicious holds",
        answer=(
            "By default, no. Suspended, Dormant, Terminated, lost-marked - all of them "
            "still pay when their month comes round, and the bank's workbook records "
            "it that way.",
            "Three things put a card on a **temporary block**: the holder asks, the "
            "activity looks fraudulent, or the PIN is wrong more than three times. The "
            "status goes to Suspended, the reason is written on the card and travels "
            "onto the record, and lifting the block clears it. The fee is untouched "
            "throughout.",
            "If you want status to stop the fee, switch on **a card's status holds its "
            "annual fee** in Configuration. Then the due date stands still while the "
            "card is off, and every year that fell due meanwhile is collected together "
            "on the first run after it is back.",
        ),
        suggests=("rule-hardblock", "config-screen", "rule-cancel"),
    ),
    Topic(
        key="rule-never",
        question="What about a card nobody activated?",
        terms="never activated unused issued switched nothing charged case discontinue "
              "customer care",
        answer=(
            "It never owes anything. Not one anniversary collects a thing.",
            "The plastic card fee waits with it - issuing a card is a "
            "non-transactional fee too. The card can expire unused and be renewed on "
            "the same number, keep the anniversary it always had, and still owe "
            "nothing.",
            "Issued on a 1 March 2025 anniversary and never switched on: nothing on 5 "
            "March 2026, 2027 or 2028; the plastic expires unused; the renewal is not "
            "charged either.",
            "Then the three cases on that sheet: the bank's calls bring the holder in "
            "on 1 March 2029 and the billing day moves from 5 to 10; the holder rings "
            "Customer Care on 10 February 2028 to drop the card; the card is lost "
            "before it was ever activated, replaced on a new number, and the second "
            "card's activation is charged as the first card's fee.",
        ),
        suggests=("rule-cancel", "rule-billing", "rule-first"),
    ),
    Topic(
        key="rule-cancel",
        question="What happens when a card is cancelled?",
        terms="cancelled cancel discontinue closed stop charging cancellation reason channel",
        answer=(
            "That is the end of that card.",
            "The status goes to **Cancelled** and three facts are written on it: the "
            "date, the reason, and how the request came in.",
            "After that nothing is charged - no annual fee, and nothing for the "
            "cancelling itself - and the next due date stands exactly where it "
            "stopped. A card issued against it is not charged for either.",
            "The card *account* is a different matter and may well still be open.",
            "Putting the card back to **Active** clears the cancellation off the row.",
        ),
        suggests=("rule-hardblock", "rule-never", "rule-status"),
    ),
    Topic(
        key="rule-credit",
        question="What happens when the credit limit is finished?",
        terms="credit limit outstanding available force post negative over statement",
        answer=(
            "The fee goes through anyway, and the account goes over its limit.",
            "Limit 500,000, outstanding 500,000, nothing available. On the due date "
            "the **BDT 5,000.00** fee is posted regardless: the outstanding becomes "
            "**505,000.00** and the available credit limit reads **BDT -5,000.00** - "
            "which a statement shows as BDT CR 5,000.00.",
            "What reaches the account is the **net** for that night, so a product move "
            "pays its refund first and only the difference is posted.",
            "Turn **force-post** off in Configuration and it is declined instead: "
            "nothing posted, the due date unmoved, and it comes round again next run. "
            "The record tells you which of the two happened.",
            "A sheet with no credit limit on it is untouched by any of this.",
        ),
        suggests=("rule-decline", "rule-move", "config-screen"),
    ),
    Topic(
        key="rule-decline",
        question="What happens when TMS declines?",
        terms="declined decline failed tms retry no amount last charged date next run",
        answer=(
            "The record is written with **no amount** and a **Failed** status, and the "
            "due date does not move - so the next run takes it.",
            "That is why the two date columns exist. A fee that fell due 5 March 2027 "
            "and was taken the next morning reads **last due date 5 March 2027, last "
            "fee charged date 6 March 2027**.",
            "To see it for yourself, tick **Simulate TMS failure** on the engine "
            "screen before you run.",
        ),
        suggests=("rule-credit", "rule-hardblock", "troubleshoot"),
    ),
    Topic(
        key="rule-hardblock",
        question="What is the aging hard block?",
        terms="hard block aging ageing score eight doubtful bad loss cancelled code "
              "replacement plastic good collections held",
        answer=(
            "It is the engine stopping a card that collections has given up on.",
            "The card carries an **aging score** and an **aging status**. At score "
            "**8**, or in a classification the bank has named - **Doubtful (D/F)** "
            "out of the box - the money cannot be collected, so the system "
            "**cancels the card itself**, plastic card code **C**, and charging "
            "stops.",
            "It happens at collection time, so it lands on the first run on or after "
            "the due date. You get a record with **no amount**, the card reading "
            "Cancelled, and the due date standing exactly where it stopped. It is "
            "written **once**, not again every night.",
            "**Unclassified is the word that lifts the block** - the bank saying the "
            "holder is in order again - whatever the score says. But it does not "
            "bring "
            "the card back. A replacement card has to be issued; activating the old "
            "one will not do it.",
            "The new card keeps the **original anniversary**. On the day it is "
            "activated only the plastic card fee is taken. The annual fee that was "
            "waiting lands on the **billing cycle day of that month**: activated 1 "
            "June 2029, the **BDT 5,000.00** goes out on **5 June 2029**, covering 5 "
            "March 2029 to 4 March 2030.",
        ),
        suggests=("test-hardblock", "rule-cancel", "config-screen", "rule-status"),
    ),
    Topic(
        key="test-hardblock",
        question="How do I test the hard block?",
        terms="test hard block try drive steps walkthrough example replacement aging update "
              "prove",
        answer=(
            "Load **Hard block replacement** on the schedule screen, then follow "
            "these five steps:",
            "- **1.** Find the row whose aging reads score 8, *Doubtful (D/F)*. Those "
            "fields are live - change them yourself with **Update aging**.",
            "- **2.** Run the engine on **5 March 2029**. The card comes back "
            "Cancelled with no amount taken, and the due date has not moved.",
            "- **3.** Run it again on a later date. Nothing more happens - the "
            "cancellation is written once.",
            "- **4.** Set the aging status back to **Unclassified** and run again. "
            "Still nothing: that lifts the block, not the cancellation.",
            "- **5.** Take the row carrying the replacement card and run **1 June "
            "2029**: only the plastic card fee. Then run **5 June 2029**: the held "
            "**BDT 5,000.00**, covering 5 March 2029 to 4 March 2030.",
            "Hover the aging fields on the schedule screen as you change them and they "
            "tell you what the engine will make of the pair.",
        ),
        suggests=("rule-hardblock", "sheets", "engine-screen"),
    ),
    Topic(
        key="rule-billing",
        question="What is the billing cycle day?",
        terms="billing cycle day holder changes day month anniversary moved",
        answer=(
            "It is simply which day of the month the fee comes out on, and it is the "
            "card holder's to change.",
            "Changing it moves a fee already scheduled to the new day of the same "
            "month. The anniversary, the card's year, the waiver and the amount are "
            "all untouched.",
            "Activated 1 March 2029 with the day moved from 5 to 10: the fee is taken "
            "on the activation date, and the next one falls on **10 March 2030**.",
            "A year bought by an activation always runs a full year - the next due "
            "date is in the following year, never a few days later just because the "
            "billing day sits later in the month.",
        ),
        suggests=("rule-schedule", "rule-never", "config-screen"),
    ),
    Topic(
        key="rule-feestart",
        question="Where does the fee start counting from?",
        terms="fee start policy issuance pending missed years upcoming current only product "
              "accrues",
        answer=(
            "Two settings, and each product can have its own. Nothing is hardcoded to "
            "a product.",
            "**Where it starts** - from the *card issuance date*, so the fee builds up "
            "from the anniversary the card was created on whether or not anyone "
            "switched it on; or from the *first activation date*, so the years before "
            "that are never chargeable.",
            "**What it collects** - *all pending years* together, each priced on its "
            "own year; or the *upcoming year only*, leaving the quiet years behind.",
            "A card issued 20 March 2025 and activated 20 March 2028, at 5,000 a year: "
            "issuance + all pending takes **BDT 20,000.00** in one go. First "
            "activation + upcoming only takes **BDT 5,000.00**.",
            "Out of the box it is issuance + all pending. The anniversary never moves "
            "either way.",
        ),
        suggests=("waiver", "rule-replacement", "catalogue"),
    ),
    Topic(
        key="waiver",
        question="How does the waiver work?",
        terms="waiver discount free year percent schedule first years",
        answer=(
            "It is a discount on the card's early years, and it is **on** out of the "
            "box: **year 1 free, year 2 pays 20%, year 3 50%, year 4 the full "
            "amount**.",
            "On a BDT 5,000.00 fee that is 0.00 the first year and **BDT 1,000.00** "
            "the second.",
            "The year is counted from the card's anniversary. The discount comes off "
            "before VAT, so a waived year gives up its VAT too.",
            "A product move does not start the waiver again - the new product's first "
            "year is charged in full. With per-product pricing on, Gold and Classic "
            "carry no waiver at all.",
        ),
        suggests=("vat", "catalogue", "config-screen"),
    ),
    Topic(
        key="vat",
        question="How does VAT work?",
        terms="vat tax inclusive exclusive treatment gross",
        answer=(
            "It is **off** out of the box. Switched on it is **15%**, and there are "
            "two ways to treat it:",
            "- **Exclusive** adds it on top. A BDT 5,000.00 fee is charged as **BDT "
            "5,750.00**.",
            "- **Inclusive** takes it out of the fee already quoted. The charge stays "
            "**BDT 5,000.00** and the VAT is the part of it the bank owes.",
            "With per-product pricing on, each product carries its own treatment: "
            "**Platinum and Classic are inclusive, Titanium and Gold are exclusive, "
            "and Signature carries no VAT at all**.",
            "Validation always replays the reference sheet with VAT off, so switching "
            "it on never breaks that comparison.",
        ),
        suggests=("waiver", "catalogue", "validation-screen"),
    ),
    Topic(
        key="catalogue",
        question="What do the products cost?",
        terms="product catalogue pricing platinum signature titanium gold classic amount "
              "flat per",
        answer=(
            "With per-product pricing **off** - which is how it ships - there is one "
            "fee for everything: **BDT 5,000.00**.",
            "Switch the product catalogue on in Configuration and each product has its "
            "own:",
            "- **Platinum** 5,000 - 3 years - VAT inclusive - waiver on",
            "- **Signature** 12,000 - 5 years - no VAT - waiver on",
            "- **Titanium** 6,000 - 4 years - VAT exclusive - waiver on",
            "- **Gold** 3,000 - 3 years - VAT exclusive - no waiver",
            "- **Classic** 1,500 - 3 years - VAT inclusive - no waiver",
            "It matters most on a product move. With the catalogue off, a move refunds "
            "and charges the same flat fee - which is why the downgrade on the single "
            "card holder sheets shows 1,250 and 5,000 instead of the business's 3,000 "
            "and 5,000.",
        ),
        suggests=("rule-move", "waiver", "vat", "gaps"),
    ),
    Topic(
        key="gaps",
        question="What is not built yet?",
        terms="gaps missing limitations known unfinished rule needed assumed",
        answer=(
            "Five things, and each is waiting on a decision rather than on code:",
            "- **Later years after a product move** - whether a long-standing holder "
            "should keep the waiver year they had reached.",
            "- **Pricing a move with per-product pricing off** - one flat fee refunds "
            "and charges itself.",
            "- **Charging past the expiry date** - flagged as a warning, not blocked, "
            "because the workbook states no rule.",
            "- **Card status** - the two switches that hold a fee are off by default.",
            "- **How far a scenario runs** - a whole-scenario run stops at the run-to "
            "date, or it would charge anniversaries for ever.",
        ),
        suggests=("validation-result", "catalogue", "rule-status"),
    ),
    Topic(
        key="hosting",
        question="How do I put this on a server?",
        terms="host hosting deploy vercel render docker procfile server public url online "
              "production",
        answer=(
            "`run_web.bat` is the local way in, and nothing about that has changed.",
            "For the web, everything a host needs is in the project: a Vercel entry "
            "point and config, a `Procfile`, a `render.yaml` and a `Dockerfile`.",
            "**DEPLOY.md** is the step-by-step, including the one setting you must "
            "provide and what a serverless host does to a working state.",
            "One thing to know: on a serverless host a browser's loaded sheet survives "
            "while the same instance answers, but a fresh instance starts it back at "
            "the opening sample. Adding a key/value store removes that entirely.",
        ),
        suggests=("built", "start", "account-inside"),
    ),
    Topic(
        key="account-inside",
        question="How do I change my password?",
        terms="password change my account profile sign out logout",
        answer=(
            "**My Account**, in the menu under Tools. Your current password, then the "
            "new one twice.",
            "Passwords are only ever stored scrambled, and the file never holds a "
            "readable one.",
            "Sign out from the arrow beside your name at the top right.",
        ),
        suggests=("appearance", "hosting", "screens"),
    ),
    Topic(
        key="appearance",
        question="Can I change how it looks?",
        terms=("appearance look theme dark light colour color font ink text "
               "button shape style mascot background"),
        answer=(
            "**Appearance**, under Tools: the theme colour, the font, the colour the "
            "text is written in, the button shape and colour, and the page background. "
            "Your choice follows your account, so every screen wears it - the "
            "sign-in page too.",
            "Nothing you pick can make a page unreadable. A pale ink is darkened for "
            "the light theme and a dark one lifted for the dark theme, and a bright "
            "theme colour keeps its colour on a button but takes a darker version of "
            "itself for links. Two of the colours offered are the KONA WebView API "
            "Console's own, if you want the two tools to match.",
            "**Dark** and **Light** is the button at the top right. It follows your "
            "computer until you touch it.",
            "And me: I take a colour that stands clear of whichever theme colour you "
            "pick, so I never disappear into the page. You can **drag me anywhere** on "
            "the screen as well - I stay where you put me.",
        ),
        suggests=("account-inside", "screens", "refresh"),
    ),
    # ------------------------------------- reading what the screens print
    Topic(
        key="flow-steps",
        question="What do the steps under a record mean?",
        terms="steps trail flow filter calculate deduct record update proceed cms tms "
              "seven process",
        answer=(
            "They are the engine's seven steps, written out for that one card, so "
            "you can see where a decision was made:",
            "- **Filter data from CMS** - was this card due? The line beside it says "
            "why it was or was not.",
            "- **Annual Fee / Charge Calculation** - the amount, and where it came "
            "from.",
            "- **Check waiver - Yes / No** - whether a discount applied, and which "
            "year it was.",
            "- **Request TMS to deduct - Success / Failed** - the moment the money is "
            "asked for.",
            "- **Record fee collection history** - the row written into the deduction "
            "table, and the period it covers.",
            "- **Update CMS table** - the new next due date, last due date and last "
            "fee/charged date.",
            "- **Proceed to next record** - done with this card.",
            "A step in grey was skipped, and the line under it says what skipped it.",
        ),
        suggests=("record-figures", "decisions", "engine-screen", "howitworks-page"),
    ),
    Topic(
        key="record-figures",
        question="What do Charged, Fee part, VAT part and Waived mean?",
        terms="charged fee part vat part waived figures amount breakdown numbers",
        answer=(
            "They are the one amount, taken apart:",
            "- **Charged** - what actually left the account for this card.",
            "- **Fee part** - the annual fee inside that amount.",
            "- **VAT part** - the tax inside it. 0.00 while VAT is switched off.",
            "- **Waived** - what the discount took off before any of it was charged.",
            "Fee part plus VAT part is what was charged. Waived is not in the charge "
            "- it is what the card holder did not pay.",
        ),
        suggests=("waiver", "vat", "flow-steps", "credit-line"),
    ),
    Topic(
        key="credit-line",
        question="Explain the credit limit line on a record",
        terms="credit limit outstanding available posting balance against explain line "
              "arithmetic figures sum",
        answer=(
            "That line is the card account's credit line, before and after the fee "
            "was posted. It reads in three parts:",
            "- **What there was.** Total credit limit less purchase outstanding is "
            "the available credit limit. 1,000,000 less 180,000 leaves 820,000.",
            "- **What the posting did.** The fee is charged to the account like any "
            "other purchase, so it is added to the outstanding. 180,000 plus 10,750 "
            "is 190,750.",
            "- **What is left.** The limit less the new outstanding. 1,000,000 less "
            "190,750 leaves **809,250** available.",
            "The fee always goes on the account, never into a separate pot - that is "
            "why it moves the available credit at all.",
            "Where the fee does not fit, the same arithmetic simply goes past the "
            "limit: the available credit turns negative by the amount the account is "
            "over by, and a statement shows that as BDT CR.",
        ),
        suggests=("rule-credit", "record-figures", "config-screen"),
    ),
    Topic(
        key="run-preview",
        question="What is 'This run - to charge - total to deduct'?",
        terms="this run to charge skipped total deduct preview before pressing first "
              "record",
        answer=(
            "It is what the run will do, shown **before** you press it.",
            "- **This run** - the date you have set.",
            "- **n to charge** and **n skipped** - how many cards are due on that "
            "date, and how many are not.",
            "- **Total to deduct** - the money that will leave accounts if you run it.",
            "- **First record this run will take** - the first card in line, with its "
            "anniversary, its next due date, the card's year, the VAT treatment, the "
            "waiver and the amount.",
            "Nothing has happened yet at this point. Press **Run engine for this "
            "date** to make it happen.",
        ),
        suggests=("engine-screen", "calculating-on", "decisions"),
    ),
    Topic(
        key="calculating-on",
        question="What is the 'Calculating on' panel?",
        terms="calculating on data source records fee basis products vat rules panel "
              "header terms",
        answer=(
            "The terms this run will use, in one place, so there is no doubt what "
            "produced the figures:",
            "- **Data source** - the sheet that is loaded.",
            "- **Records** - how many rows are on it.",
            "- **Fee basis** - *Single configuration* when one fee covers every "
            "product, or *Per-product profiles* when the catalogue is on.",
            "- **Products · VAT · fee rules** - each product in play with its VAT "
            "treatment and where its fee starts.",
            "Change any of it on **Configuration**, and this panel changes with it.",
        ),
        suggests=("config-screen", "catalogue", "run-preview"),
    ),
    Topic(
        key="decisions",
        question="What do Due, Not due yet and No annual fee mean?",
        terms="due not yet no annual fee decision pill label skipped why badge",
        answer=(
            "They are the engine's verdict on a card for the date you ran:",
            "- **Due** - the next due date has arrived, so the fee goes out.",
            "- **Not due yet** - the date is still ahead; the card is left alone.",
            "- **No annual fee** - nothing is owed on this cycle at all. A card never "
            "activated, a cancelled card, a replacement whose period is already paid.",
            "Every one of them carries its reason on the first step, **Filter data "
            "from CMS**.",
        ),
        suggests=("troubleshoot", "flow-steps", "scenario-labels"),
    ),
    Topic(
        key="scenario-labels",
        question="What do the scenario labels mean?",
        terms="scenario label pill name first activation scheduled replaced renewal "
              "upgrade downgrade cancelled hard block temporary collection halted",
        answer=(
            "Every record is labelled with the business case it belongs to, read off "
            "what the engine did:",
            "- **First activation** - the first annual fee, on the activation date.",
            "- **Scheduled** - a routine year on the billing cycle day.",
            "- **Card Replaced** / **Lost card replaced** / **Renewal after expiry** - "
            "a new plastic; the annual fee is not charged again for a period already "
            "paid.",
            "- **Product upgrade** / **Product downgrade** / **Product change** - a "
            "move: the unused months come back, then the new product's year goes out.",
            "- **Temporary block** - the card is off for a while; the fee is "
            "untouched unless the bank's switch holds it.",
            "- **Hard block** - the aging went past what the bank allows, so the "
            "system cancelled the card.",
            "- **Card cancelled** - the holder asked to be done with the card.",
            "- **Collection halted** - the due date passed but the renewed card is "
            "not activated yet.",
            "- **No annual fee** - nothing was owed on this cycle.",
            "Hover any label to read what it means on that row.",
        ),
        suggests=("decisions", "deduction-screen", "graphs-screen"),
    ),
    Topic(
        key="simulate",
        question="What does 'Simulate TMS failure' do?",
        terms="simulate tms failure declined test tick checkbox decline force",
        answer=(
            "It makes the next run's deduction fail on purpose, so you can see what "
            "a decline looks like without waiting for a real one.",
            "The record is written with **no amount** and a **Failed** status, and "
            "the schedule is **not advanced** - the due date stays where it is.",
            "Untick it and run the next day: the engine picks the same fee straight "
            "back up, and the record then shows the day it fell due and the day the "
            "money moved as two different dates.",
        ),
        suggests=("rule-decline", "engine-screen", "troubleshoot"),
    ),
    Topic(
        key="validation-read",
        question="How do I read the Validation page?",
        terms="validation page read rows reproduced differs matched row by row report "
              "open questions",
        answer=(
            "Top line first: **reference rows checked** and **rows reproduced "
            "exactly**. Seven of seven means the engine reproduced the bank's own "
            "sheet.",
            "Then **row by row**, one panel per date:",
            "- **Reproduced** - every field the engine owns matched.",
            "- **Differs** - at least one did not, and the fields are listed with "
            "what the sheet says against what the engine produced.",
            "- **Matched** - the fields that did line up.",
            "Card status, expiry and activation date are reported separately and "
            "never counted as failures: they change through card events, not through "
            "the fee engine.",
            "The replay always uses the flat fee with no VAT and no waiver, because "
            "that is how the sheet was recorded.",
        ),
        suggests=("validation-result", "validation-screen", "gaps"),
    ),
    Topic(
        key="howitworks-page",
        question="What is on 'How the Engine Works'?",
        terms="how engine works page diagram flow chart chain explanation seven step "
              "picture",
        answer=(
            "The whole flow as a diagram: the seven steps end to end, with the fee "
            "calculation, the VAT treatment and the waiver drawn out beside them.",
            "It is the page to put in front of someone who has to sign the engine "
            "off, because it shows the order things happen in rather than the code "
            "that does them.",
        ),
        suggests=("flow-steps", "validation-screen", "screens"),
    ),
    Topic(
        key="notes-panel",
        question="What is 'What this sheet is carrying'?",
        terms="notes panel sheet carrying what engine will do each card press change "
              "fold",
        answer=(
            "The notes the schedule screen writes about the sheet you just loaded: "
            "what the engine will do with each card, and what to press to change it.",
            "A card waiting on its first fee, a card whose aging will stop it, a "
            "product move that is about to settle, a credit line that has run out - "
            "each gets a line, with a link straight to the engine on the date it "
            "happens.",
            "It opens by itself the first time a sheet is loaded, and folds away "
            "after that. The number beside the heading is how many notes there are.",
        ),
        suggests=("sheets", "start", "engine-screen"),
    ),
    Topic(
        key="plastic-fee",
        question="When is the plastic card fee charged?",
        terms="plastic card fee replacement fee new card issued issuance charge 150 "
              "reissue damaged lost renewal",
        answer=(
            "At **end of day on the day the card holder activates the new plastic**, "
            "and it is a charge of its own - nothing to do with the annual fee.",
            "It is **BDT 150.00** out of the box. With per-product pricing on each "
            "product has its own: Platinum 150, Signature 250, Titanium 200, Gold "
            "120, Classic 100.",
            "A replacement for a card that was activated carries it - damaged, lost "
            "or renewed. A card holder who has **never** activated anything does not "
            "pay it: issuing a card is a non-transactional fee too, so it waits with "
            "the annual fee.",
            "It is charged once per plastic. On the record it sits in its own column, "
            "**Replacement fee**, so the annual fee's amount and status are left "
            "alone.",
        ),
        suggests=("rule-replacement", "record-figures", "catalogue", "rule-never"),
    ),
    Topic(
        key="troubleshoot",
        question="Nothing was charged - why?",
        terms="nothing charged skipped record missing problem wrong empty zero",
        answer=(
            "Work down this list. The engine names the reason on every card it "
            "skipped, so you can check each one on the screen:",
            "- **The date.** A card is only charged once its next due date has "
            "arrived.",
            "- **Never activated.** A card nobody switched on pays nothing, ever.",
            "- **Cancelled.** By the holder, or by the system on a hard block. Either "
            "way that card is finished.",
            "- **A held fee.** After a hard block, the fee waits for the replacement's "
            "billing day - not for its activation.",
            "- **Already paid.** The due date moved on a year when the deduction "
            "succeeded, so the same run will not take it twice.",
            "- **A switch.** *A card's status holds its annual fee*, or the aging "
            "system, can hold a charge that would otherwise go out.",
            "Open the card on the engine screen and read its steps - the skipped ones "
            "say why they were skipped.",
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


# Phrases the application itself prints. Someone who copies a line off a
# record and asks what it means is not asking a question in their own words -
# they are handing back our words, so those are worth recognising outright.
CUES = {
    "rule-credit": ("available credit limit", "force-post", "force posted",
                    "over the limit", "purchase outstanding", "total credit limit",
                    "outstanding balance", "bdt cr"),
    "credit-line": ("posting the annual fee", "takes the outstanding balance",
                    "against a limit of"),
    "rule-decline": ("tms declined", "the deduction is declined", "no fee was taken"),
    "rule-hardblock": ("hard block", "aging score", "aging status", "doubtful (d/f)",
                       "bad / loss", "plastic card code c", "system initiated",
                       "classifications named", "held annual fee", "aging decision",
                       "name the aging system", "cancels the card"),
    "rule-move": ("upgraded from product", "product upgrade date", "refund/reversal",
                  "unused months", "refunded at end of day", "moving from",
                  "refunded first", "comes back first", "whichever way the move went",
                  "which way the move goes", "reverse the unused fee", "a twelfth",
                  "are unused", "a month of a full", "net bdt", "product move"),
    "rule-schedule": ("next due date", "due date to onwards", "last due date",
                      "last fee/charged date", "covering"),
    "rule-first": ("on card activation date", "first annual fee is triggered"),
    "rule-status": ("block/suspension reason", "temporary block", "suspected "
                    "suspicious", "incorrect pin", "card status:",
                    "still deducted on schedule", "whatever the status says",
                    "does not wait to be activated again", "halts the annual fee",
                    "collected together", "the card holder relationship",
                    "case 3 of a block", "suspended / lost marked", "is terminated",
                    "schedule rules", "deducted as configured",
                    "fee-triggering month"),
    "rule-cancel": ("cancellation date", "cancellation reason",
                    "cancellation request channel", "nothing is charged on the card"),
    "rule-never": ("never activated", "no activation date"),
    "rule-billing": ("billing cycle day", "day of the month"),
    "rule-feestart": ("fee calculation starts from", "pending fee collection policy",
                      "card issuance date", "first activation date",
                      "all pending", "upcoming year"),
    "vat": ("vat part", "vat treatment", "vat inclusive", "vat exclusive",
            "15% vat", "apply vat"),
    "columns": ("reason/remarks", "fee/charged status", "first activation date",
                "card replacement date", "anniversary/creation"),
    "flow-steps": ("filter data from cms", "annual fee / charge calculation",
                   "request tms to deduct", "record fee collection history",
                   "update cms table", "proceed to next record"),
    "record-figures": ("fee part", "vat part", "will be deducted", "charged bdt"),
    "run-preview": ("this run", "to charge", "total to deduct",
                    "first record this run will take", "records examined on"),
    "calculating-on": ("calculating on", "data source", "fee basis",
                       "per-product profiles", "single configuration",
                       "products · vat · fee rules"),
    "decisions": ("not due yet", "no annual fee", "already paid"),
    "simulate": ("simulate tms failure",),
    "validation-read": ("reference rows checked", "rows reproduced exactly",
                        "row by row", "reproduced", "differs"),
    "howitworks-page": ("how the engine works", "seven-step"),
    "notes-panel": ("what this sheet is carrying",),
    "scenario-labels": ("first activation", "card replaced", "renewal after expiry",
                        "product upgrade", "product downgrade", "lost card replaced",
                        "scheduled"),
    "engine-screen": ("run engine for this date", "run whole scenario",
                      "processing date", "run-to date", "scenario horizon"),
    "deduction-screen": ("card holder fee deduction", "deduction record",
                         "labelled with the scenario", "processed and deducted",
                         "nothing retyped"),
    "plastic-fee": ("plastic card fee", "replacement fee", "replacement card created",
                    "new plastic created", "falls due at end of day",
                    "deducted at end of day of the activation"),
    "validation-screen": ("replay the scenario", "deduction sheet supplied",
                          "opening record and compare"),
    "waiver": ("check waiver", "waiver schedule", "waived", "no waiver", "year 1",
               "year 2", "year 3", "year 4"),
    "sheets": ("hard block replacement", "card lost and dormant", "never activated",
               "fee start policy", "mixed 12", "single card holder"),
    "troubleshoot": ("skipped", "nothing was charged"),
    "refresh": ("reset to opening record", "refresh"),
    "upload": ("upload file", "download csv"),
    "config-screen": ("configuration", "force-post the fee",
                      "stores the calculation step reads", "with this on",
                      "with this off", "priced from the single", "apply vat"),
    "catalogue": ("per-product", "product catalogue", "product profile", "signature",
                  "titanium", "classic", "each product chooses"),
    "appearance": ("theme colour", "button shape"),
}

# Words that carry no question with them: an amount, a currency, a serial.
NOISE = frozenset(("bdt", "usd", "taka", "tk"))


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


def _carried(asked: list) -> int:
    """How many words in a question could have matched anything at all.

    A line copied off a record is mostly figures. Counting those against the
    fit would bury the handful of words that say what it is about.
    """
    real = [w for w in asked if not w.isdigit() and w not in NOISE]
    return max(len(real), 1)


def _cues_in(topic_key: str, blob: str) -> int:
    """How many of this topic's own phrases appear in what was typed."""
    return sum(1 for cue in CUES.get(topic_key, ()) if cue in blob)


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
    return hit / _carried(asked)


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

    blob = " ".join((text or "").lower().split())

    def best_of(pool):
        """The answer that fits best, by the application's own words first.

        Someone pasting a line off a record is handing back wording this
        application printed, so a phrase it recognises counts for far more
        than the scatter of ordinary words around it.
        """
        best, score, by_cue = None, 0.0, False
        for topic in pool:
            cues = _cues_in(topic.key, blob)
            share = _score(topic, asked)
            # A phrase of ours carries a question whose own words say little -
            # a line copied off a record. Where the words already fit well, it
            # only nudges: "how do I test the hard block" is a question about
            # testing, not a line about hard blocks.
            got = share + min(cues, 3) * (0.6 if share < 0.5 else 0.12)
            if got > score:
                best, score, by_cue = topic, got, cues > 0
        # One phrase of ours is enough to answer on. Failing that, a third of
        # the words landing somewhere; below that a guess would be worse than
        # saying so.
        return best if (by_cue or score >= 0.34) else None

    counted = _carried(asked)
    read = ["Read your question: %d word%s to go on%s"
            % (counted, "" if counted == 1 else "s",
               " (the figures in it carry no question)"
               if counted < len(asked) else ""),
            "Scored it against %d written answers" % len(pool)]

    best = best_of(pool)
    if best is not None:
        onward = suggestions(best, scope, seen)
        known = [cue for cue in CUES.get(best.key, ()) if cue in blob]
        read = read + (["Knew %r in it - that is this application's own wording"
                        % known[0]] if known else [])
        return {"key": best.key, "question": best.question, "found": True,
                "html": _html(best.answer),
                "trace": read + ["Closest was %r" % best.question,
                                 "Lined up %d question%s it leads to"
                                 % (len(onward), "" if len(onward) == 1 else "s")],
                "suggestions": onward}

    # A line of pure figures - an amount, a date - is one of the engine's own,
    # and what it is made of is a fair thing to ask about.
    if re.search(r"\b\d[\d,]*\.\d\d\b", blob) and "record-figures" in {
            t.key for t in pool}:
        money = BY_KEY["record-figures"]
        onward = suggestions(money, scope, seen)
        return {"key": money.key, "question": money.question, "found": True,
                "html": _html(money.answer),
                "trace": read + ["There is an amount in it and little else",
                                 "Took it for one of the figures the engine writes",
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
