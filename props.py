import altair as alt
import requests
import streamlit as st

from core import STATS, check_leg, hit_rate, minutes, parse_games, parse_props, project
from slip import api, game_logs, plain
from data_edge import ProviderError

MARKETS = {"PTS": "player_points", "REB": "player_rebounds", "AST": "player_assists",
           "PRA": "player_points_rebounds_assists", "PR": "player_points_rebounds",
           "PA": "player_points_assists", "RA": "player_rebounds_assists"}


@st.cache_data(ttl=1800, show_spinner="Loading player lines")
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
    game = st.selectbox("Game", list(games), key="props_game_select")
    stat = st.radio("Stat", list(MARKETS), horizontal=True, key="props_market_radio")
    if not st.toggle("Load player lines (uses odds credits)", key="props_load_lines_toggle"):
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
    pick = st.selectbox("Tap a player", list(lines), index=None,
                        format_func=lambda p: f"{p}  |  {lines[p]} {stat}", key="props_player_select")
    if pick:
        detail(pick, lines[pick], stat, game, today)


@st.cache_data(ttl=86400)
def team_names():
    return {t["id"]: t["full_name"] for t in api("teams")}


@st.cache_data(ttl=900)
def injuries(team_id):
    return api("player_injuries", **{"team_ids[]": team_id, "per_page": 100})


def detail(player, posted, stat, game, today):
    if "BDL_API_KEY" not in st.secrets:
        st.warning("Add BDL_API_KEY in Secrets to see player stats.")
        return
    season = today.year if today.month >= 10 else today.year - 1
    try:
        current = game_logs(player, season)
        previous = game_logs(player, season - 1) if current else None
        names = team_names()
    except (requests.RequestException, ProviderError, ValueError, IndexError):
        st.error("Couldn't load stats. Check your stats plan, wait a minute and retry.")
        return
    played = [g for g in current or [] if minutes(g) > 0]
    if not played:
        st.info("No games found for this player this season.")
        return

    def value(g):
        return sum(g[k] for k in STATS[stat])

    line = st.number_input("Line", value=float(posted), step=1.0, key=f"props_line_{plain(player)}_{stat}")
    projection, chance, color, _ = check_leg(played, stat, line, "over")
    a, b = st.columns(2)
    a.metric("Model projection", f"{project(played, stat)[0]:.1f}",
             f"{project(played, stat)[0] - line:+.1f} vs line")
    b.metric("Expected minutes", f"{project(played, stat)[1]:.0f}")
    if chance is not None:
        st.markdown(f"### Over estimate :{color}[{chance}%]")

    team_id = played[0]["team"]["id"]
    mine = names.get(team_id, "").split()[-1:]
    opponent = next((t for t in game.split(" at ") if t.split()[-1:] != mine), "")
    nickname = plain(opponent).split()[-1:]

    def against(g):
        match = g["game"]
        other = match["visitor_team_id"] if match["home_team_id"] == g["team"]["id"] else match["home_team_id"]
        return plain(names.get(other, "")).split()[-1:] == nickname

    h2h = [g for g in played + (previous or []) if minutes(g) > 0 and against(g)]
    rows = []
    for label, games in (("Last 5", played[:5]), ("Last 10", played[:10]), ("Last 20", played[:20]),
                         ("Season", played), ("H2H, 2 seasons", h2h)):
        if games:
            values = [value(g) for g in games]
            rate = hit_rate(values, line)
            rows.append({"Span": label, "Games": len(values), "Over %": rate,
                         "Average": round(sum(values) / len(values), 1)})
    st.dataframe(rows, hide_index=True)

    chart = [{"date": g["game"]["date"][5:10], "value": value(g), "over": value(g) > line}
             for g in reversed(played[:10])]
    bars = alt.Chart(alt.Data(values=chart)).mark_bar().encode(
        x=alt.X("date:N", sort=None, title=None), y=alt.Y("value:Q", title=stat),
        color=alt.condition("datum.over", alt.value("#22c55e"), alt.value("#ef4444")))
    rule = alt.Chart(alt.Data(values=[{"line": line}])).mark_rule(strokeDash=[6, 4]).encode(y="line:Q")
    st.altair_chart(bars + rule, width="stretch")

    try:
        out = injuries(team_id)
        with st.expander(f"Team injury report ({len(out)})"):
            for i in out:
                st.write(f"{i['player']['first_name']} {i['player']['last_name']}: {i['status']}")
    except requests.RequestException:
        st.caption("Injury report unavailable.")
    st.caption("The projection uses minutes and per-minute production. It does not yet adjust "
               "for injuries, opponent or blowouts.")
