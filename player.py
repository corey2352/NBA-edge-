"""Hit rates with a line selector, shot zones and the matchup verdict."""
from datetime import date
import altair as alt
import streamlit as st
import cards
import shots
from core import STATS, minutes
from data_edge import ProviderError, league_defense, logs


def value(g, stat):
    return minutes(g) if stat == "MIN" else sum(g[k] for k in STATS[stat])


def with_rest(games):
    """Attach days of rest (days between games minus one); games are newest first."""
    out = []
    for g, before in zip(games, games[1:] + [None]):
        gap = None if before is None else (date.fromisoformat(g["game"]["date"]) - date.fromisoformat(before["game"]["date"])).days - 1
        out.append({**g, "rest": gap})
    return out


def verdict(projection, line, defense_rank, zone_rank):
    """Rank 1 is toughest, 30 weakest."""
    ranks = [x for x in (defense_rank, zone_rank) if x is not None]
    if projection <= line:
        return "red", "Not an over: projection is at or under the line"
    if not ranks:
        return "orange", "Projected over, matchup not loaded"
    if min(ranks) <= 10:
        return "red", "Avoid the over: tough defense or tough primary zone"
    if min(ranks) >= 16:
        return "green", "Good over: projected over against a softer defense"
    return "orange", "Projected over, average matchup"


def render(r, season, opponent, names):
    p, pid = r["player"], r["player"]["id"]
    current = with_rest([g for g in r["base"]["splits"]["Season"] if minutes(g) > 0])
    previous = with_rest([g for g in logs((pid,), season - 1).get(pid, []) if minutes(g) > 0]) if st.toggle(
        "Include last season in H2H", key="edge_prev") else []
    stat = st.segmented_control("Stat", ["MIN", *STATS], default="PTS", key="edge_stat") or "PTS"
    projected = r["minutes"] if stat == "MIN" else r["stats"][stat]
    line = st.number_input("Line", value=int(projected) + .5, step=1.0, key=f"edge_line_{pid}_{stat}")
    venue = st.segmented_control("Venue", ["All", "Home", "Away"], default="All", key="edge_venue") or "All"
    rest = st.segmented_control("Days of rest", ["Any", "0", "1", "2+"], default="Any", key="edge_rest") or "Any"

    def keep(g):
        home = g["game"]["home_team_id"] == g["team"]["id"]
        days = g["rest"]
        return (venue == "All" or home == (venue == "Home")) and (
            rest == "Any" or (days is not None and (days >= 2 if rest == "2+" else days == int(rest))))

    def versus(g):
        return opponent in (g["game"]["home_team_id"], g["game"]["visitor_team_id"])

    pool = [g for g in current if keep(g)]
    spans = [("L5", pool[:5]), ("L10", pool[:10]), ("L15", pool[:15]), ("L20", pool[:20]), ("Season", pool),
             ("H2H", [g for g in current + previous if keep(g) and versus(g)])]
    tiles = ""
    for label, games in spans:
        values = [value(g, stat) for g in games]
        rate = round(100 * sum(v > line for v in values) / len(values)) if values else None
        color = cards.GREEN if rate is not None and rate >= 57 else cards.RED if rate is not None and rate <= 43 else cards.AMBER
        text = "—" if rate is None else f"{rate}%"
        average = "—" if not values else f"{sum(values) / len(values):.1f}"
        tiles += (f'<div style="{cards.PANEL};margin:0;padding:6px;text-align:center"><b>{label}</b><br>'
                  f'<span style="color:{color}">HR {text}</span><br><small>Avg {average} · {len(values)}G</small></div>')
    st.markdown(f'<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px">{tiles}</div>', unsafe_allow_html=True)

    chart = [{"game": f"{g['game']['date'][5:]} {names.get(g['game']['visitor_team_id'] if g['game']['home_team_id'] == g['team']['id'] else g['game']['home_team_id'], '')}",
              "value": value(g, stat)} for g in reversed(pool[:15])]
    if chart:
        base = alt.Chart(alt.Data(values=chart)).encode(x=alt.X("game:N", sort=None, title=None), y=alt.Y("value:Q", title=stat))
        bars = base.mark_bar().encode(color=alt.condition(f"datum.value > {line}", alt.value(cards.GREEN), alt.value(cards.RED)))
        rule = alt.Chart(alt.Data(values=[{"line": line}])).mark_rule(strokeDash=[6, 4], color="#cbd5e1").encode(y="line:Q")
        st.altair_chart(bars + base.mark_text(dy=-6, color="#f8fafc").encode(text="value:Q") + rule, width="stretch")

    st.markdown("#### Matchup and shot zones")
    if st.button("Load matchup and shot zones (first time is slow)", key="edge_zones", width="stretch"):
        st.session_state.edge_zone_on = True
    ranks = zones = defense = None
    if st.session_state.get("edge_zone_on"):
        try:
            with st.spinner("Reading ESPN play-by-play"):
                zones = shots.player_zones(pid, current)
                defense = shots.defense_zones(season).get(opponent, {})
                ranks = league_defense(season)
        except ProviderError as exc:
            st.error(str(exc))
    letters = str(p.get("position", "")).upper()
    group = "C" if letters == "C" else "G" if "G" in letters else "F"
    found = (ranks or {}).get(group, {}).get(opponent, {})
    used = [found[k.upper()][1] for k in STATS.get(stat, ()) if k.upper() in found]
    zone_rank = None
    if zones:
        primary = max(zones, key=lambda z: z["Share of points"])["Zone"]
        if stat in ("PTS", "PRA", "PR", "PA"):
            zone_rank = (defense or {}).get(primary, (None, None))[1]
        for z in zones:
            z["Opp rank"] = (defense or {}).get(z["Zone"], (None, None))[1]
        colored = [{**z, "color": "#94a3b8" if z["Opp rank"] is None else cards.RED if z["Opp rank"] <= 10
                    else cards.GREEN if z["Opp rank"] >= 21 else cards.AMBER} for z in zones]
        bars = alt.Chart(alt.Data(values=colored)).mark_bar().encode(
            y=alt.Y("Zone:N", sort=list(shots.ZONES), title=None), x=alt.X("Share of points:Q", title="Share of his field-goal points (%)"),
            color=alt.Color("color:N", scale=None))
        st.altair_chart(bars, width="stretch")
        st.dataframe(zones, hide_index=True, width="stretch")
        st.caption(f"Primary zone: {primary}. Red is a tough defense there, green is soft. Rank 1 is toughest.")
    rank = None if not used or stat == "MIN" else round(sum(used) / len(used))
    color, text = verdict(projected, line, rank, zone_rank)
    st.markdown(f"### :{color}[{text}]")
    st.caption(f"Projected {projected:.1f} vs line {line:g}. Defense rank {rank or '—'}, primary zone rank {zone_rank or '—'}. "
               "A rating, not a guarantee.")
