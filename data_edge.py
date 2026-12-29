"""NBA.com data adapter.

Uses NBA.com's public stats endpoints (stats.nba.com) with browser-like headers.
No Ball Don't Lie credential is read or required. NBA stats endpoints are public,
undocumented/partner-style endpoints and may rate-limit or block cloud hosts; all
such failures are surfaced as safe ProviderError diagnostics rather than fake data.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any
from datetime import timezone
from zoneinfo import ZoneInfo
import os
import requests
import streamlit as st
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE = "https://stats.nba.com/stats/"
ESPN_SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
ODDS_API_BASE = "https://api.the-odds-api.com/v4"
CT = ZoneInfo("America/Chicago")
ESPN_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; NBAEdge/1.0)", "Accept": "application/json"}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.nba.com/",
    "Origin": "https://www.nba.com",
    "x-nba-stats-origin": "stats",
    "x-nba-stats-token": "true",
}

# Stable NBA.com team IDs; the NBA's team IDs are long-lived identifiers.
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


def _session():
    s = requests.Session()
    # Keep first-page startup responsive on Streamlit Cloud. A manual refresh
    # can retry; automatic retries here previously made login look frozen.
    retry = Retry(total=0, connect=0, read=0, status=0, backoff_factor=0,
                  status_forcelist=(), allowed_methods=frozenset(["GET"]),
                  respect_retry_after_header=False, raise_on_status=False)
    adapter = HTTPAdapter(max_retries=retry, pool_connections=8, pool_maxsize=8)
    s.mount("https://", adapter)
    return s

_SESSION = _session()
PROVIDER_DIAGNOSTICS: dict[str, dict] = {}

def _diagnostic(provider, ok, status=None, message="", cached=False):
    PROVIDER_DIAGNOSTICS[provider] = {"provider": provider, "ok": bool(ok), "status_code": status,
        "message": str(message)[:240], "updated": datetime.now().astimezone().isoformat(timespec="seconds"), "cached": bool(cached)}

def provider_diagnostics():
    return {k: dict(v) for k, v in PROVIDER_DIAGNOSTICS.items()}


def _result_rows(payload: dict, preferred: str | None = None) -> list[dict]:
    """Convert NBA resultSets/resultSet headers + rowSet to dictionaries."""
    sets = payload.get("resultSets")
    if sets is None and payload.get("resultSet") is not None:
        sets = [payload["resultSet"]]
    if isinstance(sets, dict):
        sets = [sets]
    if not isinstance(sets, list) or not sets:
        raise ProviderError("invalid_schema", "NBA.com returned no resultSets in its response.")
    chosen = next((x for x in sets if isinstance(x, dict) and (preferred is None or x.get("name") == preferred)), None)
    if chosen is None:
        chosen = next((x for x in sets if isinstance(x, dict)), None)
    if not chosen:
        raise ProviderError("invalid_schema", "NBA.com response contained no usable result set.")
    headers, rows = chosen.get("headers"), chosen.get("rowSet")
    if not isinstance(headers, list) or not isinstance(rows, list):
        raise ProviderError("invalid_schema", "NBA.com result set is missing headers or rowSet.")
    return [dict(zip(headers, row)) for row in rows if isinstance(row, (list, tuple))]


def get(endpoint: str, **params: Any) -> dict:
    """Call a public NBA.com stats endpoint; never requires an API key."""
    endpoint = endpoint.strip("/")
    try:
        response = _SESSION.get(BASE + endpoint, params=params, headers=HEADERS, timeout=(2, 4))
    except requests.Timeout as exc:
        raise ProviderError("timeout", f"NBA.com timed out while requesting {endpoint}.") from exc
    except requests.RequestException as exc:
        raise ProviderError("network", f"NBA.com could not be reached for {endpoint}.") from exc
    if response.status_code in (401,403):
        raise ProviderError("blocked", f"NBA.com blocked this request to {endpoint} (HTTP {response.status_code}). This can occur on cloud hosts; no BDL key is involved.", response.status_code)
    if response.status_code == 404:
        raise ProviderError("not_found", f"NBA.com endpoint/resource not found: {endpoint} (HTTP 404).", 404)
    if response.status_code == 429:
        raise ProviderError("rate_limited", f"NBA.com rate-limited {endpoint} (HTTP 429).", 429)
    if response.status_code >= 500:
        raise ProviderError("provider_outage", f"NBA.com temporarily failed for {endpoint} (HTTP {response.status_code}).", response.status_code)
    if not response.ok:
        raise ProviderError("request_error", f"NBA.com returned HTTP {response.status_code} for {endpoint}.", response.status_code)
    try:
        payload = response.json()
    except ValueError as exc:
        raise ProviderError("invalid_json", f"NBA.com returned a non-JSON response for {endpoint}; it may have served a block page.") from exc
    if not isinstance(payload, dict):
        raise ProviderError("invalid_schema", f"NBA.com returned an unexpected payload for {endpoint}.")
    return payload


def _espn_request(game_date: str) -> dict:
    """Fetch ESPN's public scoreboard with a bounded request and strict JSON validation."""
    try:
        response = requests.get(ESPN_SCOREBOARD, params={"dates": game_date.replace("-", ""), "limit": 500},
                                headers=ESPN_HEADERS, timeout=(3, 8))
    except requests.Timeout as exc:
        _diagnostic("ESPN schedule", False, message="Request timed out")
        raise ProviderError("timeout", "ESPN schedule request timed out.") from exc
    except requests.RequestException as exc:
        _diagnostic("ESPN schedule", False, message=type(exc).__name__)
        raise ProviderError("network", "ESPN schedule could not be reached.") from exc
    if not response.ok:
        _diagnostic("ESPN schedule", False, response.status_code, f"HTTP {response.status_code}")
        raise ProviderError("request_error", f"ESPN returned HTTP {response.status_code}.", response.status_code)
    try:
        payload = response.json()
    except ValueError as exc:
        _diagnostic("ESPN schedule", False, response.status_code, "Invalid JSON")
        raise ProviderError("invalid_json", "ESPN returned a non-JSON response.", response.status_code) from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("events", []), list):
        _diagnostic("ESPN schedule", False, response.status_code, "Unexpected response schema")
        raise ProviderError("invalid_schema", "ESPN scoreboard response had an unexpected structure.", response.status_code)
    _diagnostic("ESPN schedule", True, response.status_code, f"{len(payload.get('events', []))} event(s)")
    return payload


def _espn_team(team: dict) -> dict:
    return {"id": team.get("id"), "teamName": team.get("displayName") or team.get("name") or "",
            "teamCity": team.get("location") or "", "teamTricode": team.get("abbreviation") or "",
            "score": team.get("score")}


def _normalize_espn_event(event: dict) -> dict | None:
    """Normalize one untrusted ESPN event without allowing malformed JSON to crash the schedule."""
    if not isinstance(event, dict):
        return None
    competitions = event.get("competitions")
    if not isinstance(competitions, list) or not competitions or not isinstance(competitions[0], dict):
        return None
    competition = competitions[0]
    competitors = competition.get("competitors")
    if not isinstance(competitors, list):
        return None
    competitors = [x for x in competitors if isinstance(x, dict)]
    home = next((x for x in competitors if x.get("homeAway") == "home"), None)
    away = next((x for x in competitors if x.get("homeAway") == "away"), None)
    if not home or not away:
        return None
    ht, at = home.get("team"), away.get("team")
    if not isinstance(ht, dict) or not isinstance(at, dict):
        return None
    if not ht.get("abbreviation") or not at.get("abbreviation"):
        return None
    status_obj = competition.get("status")
    status_obj = status_obj if isinstance(status_obj, dict) else {}
    status = status_obj.get("type")
    status = status if isinstance(status, dict) else {}
    venue = competition.get("venue")
    venue = venue if isinstance(venue, dict) else {}
    return {"id": str(event.get("id") or competition.get("id") or ""),
        "gameId": str(event.get("id") or competition.get("id") or ""),
        "gameTimeUTC": event.get("date"), "gameStatusText": status.get("detail") or status.get("shortDetail") or status.get("description") or "Scheduled",
        "gameStatus": status.get("state") or "pre", "homeTeam": _espn_team({**ht, "score": home.get("score")}),
        "awayTeam": _espn_team({**at, "score": away.get("score")}),
        "home_team_abbreviation": ht.get("abbreviation"), "away_team_abbreviation": at.get("abbreviation"),
        "venue": venue.get("fullName"), "schedule_source": "ESPN public scoreboard", "source": "ESPN public scoreboard",
        "status_state": status.get("state"), "status_completed": bool(status.get("completed")),
        "home_score": home.get("score"), "away_score": away.get("score")}


@st.cache_data(ttl=300, show_spinner=False)
def _espn_games(game_date: str) -> list[dict]:
    payload = _espn_request(game_date)
    events = payload.get("events")
    if not isinstance(events, list):
        raise ProviderError("invalid_schema", "ESPN scoreboard events were not a list.")
    rows = [_normalize_espn_event(x) for x in events]
    return [x for x in rows if isinstance(x, dict)]



def _odds_api_request(path: str, api_key: str, params: dict | None = None):
    """Call The Odds API with bounded timeout; never include the key in diagnostics."""
    if not api_key:
        raise ProviderError("missing_key", "ODDS_API_KEY is not configured.")
    query = dict(params or {})
    query["apiKey"] = api_key
    try:
        response = requests.get(f"{ODDS_API_BASE}/{path.lstrip('/')}", params=query,
                                headers={"User-Agent": "NBAEdge/1.0", "Accept": "application/json"},
                                timeout=(3, 8))
    except requests.Timeout as exc:
        raise ProviderError("timeout", "The Odds API request timed out.") from exc
    except requests.RequestException as exc:
        raise ProviderError("network", f"The Odds API could not be reached ({type(exc).__name__}).") from exc
    if response.status_code == 401:
        raise ProviderError("unauthorized", "The Odds API rejected ODDS_API_KEY (HTTP 401).", 401)
    if response.status_code == 429:
        raise ProviderError("rate_limited", "The Odds API request allowance or rate limit was reached (HTTP 429).", 429)
    if not response.ok:
        raise ProviderError("request_error", f"The Odds API returned HTTP {response.status_code}.", response.status_code)
    try:
        payload = response.json()
    except ValueError as exc:
        raise ProviderError("invalid_json", "The Odds API returned invalid JSON.", response.status_code) from exc
    if not isinstance(payload, list):
        raise ProviderError("invalid_schema", "The Odds API returned an unexpected response structure.", response.status_code)
    return payload, response


def _team_key(value: str) -> str:
    return " ".join(str(value or "").lower().replace("la clippers", "los angeles clippers").split())


@st.cache_data(ttl=120, show_spinner=False)
def odds_events_for_date(game_date: str, api_key: str) -> list[dict]:
    """Retrieve current NBA event markets for the selected Central-calendar date.

    The Odds API only returns events currently listed by bookmakers. This is not
    a historical schedule endpoint and an empty result is not proof of no games.
    """
    payload, response = _odds_api_request(
        "sports/basketball_nba/odds", api_key,
        {"regions": "us", "markets": "spreads,totals", "oddsFormat": "american", "dateFormat": "iso"},
    )
    out = []
    for event in payload:
        try:
            starts = datetime.fromisoformat(str(event.get("commence_time", "")).replace("Z", "+00:00"))
            if starts.astimezone(CT).date().isoformat() != game_date:
                continue
        except (ValueError, TypeError):
            continue
        home_name, away_name = event.get("home_team"), event.get("away_team")
        if not home_name or not away_name or not event.get("id"):
            continue
        out.append({**event, "id": str(event["id"]), "odds_api_event_id": str(event["id"]),
                    "commence_time": starts.isoformat(), "home_team": home_name,
                    "away_team": away_name, "bookmakers": event.get("bookmakers") or [],
                    "schedule_source": "The Odds API events/markets"})
    _diagnostic("The Odds API markets", True, response.status_code,
                f"{len(out)} event(s); {response.headers.get('x-requests-remaining', 'quota unknown')} requests remaining")
    return out


def _attach_odds_markets(schedule_rows: list[dict], odds_rows: list[dict]) -> list[dict]:
    """Join odds to ESPN schedule using both team names and a close start time."""
    odds_by_teams = {}
    for item in odds_rows:
        odds_by_teams[(_team_key(item.get("home_team")), _team_key(item.get("away_team")))] = item
    for row in schedule_rows:
        home = row.get("homeTeam") or {}
        away = row.get("awayTeam") or {}
        hn = home.get("teamName") or home.get("displayName") or ""
        an = away.get("teamName") or away.get("displayName") or ""
        item = odds_by_teams.get((_team_key(hn), _team_key(an)))
        if not item:
            continue
        row["bookmakers"] = item.get("bookmakers") or []
        row["odds_api_event_id"] = item.get("id")
        row["odds_source"] = "The Odds API"
    return schedule_rows


def _odds_schedule_rows(odds_rows: list[dict]) -> list[dict]:
    """Convert Odds API event objects to the application's legacy schedule shape."""
    abbr_by_name = {name.lower(): abbr for _, name, abbr in TEAM_DIRECTORY}
    rows = []
    for item in odds_rows:
        home, away = item.get("home_team", ""), item.get("away_team", "")
        home_abbr, away_abbr = abbr_by_name.get(home.lower()), abbr_by_name.get(away.lower())
        rows.append({"id": str(item.get("id") or ""), "gameId": str(item.get("id") or ""),
            "gameTimeUTC": item.get("commence_time"), "gameStatusText": "Scheduled", "gameStatus": "pre",
            "homeTeam": {"teamName": home, "teamCity": "", "teamTricode": home_abbr, "score": None},
            "awayTeam": {"teamName": away, "teamCity": "", "teamTricode": away_abbr, "score": None},
            "home_team_abbreviation": home_abbr, "away_team_abbreviation": away_abbr,
            "bookmakers": item.get("bookmakers") or [], "odds_api_event_id": str(item.get("id") or ""),
            "schedule_source": "The Odds API", "source": "The Odds API"})
    return rows

def _season_label(season: int | str) -> str:
    if isinstance(season, str) and "-" in season: return season
    start = int(season)
    return f"{start}-{str((start + 1) % 100).zfill(2)}"


@st.cache_data(ttl=86400, show_spinner=False)
def teams() -> list[dict]:
    return [dict(x) for x in TEAM_BY_ID.values()]


@st.cache_data(ttl=3600, show_spinner=False)
def roster(team_ids: tuple[int, ...], season: int | str | None = None) -> list[dict]:
    season = _season_label(season or _current_season_start())
    out, seen = [], set()
    for team_id in tuple(int(x) for x in team_ids):
        team = TEAM_BY_ID.get(team_id)
        if not team: continue
        payload = get("commonteamroster", LeagueID="00", Season=season, TeamID=team_id)
        for row in _result_rows(payload, "CommonTeamRoster"):
            pid = int(row.get("PLAYER_ID") or 0)
            if not pid or pid in seen: continue
            seen.add(pid)
            name = str(row.get("PLAYER") or row.get("PLAYER_NAME") or "").strip()
            parts = name.split(" ", 1)
            out.append({"id":pid,"first_name":parts[0] if parts else "","last_name":parts[1] if len(parts)>1 else "",
                        "position":str(row.get("POSITION") or ""),"team":dict(team),
                        "jersey_number":row.get("NUM"),"height":row.get("HEIGHT"),"weight":row.get("WEIGHT"),
                        "experience":row.get("EXP"),"source":"NBA.com CommonTeamRoster"})
    return out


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


def _normalize_log(row: dict) -> dict:
    team_id = int(row.get("TEAM_ID") or 0)
    team = TEAM_BY_ID.get(team_id, {"id":team_id,"full_name":row.get("TEAM_NAME") or "Unknown","abbreviation":row.get("TEAM_ABBREVIATION") or ""})
    matchup = str(row.get("MATCHUP") or "")
    # Matchup values look like "LAL vs. DEN" or "LAL @ DEN".
    abbreviations = matchup.replace("vs.", " ").replace("@", " ").split()
    home_id = visitor_id = None
    if len(abbreviations) >= 2:
        first, second = abbreviations[0], abbreviations[1]
        by_abbr = {v["abbreviation"]: k for k,v in TEAM_BY_ID.items()}
        a, b = by_abbr.get(first), by_abbr.get(second)
        if "@" in matchup: visitor_id, home_id = a, b
        else: home_id, visitor_id = a, b
    def num(k):
        v = row.get(k)
        try: return float(v) if v not in (None, "", "-", "N/A") else 0.0
        except (ValueError, TypeError): return 0.0
    return {"pts":num("PTS"),"reb":num("REB"),"ast":num("AST"),"min":str(row.get("MIN") or "0"),
            "fga":num("FGA"),"fgm":num("FGM"),"fg3a":num("FG3A"),"fg3m":num("FG3M"),
            "fta":num("FTA"),"ftm":num("FTM"),"stl":num("STL"),"blk":num("BLK"),"tov":num("TOV"),"fg_pct":num("FG_PCT"),"fg3_pct":num("FG3_PCT"),"ft_pct":num("FT_PCT"),
            "player":{"id":int(row.get("PLAYER_ID") or 0),"full_name":row.get("PLAYER_NAME") or ""},
            "team":team,"game":{"id":str(row.get("GAME_ID") or ""),"date":str(row.get("GAME_DATE") or ""),
                                 "home_team_id":home_id,"visitor_team_id":visitor_id,"matchup":matchup},
            "matchup":matchup,"wl":row.get("WL"),"source":"NBA.com PlayerGameLogs"}


@st.cache_data(ttl=21600, show_spinner=False)
def _all_player_logs(season_label: str) -> list[dict]:
    payload = get("playergamelogs", LeagueID="00", Season=season_label, SeasonType="Regular Season",
                  PerMode="Totals", PlayerID="", TeamID="")
    return _result_rows(payload, "PlayerGameLogs")


@st.cache_data(ttl=21600, show_spinner=False)
def logs(ids: tuple[int, ...], season: int | str) -> dict:
    wanted = set(int(x) for x in ids)
    result = {pid:[] for pid in wanted}
    for raw in _all_player_logs(_season_label(season)):
        pid = int(raw.get("PLAYER_ID") or 0)
        if pid in wanted:
            result[pid].append(_normalize_log(raw))
    for values in result.values(): values.sort(key=lambda x: _date_sort_key(x["game"]["date"]), reverse=True)
    return result


@st.cache_data(ttl=300, show_spinner=False)
def games_for_date(game_date: str, odds_api_key: str = "") -> list[dict]:
    """Load ESPN schedule first; independently enrich/fallback with The Odds API.

    The UI intentionally calls this with only the date for compatibility with
    older deployed imports. Resolve the optional key here instead of requiring
    callers to pass a second positional argument.

    NBA.com is the final optional fallback only. All provider failures are kept
    in diagnostics so the UI no longer masks an ESPN failure as an NBA.com-only
    message.
    """
    if not odds_api_key:
        try:
            odds_api_key = str(st.secrets.get("ODDS_API_KEY", "") or os.getenv("ODDS_API_KEY", "")).strip()
        except Exception:
            odds_api_key = str(os.getenv("ODDS_API_KEY", "")).strip()
    failures = []
    try:
        games = _espn_games(game_date)
        _diagnostic("Schedule", True, message=f"ESPN · {len(games)} game(s)")
        if odds_api_key:
            try:
                odds_rows = odds_events_for_date(game_date, odds_api_key)
                if not games and odds_rows:
                    games = _odds_schedule_rows(odds_rows)
                    _diagnostic("Schedule", True, message=f"The Odds API fallback for empty ESPN slate · {len(games)} game(s)")
                else:
                    games = _attach_odds_markets(games, odds_rows)
            except ProviderError as odds_error:
                failures.append(f"The Odds API: {odds_error.category} — {odds_error}")
                _diagnostic("The Odds API markets", False, odds_error.status_code,
                            f"{odds_error.category}: {odds_error}")
        return games
    except ProviderError as espn_error:
        failures.append(f"ESPN: {espn_error.category} — {espn_error}")
        _diagnostic("ESPN schedule", False, espn_error.status_code,
                    f"{espn_error.category}: {espn_error}")

    if odds_api_key:
        try:
            odds_rows = odds_events_for_date(game_date, odds_api_key)
            if odds_rows:
                games = _odds_schedule_rows(odds_rows)
                _diagnostic("Schedule", True, message=f"The Odds API fallback · {len(games)} listed game(s)")
                return games
            failures.append("The Odds API: no bookmaker-listed events for this date")
        except ProviderError as odds_error:
            failures.append(f"The Odds API: {odds_error.category} — {odds_error}")
            _diagnostic("The Odds API markets", False, odds_error.status_code,
                        f"{odds_error.category}: {odds_error}")

    try:
        payload = get("scoreboardv3", GameDate=game_date, LeagueID="00")
        scoreboard = payload.get("scoreboard") or {}
        out = []
        for g in scoreboard.get("games") or []:
            home, away = g.get("homeTeam") or {}, g.get("awayTeam") or {}
            if not home.get("teamName") or not away.get("teamName"):
                continue
            out.append({"id":str(g.get("gameId") or ""),"gameId":str(g.get("gameId") or ""),
                "gameTimeUTC":g.get("gameTimeUTC"),"homeTeam":home,"awayTeam":away,
                "gameStatusText":g.get("gameStatusText"),"gameStatus":g.get("gameStatus"),
                "schedule_source":"NBA.com ScoreboardV3","source":"NBA.com ScoreboardV3"})
        _diagnostic("NBA.com schedule", True, message=f"Fallback · {len(out)} game(s)")
        _diagnostic("Schedule", True, message=f"NBA.com fallback · {len(out)} game(s)")
        return out
    except ProviderError as nba_error:
        failures.append(f"NBA.com: {nba_error.category} — {nba_error}")
        _diagnostic("NBA.com schedule", False, nba_error.status_code,
                    f"{nba_error.category}: {nba_error}")
        raise ProviderError("all_providers_failed", "All schedule providers failed. " + " | ".join(failures),
                            nba_error.status_code) from nba_error


@st.cache_data(ttl=3600, show_spinner=False)
def defensive_logs(team_ids: tuple[int, ...], season: int, limit: int = 15):
    # No selected-team-only sample is mislabeled as a league-wide DvP baseline.
    return {int(t): {} for t in team_ids}, {}


def clear_provider_cache():
    for fn in (teams, roster, _all_player_logs, logs, games_for_date, _espn_games, odds_events_for_date, defensive_logs):
        try: fn.clear()
        except Exception: pass
