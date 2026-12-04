"""Screens for the Annual Fee Recurring Engine.

Presentation only: every business decision is taken in the rfc package.
"""
from __future__ import annotations

from datetime import date

import streamlit as st

from rfc import schema as S
from rfc import store as store_mod
from rfc.calculator import calculate
from rfc.dateutils import format_date, parse_date
from rfc.engine import Decision, run_batch
from rfc.validation import replay

from .theme import header, pill

PILL_FOR = {
    Decision.FIRST_FEE: "ok",
    Decision.DUE: "ok",
    Decision.NOT_DUE: "skip",
    Decision.NOT_ACTIVATED: "skip",
    Decision.STOPPED: "fail",
    Decision.INVALID: "fail",
}


# --------------------------------------------------------------------------- helpers
def _store():
    return st.session_state.store


def _config():
    return st.session_state.config


def _frame(rows, columns):
    return store_mod.to_frame(rows, columns)


def _table(rows, columns, height=None):
    if not rows:
        st.info("No records yet.")
        return
    kwargs = {"hide_index": True}
    if height:
        kwargs["height"] = height
    try:
        st.dataframe(_frame(rows, columns), width="stretch", **kwargs)
    except TypeError:                     # older Streamlit
        st.dataframe(_frame(rows, columns), use_container_width=True, **kwargs)


def _download(rows, columns, label, filename):
    st.download_button(label, store_mod.rows_to_csv(rows, columns),
                       file_name=filename, mime="text/csv")


def _total_collected() -> float:
    total = 0.0
    for r in _store().deductions:
        raw = str(r.get(S.BANK_FEE, "")).replace(",", "").strip()
        if raw and str(r.get(S.FEE_STATUS, "")).strip().lower() == "success":
            try:
                total += float(raw)
            except ValueError:
                pass
    return total


def _earliest_actionable() -> date:
    """The date the engine would next do something, so the picker opens there."""
    candidates = []
    for row in _store().schedule:
        nxt = parse_date(row.get(S.NEXT_DUE))
        act = parse_date(row.get(S.ACTIVATION))
        candidates.append(nxt or act)
    candidates = [c for c in candidates if c]
    return min(candidates) if candidates else date.today()


def _currency() -> str:
    return _config().fee.currency


# --------------------------------------------------------------------------- dashboard
def dashboard():
    st.markdown(header("Dashboard", "Annual fee recurring engine for card holder fee schedules.",
                       "Overview"), unsafe_allow_html=True)
    s = _store()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Fee schedules", len(s.schedule))
    c2.metric("Deduction records", len(s.deductions))
    c3.metric(f"Collected ({_currency()})", f"{_total_collected():,.2f}")
    c4.metric("Next action", format_date(_earliest_actionable()) or "—")

    st.markdown("")
    left, right = st.columns(2)
    with left:
        st.markdown(
            '<div class="rfc-card"><h4>Card Holders Fee Schedule</h4>'
            '<p>Upload a CSV or Excel sheet of annual fee schedules, or work from the sample. '
            'Each row is one card holder\'s schedule for a fee type.</p></div>',
            unsafe_allow_html=True)
        st.markdown(
            '<div class="rfc-card"><h4>Recurring Fee Engine</h4>'
            '<p>Pick a processing date and run. The engine filters the schedule for records '
            'whose next due date has arrived, calculates, deducts through TMS and records it.</p></div>',
            unsafe_allow_html=True)
    with right:
        st.markdown(
            '<div class="rfc-card"><h4>Card Holder Fee Deduction</h4>'
            '<p>Collections that completed successfully. Populated automatically by the engine '
            'after each deduction, never typed in by hand.</p></div>',
            unsafe_allow_html=True)
        st.markdown(
            '<div class="rfc-card"><h4>Validation</h4>'
            '<p>Replays the scenario from the opening record and lines the result up against the '
            'deduction sheet supplied with the workbook, field by field.</p></div>',
            unsafe_allow_html=True)

    if s.schedule_notes:
        st.markdown("#### Scenario notes from the source sheet")
        for note in s.schedule_notes:
            st.markdown(f'<div class="rfc-note">{note}</div>', unsafe_allow_html=True)


# --------------------------------------------------------------------------- schedule
def schedule_view():
    st.markdown(header("Card Holders Fee Schedule",
                       "Annual fee schedules, one row per card holder and fee type.",
                       "Menu"), unsafe_allow_html=True)
    s = _store()

    with st.expander("Upload a schedule (CSV or Excel)", expanded=not s.schedule):
        uploaded = st.file_uploader("Schedule file", type=["csv", "xlsx", "xlsm"],
                                    label_visibility="collapsed")
        c1, c2, c3 = st.columns([1, 1, 2])
        if uploaded is not None and c1.button("Load this file", type="primary"):
            try:
                rows, notes = store_mod.load_any(uploaded.name, uploaded.getvalue(),
                                                 S.SCHEDULE_COLUMNS)
                if not rows:
                    st.error("No schedule rows found. Check the header row of the sheet.")
                else:
                    s.seed_schedule(rows, notes, uploaded.name)
                    st.success(f"Loaded {len(rows)} schedule rows from {uploaded.name}.")
                    st.rerun()
            except Exception as exc:
                st.error(f"Could not read that file: {exc}")
        if c2.button("Load sample data"):
            st.session_state.store = store_mod.DataStore.from_sample()
            st.rerun()
        c3.caption(f"Current source: **{s.source_name or 'none'}**")

    st.caption(f"{len(s.schedule)} schedule rows · {len(S.SCHEDULE_COLUMNS)} columns")
    _table(s.schedule, S.SCHEDULE_COLUMNS)

    c1, c2, _ = st.columns([1, 1, 2])
    with c1:
        _download(s.schedule, S.SCHEDULE_COLUMNS, "Download schedule CSV",
                  "card_holders_fee_schedule.csv")
    if c2.button("Reset to opening record",
                 help="Keep only the first record so the engine can replay the whole scenario."):
        s.first_cycle_only()
        st.rerun()

    if s.schedule_notes:
        with st.expander("Scenario notes carried in the sheet"):
            for note in s.schedule_notes:
                st.markdown(f'<div class="rfc-note">{note}</div>', unsafe_allow_html=True)


# --------------------------------------------------------------------------- deduction
def deduction_view():
    st.markdown(header("Card Holder Fee Deduction",
                       "Annual fees the engine has processed and deducted successfully.",
                       "Menu"), unsafe_allow_html=True)
    s = _store()

    c1, c2, c3 = st.columns(3)
    c1.metric("Records", len(s.deductions))
    c2.metric(f"Collected ({_currency()})", f"{_total_collected():,.2f}")
    success = sum(1 for r in s.deductions
                  if str(r.get(S.FEE_STATUS, "")).lower() == "success")
    c3.metric("Successful", f"{success} of {len(s.deductions)}")

    if not s.deductions:
        st.info("Nothing here yet. Run the recurring fee engine and successful deductions "
                "will appear automatically.")
    else:
        _table(s.deductions, S.DEDUCTION_COLUMNS)
        _download(s.deductions, S.DEDUCTION_COLUMNS, "Download deduction CSV",
                  "card_holder_fee_deduction.csv")

    if s.reference_deductions:
        with st.expander("Reference deduction sheet supplied with the workbook"):
            st.caption("Read-only. The Validation screen compares the engine against this.")
            _table(s.reference_deductions, S.DEDUCTION_COLUMNS)


# --------------------------------------------------------------------------- engine
def _render_trail(trail):
    for title, detail in trail:
        klass = "rfc-step" if detail else "rfc-step rfc-step-skip"
        body = f"<span>{detail}</span>" if detail else ""
        st.markdown(f'<div class="{klass}"><b>{title}</b>{body}</div>', unsafe_allow_html=True)


def engine_view():
    st.markdown(header("Recurring Fee Engine",
                       "Filter the schedule by next due date, calculate, deduct, record, advance.",
                       "Processing"), unsafe_allow_html=True)
    s, cfg = _store(), _config()

    if not s.schedule:
        st.warning("Load a fee schedule first.")
        return

    c1, c2, c3 = st.columns([1.2, 1, 1.4])
    with c1:
        processing_date = st.date_input(
            "Processing date (Current Date / Today)",
            value=st.session_state.get("proc_date", _earliest_actionable()),
            min_value=date(2000, 1, 1), max_value=date(2100, 12, 31), format="YYYY-MM-DD")
        st.session_state.proc_date = processing_date
    with c2:
        tms_ok = not st.checkbox("Simulate TMS failure", value=False,
                                 help="Deduction is declined, so the schedule is not advanced.")
    with c3:
        horizon = st.date_input(
            "Run-to date (scenario horizon)", value=_default_horizon(),
            min_value=date(2000, 1, 1), max_value=date(2100, 12, 31), format="YYYY-MM-DD",
            help="'Run whole scenario' keeps charging due cycles up to this date, then stops.")
        j1, j2 = st.columns(2)
        if j1.button("Next due date"):
            st.session_state.proc_date = _earliest_actionable()
            st.rerun()
        if j2.button("Run whole scenario", type="secondary"):
            count = _run_scenario(tms_ok, horizon)
            st.session_state.scenario_msg = (
                f"Scenario run to {format_date(horizon)}: {count} deduction(s) processed.")
            st.rerun()

    message = st.session_state.pop("scenario_msg", None)
    if message:
        st.success(message)

    _timeline_warning()

    run = st.button("Run engine for this date", type="primary")
    st.divider()

    preview = run_batch(s.schedule, processing_date, cfg, tms_ok)

    if run:
        s.schedule = preview.schedule
        s.deductions.extend(preview.new_records)
        s.history.append((processing_date, preview.charged, preview.skipped))
        st.success(f"{preview.charged} deduction(s) processed, {preview.skipped} skipped "
                   f"on {format_date(processing_date)}.")

    st.markdown(f"#### Records examined on {format_date(processing_date)}")
    for index, result in preview.results:
        ev = result.evaluation
        row = s.schedule[index] if index < len(s.schedule) else {}
        label = f"{row.get(S.CARD_HOLDER, '?')} · {row.get(S.PRODUCT, '')} · {row.get(S.FEE_TYPE, '')}"
        st.markdown(f"**{label}** &nbsp; {pill(ev.decision.value, PILL_FOR.get(ev.decision, 'note'))}",
                    unsafe_allow_html=True)
        if result.breakdown:
            b = result.breakdown
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Charged", f"{b.currency} {b.amount:,.2f}")
            m2.metric("Fee part", f"{b.fee_component:,.2f}")
            m3.metric("VAT part", f"{b.vat_component:,.2f}")
            m4.metric("Waived", f"{b.waived:,.2f}")
        for note in result.warnings:
            st.warning(note, icon=":material/report:")
        _render_trail(result.trail)
        st.markdown("")

    if s.history:
        with st.expander("Run history"):
            for when, charged, skipped in reversed(s.history):
                st.write(f"{format_date(when)} — {charged} charged, {skipped} skipped")


def _default_horizon() -> date:
    """Stop a scenario run at the last date the reference sheet covers."""
    dates = [parse_date(r.get(S.TODAY)) for r in _store().reference_deductions]
    dates = [d for d in dates if d]
    return max(dates) if dates else date.today()


def _run_scenario(tms_ok: bool, horizon: date) -> int:
    """Charge every cycle that falls due up to the horizon, then stop."""
    s, cfg = _store(), _config()
    charged_total = 0
    for _ in range(200):                      # hard stop against a runaway loop
        when = _earliest_actionable()
        if when > horizon:
            break
        batch = run_batch(s.schedule, when, cfg, tms_ok)
        if batch.charged == 0:
            break
        s.schedule = batch.schedule
        s.deductions.extend(batch.new_records)
        s.history.append((when, batch.charged, batch.skipped))
        charged_total += batch.charged
    return charged_total


def _timeline_warning() -> None:
    """The sample sheet is one card over time, not several cards."""
    seen: dict = {}
    for row in _store().schedule:
        key = (row.get(S.CARD_HOLDER, ""), row.get(S.FEE_TYPE, ""))
        seen[key] = seen.get(key, 0) + 1
    repeated = {k: n for k, n in seen.items() if n > 1}
    if not repeated:
        return
    holder, fee_type = next(iter(repeated))
    st.warning(
        f"The loaded sheet holds {repeated[(holder, fee_type)]} rows for **{holder} · {fee_type}** "
        "— successive snapshots of the same card, not separate cards. Running the engine as-is "
        "charges each snapshot once. Use **Reset to opening record** on the schedule screen to "
        "replay the timeline from the start.", icon=":material/warning:")
    if st.button("Reset to opening record now"):
        _store().first_cycle_only()
        st.rerun()


# --------------------------------------------------------------------------- configuration
def config_view():
    st.markdown(header("Configuration",
                       "The stores the calculation step reads: fee/charge, product, VAT and aging.",
                       "Setup"), unsafe_allow_html=True)
    cfg = _config()

    st.info("Defaults reproduce the sample workbook exactly: a Platinum annual fee of "
            "BDT 5,000.00, no VAT and no waiver.", icon=":material/info:")

    left, right = st.columns(2)

    with left:
        st.markdown("#### Fee / Charge Configuration")
        cfg.fee.annual_fee = st.number_input("Annual fee", value=float(cfg.fee.annual_fee),
                                             step=100.0, format="%.2f")
        cfg.fee.replacement_fee = st.number_input("Replacement / plastic card fee",
                                                  value=float(cfg.fee.replacement_fee),
                                                  step=10.0, format="%.2f")
        cfg.fee.currency = st.text_input("Currency", value=cfg.fee.currency)
        cfg.fee.vat_enabled = st.toggle("Apply VAT", value=cfg.fee.vat_enabled)
        if cfg.fee.vat_enabled:
            cfg.fee.vat_rate = st.slider("VAT rate", 0.0, 0.30, float(cfg.fee.vat_rate), 0.01)
            cfg.fee.vat_mode = st.radio(
                "VAT treatment", ["exclusive", "inclusive"],
                index=0 if cfg.fee.vat_mode == "exclusive" else 1, horizontal=True,
                help="Exclusive adds VAT on top of the fee. Inclusive means the configured "
                     "amount already contains VAT.")

    with right:
        st.markdown("#### Product Configuration")
        cfg.product.product = st.text_input("Product", value=cfg.product.product)
        cfg.product.card_validity_years = st.number_input(
            "Card validity (years)", value=int(cfg.product.card_validity_years), min_value=1, max_value=10)
        cfg.product.waiver_enabled = st.toggle("Apply waiver rule", value=cfg.product.waiver_enabled)
        if cfg.product.waiver_enabled:
            st.caption("Percentage of the fee the customer pays in each year of the card's life.")
            cols = st.columns(4)
            for i, year in enumerate(sorted(cfg.product.waiver_schedule)):
                cfg.product.waiver_schedule[year] = cols[i].number_input(
                    f"Year {year}", value=int(cfg.product.waiver_schedule[year]),
                    min_value=0, max_value=100, step=5, key=f"waiver_{year}")

        st.markdown("#### Aging System")
        cfg.aging.stop_on_status_enabled = st.toggle(
            "Stop the fee for non-active cards", value=cfg.aging.stop_on_status_enabled,
            help="Off by default: the sample workbook charges whenever the next due date has "
                 "arrived, including on rows whose status reads Terminated.")
        if cfg.aging.stop_on_status_enabled:
            st.caption("Stops on: " + ", ".join(cfg.aging.stop_statuses))

    st.divider()
    st.markdown("#### What a charge looks like with these settings")
    sample = calculate(cfg, date(2025, 3, 1), date(2025, 3, 15))
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Customer charge", f"{sample.currency} {sample.amount:,.2f}")
    m2.metric("Fee component", f"{sample.fee_component:,.2f}")
    m3.metric("VAT component", f"{sample.vat_component:,.2f}")
    m4.metric("Waived", f"{sample.waived:,.2f}")
    if sample.notes:
        st.caption(" · ".join(sample.notes))


# --------------------------------------------------------------------------- validation
def validation_view():
    st.markdown(header("Validation",
                       "Replay the scenario from the opening record and compare with the "
                       "deduction sheet supplied with the workbook.", "Checks"),
                unsafe_allow_html=True)
    s, cfg = _store(), _config()

    if not s.reference_deductions:
        st.warning("No reference deduction sheet is loaded, so there is nothing to compare against.")
        return

    report = replay(s.schedule, s.reference_deductions, cfg)
    c1, c2 = st.columns(2)
    c1.metric("Reference rows checked", report.total)
    c2.metric("Rows reproduced exactly", f"{report.passed} of {report.total}")

    if cfg.fee.vat_enabled or cfg.product.waiver_enabled:
        st.warning("VAT or the waiver rule is switched on, so the amounts will not match the "
                   "sample workbook. Turn both off on the Configuration screen to compare.")

    st.markdown("#### Row by row")
    for check in report.checks:
        when = format_date(check.processing_date)
        state = pill("Reproduced", "ok") if check.passed else pill("Differs", "fail")
        st.markdown(f"**{when}** &nbsp; {state}", unsafe_allow_html=True)
        if check.produced != check.expected_fee:
            st.error(f"Engine produced a charge: {check.produced}; "
                     f"the reference row has a fee: {check.expected_fee}.")
        if check.matches:
            st.caption(f"Matched: {', '.join(check.matches)}")
        for column, ref, got in check.differences:
            st.markdown(f"- **{column}** — reference `{ref or 'blank'}`, engine `{got or 'blank'}`")
        for column, ref, got in check.card_notes:
            st.caption(f"CMS field (not owned by the engine) · {column}: "
                       f"reference `{ref}`, engine carried `{got}`")
        st.markdown("")

    if report.open_questions:
        st.markdown("#### Open question for the business")
        for column, instances in report.open_questions:
            st.markdown(
                f'<div class="rfc-note"><b>{column}</b> — the sample fills this in for the early '
                f'cycles and leaves it blank for the last {len(instances)}. No rule in the workbook '
                f'explains when it stops, so the engine fills it in consistently '
                f'(charge date to the end of the anniversary month). Confirm the intended rule.'
                f'</div>', unsafe_allow_html=True)


# --------------------------------------------------------------------------- account
def account_view():
    from rfc import auth

    st.markdown(header("My Account",
                       "Your sign-in details for this installation.", "Account"),
                unsafe_allow_html=True)

    username = st.session_state.get("user", "")
    full_name = st.session_state.get("full_name", username)

    c1, c2 = st.columns(2)
    c1.metric("User name", username or "—")
    c2.metric("Registered accounts", auth.account_count())
    st.caption(f"Signed in as {full_name}.")

    st.divider()
    st.markdown("#### Change password")
    with st.form("change_password", border=True):
        current = st.text_input("Current password", type="password")
        a, b = st.columns(2)
        new = a.text_input("New password", type="password",
                           help=f"At least {auth.MIN_PASSWORD} characters.")
        confirm = b.text_input("Confirm new password", type="password")
        submitted = st.form_submit_button("Update password", type="primary")
    if submitted:
        result = auth.change_password(username, current, new, confirm)
        if result.ok:
            st.success(result.message)
        else:
            st.error(result.message)

    st.markdown('<div class="rfc-note">Accounts are stored in <code>data/users.json</code> as '
                'PBKDF2-SHA256 hashes with a per-account salt. That is fine for an internal '
                'tool, but a bank deployment should authenticate against the corporate '
                'directory instead of this file.</div>', unsafe_allow_html=True)
