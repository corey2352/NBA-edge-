"""Shot zones from ESPN play-by-play. Coordinates are feet with the hoop at (25, 0)."""
from concurrent.futures import ThreadPoolExecutor
from math import hypot
import streamlit as st
import data_edge as d

ZONES = ("At rim", "Paint", "Mid-range", "Corner 3", "Above break 3")


def zone(x, y, points):
    if points == 3:
        return "Corner 3" if y <= 9 else "Above break 3"
    if hypot(x - 25, y) <= 4:
        return "At rim"
    return "Paint" if abs(x - 25) <= 8 and y <= 13.75 else "Mid-range"


def parse(payload):
    """[(shooter id, shooter team, zone, made, points)], free throws excluded."""
    try:
        competitors = payload["header"]["competitions"][0]["competitors"]
        codes = {str(c["team"]["id"]): c["team"]["abbreviation"] for c in competitors}
    except (KeyError, IndexError, TypeError):
        raise d.ProviderError("invalid_schema", "ESPN: play-by-play format was not recognised.") from None
    out = []
    for play in payload.get("plays") or []:
        spot, points = play.get("coordinate") or {}, play.get("pointsAttempted")
        x, y = spot.get("x"), spot.get("y")
        if not play.get("shootingPlay") or points not in (2, 3) or x is None or y is None or not (0 <= x <= 50 and -6 <= y <= 47):
            continue
        try:
            shooter = int(play["participants"][0]["athlete"]["id"])
            code = codes[str(play["team"]["id"])]
        except (KeyError, IndexError, TypeError, ValueError):
            continue
        team = d.ID_BY_ABBR.get(d.FROM_ESPN.get(code, code))
        out.append((shooter, team, zone(x, y, points), bool(play.get("scoringPlay")), points))
    return out


@st.cache_data(ttl=86400, show_spinner=False)
def _game(event_id):
    return parse(d._fetch("ESPN", f"{d.ESPN_SITE}/summary", {"event": event_id}))


def games(ids):
    def one(i):
        try:
            return i, _game(i)
        except d.ProviderError:
            return i, None
    with ThreadPoolExecutor(max_workers=6) as pool:
        found = dict(pool.map(one, ids))
    if sum(v is None for v in found.values()) > len(found) * .1:
        raise d.ProviderError("incomplete", "ESPN: too many play-by-play requests failed. Try again shortly.")
    return {k: v for k, v in found.items() if v is not None}


def player_zones(player_id, logs):
    """His zones over the last 10 games."""
    recent = games([g["game"]["id"] for g in logs[:10]])
    mine = [s for shots in recent.values() for s in shots if s[0] == player_id]
    total = sum(s[4] for s in mine if s[3])
    out = []
    for name in ZONES:
        here = [s for s in mine if s[2] == name]
        made = [s for s in here if s[3]]
        out.append({"Zone": name, "Attempts/game": round(len(here) / max(1, len(recent)), 1),
                    "FG%": round(100 * len(made) / len(here)) if here else 0,
                    "Share of points": round(100 * sum(s[4] for s in made) / total) if total else 0})
    return out


@st.cache_data(ttl=21600, show_spinner=False)
def defense_zones(season):
    """{team: {zone: (field-goal points allowed per game, rank)}} over each team's last 10. Rank 1 is toughest."""
    players = d.roster(tuple(d.TEAM_BY_ID), season)
    logs = d.logs(tuple(p["id"] for p in players), season)
    by_team = {}
    for p in players:
        for g in logs.get(p["id"], []):
            by_team.setdefault(g["team"]["id"], {})[g["game"]["id"]] = g["game"]["date"]
    recent = {t: sorted(v, key=v.get, reverse=True)[:10] for t, v in by_team.items()}
    shots = games(sorted({i for ids in recent.values() for i in ids}))
    allowed = {}
    for team, ids in recent.items():
        used = [i for i in ids if i in shots]
        if used:
            allowed[team] = {z: sum(s[4] for i in used for s in shots[i] if s[1] != team and s[2] == z and s[3]) / len(used)
                             for z in ZONES}
    result = {}
    for z in ZONES:
        for rank, team in enumerate(sorted(allowed, key=lambda t: allowed[t][z]), 1):
            result.setdefault(team, {})[z] = (allowed[team][z], rank)
    return result
