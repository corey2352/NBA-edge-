"""NBA Edge Streamlit entry point with stable page navigation."""
import hmac
from datetime import datetime

import requests
import streamlit as st
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import edge_ui
import slip
from core import CT, parse_games, normalize_nba_game
from data_edge import games_for_date, ProviderError

st.set_page_config(
    page_title="NBA Edge AI",
    page_icon="🏀",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """<style>
    [data-testid="stSidebar"]{display:none}
    .block-container{max-width:900px;padding-bottom:7.6rem!important}
    .st-key-edge-mobile-nav{position:fixed;z-index:999;left:0;right:0;bottom:0;width:100%;padding:8px 10px calc(8px + env(safe-area-inset-bottom));background:rgba(6,12,23,.97);border-top:1px solid #243653;backdrop-filter:blur(14px)}
    .st-key-edge-mobile-nav [data-testid="stHorizontalBlock"]{
      max-width:900px;margin:0 auto;gap:5px;display:flex!important;flex-direction:row!important;
      flex-wrap:nowrap!important;align-items:stretch!important;width:100%!important
    }
    .st-key-edge-mobile-nav [data-testid="column"]{
      min-width:0!important;width:20%!important;flex:1 1 20%!important;
    }
    .st-key-edge-mobile-nav button{min-height:46px!important;height:46px!important;
      font-size:.68rem!important;line-height:1.05!important;padding:3px 1px!important;
      white-space:normal!important;border-radius:10px!important}
    .st-key-edge-mobile-nav [data-testid="stPopover"]{width:100%}
    [data-testid="stBottomBlockContainer"]{padding-bottom:env(safe-area-inset-bottom, 0px)}
    [data-testid="stAppDeployButton"],.stDeployButton{display:none!important}
    #MainMenu,footer{visibility:hidden!important}
    @media(max-width:430px){.block-container{padding-top:.65rem!important;padding-bottom:6.5rem!important}}
    </style>""",
    unsafe_allow_html=True,
)

# Authentication gate. Password is never printed or placed in a URL.
password = st.secrets.get("APP_PASSWORD")
if not password:
    st.error("Add APP_PASSWORD in Streamlit Secrets, then reload.")
    st.stop()
if not st.session_state.get("edge_authenticated", False):
    st.markdown("## 🏀 NBA EDGE AI")
    st.caption("SECURE PLAYER PROJECTION WORKSPACE")
    entry = st.text_input("APP PASSWORD", type="password", key="edge_password_entry")
    if entry and hmac.compare_digest(entry.encode(), str(password).encode()):
        st.session_state.edge_authenticated = True
        st.rerun()
    elif entry:
        st.error("That password didn't match.")
    st.stop()


@st.cache_data(ttl=900, show_spinner="Loading NBA games and market lines")
def fetch_odds(key: str):
    retry = Retry(
        total=2,
        connect=2,
        read=2,
        status=2,
        backoff_factor=0.4,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        respect_retry_after_header=True,
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    response = session.get(
        "https://api.the-odds-api.com/v4/sports/basketball_nba/odds",
        params={"apiKey": key, "regions": "us", "markets": "spreads,totals"},
        timeout=(5, 20),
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
page = st.session_state.edge_nav
today = datetime.now(CT).date()

if page == "Slip checker":
    st.markdown(edge_ui.CSS, unsafe_allow_html=True)
    slip.render(today)
elif page in ("Settings", "Results"):
    edge_ui.render([], today, page)
else:
    day = st.date_input("GAME DATE", value=today, key="edge_selected_date")
    odds_events = []
    odds_error = None
    fetched = None
    remaining = None
    try:
        odds_key = str(st.secrets.get("ODDS_API_KEY", "")).strip()
        if odds_key:
            odds_events, fetched, remaining = fetch_odds(odds_key)
            odds_events = [e for e in odds_events if any(g["start"].date() == day for g in parse_games([e], day))]
        else:
            odds_error = "ODDS_API_KEY is not configured; schedule can still load without sportsbook markets."
    except (requests.RequestException, RuntimeError, ValueError) as exc:
        odds_error = f"Sportsbook market data unavailable: {exc}"

    # Schedule is a separate feed: do not make the existence of a game depend on odds.
    schedule_events = []
    schedule_error = None
    try:
        schedule_rows = games_for_date(day.isoformat())
        schedule_events = [x for x in (normalize_nba_game(row) for row in schedule_rows) if x]
    except ProviderError as exc:
        schedule_error = str(exc)

    # Join odds onto the schedule by the exact home/away team pairing.
    odds_by_pair = {(e.get("home_team"), e.get("away_team")): e for e in odds_events}
    events = []
    for scheduled in schedule_events:
        market = odds_by_pair.get((scheduled["home_team"], scheduled["away_team"]))
        if market:
            scheduled = {**scheduled, **market, "schedule_source": "NBA.com schedule + The Odds API markets"}
        events.append(scheduled)
    # If NBA.com schedule is unavailable, retain odds-only games rather than showing an empty page.
    if not events:
        events = odds_events

    if fetched:
        st.caption(
            f"Odds refreshed {fetched:%b %d · %I:%M %p CT} · cached market data · "
            f"credits remaining: {remaining if remaining is not None else 'not supplied'}"
        )
    elif odds_error:
        st.caption(odds_error)
    if schedule_error:
        st.caption(f"Schedule fallback unavailable: {schedule_error}")
    edge_ui.render(events, day, page)

# Navigation is rendered exactly once per run in a fixed mobile-safe footer.
with st.container(key="edge-mobile-nav"):
    cols = st.columns(5)
    items = [("Today", "⌂"), ("Players", "♙"), ("Matchups", "◎"), ("Injuries", "+")]
    for col, (label, icon) in zip(cols[:4], items):
        with col:
            if st.button(f"{icon}\n{label}", key=f"edge_nav_{label.lower()}", use_container_width=True, type="primary" if page == label else "secondary"):
                st.session_state.edge_nav = label
                st.rerun()
    with cols[4]:
        with st.popover("••• More", use_container_width=True):
            for label in ("Scenarios", "Results", "Settings", "Slip checker"):
                if st.button(label, key=f"edge_nav_more_{label.lower().replace(' ', '_')}", use_container_width=True):
                    st.session_state.edge_nav = label
                    st.rerun()
