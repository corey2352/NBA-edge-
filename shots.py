"""Shot zones from ESPN play-by-play. Coordinates are feet with the hoop at (25, 0)."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from math import hypot
import streamlit as st
from core import STATS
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


FIVE = ("PG", "SG", "SF", "PF", "C")


def parse_players(payload):
    """[(position group, team id, {PTS, REB, AST})] for everyone who played, from the box score."""
    out = []
    for block in ((payload or {}).get("boxscore") or {}).get("players") or []:
        code = str((block.get("team") or {}).get("abbreviation", ""))
        team = d.ID_BY_ABBR.get(d.FROM_ESPN.get(code, code))
        for table in block.get("statistics") or []:
            labels = table.get("labels") or table.get("names") or []
            for row in table.get("athletes") or []:
                stats = dict(zip(labels, row.get("stats") or []))
                letters = str(((row.get("athlete") or {}).get("position") or {}).get("abbreviation", "")).upper()
                group = "C" if letters == "C" else "G" if "G" in letters else "F" if "F" in letters else None
                try:
                    line = {k: float(stats[k]) for k in ("PTS", "REB", "AST")}
                except (KeyError, ValueError):
                    continue
                made = str(stats.get("3PT", "")).split("-")[0]
                if made.isdigit():
                    line["3PM"] = float(made)
                tried = str(stats.get("FG", "")).split("-")[-1]
                if tried.isdigit():
                    line["FGA"] = float(tried)
                who = str((row.get("athlete") or {}).get("id", ""))
                line["id"], line["spot"] = int(who) if who.isdigit() else None, letters if letters in FIVE else None
                if group and team:
                    out.append((group, team, line))
    return out


@st.cache_data(ttl=604800, show_spinner=False)
def _summary(event_id):
    payload = d._fetch("ESPN", f"{d.ESPN_SITE}/summary", {"event": event_id})
    return parse(payload), parse_players(payload)


def _game(event_id):
    return _summary(event_id)[0]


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


def points_by_zone(event_ids):
    """{player id: {zone: field-goal points}} over the given games."""
    out = {}
    for shots in games(list(event_ids)).values():
        for shooter, _, where, made, points, _ in shots:
            if made and where in ZONES:
                mine = out.setdefault(shooter, dict.fromkeys(ZONES, 0))
                mine[where] += points
    return out


def player_how(player_id, logs):
    """His points by how they were scored, per game over the last 10."""
    recent = games([g["game"]["id"] for g in logs[:10]])
    mine = [s for shots in recent.values() for s in shots if s[0] == player_id and s[3]]
    total = sum(s[4] for s in mine)
    out = [{"Type": name, "Points": sum(s[4] for s in mine if s[5] == name) / max(1, len(recent)),
            "Share": round(100 * sum(s[4] for s in mine if s[5] == name) / total) if total else 0} for name in HOW]
    return sorted((row for row in out if row["Points"]), key=lambda row: -row["Points"])


def _finished_games(day, days_back=24):
    """{event id: (date, [team ids], winning margin or None)} for completed regular season games before `day`."""
    def one(n):
        stamp = (date.fromisoformat(day) - timedelta(days=n)).strftime("%Y%m%d")
        try:
            return d._fetch("ESPN", f"{d.ESPN_SITE}/scoreboard", {"dates": stamp}), stamp
        except d.ProviderError:
            return None, stamp
    with ThreadPoolExecutor(max_workers=8) as pool:
        boards = list(pool.map(one, range(1, days_back + 1)))
    if sum(board is None for board, _ in boards) > 3:
        raise d.ProviderError("incomplete", "ESPN: too many scoreboard requests failed. Try again shortly.")
    found = {}
    for board, stamp in boards:
        for event in (board or {}).get("events") or []:
            state = ((event.get("status") or {}).get("type") or {})
            if not state.get("completed") or (event.get("season") or {}).get("type", 2) != 2:
                continue
            codes = [str((c.get("team") or {}).get("abbreviation", ""))
                     for comp in event.get("competitions") or [] for c in comp.get("competitors") or []]
            teams = [d.ID_BY_ABBR.get(d.FROM_ESPN.get(c, c)) for c in codes]
            if len(teams) == 2 and all(teams):
                try:
                    one_score, two_score = [int(c.get("score")) for comp in event.get("competitions") or []
                                            for c in comp.get("competitors") or []]
                    margin = abs(one_score - two_score)
                except (TypeError, ValueError):
                    margin = None
                found[str(event.get("id"))] = (stamp, teams, margin)
    return found


def _ranked(allowed, keys):
    """{team: {key: (allowed per game, rank)}}; rank 1 allows the least."""
    out = {}
    for key in keys:
        for rank, team in enumerate(sorted(allowed, key=lambda t: allowed[t][key]), 1):
            out.setdefault(team, {})[key] = (allowed[team][key], rank)
    return out


def position_ranks(recent, data, last=None, spots=None):
    """{G/F/C, plus PG/SG/SF/PF/C where exact positions are known: {team: {stat: (allowed per game, rank)}}}. Combos like PRA are ranked on their own total,
    so one tough part (say rebounds) does not turn a soft-scoring matchup red."""
    positions = {}
    spots = spots or {}
    everyone = [line for found in data.values() if found for _, _, line in found[1]]
    where = lambda line: spots.get(line.get("id")) or line.get("spot")
    # Exact spots are only used when nearly every player has one; a partial list would make defenses look soft.
    exact = bool(everyone) and sum(where(line) is not None for line in everyone) >= .85 * len(everyone)
    groups = [(g, lambda group, line, g=g: group == g) for g in ("G", "F", "C")]
    if exact:
        groups += [(spot, lambda group, line, spot=spot: where(line) == spot) for spot in FIVE]  # C is replaced
    for team, ids in recent.items():
        used = [i for i in ids if data.get(i)][:last]
        if not used:
            continue
        for group, fits in groups:
            rows = [line for i in used for g, other, line in data[i][1] if fits(g, line) and other != team]
            if rows:
                allowed = {k: sum(r[k] for r in rows) / len(used) for k in ("PTS", "REB", "AST")}
                for combo, keys in STATS.items():
                    allowed[combo] = sum(allowed[k.upper()] for k in keys)
                for extra in ("3PM", "FGA"):
                    if all(extra in r for r in rows):
                        allowed[extra] = sum(r[extra] for r in rows) / len(used)
                positions.setdefault(group, {})[team] = allowed
    return {group: _ranked(teams, tuple(k for k in next(iter(teams.values())) if all(k in t for t in teams.values())))
            for group, teams in positions.items()}


def _load_games(day, days_back):
    """({team: [game ids, newest first]}, {game id: summary})"""
    found = _finished_games(day, days_back)
    recent = {}
    for event_id, (stamp, teams, _) in sorted(found.items(), key=lambda kv: kv[1][0], reverse=True):
        for team in teams:
            recent.setdefault(team, []).append(event_id)

    def one(i):
        try:
            return i, _summary(i)
        except d.ProviderError:
            return i, None
    with ThreadPoolExecutor(max_workers=10) as pool:
        data = dict(pool.map(one, found))
    if not found or sum(v is None for v in data.values()) > len(found) * .1:
        raise d.ProviderError("incomplete", "ESPN: recent games could not be loaded for defense ranks.")
    return recent, data, {i: v[2] for i, v in found.items() if v[2] is not None}


def recent_allowed(l10, l5):
    """What each defense has allowed lately: half its last 10 games and half its last 5, ranked again.
    The newest five games therefore count three times as much as the five before them."""
    out = {}
    for group, teams in l10.items():
        newer = l5.get(group, {})
        allowed = {team: {k: (value + newer.get(team, {}).get(k, (value,))[0]) / 2 for k, (value, _) in stats.items()}
                   for team, stats in teams.items()}
        keys = tuple(k for k in next(iter(allowed.values()), {}) if all(k in t for t in allowed.values()))
        out[group] = _ranked(allowed, keys)
    return out


@st.cache_data(ttl=21600, show_spinner=False)
def league(day: str):
    """What every team has allowed: by position lately (with last 10, last 5 and the season to compare),
    by zone and shot type over the last 10."""
    today = date.fromisoformat(day)
    opening = date(today.year if today.month >= 10 else today.year - 1, 10, 15)
    window = "season"
    try:
        recent, data, margins = _load_games(day, max((today - opening).days, 24))
    except d.ProviderError:
        window = "last 10"  # the whole season would not load, so fall back to recent games
        recent, data, margins = _load_games(day, 24)
    wanted = sorted({i for ids in recent.values() for i in ids[:10]})
    spots = d.depth_positions(tuple(sorted(d.TEAM_BY_ID)))
    zones, fta = {}, {}
    for team, ids in recent.items():
        used = [i for i in ids if data.get(i)][:10]
        if not used:
            continue
        zones[team] = {z: sum(s[4] for i in used for s in data[i][0] if s[1] != team and z in (s[2], s[5]) and s[3]) / len(used)
                       for z in (*ZONES, *HOW)}
        fta[team] = sum(1 for i in used for s in data[i][0] if s[1] == team and s[2] == "FT") / len(used)
    l10, l5 = position_ranks(recent, data, 10, spots), position_ranks(recent, data, 5, spots)
    return {"zones": _ranked(zones, (*ZONES, *HOW)),
            "positions": recent_allowed(l10, l5),  # projections, colors and picks go by this
            "positions_season": position_ranks(recent, data, None if window == "season" else 10, spots),
            "positions_recent": {"L10": l10, "L5": l5},
            "window": window, "margins": margins, "fta": fta, "games": len(wanted)}


PLAY_KEYS = {"pts": "PTS", "reb": "REB", "ast": "AST", "fga": "FGA", "fgm": "FGM", "fta": "FTA", "fg3m": "3PM", "fg3a": "3PA"}
PERIODS = {"1Q": (1,), "1H": (1, 2), "2H": (3, 4), "4Q": (4,)}


def parse_periods(payload):
    """{athlete id: {period: stats}} counted from play-by-play."""
    out = {}
    for play in (payload or {}).get("plays") or []:
        period = (play.get("period") or {}).get("number")
        people = []
        for p in play.get("participants") or []:
            found = str((p.get("athlete") or {}).get("id", ""))
            people.append(int(found) if found.isdigit() else None)
        if not period or not people or people[0] is None:
            continue
        def add(who, key, amount=1):
            line = out.setdefault(who, {}).setdefault(int(period), {})
            line[key] = line.get(key, 0) + amount
        kind = str((play.get("type") or {}).get("text", "")).lower()
        points, made = play.get("pointsAttempted"), bool(play.get("scoringPlay"))
        if play.get("shootingPlay") and points in (1, 2, 3):
            if made:
                add(people[0], "PTS", points)
            if points == 1:
                add(people[0], "FTA")
            else:
                add(people[0], "FGA")
                if made:
                    add(people[0], "FGM")
                    if len(people) > 1 and people[1] is not None and "assist" in str(play.get("text", "")).lower():
                        add(people[1], "AST")
                if points == 3:
                    add(people[0], "3PA")
                    if made:
                        add(people[0], "3PM")
        elif "rebound" in kind:
            add(people[0], "REB")
    return out


@st.cache_data(ttl=86400, show_spinner=False)
def _periods(event_id):
    return parse_periods(d._fetch("ESPN", f"{d.ESPN_SITE}/summary", {"event": event_id}))


def period_values(player_id, logs, span, keys):
    """{game id: total of `keys` in that part of the game}. A game is kept only when the play-by-play
    adds up to his box score, so a misread feed is left out instead of shown wrong."""
    def one(g):
        try:
            mine = _periods(g["game"]["id"]).get(player_id, {})
        except d.ProviderError:
            return None
        for key in keys:
            if sum(line.get(PLAY_KEYS[key], 0) for line in mine.values()) != (g.get(key) or 0):
                return None
        return g["game"]["id"], sum(mine.get(q, {}).get(PLAY_KEYS[key], 0) for q in PERIODS[span] for key in keys)
    with ThreadPoolExecutor(max_workers=6) as pool:
        return dict(x for x in pool.map(one, logs) if x)
