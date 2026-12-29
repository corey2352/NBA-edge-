import requests
import streamlit as st

from core import check_leg, parse_games, parse_props
from slip import game_logs

MARKETS = {"PTS": "player_points", "REB": "player_rebounds", "AST": "player_assists",
           "PRA": "player_points_rebounds_assists", "PR": "player_points_rebounds",
           "PA": "player_points_assists", "RA": "player_rebounds_assists"}


@st.cache_data(ttl=900, show_spinner="Loading player lines")
def fetch_props(key, event_id, market):
    r = requests.get(
        f"https://api.the-odds-api.com/v4/sports/basketball_nba/events/{event_id}/odds",
        params={"apiKey": key, "regions": "us", "markets": market}, timeout=20)
    if not r.ok:
        raise RuntimeError(f"Odds provider returned {r.status_code}")
    return r.json()


def render(events, today):
    st.title("Players")
    games = {f"{e['away_team']} at {e['home_team']}": e["id"]
             for e in events if parse_games([e], today)}
    if not games:
        st.info("No games listed for today.")
        return
    game = st.selectbox("Game", list(games))
    stat = st.radio("Stat", list(MARKETS), horizontal=True)
    if not st.toggle("Load player lines (uses odds credits)"):
        return
    try:
        event = fetch_props(st.secrets["ODDS_API_KEY"], games[game], MARKETS[stat])
    except (requests.RequestException, RuntimeError):
        st.error("Couldn't load player lines. Check your odds usage, or try again shortly.")
        return
    lines = parse_props(event, MARKETS[stat])
    if not lines:
        st.info("No lines posted for this stat yet.")
        return
    has_stats = "BDL_API_KEY" in st.secrets
    if not has_stats:
        st.warning("Showing lines only. Add BDL_API_KEY in Secrets to get projections.")
    season = today.year if today.month >= 10 else today.year - 1
    rows, failed = [], False
    with st.spinner("Projecting players"):
        for player, line in lines.items():
            logs = None
            if has_stats and not failed:
                try:
                    logs = game_logs(player, season)
                except (requests.RequestException, ValueError, IndexError):
                    failed = True
            projection, chance, color, _ = check_leg(logs or [], stat, line, "over")
            rows.append((player, line, projection, chance, color))
    if failed:
        st.error("Player stats stopped loading. Check your stats plan, wait a minute and retry.")
    rows.sort(key=lambda r: -(r[2] - r[1]) if r[2] is not None else float("inf"))
    for player, line, projection, chance, color in rows:
        with st.container(border=True):
            st.markdown(f"**{player}**")
            if projection is None:
                st.write(f"Line {line} {stat}, no projection")
            else:
                st.markdown(f"Line {line}, projected **{projection} {stat}**, "
                            f":{color}[over hit estimate {chance}%]")
    st.caption("Past games only: no injury, matchup or blowout adjustment yet.")
