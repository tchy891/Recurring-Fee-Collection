"""Annual Fee Recurring Engine — Streamlit front end.

Run with:  streamlit run app.py
"""
from __future__ import annotations

import os
import sys

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rfc import auth                          # noqa: E402
from rfc.config import default_config         # noqa: E402
from rfc.store import DataStore               # noqa: E402
from ui import views                          # noqa: E402
from ui.theme import CSS, header              # noqa: E402

MENU = {
    "Dashboard": views.dashboard,
    "Card Holders Fee Schedule": views.schedule_view,
    "Card Holder Fee Deduction": views.deduction_view,
    "Recurring Fee Engine": views.engine_view,
    "Configuration": views.config_view,
    "Validation": views.validation_view,
    "My Account": views.account_view,
}


def boot_state() -> None:
    auth.ensure_seed_accounts()
    st.session_state.setdefault("authenticated", False)
    st.session_state.setdefault("user", "")
    st.session_state.setdefault("full_name", "")
    if "store" not in st.session_state:
        st.session_state.store = DataStore.from_sample()
    if "config" not in st.session_state:
        st.session_state.config = default_config()


def _sign_in(result: auth.AuthResult) -> None:
    st.session_state.authenticated = True
    st.session_state.user = result.username
    st.session_state.full_name = result.full_name or result.username


def _sign_in_tab() -> None:
    with st.form("sign_in", border=True):
        user = st.text_input("User name", key="in_user")
        pwd = st.text_input("Password", type="password", key="in_pwd")
        submitted = st.form_submit_button("Sign in", type="primary")
    if submitted:
        result = auth.authenticate(user, pwd)
        if result.ok:
            _sign_in(result)
            st.rerun()
        else:
            st.error(result.message)


def _sign_up_tab() -> None:
    with st.form("sign_up", border=True):
        full_name = st.text_input("Full name", placeholder="Badrun Nahar", key="up_name")
        user = st.text_input("User name", placeholder="3-32 characters", key="up_user")
        c1, c2 = st.columns(2)
        pwd = c1.text_input("Password", type="password", key="up_pwd",
                            help=f"At least {auth.MIN_PASSWORD} characters.")
        confirm = c2.text_input("Confirm password", type="password", key="up_confirm")
        agreed = st.checkbox("This is an internal tool and I will not load live card data into it.",
                             key="up_agree")
        submitted = st.form_submit_button("Create account", type="primary")

    if submitted:
        if not agreed:
            st.error("Please confirm the note above before creating an account.")
            return
        result = auth.create_account(user, full_name, pwd, confirm)
        if result.ok:
            _sign_in(result)
            st.success(f"Welcome, {result.full_name}. Your account is ready.")
            st.rerun()
        else:
            st.error(result.message)


def login_screen() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    public = auth.is_public_mode()
    _, mid, _ = st.columns([1, 2.4, 1])
    with mid:
        st.markdown('<div class="rfc-login-head">' + header("Annual Fee Recurring Engine",
                           "Manage card holder fee schedules and recurring deductions.",
                           "Recurring Fee Collection") + '</div>', unsafe_allow_html=True)

        if public:
            st.warning("This instance is reachable on a public URL. Shared demo logins are "
                       "switched off — create your own account.", icon=":material/public:")
            stale = auth.seeded_accounts()
            if stale:
                st.error("These accounts still use the shipped demo password and can be "
                         "signed into by anyone with the link: **" + ", ".join(stale) +
                         "**. Change them under My Account, or delete `data/users.json` "
                         "and register again.", icon=":material/lock_open:")

        tabs = st.tabs(["Sign in", "Create account"])
        with tabs[0]:
            _sign_in_tab()
            if not public:
                st.caption("Demo accounts — **admin / rfc@2025** or **operator / fee@2025**")
            elif auth.account_count() == 0:
                st.info("No accounts yet. Open **Create account** to register the first one.")
        with tabs[1]:
            _sign_up_tab()

        st.caption(f"{auth.account_count()} account(s) registered on this installation."
                   + ("  ·  Live mode" if public else "  ·  Local mode"))


def shell() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    store = st.session_state.store

    with st.sidebar:
        st.markdown('<div class="rfc-eyebrow">Recurring Fee Collection</div>'
                    '<p style="font-size:1.1rem;font-weight:700;margin:0 0 1rem;">'
                    'Annual Fee Engine</p>', unsafe_allow_html=True)
        choice = st.radio("Menu", list(MENU), label_visibility="collapsed")
        st.divider()
        st.caption(f"Signed in as **{st.session_state.full_name or st.session_state.user}**")
        st.caption(f"Schedules: {len(store.schedule)} · Deductions: {len(store.deductions)}")
        if st.button("Sign out"):
            st.session_state.authenticated = False
            st.session_state.user = ""
            st.session_state.full_name = ""
            st.rerun()

    MENU[choice]()


def main() -> None:
    st.set_page_config(page_title="Annual Fee Recurring Engine",
                       page_icon=":material/credit_card:", layout="wide")
    boot_state()
    if st.session_state.authenticated:
        shell()
    else:
        login_screen()


if __name__ == "__main__":
    main()
