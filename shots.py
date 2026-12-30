"""Shot zones from ESPN play-by-play. Coordinates are feet with the hoop at (25, 0)."""
from concurrent.futures import ThreadPoolExecutor
from math import hypot
import streamlit as st
import data_edge as d

ZONES = ("At rim", "Paint", "Mid-range", "Corner 3", "Above break 3")
HOW = ("Catch and shoot", "Self-made jumpers", "Drives", "Cuts and lobs", "Putbacks", "Other close shots", "Free throws")


def how(play, points):
    """How the shot was created, from ESPN's shot description. An estimate, not Synergy play types."""
    if points == 1:
        return "Free throws"
    kind = str((play.get("type") or {}).get("text", "")).lower().replace("-", "").replace(" ", "")
    if "putback" in kind or "tip" in kind:
        return "Putbacks"
    if "alley" in kind or "cutting" in kind:
        return "Cuts and lobs"
    if "driving" in kind:
        return "Drives"
    if any(word in kind for word in ("pullup", "stepback", "fadeaway", "turnaround")):
        return "Self-made jumpers"
    if "jump" in kind:
        return "Catch and shoot" if "assists)" in str(play.get("text", "")) else "Self-made jumpers"
    return "Other close shots"


def zone(x, y, points):
    if points == 3:
        return "Corner 3" if y <= 9 else "Above break 3"
    if hypot(x - 25, y) <= 4:
        return "At rim"
    return "Paint" if abs(x - 25) <= 8 and y <= 13.75 else "Mid-range"


def parse(payload):
    """[(shooter id, shooter team, zone, made, points, how)]. Free throws have zone "FT"."""
    try:
        competitors = payload["header"]["competitions"][0]["competitors"]
        codes = {str(c["team"]["id"]): c["team"]["abbreviation"] for c in competitors}
    except (KeyError, IndexError, TypeError):
        raise d.ProviderError("invalid_schema", "ESPN: play-by-play format was not recognised.") from None
    out = []
    for play in payload.get("plays") or []:
        spot, points = play.get("coordinate") or {}, play.get("pointsAttempted")
        x, y = spot.get("x"), spot.get("y")
        on_court = x is not None and y is not None and 0 <= x <= 50 and -6 <= y <= 47
        if not play.get("shootingPlay") or points not in (1, 2, 3) or (points != 1 and not on_court):
            continue
        try:
            shooter = int(play["participants"][0]["athlete"]["id"])
            code = codes[str(play["team"]["id"])]
        except (KeyError, IndexError, TypeError, ValueError):
            continue
        team = d.ID_BY_ABBR.get(d.FROM_ESPN.get(code, code))
        where = "FT" if points == 1 else zone(x, y, points)
        out.append((shooter, team, where, bool(play.get("scoringPlay")), points, how(play, points)))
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
    total = sum(s[4] for s in mine if s[3] and s[2] in ZONES)
    out = []
    for name in ZONES:
        here = [s for s in mine if s[2] == name]
        made = [s for s in here if s[3]]
        out.append({"Zone": name, "Attempts/game": round(len(here) / max(1, len(recent)), 1),
                    "FG%": round(100 * len(made) / len(here)) if here else 0,
                    "Share of points": round(100 * sum(s[4] for s in made) / total) if total else 0})
    return out


def player_how(player_id, logs):
    """His points by how they were scored, per game over the last 10."""
    recent = games([g["game"]["id"] for g in logs[:10]])
    mine = [s for shots in recent.values() for s in shots if s[0] == player_id and s[3]]
    total = sum(s[4] for s in mine)
    out = [{"Type": name, "Points": sum(s[4] for s in mine if s[5] == name) / max(1, len(recent)),
            "Share": round(100 * sum(s[4] for s in mine if s[5] == name) / total) if total else 0} for name in HOW]
    return sorted((row for row in out if row["Points"]), key=lambda row: -row["Points"])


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
            allowed[team] = {z: sum(s[4] for i in used for s in shots[i] if s[1] != team and z in (s[2], s[5]) and s[3]) / len(used)
                             for z in (*ZONES, *HOW)}
    result = {}
    for z in (*ZONES, *HOW):
        for rank, team in enumerate(sorted(allowed, key=lambda t: allowed[t][z]), 1):
            result.setdefault(team, {})[z] = (allowed[team][z], rank)
    return result
