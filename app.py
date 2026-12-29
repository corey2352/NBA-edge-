import hmac
from datetime import datetime

import requests
import streamlit as st

import props
import slip
import edge_ui
from core import CT, parse_games

st.set_page_config(page_title="NBA Edge AI", page_icon="🏀")

password = st.secrets.get("APP_PASSWORD")
if not password:
    st.error("Add APP_PASSWORD in the app's Secrets, then reload.")
    st.stop()
if not st.session_state.get("ok"):
    entry = st.text_input("Password", type="password")
    if entry and hmac.compare_digest(entry.encode(), password.encode()):
        st.session_state.ok = True
        st.rerun()
    if entry:
        st.error("That password didn't match.")
    st.stop()


@st.cache_data(ttl=900, show_spinner="Loading lines")
def fetch(key):
    r = requests.get(
        "https://api.the-odds-api.com/v4/sports/basketball_nba/odds",
        params={"apiKey": key, "regions": "us", "markets": "spreads,totals"},
        timeout=20,
    )
    if not r.ok:  # never echo the URL: it contains the key
        raise RuntimeError(f"Odds provider returned {r.status_code}")
    return r.json(), datetime.now(CT)


nav = ["Today", "Players", "Matchups", "Injuries", "Scenarios", "Results", "Settings", "Slip checker"]
if st.session_state.get("edge_nav") not in nav:
    st.session_state.edge_nav = "Today"
page = st.selectbox("Page", nav, key="edge_nav")
today = datetime.now(CT).date()
if page == "Slip checker":
    slip.render(today)
    st.stop()
if page == "Settings":
    st.title("Settings and data status")
    for key in ("ODDS_API_KEY", "BDL_API_KEY", "ANTHROPIC_API_KEY"):
        st.write(f"{key}: {'configured' if key in st.secrets else 'not configured'}")
    st.caption("Credentials are managed in Streamlit Secrets. Deployment not verified.")
    st.stop()
if page == "Results":
    st.title("Results")
    st.info("Persistent projection history and backtesting require durable storage and scheduled pregame snapshots. Not implemented yet.")
    st.stop()
try:
    events, fetched = fetch(st.secrets["ODDS_API_KEY"])
except (KeyError, requests.RequestException, RuntimeError) as exc:
    st.error(f"Couldn't load games: {exc}")
    st.stop()
if page != "Today":
    edge_ui.render(events, today, page)
    st.stop()
st.title("Today’s slate")
day = st.date_input("Date", datetime.now(CT).date())
search = st.text_input("Search team").lower()
try:
    events, fetched = fetch(st.secrets["ODDS_API_KEY"])
except KeyError:
    st.error("Add ODDS_API_KEY in the app's Secrets.")
    st.stop()
except (requests.RequestException, RuntimeError) as err:
    st.error(str(err) if isinstance(err, RuntimeError) else "Couldn't reach the odds provider. Try again.")
    st.stop()

st.caption(f"Fetched {fetched:%b %d, %I:%M %p} CT")
games = [g for g in parse_games(events, day) if search in f"{g['away']} {g['home']}".lower()]
if not games:
    st.info("No games with lines for this date. Past and far-off dates aren't listed.")


def show(value, fmt=".1f"):
    return "—" if value is None else format(value, fmt)


for g in games:
    with st.container(border=True):
        st.markdown(f"**{g['away']} at {g['home']}**")
        st.caption(f"{g['start']:%I:%M %p} CT")
        st.markdown(f"Home spread **{show(g['spread'], '+.1f')}**, total **{show(g['total'])}**")
        st.markdown(f"Implied: away **{show(g['away_implied'])}**, home **{show(g['home_implied'])}**")

st.divider()
edge_ui.render(events, today, "Today")
