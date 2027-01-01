"""NBA Edge Streamlit entry point with stable page navigation."""
import hmac
import os
from datetime import datetime

import requests
import streamlit as st
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import edge_ui
import slip
from core import CT, parse_games, normalize_nba_game
from data_edge import games_for_date, clear_provider_cache, ProviderError

VERSION = "v91"
st._config.set_option("theme.base", "dark")
st._config.set_option("theme.primaryColor", "#7c5cff")
st._config.set_option("theme.backgroundColor", "#050b18")
st._config.set_option("theme.secondaryBackgroundColor", "#0f1a30")
st._config.set_option("theme.textColor", "#f8fafc")

st.set_page_config(
    page_title="Corey’s Picks",
    page_icon="🏀",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """<style>
    .block-container{max-width:900px;padding-bottom:2rem!important}
    [data-testid="stSidebar"]{background:#091426;border-right:1px solid #243653}
    [data-testid="stSidebar"] button{min-height:46px;border-radius:10px;text-align:left}
    [data-testid="stAppDeployButton"],.stDeployButton{display:none!important}
    #MainMenu,footer{visibility:hidden!important}
    @media(max-width:430px){.block-container{padding-top:.65rem!important;padding-left:.65rem!important;padding-right:.65rem!important}}
    </style>""",
    unsafe_allow_html=True,
)

if VERSION != getattr(edge_ui, "VERSION", None) or VERSION != getattr(edge_ui.player, "VERSION", None):
    st.error("Some files on GitHub are old copies. Upload every file from the newest ZIP, then reboot.")
    st.stop()

st.markdown(edge_ui.CSS, unsafe_allow_html=True)
# Authentication gate. Password is never printed or placed in a URL.
# Use a form so the app only checks the password after an explicit submit.
# Trim accidental whitespace from the Streamlit secret/input, which commonly
# happens when copying credentials on mobile.
try:
    configured_password = str(st.secrets.get("APP_PASSWORD", "") or os.getenv("APP_PASSWORD", "")).strip()
except Exception:
    configured_password = ""

if not configured_password:
    st.error("APP_PASSWORD is missing from Streamlit Cloud → App settings → Secrets.")
    st.info('Add a line such as APP_PASSWORD = "your-password" and save, then reboot the app.')
    st.stop()

if not st.session_state.get("edge_authenticated", False):
    st.markdown(edge_ui.LOGIN, unsafe_allow_html=True)
    with st.form("edge_login_form", clear_on_submit=False):
        entry = st.text_input("Password", type="password", key="edge_password_entry", placeholder="Enter your password")
        submitted = st.form_submit_button("Unlock Corey’s Picks", type="primary", width="stretch")
    if submitted:
        supplied_password = str(entry or "").strip()
        if hmac.compare_digest(supplied_password.encode("utf-8"), configured_password.encode("utf-8")):
            st.session_state.edge_authenticated = True
            st.rerun()
        else:
            st.error("That password didn't match. Check the APP_PASSWORD value in Streamlit Secrets.")
    st.markdown('<div class="login-foot">🔒 Private app · Only people with the password can get in</div>', unsafe_allow_html=True)
    st.stop()


@st.cache_data(ttl=900, show_spinner="Loading NBA games and market lines")
def fetch_odds(key: str):
    retry = Retry(
        total=0,
        connect=0,
        read=0,
        status=0,
        backoff_factor=0.3,
        status_forcelist=(500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        respect_retry_after_header=True,
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    response = session.get(
        "https://api.the-odds-api.com/v4/sports/basketball_nba/odds",
        params={"apiKey": key, "regions": "us", "markets": "spreads,totals"},
        timeout=(2, 5),
    )
    if response.status_code == 401:
        raise RuntimeError("The Odds API rejected the configured key (HTTP 401). Check ODDS_API_KEY in Streamlit Secrets.")
    if response.status_code == 429:
        raise RuntimeError("The Odds API rate limit or request allowance was reached (HTTP 429).")
    if response.status_code >= 500:
        raise RuntimeError(f"The Odds API is temporarily unavailable (HTTP {response.status_code}).")
    if not response.ok:
        raise RuntimeError(f"The Odds API returned HTTP {response.status_code}.")
    payload = response.json()
    if not isinstance(payload, list):
        raise RuntimeError("The Odds API returned an unexpected response format.")
    return payload, datetime.now(CT), response.headers.get("x-requests-remaining")


NAV = {"Today": "home", "Players": "groups", "Check list": "checklist", "Best spots": "target", "Favorites": "star", "Matchups": "swords", "Injuries": "medical_services",
       "Scenarios": "tune", "Results": "monitoring", "Settings": "settings", "Slip checker": "receipt_long"}
if st.session_state.get("edge_nav") not in NAV:
    st.session_state.edge_nav = "Today"
page = st.session_state.edge_nav
with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center", key="topbar"):
    st.markdown('<div class="brand"><div class="ball"></div><div><b>COREY’S <span>PICKS</span></b><br>'
                f'<small>{page} · {VERSION}</small></div></div>', unsafe_allow_html=True, width="content")
    with st.container(key=f"nav_{page}_{st.session_state.get('edge_nav_n', 0)}", width="content"):  # new key closes the menu
        with st.popover("☰"):
            for name, icon in NAV.items():
                if st.button(name, key=f"menu_{name}", icon=f":material/{icon}:", width="stretch",
                             type="primary" if name == page else "secondary"):
                    st.session_state.edge_nav = name
                    if name == "Today":
                        st.session_state.edge_open_game = False
                    st.session_state.edge_nav_n = st.session_state.get("edge_nav_n", 0) + 1
                    st.rerun()
            if st.button("Lock app", key="menu_lock", icon=":material/lock:", width="stretch"):
                st.session_state.edge_authenticated = False
                st.rerun()
today = datetime.now(CT).date()

if page == "Slip checker":
    st.markdown(edge_ui.CSS, unsafe_allow_html=True)
    slip.render(today)
elif page == "Results":
    edge_ui.results(today)
elif page == "Settings":
    edge_ui.render([], today, page)
else:
    day = st.date_input("GAME DATE", value=today, key="edge_selected_date")
    # Never call an external schedule provider during the first authenticated
    # page render. The app shell and navigation must load independently.
    schedule_key = f"edge_schedule_{day.isoformat()}"
    if schedule_key not in st.session_state:
        st.session_state[schedule_key] = None

    schedule_events = None
    if st.session_state[schedule_key] is None:
        st.info("NBA schedule has not been loaded yet. The app is ready; load games when you need them.")
        if st.button("Load NBA schedule", key="edge_load_schedule", width="stretch"):
            st.session_state[schedule_key] = True
            st.rerun()
    else:
        try:
            with st.spinner("Loading NBA schedule..."):
                schedule_rows = games_for_date(day.isoformat())
            schedule_events = [x for x in (normalize_nba_game(row) for row in schedule_rows) if x]
            if not schedule_events:
                st.info("The Odds API lists no NBA games for this date. It only lists upcoming and live games. To grade finished games, open ☰ → Results.")
        except ProviderError as exc:
            st.error(f"NBA schedule unavailable. {exc}")

    # Optional sportsbook odds are intentionally not fetched automatically.
    if schedule_events is not None or st.session_state[schedule_key] is None:
        edge_ui.render(schedule_events or [], day, page)
    if st.session_state[schedule_key] and st.button("Refresh games, injuries and stats", key="edge_refresh_schedule", width="stretch"):
        clear_provider_cache()
        st.rerun()

