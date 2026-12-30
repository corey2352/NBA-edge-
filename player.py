"""Player page: line selector, hit rates, game chart, shot chart and rebound/assist leaders."""
import base64
from datetime import date
from html import escape
import streamlit as st
import cards
import shots
from core import STATS, minutes
from data_edge import ProviderError, logs

VERSION = "v25"
SOURCES = {"Sportsbooks": None, "PrizePicks": "prizepicks", "Underdog": "underdog"}
CHOICES = ["PTS", "REB", "AST", "PRA", "PR", "PA", "RA", "3PM", "MIN"]
SPANS = {"L5": 5, "L10": 10, "L15": 15, "L20": 20, "Season": None}


def value(g, stat):
    if stat == "MIN":
        return minutes(g)
    if stat == "3PM":
        return g.get("fg3m") or 0
    return sum(g[k] for k in STATS[stat])


def projection(r, stat):
    """None when the model does not project this stat."""
    if r["status"] in ("out", "long-term out", "not playing"):
        return None
    return r["minutes"] if stat == "MIN" else r["stats"].get(stat)


def with_rest(games):
    """Attach days of rest (days between games minus one); games are newest first."""
    out = []
    for g, before in zip(games, games[1:] + [None]):
        gap = None if before is None else (date.fromisoformat(g["game"]["date"]) - date.fromisoformat(before["game"]["date"])).days - 1
        out.append({**g, "rest": gap})
    return out


def verdict(projected, line, defense_rank, zone_rank, blowout=False):
    """Rank 1 is toughest, 30 weakest."""
    ranks = [x for x in (defense_rank, zone_rank) if x is not None]
    if projected <= line:
        return "red", "Not an over: projection is at or under the line"
    if blowout:
        return "red", "Not an over: heavily favored game, starters may sit late"
    if not ranks:
        return "orange", "Projected over, matchup not loaded"
    if min(ranks) <= 10:
        return "red", "Avoid the over: tough defense or tough primary zone"
    if min(ranks) >= 16:
        return "green", "Good over: projected over against a softer defense"
    return "orange", "Projected over, average matchup"


def opponent_of(g, names):
    home = g["game"]["home_team_id"] == g["team"]["id"]
    other = g["game"]["visitor_team_id"] if home else g["game"]["home_team_id"]
    return ("" if home else "@") + str(names.get(other, ""))


def bar_chart(games, stat, line, names):
    """games are oldest first."""
    values = [value(g, stat) for g in games]
    top = max(values + [line, 1]) * 1.15
    bars = ""
    for g, v in zip(games, values):
        color = "linear-gradient(#1fd69a,#0e8f63)" if v > line else "linear-gradient(#ff5a5a,#b83232)"
        bars += ('<div style="flex:1;min-width:34px;display:flex;flex-direction:column;align-items:center">'
                 '<div style="height:170px;width:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center">'
                 f'<div style="font-size:.75rem;color:{"#2ee6a0" if v > line else "#ff6b6b"}">{v:g}</div>'
                 f'<div class="bar" style="height:{150 * v / top:.0f}px;width:86%;background:{color};border-radius:6px 6px 0 0"></div></div>'
                 f'<div style="font-size:.62rem;color:#8fa3c4;text-align:center;line-height:1.2;padding-top:3px">{g["game"]["date"][5:].replace("-", "/")}'
                 f'<br>{escape(opponent_of(g, names))}</div></div>')
    # The dashed line sits on the same 150px scale as the bars, which end 170px from the top of each column.
    mark = 170 - 150 * line / top
    return ('<div style="overflow-x:auto;background:#0b1426;border:1px solid #223457;border-radius:14px;padding:8px 4px">'
            f'<div style="position:relative;display:flex;gap:3px;min-width:{37 * len(games)}px">{bars}'
            f'<div style="position:absolute;left:0;right:0;top:{mark:.0f}px;border-top:2px dashed #cbd5e1"></div></div></div>')


def hit_rates(r, season, opponent, names, book_line=None):
    """Draws the stat tabs, line selector, hit rate tiles and chart. Returns (stat, line, book line)."""
    pid = r["player"]["id"]
    current = with_rest([g for g in r["base"]["splits"]["Season"] if minutes(g) > 0])
    stat = st.segmented_control("Stat", CHOICES, default="PTS", key="edge_stat", label_visibility="collapsed") or "PTS"
    projected = projection(r, stat)
    st.segmented_control("Line source", list(SOURCES), default="Sportsbooks", key="edge_source")
    book, note = (None, "Sportsbooks do not offer a line for this stat here.")
    if book_line:
        book, note = book_line(stat)
    average = [value(g, stat) for g in current[:10]]
    start = float(book) if book is not None else int(sum(average) / len(average) if average else 0) + .5
    line = st.number_input("LINE (tap − or + to change)", min_value=0.0, value=start, step=1.0, format="%.1f",
                           key=f"edge_line_{pid}_{stat}_{st.session_state.get('edge_source')}_{book}")
    st.caption(note if book is not None else f"{note} The starting number is from his last 10 games, NOT a sportsbook line.")

    with st.expander("Filters: home/away, days of rest, last season"):
        venue = st.segmented_control("Venue", ["All", "Home", "Away"], default="All", key="edge_venue") or "All"
        rest = st.segmented_control("Days of rest", ["Any", "0", "1", "2+"], default="Any", key="edge_rest") or "Any"
        use_previous = st.toggle("Include last season in H2H", value=True, key="edge_prev")
    previous = []
    if use_previous:
        try:
            previous = with_rest([g for g in logs((pid,), season - 1).get(pid, []) if minutes(g) > 0])
        except ProviderError:
            st.caption("Last season's games could not be loaded, so H2H shows this season only.")

    def keep(g):
        home = g["game"]["home_team_id"] == g["team"]["id"]
        days = g["rest"]
        return (venue == "All" or home == (venue == "Home")) and (
            rest == "Any" or (days is not None and (days >= 2 if rest == "2+" else days == int(rest))))

    pool = [g for g in current if keep(g)]
    h2h = [g for g in current + previous if keep(g) and opponent in (g["game"]["home_team_id"], g["game"]["visitor_team_id"])]
    spans = [(label, pool[:n]) for label, n in SPANS.items()] + [("H2H", h2h)]
    tiles = ""
    for label, games in spans:
        values = [value(g, stat) for g in games]
        rate = round(100 * sum(v > line for v in values) / len(values)) if values else None
        color = cards.GREEN if rate is not None and rate >= 57 else cards.RED if rate is not None and rate <= 43 else cards.AMBER
        mean = "—" if not values else f"{sum(values) / len(values):.1f}"
        tiles += (f'<div class="tile"><b>{label}</b><br><b style="color:{color};font-size:1.1rem">HR {"—" if rate is None else f"{rate}%"}</b>'
                  f'<br><small>Avg {mean} · {len(values)}G</small></div>')
    st.markdown(f'<div class="g3">{tiles}</div>', unsafe_allow_html=True)

    span = st.segmented_control("Chart games", [*SPANS, "H2H"], default="L10", key="edge_span") or "L10"
    shown = dict(spans)[span][:30]
    if shown:
        st.markdown(bar_chart(list(reversed(shown)), stat, line, names), unsafe_allow_html=True)
        keys = (("MIN", minutes), ("FGA", lambda g: g.get("fga") or 0), ("3PA", lambda g: g.get("fg3a") or 0),
                ("FTA", lambda g: g.get("fta") or 0), ("REB", lambda g: g["reb"]), ("AST", lambda g: g["ast"]))
        cells = "".join(f'<div class="tile"><small>{k}</small><br><b>{sum(map(f, shown)) / len(shown):.1f}</b></div>' for k, f in keys)
        st.caption(f"Supporting stats, average of the {len(shown)} games charted")
        st.markdown(f'<div class="g3">{cells}</div>', unsafe_allow_html=True)
    else:
        st.info("No games match this choice.")
    return stat, line, book


GOOD, FAIR, BAD, NONE = "#22c55e", "#facc15", "#ef4444", "#52617d"
POINT_STATS = ("PTS", "PRA", "PR", "PA", "3PM")


def zone_color(rank, over, attempts):
    """Green: soft defense there AND he is projected over the line. Red: tough defense there."""
    if rank is None or over is None or not attempts:
        return NONE
    if rank <= 10:
        return BAD
    return GOOD if rank >= 16 and over else FAIR


def court(zones, ranks, over, stat="PTS", shade=None):
    """Half court as an image. Color = good or bad for the line; label = share, FG% and opponent rank."""
    by_name = {z["Zone"]: z for z in zones}
    rank_of = {z: (ranks or {}).get(z, (None, None))[1] for z in shots.ZONES}
    fill = {z: zone_color(rank_of[z], over, by_name.get(z, {}).get("Attempts/game")) for z in shots.ZONES}

    if stat == "3PM":
        fill.update({z: NONE for z in shots.ZONES if z not in ("Corner 3", "Above break 3")})
    if shade:
        fill = dict.fromkeys(shots.ZONES, shade)

    def tag(x, y, name, title):
        z, rank = by_name.get(name, {}), rank_of[name]
        made = f'{z.get("FG%", 0)}% FG' if z.get("Attempts/game") else "no shots"
        return (f'<rect x="{x - 33}" y="{y - 31}" width="66" height="62" rx="10" fill="#0b1426" opacity=".88"/>'
                f'<text x="{x}" y="{y - 18}" font-size="10" fill="#8fa3c4">{title}</text>'
                f'<text x="{x}" y="{y - 2}" font-size="14" font-weight="bold" fill="#fff">{made}</text>'
                f'<text x="{x}" y="{y + 12}" font-size="10" fill="#cbd5e1">{z.get("Share of points", 0)}% of pts</text>'
                f'<text x="{x}" y="{y + 25}" font-size="10" fill="#cbd5e1">{f"DEF #{rank}" if rank else "no rank"}</text>')

    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 330" font-family="Arial" text-anchor="middle">'
           f'<rect x="2" y="2" width="396" height="326" rx="16" fill="{fill["Above break 3"]}" stroke="#000" stroke-width="3"/>'
           f'<path d="M60 328V180A140 140 0 0 1 340 180V328Z" fill="{fill["Mid-range"]}" stroke="#000" stroke-width="3"/>'
           f'<rect x="2" y="236" width="58" height="92" fill="{fill["Corner 3"]}" stroke="#000" stroke-width="3"/>'
           f'<rect x="340" y="236" width="58" height="92" fill="{fill["Corner 3"]}" stroke="#000" stroke-width="3"/>'
           f'<rect x="135" y="160" width="130" height="168" fill="{fill["Paint"]}" stroke="#000" stroke-width="3"/>'
           f'<path d="M160 328V292A40 40 0 0 1 240 292V328Z" fill="{fill["At rim"]}" stroke="#000" stroke-width="3"/>'
           + tag(200, 38, "Above break 3", "3PT top") + tag(200, 116, "Mid-range", "Mid") + tag(200, 202, "Paint", "Paint")
           + tag(200, 291, "At rim", "Rim") + tag(36, 279, "Corner 3", "Corners") + "</svg>")
    return f'<img class="court" style="width:100%" src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}">'


def shot_chart(r, day, opponent, opponent_code, stat, line):
    p, pid = r["player"], r["player"]["id"]
    current = [g for g in r["base"]["splits"]["Season"] if minutes(g) > 0]
    st.markdown("#### Shot chart")
    zones, defense, ranks = None, {}, {}
    try:
        with st.spinner("Loading shot locations and what every team allows (about a minute the first time)"):
            zones = shots.player_zones(pid, current)
    except ProviderError as exc:
        st.error(str(exc))
    try:
        table = shots.league(day)
        defense, ranks = table["zones"].get(opponent, {}), table["positions"]
    except ProviderError as exc:
        st.error(f"Defense ranks unavailable. {exc}")
    letters = str(p.get("position", "")).upper()
    group = "C" if letters == "C" else "G" if "G" in letters else "F"
    found = ranks.get(group, {}).get(opponent, {})
    used = [found[k.upper()][1] for k in STATS.get(stat, ()) if k.upper() in found]
    if found:
        role = {"G": "guards", "F": "forwards", "C": "centers"}[group]
        tiles = "".join(f'<div class="tile"><small>{k} allowed</small><br><b style="font-size:1.25rem">{v:.1f}</b><br>'
                        f'<span style="background:{zone_color(rank, True, 1)};color:#06120a;border-radius:6px;padding:1px 8px">#{rank}</span></div>'
                        for k, (v, rank) in found.items())
        st.markdown(f"**What {opponent_code} allows to {role}** (per game, last 10)")
        st.markdown(f'<div class="g3">{tiles}</div>', unsafe_allow_html=True)
    zone_rank = None
    if zones and any(z["Attempts/game"] for z in zones):
        projected = projection(r, stat)
        if stat == "3PM" and r["status"] not in ("out", "long-term out", "not playing"):
            last = [value(g, stat) for g in current[:10]]
            projected = sum(last) / len(last) if last else None
        over = None if stat not in POINT_STATS or projected is None else projected > line and not r.get("blowout")
        shade = None
        if stat not in POINT_STATS:
            prop_rank = round(sum(used) / len(used)) if used else None
            shade = zone_color(prop_rank, None if projected is None else projected > line and not r.get("blowout"), 1)
        st.markdown(court(zones, defense, over, stat, shade), unsafe_allow_html=True)
        if stat not in POINT_STATS:
            st.caption(f"Zones don't apply to {stat}, so the whole court shows one color: {opponent_code}'s defense against his position "
                       f"for {stat}. GREEN: soft and he is projected over {line:g}. YELLOW: average, or soft but not over. RED: tough. GREY: no data.")
        elif not defense:
            st.caption("Grey until the opponent's defense is loaded.")
        else:
            st.caption(f"GREEN: soft defense there and {'he is' if over else 'would need him'} projected over {line:g}. "
                       "YELLOW: average, or soft but not projected over. RED: tough defense there.")
        st.caption(f"FG% and share of his field-goal points are from his last 10 games. DEF # is {opponent_code}'s rank, 1 is hardest.")
        primary = max(zones, key=lambda z: z["Share of points"])["Zone"]
        if stat in ("PTS", "PRA", "PR", "PA"):
            zone_rank = defense.get(primary, (None, None))[1]
        rows = "".join(f'<tr><td>{z["Zone"]}</td><td>{z["Attempts/game"]}</td><td>{z["FG%"]}%</td><td>{z["Share of points"]}%</td>'
                       f'<td><span style="background:{zone_color(defense.get(z["Zone"], (None, None))[1], over, z["Attempts/game"])};color:#06120a;border-radius:6px;padding:2px 8px">'
                       f'{defense.get(z["Zone"], (None, None))[1] or "N/A"}</span></td><td>{_allowed(defense, z["Zone"])}</td></tr>' for z in zones)
        st.markdown(f'<div class="nx"><table><tr><th>Zone</th><th>Shots</th><th>FG%</th><th>Share</th><th>Rank</th><th>Allows</th></tr>{rows}</table></div>',
                    unsafe_allow_html=True)
    else:
        st.info("No shot locations found for his recent games.")
    scoring_types(pid, current, defense, opponent_code, stat, line, projection(r, stat))
    projected = projection(r, stat)
    if projected is None:
        return
    rank = round(sum(used) / len(used)) if used else None
    color, text = verdict(projected, line, rank, zone_rank, r.get("blowout", False))
    st.markdown(f"### :{color}[{text}]")
    st.caption(f"Projected {projected:.1f} vs line {line:g}. Position defense rank {rank or '—'}, primary zone rank {zone_rank or '—'}. "
               "A rating, not a guarantee.")


def _allowed(defense, key):
    value = defense.get(key, (None, None))[0]
    return "—" if value is None else f"{value:.1f}"


def scoring_types(pid, current, defense, opponent_code, stat, line, projected):
    st.markdown("#### How he scores")
    try:
        rows = shots.player_how(pid, current)
    except ProviderError as exc:
        st.error(str(exc))
        return
    if not rows:
        st.info("No scoring plays found for his recent games.")
        return
    over = None if stat not in POINT_STATS or projected is None else projected > line
    body = ""
    for row in rows:
        rank = defense.get(row["Type"], (None, None))[1]
        body += (f'<tr><td>{row["Type"]}</td><td>{row["Points"]:.1f} ({row["Share"]}%)</td><td>'
                 f'<span style="background:{zone_color(rank, over, row["Points"])};color:#06120a;border-radius:6px;padding:2px 8px">{rank or "N/A"}</span></td><td>{_allowed(defense, row["Type"])}</td></tr>')
    st.markdown(f'<div class="nx"><table><tr><th>Type</th><th>Points</th><th>{opponent_code} rank</th><th>Allows</th></tr>{body}</table></div>', unsafe_allow_html=True)
    st.caption("Points per game, last 10. Sorted from ESPN's shot descriptions, so these are my own groups, not PickFinder's "
               "play types. Green is good for your line, red is tough defense, 1 is hardest.")


def leaders(players, hist, team_id):
    """Per game rebounds and assists with each player's share of his team's total in games he played."""
    mine = [p for p in players if (p.get("team") or {}).get("id") == team_id]
    totals = {}
    for p in mine:
        for g in hist.get(p["id"], []):
            if g["team"].get("id") == team_id:
                t = totals.setdefault(g["game"]["id"], {"reb": 0, "ast": 0})
                t["reb"] += g["reb"]
                t["ast"] += g["ast"]
    out = []
    for p in mine:
        games = [g for g in hist.get(p["id"], []) if minutes(g) > 0 and g["team"].get("id") == team_id][:10]
        if len(games) < 3:
            continue
        row = {"player": p}
        for k in ("reb", "ast"):
            team = sum(totals[g["game"]["id"]][k] for g in games)
            row[k] = sum(g[k] for g in games) / len(games)
            row[k + "_share"] = 100 * sum(g[k] for g in games) / team if team else 0
        out.append(row)
    return out
