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

st.set_page_config(
    page_title="NBA Edge AI",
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
    st.markdown("## 🏀 NBA EDGE AI")
    st.caption("SECURE PLAYER PROJECTION WORKSPACE")
    with st.form("edge_login_form", clear_on_submit=False):
        entry = st.text_input("APP PASSWORD", type="password", key="edge_password_entry")
        submitted = st.form_submit_button("Unlock NBA Edge", use_container_width=True)
    if submitted:
        supplied_password = str(entry or "").strip()
        if hmac.compare_digest(supplied_password.encode("utf-8"), configured_password.encode("utf-8")):
            st.session_state.edge_authenticated = True
            st.rerun()
        else:
            st.error("That password didn't match. Check the APP_PASSWORD value in Streamlit Secrets.")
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


NAV = ["Today", "Players", "Matchups", "Injuries", "Scenarios", "Results", "Settings", "Slip checker"]
if st.session_state.get("edge_nav") not in NAV:
    st.session_state.edge_nav = "Today"
# Streamlit's native sidebar toggle is the actual top-left hamburger control.
# The sidebar starts collapsed and its radio navigation works on touch and desktop.
with st.sidebar:
    st.markdown("## 🏀 NBA EDGE AI")
    st.caption("NAVIGATION")
    selected_page = st.radio("APPLICATION SECTIONS", NAV,
        index=NAV.index(st.session_state.edge_nav), key="edge_sidebar_nav", label_visibility="collapsed")
    if selected_page != st.session_state.edge_nav:
        st.session_state.edge_nav = selected_page
        st.rerun()
    st.divider()
    st.caption("NBA EDGE · DATA WORKSPACE")
page = st.session_state.edge_nav
today = datetime.now(CT).date()

if page == "Slip checker":
    st.markdown(edge_ui.CSS, unsafe_allow_html=True)
    slip.render(today)
elif page in ("Settings", "Results"):
    edge_ui.render([], today, page)
else:
    day = st.date_input("GAME DATE", value=today, key="edge_selected_date")
    # Never call an external schedule provider during the first authenticated
    # page render. The app shell and navigation must load independently.
    schedule_key = f"edge_schedule_{day.isoformat()}"
    if schedule_key not in st.session_state:
        st.session_state[schedule_key] = None

    schedule_events = st.session_state[schedule_key]
    if schedule_events is None:
        st.info("NBA schedule has not been loaded yet. The app is ready; load games when you need them.")
        if st.button("Load NBA schedule", key="edge_load_schedule", use_container_width=True):
            try:
                with st.spinner("Loading NBA schedule..."):
                    try:
                        odds_key = str(st.secrets.get("ODDS_API_KEY", "") or os.getenv("ODDS_API_KEY", "")).strip()
                    except Exception:
                        odds_key = str(os.getenv("ODDS_API_KEY", "")).strip()
                    schedule_rows = games_for_date(day.isoformat(), odds_key)
                    schedule_events = [
                        x for x in (normalize_nba_game(row) for row in schedule_rows) if x
                    ]
                st.session_state[schedule_key] = schedule_events
                st.rerun()
            except ProviderError as exc:
                st.error(f"NBA schedule unavailable: {exc}")
                st.caption("Open Settings → Provider status & diagnostics to see each provider response separately. The error above now includes ESPN, The Odds API (if configured), and NBA.com outcomes.")
            except Exception as exc:
                # Keep the exception class visible, but include a bounded message
                # so an unexpected provider/schema error is actionable in Cloud logs.
                detail = str(exc).strip()[:240] or "No additional error details."
                st.error(f"NBA schedule could not be loaded ({type(exc).__name__}): {detail}")
        schedule_events = []
    else:
        st.caption(f"Schedule loaded for {day.isoformat()}.")
        if st.button("Refresh NBA schedule", key="edge_refresh_schedule", use_container_width=True):
            clear_provider_cache()
            st.session_state[schedule_key] = None
            st.rerun()
        if not schedule_events:
            st.info("No NBA games were returned for this date.")

    # Optional sportsbook odds are intentionally not fetched automatically.
    edge_ui.render(schedule_events or [], day, page)

