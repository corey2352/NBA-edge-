"""Pure logic: no network, no UI."""
import math
from datetime import datetime
from statistics import median, median_low, multimode
from zoneinfo import ZoneInfo

CT = ZoneInfo("America/Chicago")


def implied_totals(total, home_spread):
    """Return (home, away). Negative home_spread means the home team is favored."""
    return (total - home_spread) / 2, (total + home_spread) / 2


def parse_games(events, day):
    """Turn The Odds API events into one consensus row per game on a Central date."""
    games = []
    for e in events:
        start = datetime.fromisoformat(e["commence_time"].replace("Z", "+00:00")).astimezone(CT)
        if start.date() != day:
            continue
        spreads, totals, updates = [], [], []
        for book in e.get("bookmakers", []):
            for m in book.get("markets", []):
                for o in m["outcomes"]:
                    if m["key"] == "spreads" and o["name"] == e["home_team"]:
                        spreads.append(o["point"])
                    elif m["key"] == "totals" and o["name"] == "Over":
                        totals.append(o["point"])
                if m.get("last_update"):
                    updates.append(m["last_update"])
        spread = median(spreads) if spreads else None
        total = median(totals) if totals else None
        implied = implied_totals(total, spread) if spread is not None and total is not None else (None, None)
        games.append({
            "home": e["home_team"], "away": e["away_team"], "start": start,
            "spread": spread, "total": total,
            "home_implied": implied[0], "away_implied": implied[1],
            "updated": max(updates) if updates else None,
        })
    return sorted(games, key=lambda g: g["start"])


STATS = {"PTS": ("pts",), "REB": ("reb",), "AST": ("ast",), "PRA": ("pts", "reb", "ast"),
         "PR": ("pts", "reb"), "PA": ("pts", "ast"), "RA": ("reb", "ast")}


def minutes(game):
    """Parse provider minute strings without discarding seconds (e.g. 34:30)."""
    raw = str(game.get("min") or "0").strip()
    if not raw or raw in ("-", "DNP"):
        return 0.0
    try:
        if ":" in raw:
            whole, seconds = raw.split(":", 1)
            return max(0.0, float(whole) + float(seconds) / 60.0)
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return 0.0


def project(played, stat):
    """Expected minutes (recent games count more) times per-minute rate."""
    played = [g for g in played if minutes(g) > 0]
    if not played:
        return 0.0, 0.0
    mins = [minutes(g) for g in played]
    expected = 0.6 * sum(mins[:5]) / len(mins[:5]) + 0.4 * sum(mins[:15]) / len(mins[:15])
    rate = sum(g[k] for g in played[:20] for k in STATS[stat]) / sum(mins[:20])
    return expected * rate, expected


def hit_rate(values, line):
    """Over percentage, ignoring pushes."""
    decided = [v for v in values if v != line]
    return round(100 * sum(v > line for v in decided) / len(decided)) if decided else None


def check_leg(logs, stat, line, side):
    """logs: box-score rows, newest first. Returns (projection, chance %, color, games)."""
    played = [g for g in logs if minutes(g) > 0]
    values = [sum(g[k] for k in STATS[stat]) for g in played]
    if len(values) < 10:
        return None, None, "gray", len(values)
    recent = values[:10]
    projection = project(played, stat)[0]
    over = sum(v > line for v in values) + sum(v > line for v in recent)
    under = sum(v < line for v in values) + sum(v < line for v in recent)
    wins = over if side == "over" else under
    chance = round(100 * (wins + 1) / (over + under + 2))  # recent games count twice
    color = "green" if chance >= 57 else "red" if chance <= 43 else "orange"
    return round(projection, 1), chance, color, len(values)


def parse_props(event, market):
    """Median line per player for one prop market, across books."""
    lines = {}
    for book in event.get("bookmakers", []):
        for m in book.get("markets", []):
            if m["key"] == market:
                for o in m["outcomes"]:
                    if o["name"] == "Over":
                        lines.setdefault(o["description"], []).append(o["point"])
    return {player: median_low(multimode(points)) for player, points in lines.items()}



def normalize_nba_game(row):
    """Normalize schedule records to the existing event shape."""
    from datetime import timezone
    if not isinstance(row, dict):
        return None
    home, away = row.get("homeTeam"), row.get("awayTeam")
    home = home if isinstance(home, dict) else {}
    away = away if isinstance(away, dict) else {}
    home_name = home.get("displayName") or home.get("teamName") or ""
    away_name = away.get("displayName") or away.get("teamName") or ""
    if home.get("teamCity") and home_name == home.get("teamName"):
        home_name = f"{home['teamCity']} {home_name}"
    if away.get("teamCity") and away_name == away.get("teamName"):
        away_name = f"{away['teamCity']} {away_name}"
    if not home_name or not away_name:
        return None
    raw_start = row.get("gameTimeUTC") or row.get("gameEt") or row.get("gameTime")
    if raw_start:
        try:
            start = datetime.fromisoformat(str(raw_start).replace("Z", "+00:00"))
            if start.tzinfo is None:
                start = start.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError, OverflowError):
            return None
    else:
        raw_date = str(row.get("gameDate") or row.get("gameDateEst") or "")[:10]
        if not raw_date:
            return None
        start = datetime.fromisoformat(raw_date).replace(tzinfo=timezone.utc)
    status = row.get("gameStatusText") or row.get("gameStatus") or "Scheduled"
    home_abbr = home.get("teamTricode") or home.get("abbreviation") or row.get("home_team_abbreviation")
    away_abbr = away.get("teamTricode") or away.get("abbreviation") or row.get("away_team_abbreviation")
    return {"id":str(row.get("gameId") or row.get("id") or ""),
            "commence_time":start.isoformat(), "home_team":home_name, "away_team":away_name,
            "home_team_abbreviation":home_abbr, "away_team_abbreviation":away_abbr,
            "home_score":home.get("score", row.get("home_score")),
            "away_score":away.get("score", row.get("away_score")),
            "venue":row.get("venue"), "bookmakers":row.get("bookmakers") or [],
            "odds_api_event_id":row.get("odds_api_event_id"), "schedule_status":str(status),
            "schedule_state":row.get("status_state") or row.get("gameStatus"),
            "schedule_completed":row.get("status_completed"),
            "schedule_source":row.get("schedule_source") or row.get("source") or "Schedule provider"}


# Backward-compatible alias for old tests and external integrations.
normalize_bdl_game = normalize_nba_game


def name_key(name):
    """One spelling for matching names across ESPN and sportsbooks."""
    import unicodedata
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    words = "".join(c if c.isalnum() or c == " " else "" if c in ".'" else " " for c in text).split()
    return " ".join(w for w in words if w not in ("jr", "sr", "ii", "iii", "iv", "v"))


def game_started(event, now=None):
    """True once tip-off has passed. Books then post live lines, which are not pregame lines."""
    try:
        start = datetime.fromisoformat(str(event["commence_time"]).replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return False
    return start <= (now or datetime.now(CT))


def blowout_chance(spread, margin=20, swing=13.0):
    """Estimated chance, before tip, that either team wins by `margin` or more. Treats the final margin as a
    bell curve around the spread; a `swing` of 13 points is an assumption about NBA games, not fitted here."""
    if spread is None:
        return None
    def below(x):
        return 0.5 * (1 + math.erf((x - abs(spread)) / (swing * math.sqrt(2))))
    cut = margin - 0.5
    return (1 - below(cut)) + below(-cut)
