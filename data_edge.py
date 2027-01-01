"""Schedule and odds: The Odds API. Rosters and player game logs: ESPN."""
from __future__ import annotations
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from zoneinfo import ZoneInfo
import requests
import streamlit as st
from core import name_key

ODDS_API_BASE = "https://api.the-odds-api.com/v4"
ESPN_SITE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
ESPN_WEB = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba"
CT = ZoneInfo("America/Chicago")

# Internal team IDs used throughout the app (a static table, no network).
TEAM_DIRECTORY = [
    (1610612737,"Atlanta Hawks","ATL"),(1610612738,"Boston Celtics","BOS"),
    (1610612751,"Brooklyn Nets","BKN"),(1610612766,"Charlotte Hornets","CHA"),
    (1610612741,"Chicago Bulls","CHI"),(1610612739,"Cleveland Cavaliers","CLE"),
    (1610612742,"Dallas Mavericks","DAL"),(1610612743,"Denver Nuggets","DEN"),
    (1610612765,"Detroit Pistons","DET"),(1610612744,"Golden State Warriors","GSW"),
    (1610612745,"Houston Rockets","HOU"),(1610612754,"Indiana Pacers","IND"),
    (1610612746,"LA Clippers","LAC"),(1610612747,"Los Angeles Lakers","LAL"),
    (1610612763,"Memphis Grizzlies","MEM"),(1610612748,"Miami Heat","MIA"),
    (1610612749,"Milwaukee Bucks","MIL"),(1610612750,"Minnesota Timberwolves","MIN"),
    (1610612740,"New Orleans Pelicans","NOP"),(1610612752,"New York Knicks","NYK"),
    (1610612760,"Oklahoma City Thunder","OKC"),(1610612753,"Orlando Magic","ORL"),
    (1610612755,"Philadelphia 76ers","PHI"),(1610612756,"Phoenix Suns","PHX"),
    (1610612757,"Portland Trail Blazers","POR"),(1610612758,"Sacramento Kings","SAC"),
    (1610612759,"San Antonio Spurs","SAS"),(1610612761,"Toronto Raptors","TOR"),
    (1610612762,"Utah Jazz","UTA"),(1610612764,"Washington Wizards","WAS"),
]
TEAM_BY_ID = {x[0]: {"id":x[0],"full_name":x[1],"abbreviation":x[2]} for x in TEAM_DIRECTORY}
TEAM_BY_NAME = {x[1]: x[0] for x in TEAM_DIRECTORY}

class ProviderError(RuntimeError):
    def __init__(self, category: str, message: str, status_code: int | None = None):
        super().__init__(message)
        self.category, self.status_code = category, status_code


PROVIDER_DIAGNOSTICS: dict[str, dict] = {}

def _diagnostic(provider, ok, status=None, message="", cached=False):
    PROVIDER_DIAGNOSTICS[provider] = {"provider": provider, "ok": bool(ok), "status_code": status,
        "message": str(message)[:240], "updated": datetime.now().astimezone().isoformat(timespec="seconds"), "cached": bool(cached)}

def provider_diagnostics():
    return {k: dict(v) for k, v in PROVIDER_DIAGNOSTICS.items()}


ALIASES = {"los angeles clippers": "LA Clippers"}
NAMES = {name.lower(): name for _, name, _ in TEAM_DIRECTORY}
ABBR = {name: abbr for _, name, abbr in TEAM_DIRECTORY}
ID_BY_ABBR = {abbr: tid for tid, _, abbr in TEAM_DIRECTORY}
ESPN_ABBR = {"GSW": "GS", "NYK": "NY", "NOP": "NO", "SAS": "SA", "UTA": "UTAH", "WAS": "WSH"}
FROM_ESPN = {v: k for k, v in ESPN_ABBR.items()}


def _team_name(value):
    key = " ".join(str(value or "").lower().split())
    return ALIASES.get(key) or NAMES.get(key) or str(value or "").strip()


def _fetch(provider, url, params=None):
    """GET JSON. Errors never include the URL or parameters, which may hold a key."""
    def fail(category, text, status=None):
        _diagnostic(provider, False, status, text)
        return ProviderError(category, f"{provider}: {text}", status)
    try:
        response = requests.get(url, params=params, timeout=(4, 10),
                                headers={"User-Agent": "NBAEdge/1.0", "Accept": "application/json"})
    except requests.Timeout:
        raise fail("timeout", "request timed out.") from None
    except requests.RequestException:
        raise fail("network", "could not be reached.") from None
    status = response.status_code
    if status in (401, 403):
        raise fail("unauthorized", f"request was rejected (HTTP {status}). "
                   + ("Check ODDS_API_KEY and your usage." if provider == "The Odds API" else ""), status)
    if status == 429:
        raise fail("rate_limited", "rate limit or request allowance reached (HTTP 429).", status)
    if not response.ok:
        raise fail("request_error", f"returned HTTP {status}.", status)
    try:
        payload = response.json()
    except ValueError:
        raise fail("invalid_json", "returned invalid JSON.", status) from None
    _diagnostic(provider, True, status, "OK")
    return payload


def get_odds_key():
    """Streamlit Secrets first, then the environment."""
    try:
        key = str(st.secrets.get("ODDS_API_KEY", "") or "").strip()
    except Exception:
        key = ""
    return key or os.getenv("ODDS_API_KEY", "").strip()


@st.cache_data(ttl=600, show_spinner=False)
def _odds_board(api_key: str) -> list:
    payload = _fetch("The Odds API", f"{ODDS_API_BASE}/sports/basketball_nba/odds",
                     {"apiKey": api_key, "regions": "us", "markets": "spreads,totals",
                      "oddsFormat": "american", "dateFormat": "iso"})
    if not isinstance(payload, list):
        raise ProviderError("invalid_schema", "The Odds API: unexpected response structure.")
    return payload


def _books(raw):
    """Keep well-formed markets and use the same team names as the schedule."""
    books = []
    for book in raw if isinstance(raw, list) else []:
        markets = []
        for market in (book.get("markets") or []) if isinstance(book, dict) else []:
            if not isinstance(market, dict) or not market.get("key"):
                continue
            outcomes = [{**o, "name": _team_name(o["name"])} for o in market.get("outcomes") or []
                        if isinstance(o, dict) and o.get("name") and o.get("point") is not None]
            markets.append({**market, "outcomes": outcomes})
        if markets:
            books.append({**book, "markets": markets})
    return books


def games_for_date(game_date: str, odds_api_key: str = "") -> list:
    """Games on a Central Time date. Raises ProviderError on failure; [] means none listed."""
    key = odds_api_key or get_odds_key()
    if not key:
        raise ProviderError("missing_key", "The Odds API: ODDS_API_KEY is not configured.")
    events = _odds_board(key)
    games, seen, bad = [], set(), 0
    for event in events:
        try:
            start = datetime.fromisoformat(str(event["commence_time"]).replace("Z", "+00:00"))
            local = start.astimezone(CT).date().isoformat()
            event_id = str(event["id"])
            home, away = _team_name(event["home_team"]), _team_name(event["away_team"])
            if not (event_id and home and away and start.tzinfo):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            bad += 1
            continue
        if local != game_date or event_id in seen or (home, away) in seen:
            continue
        seen.update({event_id, (home, away)})
        games.append({"id": event_id, "gameId": event_id, "odds_api_event_id": event_id,
                      "gameTimeUTC": start.isoformat(), "gameStatusText": "Listed",
                      "homeTeam": {"teamName": home, "teamTricode": ABBR.get(home)},
                      "awayTeam": {"teamName": away, "teamTricode": ABBR.get(away)},
                      "bookmakers": _books(event.get("bookmakers")),
                      "schedule_source": "The Odds API"})
    if events and bad == len(events):
        raise ProviderError("invalid_schema", "The Odds API: no usable events in the response.")
    return sorted(games, key=lambda g: g["gameTimeUTC"])


def _season_label(season):
    if isinstance(season, str) and "-" in season:
        return season
    return f"{int(season)}-{(int(season) + 1) % 100:02d}"


@st.cache_data(ttl=86400, show_spinner=False)
def teams() -> list:
    return [dict(x) for x in TEAM_BY_ID.values()]


@st.cache_data(ttl=3600, show_spinner=False)
def roster(team_ids: tuple, season=None) -> list:
    out = []
    for team_id in team_ids:
        team = TEAM_BY_ID.get(int(team_id))
        if not team:
            continue
        code = ESPN_ABBR.get(team["abbreviation"], team["abbreviation"]).lower()
        payload = _fetch("ESPN", f"{ESPN_SITE}/teams/{code}/roster")
        athletes = payload.get("athletes") if isinstance(payload, dict) else None
        if not isinstance(athletes, list):
            raise ProviderError("invalid_schema", "ESPN: roster response had no athletes list.")
        for a in athletes:
            if not isinstance(a, dict) or not str(a.get("id", "")).isdigit():
                continue
            out.append({"id": int(a["id"]), "first_name": a.get("firstName", ""),
                        "last_name": a.get("lastName", ""), "team": dict(team),
                        "position": (a.get("position") or {}).get("abbreviation", ""),
                        "jersey_number": a.get("jersey"), "source": "ESPN"})
    return out


def _number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return 0.0


def parse_gamelog(payload) -> list:
    """ESPN athlete gamelog to the app's log rows, newest first, regular season only."""
    if not isinstance(payload, dict):
        raise ProviderError("invalid_schema", "ESPN: unexpected game log response.")
    if not payload.get("seasonTypes"):
        return []
    labels, events = payload.get("labels"), payload.get("events")
    if not isinstance(labels, list) or not isinstance(events, dict) or not {"MIN", "PTS", "REB", "AST"} <= set(labels):
        raise ProviderError("invalid_schema", "ESPN: game log format was not recognised.")
    rows, seen = [], set()
    for season_type in payload["seasonTypes"]:
        if "regular" not in str(season_type.get("displayName", "")).lower():
            continue
        for category in season_type.get("categories") or []:
            for item in category.get("events") or []:
                event_id = str(item.get("eventId"))
                game, values = events.get(event_id), item.get("stats") or []
                if event_id in seen or not game or len(values) != len(labels):
                    continue
                seen.add(event_id)
                stat = dict(zip(labels, values))
                def split(label):
                    made, _, tried = str(stat.get(label, "")).partition("-")
                    return _number(made), _number(tried)
                def team_of(node):
                    code = str((node or {}).get("abbreviation", ""))
                    return ID_BY_ABBR.get(FROM_ESPN.get(code, code))
                mine, other = team_of(game.get("team")), team_of(game.get("opponent"))
                away = game.get("atVs") == "@"
                (fgm, fga), (fg3m, fg3a), (ftm, fta) = split("FG"), split("3PT"), split("FT")
                rows.append({"pts": _number(stat["PTS"]), "reb": _number(stat["REB"]),
                             "ast": _number(stat["AST"]), "min": str(stat["MIN"]),
                             "fgm": fgm, "fga": fga, "fg3m": fg3m, "fg3a": fg3a, "ftm": ftm, "fta": fta,
                             "stl": _number(stat.get("STL")), "blk": _number(stat.get("BLK")),
                             "tov": _number(stat.get("TO")),
                             "pf": _number(stat.get("PF")) if "PF" in stat else None,
                             "team": dict(TEAM_BY_ID.get(mine, {"id": mine})),
                             "game": {"id": event_id, "date": _us_date(game.get("gameDate")),
                                      "home_team_id": other if away else mine,
                                      "visitor_team_id": mine if away else other},
                             "source": "ESPN"})
    return sorted(rows, key=lambda r: r["game"]["date"], reverse=True)


@st.cache_data(ttl=3600, show_spinner=False)
def _player_log(player_id: int, season: int) -> list:
    start = int(_season_label(season).split("-")[0])  # ESPN names a season by its end year
    return parse_gamelog(_fetch("ESPN", f"{ESPN_WEB}/athletes/{player_id}/gamelog", {"season": start + 1}))


def _us_date(raw):
    """ESPN stamps games in UTC, so an evening game would show as the next day. Use the Central date."""
    text = str(raw or "")
    try:
        when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text[:10]
    return when.astimezone(ZoneInfo("America/Chicago")).date().isoformat() if when.tzinfo else text[:10]


def logs(ids: tuple, season) -> dict:
    """Per-player logs. One failed player is left empty; if all fail, raise."""
    def one(player_id):
        try:
            return player_id, _player_log(int(player_id), season), None
        except ProviderError as error:
            return player_id, [], error
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(one, ids))
    if results and all(error for _, _, error in results):
        raise results[0][2]
    return {player_id: rows for player_id, rows, _ in results}


def _current_season_start():
    d = date.today()
    return d.year if d.month >= 10 else d.year - 1


def _date_sort_key(raw):
    text = str(raw or "")
    for fmt in ("%Y-%m-%d", "%b %d, %Y", "%m/%d/%Y", "%Y-%m-%dT%H:%M:%S"):
        try: return datetime.strptime(text[:len(datetime.now().strftime(fmt))], fmt).timestamp()
        except ValueError: pass
    try: return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError: return 0.0


@st.cache_data(ttl=3600, show_spinner=False)
def defensive_logs(team_ids: tuple, season: int, limit: int = 15):
    # No league-wide defence-versus-position sample is available, so none is invented.
    return {int(t): {} for t in team_ids}, {}


def clear_provider_cache():
    for fn in (todays_starters, injury_report, _odds_board, teams, roster, _player_log, defensive_logs):
        fn.clear()


def rank_defense(entries) -> dict:
    """entries: (position, log row). Returns {position: {team_id: {stat: (allowed per game, rank)}}}.
    Rank 1 allows the least (toughest), 30 the most."""
    totals, games = {}, {}
    for group, row in entries:
        game, mine = row["game"], row["team"].get("id")
        opponent = game["visitor_team_id"] if game["home_team_id"] == mine else game["home_team_id"]
        if not opponent or _number(row["min"]) <= 0:
            continue
        games.setdefault(opponent, set()).add(game["id"])
        bucket = totals.setdefault(group, {}).setdefault(opponent, {"PTS": 0, "REB": 0, "AST": 0})
        for stat in bucket:
            bucket[stat] += row[stat.lower()]
    result = {}
    for group, by_team in totals.items():
        for stat in ("PTS", "REB", "AST"):
            ordered = sorted(by_team, key=lambda t: by_team[t][stat] / len(games[t]))
            for rank, team in enumerate(ordered, 1):
                result.setdefault(group, {}).setdefault(team, {})[stat] = (by_team[team][stat] / len(games[team]), rank)
    return result


@st.cache_data(ttl=21600, show_spinner=False)
def league_defense(season: int) -> dict:
    players = roster(tuple(TEAM_BY_ID), season)

    def one(player):
        letters = str(player["position"]).upper()
        group = "C" if letters == "C" else "G" if "G" in letters else "F" if "F" in letters else None
        try:
            return group, _player_log(player["id"], season), False
        except ProviderError:
            return group, [], True

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(one, players))
    failed = sum(bad for _, _, bad in results)
    if failed > len(players) * 0.05:  # partial data would give wrong ranks
        raise ProviderError("incomplete", f"ESPN: {failed} of {len(players)} player logs failed. Try again shortly.")
    return rank_defense((group, row) for group, rows, _ in results if group for row in rows)


def parse_injuries(payload) -> dict:
    """{team name: {player name key: {name, status, note}}} from ESPN's injury feed."""
    teams_list = payload.get("injuries") if isinstance(payload, dict) else None
    if not isinstance(teams_list, list):
        raise ProviderError("invalid_schema", "ESPN: injury report format was not recognised.")
    report, total, parsed = {}, 0, 0
    for team in teams_list:
        for item in team.get("injuries") or []:
            total += 1
            name = (item.get("athlete") or {}).get("displayName")
            listed = str(item.get("status") or "")
            if not name or not listed:
                continue
            parsed += 1
            low = listed.lower()
            status = "out" if any(w in low for w in ("out", "doubtful", "suspen")) else "questionable"
            report.setdefault(_team_name(team.get("displayName")), {})[name_key(name)] = {
                "name": name, "status": status, "note": f"{listed}. {item.get('shortComment') or ''}".strip()}
    if total and not parsed:
        raise ProviderError("invalid_schema", "ESPN: injury report entries could not be read.")
    return report


@st.cache_data(ttl=600, show_spinner=False)
def injury_report() -> tuple:
    return parse_injuries(_fetch("ESPN", f"{ESPN_SITE}/injuries")), datetime.now(CT)


def parse_starters(payload):
    """{ESPN team code: [athlete ids marked as starters]} from a game summary. Empty before lineups post."""
    out = {}
    for block in (((payload or {}).get("boxscore") or {}).get("players") or []):
        code = str((block.get("team") or {}).get("abbreviation", ""))
        code = FROM_ESPN.get(code, code)
        ids = [int(a["athlete"]["id"]) for s in block.get("statistics") or [] for a in s.get("athletes") or []
               if a.get("starter") and str((a.get("athlete") or {}).get("id", "")).isdigit()]
        if ids:
            out[code] = ids
    return out


@st.cache_data(ttl=120, show_spinner=False)
def todays_starters(day: str, home_code: str):
    """Confirmed starters for one of today's games, or {} if ESPN has not posted them."""
    board = _fetch("ESPN", f"{ESPN_SITE}/scoreboard", {"dates": day.replace("-", "")})
    for event in (board or {}).get("events") or []:
        for comp in event.get("competitions") or []:
            codes = [str((c.get("team") or {}).get("abbreviation", "")) for c in comp.get("competitors") or []]
            if home_code in [FROM_ESPN.get(c, c) for c in codes]:
                return parse_starters(_fetch("ESPN", f"{ESPN_SITE}/summary", {"event": event.get("id")}))
    return {}


@st.cache_data(ttl=86400, show_spinner=False)
def game_starters(event_id: str):
    return parse_starters(_fetch("ESPN", f"{ESPN_SITE}/summary", {"event": event_id}))


def parse_scores(payload):
    """{(away team, home team): {state, away, home, clock}} from ESPN's scoreboard."""
    out = {}
    for event in (payload or {}).get("events") or []:
        for comp in event.get("competitions") or []:
            sides = {c.get("homeAway"): c for c in comp.get("competitors") or []}
            kind = ((comp.get("status") or event.get("status") or {}).get("type")) or {}
            if "home" not in sides or "away" not in sides or kind.get("state") not in ("in", "post"):
                continue
            names = tuple(_team_name((sides[s].get("team") or {}).get("displayName")) for s in ("away", "home"))
            out[names] = {"state": kind["state"], "clock": str(kind.get("shortDetail") or ""),
                          "away": str(sides["away"].get("score", "")), "home": str(sides["home"].get("score", ""))}
    return out


@st.cache_data(ttl=20, show_spinner=False)
def live_scores(day: str):
    return parse_scores(_fetch("ESPN", f"{ESPN_SITE}/scoreboard", {"dates": day.replace("-", "")}))


def parse_finals(payload):
    """Completed games on ESPN's scoreboard."""
    out = []
    for event in (payload or {}).get("events") or []:
        for comp in event.get("competitions") or []:
            sides = {c.get("homeAway"): c for c in comp.get("competitors") or []}
            kind = ((comp.get("status") or event.get("status") or {}).get("type")) or {}
            if "home" not in sides or "away" not in sides or not (kind.get("completed") or kind.get("state") == "post"):
                continue
            game = {"id": str(event.get("id"))}
            for where, side in sides.items():
                team = side.get("team") or {}
                code = str(team.get("abbreviation", ""))
                game[f"{where}_team"] = _team_name(team.get("displayName"))
                game[f"{where}_team_abbreviation"] = FROM_ESPN.get(code, code)
                game[f"{where}_score"] = str(side.get("score", ""))
            out.append(game)
    return out


@st.cache_data(ttl=300, show_spinner=False)
def final_games(day: str):
    return parse_finals(_fetch("ESPN", f"{ESPN_SITE}/scoreboard", {"dates": day.replace("-", "")}))


def parse_depth(payload) -> dict:
    """{athlete id: {PG/SG/SF/PF/C: his rank there}} from a depth chart."""
    best = {}
    def walk(node):
        if isinstance(node, list):
            for item in node:
                walk(item)
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            if key.lower() in ("pg", "sg", "sf", "pf", "c") and isinstance(value, dict) and isinstance(value.get("athletes"), list):
                for index, entry in enumerate(value["athletes"]):
                    athlete = entry.get("athlete") or entry
                    found = str(athlete.get("id") or "") or str(athlete.get("$ref", "")).split("?")[0].rsplit("/", 1)[-1]
                    if found.isdigit():
                        rank = entry.get("rank") or index + 1
                        spots = best.setdefault(int(found), {})
                        spots[key.upper()] = min(rank, spots.get(key.upper(), rank))
            else:
                walk(value)
    walk(payload)
    return best


# Spots set by hand where the depth chart gets him wrong, usually because he is filling in for someone.
POSITION_FIXES = {"anthony black": "PG", "brandon ingram": "SF"}


def pick_spot(spots, listed, name=""):
    """His one spot. A guard is always PG or SG and a forward always SF or PF, whatever spot he is filling
    on the depth chart. An exact listed position wins over the chart. None when neither says."""
    fixed = POSITION_FIXES.get(str(name).strip().lower())
    if fixed:
        return fixed
    letters = str(listed or "").upper()
    if letters in ("PG", "SG", "SF", "PF", "C"):
        return letters
    if not spots:
        return None
    order = ("PG", "SG", "SF", "PF", "C")
    best = min(spots, key=lambda spot: (spots[spot], order.index(spot)))
    own = ("PG", "SG") if "G" in letters else ("SF", "PF") if "F" in letters else ()
    if not own:
        return best
    fits = [spot for spot in own if spot in spots]
    if fits:
        return min(fits, key=lambda spot: (spots[spot], order.index(spot)))
    return "SG" if own[0] == "PG" else "SF" if order.index(best) < 2 else "PF"  # the nearest spot of his own kind


@st.cache_data(ttl=21600, show_spinner=False)
def depth_positions(team_ids: tuple) -> dict:
    """Exact positions where ESPN publishes a depth chart. Missing teams are simply left out."""
    out = {}
    for team_id in team_ids:
        team = TEAM_BY_ID.get(int(team_id))
        if not team:
            continue
        code = ESPN_ABBR.get(team["abbreviation"], team["abbreviation"]).lower()
        try:
            out.update(parse_depth(_fetch("ESPN", f"{ESPN_SITE}/teams/{code}/depthcharts")))
        except Exception:  # a label only; it must never stop the game from loading
            pass
    return out


def parse_pace(payload):
    """Possessions per team in one game (FGA - offensive rebounds + turnovers + 0.44*FTA), or None."""
    teams_box = ((payload or {}).get("boxscore") or {}).get("teams") or []
    found = []
    for block in teams_box:
        stats = {s.get("name"): str(s.get("displayValue", "")) for s in block.get("statistics") or []}
        try:
            fga = float(stats["fieldGoalsMade-fieldGoalsAttempted"].split("-")[1])
            fta = float(stats["freeThrowsMade-freeThrowsAttempted"].split("-")[1])
            found.append(fga - float(stats["offensiveRebounds"]) + float(stats.get("totalTurnovers") or stats["turnovers"]) + .44 * fta)
        except (KeyError, IndexError, ValueError):
            return None
    return sum(found) / 2 if len(found) == 2 else None


@st.cache_data(ttl=86400, show_spinner=False)
def _game_pace(event_id: str):
    return parse_pace(_fetch("ESPN", f"{ESPN_SITE}/summary", {"event": event_id}))


def team_pace(event_ids: tuple):
    """Average pace over a team's recent games, or None with fewer than 3 readable games."""
    def one(event_id):
        try:
            return _game_pace(event_id)
        except ProviderError:
            return None
    with ThreadPoolExecutor(max_workers=6) as pool:
        values = [v for v in pool.map(one, event_ids) if v]
    return sum(values) / len(values) if len(values) >= 3 else None


# ---- Kalshi: public player-prop prices. No key or account is needed, and it uses no odds credits. ----
KALSHI_HOSTS = ("https://api.elections.kalshi.com/trade-api/v2", "https://external-api.kalshi.com/trade-api/v2")
KALSHI_SERIES = {"PTS": "KXNBAPTS", "REB": "KXNBAREB", "AST": "KXNBAAST", "PRA": "KXNBAPRA"}


def _price(market, side):
    """Cost to buy that side, 0-1, or None when nobody is offering it."""
    value = market.get(f"{side}_ask_dollars")
    if value is None and market.get(f"{side}_ask") is not None:
        value = market[f"{side}_ask"] / 100
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if 0 < value < 1 else None


def parse_kalshi(markets, stat, day_code):
    """[{name, stat, need, yes, no}] for one date. need: 25 means "25+". day_code: like 26DEC31."""
    out = []
    for m in markets:
        parts = str(m.get("event_ticker") or "").split("-")
        if len(parts) < 2 or not parts[1].startswith(day_code):
            continue
        for label in (m.get("yes_sub_title"), m.get("title")):
            found = re.match(r"\s*([^:]+?)\s*:\s*(\d+)\s*\+", str(label or ""))
            if found:
                out.append({"name": found.group(1), "stat": stat, "need": int(found.group(2)),
                            "yes": _price(m, "yes"), "no": _price(m, "no")})
                break
    return out


def _kalshi_markets(series):
    for number, host in enumerate(KALSHI_HOSTS, 1):
        try:
            markets, cursor = [], ""
            for _ in range(10):
                params = {"series_ticker": series, "status": "open", "limit": 1000}
                if cursor:
                    params["cursor"] = cursor
                payload = _fetch("Kalshi", f"{host}/markets", params)
                markets += payload.get("markets") or []
                cursor = payload.get("cursor") or ""
                if not cursor:
                    break
            return markets
        except ProviderError:
            if number == len(KALSHI_HOSTS):
                raise


@st.cache_data(ttl=120, show_spinner=False)
def kalshi_props(day_code: str):
    """(parsed lines, markets seen, one example title, stats that failed) for a date."""
    lines, seen, example, failed = [], 0, "", []
    for stat, series in KALSHI_SERIES.items():
        try:
            markets = _kalshi_markets(series)
        except ProviderError:
            failed.append(stat)
            continue
        seen += len(markets)
        if markets and not example:
            example = f"{markets[0].get('event_ticker')} | {markets[0].get('yes_sub_title')}"
        lines += parse_kalshi(markets, stat, day_code)
    return lines, seen, example, failed
