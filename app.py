import hmac
from datetime import datetime

import requests
import streamlit as st

import slip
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


if st.radio("Page", ["Today", "Slip checker"], horizontal=True) == "Slip checker":
    slip.render(datetime.now(CT).date())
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
        st.subheader(f"{g['away']} at {g['home']}")
        st.write(f"{g['start']:%I:%M %p} CT")
        a, b = st.columns(2)
        a.metric("Home spread", show(g["spread"], "+.1f"))
        b.metric("Total", show(g["total"]))
        a.metric("Away implied", show(g["away_implied"]))
        b.metric("Home implied", show(g["home_implied"]))
