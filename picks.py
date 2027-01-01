"""The record of recommended props: saved before tip-off, graded after, and used to correct the model."""
import base64
import gzip
import json
import os
import time
from pathlib import Path

import requests

from core import minutes

VERSION = "v90"
PATH = Path(__file__).with_name("picks.json")
OVER_AT, UNDER_AT = .58, .42
LEARN_AFTER = 30  # graded players needed before a correction is used
LEARN_LIMIT = .05
BEST_PER_GAME = 3


def clean(data):
    """Only well-formed records, so a wrong file cannot break the app."""
    out = {}
    if not isinstance(data, dict):
        return out
    need = {"date": str, "game": str, "away": str, "home": str, "pid": int, "name": str, "stat": str,
            "line": (int, float), "projection": (int, float), "raw": (int, float), "chance": (int, float), "pick": str}
    for key, r in data.items():
        if isinstance(r, dict) and all(isinstance(r.get(k), kind) for k, kind in need.items()):
            if r.get("actual") is None or isinstance(r["actual"], (int, float)):
                out[str(key)] = r
    return out


def _read(path):
    try:
        stamp = path.stat().st_mtime_ns
        if _cache.get(path, (None,))[0] != stamp:
            _cache[path] = (stamp, clean(json.loads(path.read_text())))
        return dict(_cache[path][1])
    except (OSError, ValueError):
        return {}


def _write(records, path):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(records))
    os.replace(temp, path)
    _cache.pop(path, None)


def _fav_file():
    return Path(PATH).with_name("favorites.json")


def favorites(day):
    """Players starred for one date: [{pid, game, name}]."""
    try:
        return json.loads(_fav_file().read_text()).get(day, [])
    except (OSError, ValueError, AttributeError):
        return []


def toggle_favorite(day, pid, game, name):
    """Adds the player, or removes him if already there. Kept on the app's server only."""
    try:
        data = json.loads(_fav_file().read_text())
    except (OSError, ValueError):
        data = {}
    rows = data.get(day, [])
    kept = [r for r in rows if r["pid"] != pid]
    data[day] = kept if len(kept) != len(rows) else rows + [{"pid": pid, "game": game, "name": name}]
    _fav_file().write_text(json.dumps({d: data[d] for d in sorted(data)[-14:]}))


def load(path=None):
    if path is None:
        sync()
    return _read(Path(path or PATH))


def save(records, path=None):
    """Keeps a copy on the server and, when set up, sends the changed days to GitHub."""
    target = Path(path or PATH)
    before = _read(target)
    _write(records, target)
    if path is None and _remote["token"]:
        changed = {r["date"] for k, r in records.items() if before.get(k) != r} | _remote["unsent"]
        _push(changed)


# ---- Automatic saving: one file per game date on a separate branch, so saving never restarts the app. ----
BRANCH = "picks-data"
FOLDER = "record"
KEEP_DAYS = 45  # newest days loaded back into the app; older files stay on GitHub
RETRY_AFTER = 300
_cache = {}
_remote = {"token": "", "repo": "", "synced": False, "tried": 0.0, "error": "", "unsent": set()}


class RemoteError(Exception):
    """Carries a plain reason only: never a web address or the token."""


def configure(token, repo):
    token, repo = str(token or "").strip(), str(repo or "").strip()
    if (token, repo) != (_remote["token"], _remote["repo"]):
        _remote.update(token=token, repo=repo, synced=False, tried=0.0, error="")


def status():
    """("off" | "on" | "error", reason)"""
    if not _remote["token"]:
        return "off", ""
    return ("error", _remote["error"]) if _remote["error"] else ("on", "")


def _call(method, path, raw=False, allow=(), **kwargs):
    headers = {"Authorization": f"Bearer {_remote['token']}", "X-GitHub-Api-Version": "2022-11-28",
               "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json"}
    try:
        response = requests.request(method, f"https://api.github.com/repos/{_remote['repo']}{path}",
                                    headers=headers, timeout=(4, 20), **kwargs)
    except (requests.RequestException, UnicodeError, ValueError):
        raise RemoteError("GitHub could not be reached, or the key was pasted with extra characters.") from None
    if response.status_code in allow:
        return None
    if response.status_code == 401:
        raise RemoteError("GitHub rejected the key. It may be mistyped or expired.")
    if response.status_code == 403:
        raise RemoteError("The key is not allowed to write. It needs Contents: Read and write.")
    if response.status_code == 404:
        raise RemoteError("GitHub could not find the project. Check the key has access to it.")
    if not response.ok:
        raise RemoteError(f"GitHub returned error {response.status_code}.")
    return response.content if raw else response.json()


def _listing():
    """{date: sha} of saved days; empty before anything has been saved."""
    found = _call("GET", f"/contents/{FOLDER}", params={"ref": BRANCH}, allow=(404,))
    return {f["name"][:-8]: f["sha"] for f in found or [] if f["name"].endswith(".json.gz")}


def _day(date):
    data = _call("GET", f"/contents/{FOLDER}/{date}.json.gz", raw=True, params={"ref": BRANCH})
    try:
        return clean(json.loads(gzip.decompress(data)))
    except (OSError, ValueError):
        raise RemoteError(f"The saved file for {date} could not be read.") from None


def _ensure_branch():
    if _call("GET", f"/git/ref/heads/{BRANCH}", allow=(404,)):
        return
    main = _call("GET", "")["default_branch"]  # also proves the project is visible to this key
    sha = _call("GET", f"/git/ref/heads/{main}")["object"]["sha"]
    _call("POST", "/git/refs", json={"ref": f"refs/heads/{BRANCH}", "sha": sha}, allow=(422,))


def sync(force=False):
    """Bring the saved record back after a restart. Runs once, and again after a failure."""
    if not _remote["token"] or (_remote["synced"] and not force):
        return
    if not force and time.time() - _remote["tried"] < RETRY_AFTER:
        return
    _remote["tried"] = time.time()
    try:
        _call("GET", "")
        records = {}
        for date in sorted(_listing())[-KEEP_DAYS:]:
            records.update(_day(date))
    except RemoteError as exc:
        _remote["error"] = str(exc)
        return
    local = _read(PATH)
    _write(merge(dict(records), local), PATH)
    _remote.update(synced=True, error="", unsent={r["date"] for k, r in local.items() if records.get(k) != r})
    if _remote["unsent"]:
        _push(set(_remote["unsent"]))


def _push(dates):
    """Read what GitHub has for each day first, so a partial copy can never wipe out saved picks."""
    if not dates:
        return
    _remote["unsent"] |= set(dates)
    try:
        _ensure_branch()
        for date in sorted(dates):
            saved = _listing().get(date)
            day = _day(date) if saved else {}
            merge(day, {k: r for k, r in _read(PATH).items() if r["date"] == date})
            body = {"message": f"Picks record {date}", "branch": BRANCH,
                    "content": base64.b64encode(gzip.compress(json.dumps(day).encode(), mtime=0)).decode()}
            if saved:
                body["sha"] = saved
            _call("PUT", f"/contents/{FOLDER}/{date}.json.gz", json=body)
            _remote["unsent"].discard(date)
        _remote["error"] = ""
    except RemoteError as exc:
        _remote["error"] = str(exc)


def check():
    """Write a tiny file so setup can be confirmed right away. Returns "" or the reason it failed."""
    try:
        _ensure_branch()
        found = _call("GET", "/contents/connection.txt", params={"ref": BRANCH}, allow=(404,))
        body = {"message": "Connection test", "branch": BRANCH,
                "content": base64.b64encode(f"checked {time.time():.0f}".encode()).decode()}
        if found:
            body["sha"] = found["sha"]
        _call("PUT", "/contents/connection.txt", json=body)
    except RemoteError as exc:
        _remote["error"] = str(exc)
        return str(exc)
    sync(force=True)
    return _remote["error"]


def side(chance, blowout=False):
    if chance >= OVER_AT:
        return "No pick" if blowout else "Over"  # no starter overs when a blowout is likely
    return "Under" if chance <= UNDER_AT else "No pick"


def merge(records, new):
    """Newest pregame numbers win, but a graded record is never overwritten."""
    for key, r in new.items():
        if records.get(key, {}).get("result") is None:
            records[key] = r
    return records


def result(pick, line, actual):
    if pick == "No pick":
        return "No pick"
    if actual == line:
        return "Push"
    return "Hit" if (actual > line) == (pick == "Over") else "Miss"


def miss_reason(r):
    """The note under a miss. A missed under says "More minutes" only when the extra time is enough to
    explain it: at his projected pace over the minutes he played, he would have passed the line."""
    why = r.get('why') or ''
    if r.get('pick') != 'Under' or r.get('result') != 'Miss':
        return why
    played, expected, projection = r.get('minutes'), r.get('projected_minutes'), r.get('projection')
    if played is None or not expected or projection is None:
        return why
    longer = played >= expected + 3 and projection * played / expected > r['line']
    return 'More minutes' if longer else 'Big night'


def tally(records):
    """(hits, misses) of recommended picks."""
    graded = [r.get("result") for r in records]
    return graded.count("Hit"), graded.count("Miss")


def correction(records, stat):
    """How far this stat has run high or low, from every lined player who played real minutes.
    Small and slow on purpose: nothing under 30 results, at most 5%."""
    rows = [r for r in records if r["stat"] == stat and r.get("actual") is not None and (r.get("minutes") or 0) >= 15]
    projected = sum(r["raw"] for r in rows)
    if len(rows) < LEARN_AFTER or not projected:
        return 0.0
    change = (sum(r["actual"] for r in rows) / projected - 1) * len(rows) / (len(rows) + 100)
    return max(-LEARN_LIMIT, min(LEARN_LIMIT, change))


def research(line, projection, chance, history, minutes, status, tiers, blowout_starter, full_strength=None):
    """Is this line backed up well enough to recommend? (score, summary) or None.
    history: his values in this stat this season, newest first. tiers: matchup color per part, 1 green, 0 yellow, -1 red."""
    over = projection > line
    sure = chance if over else 1 - chance
    wins = [(v > line) if over else (v < line) for v in history]
    if len(wins) < 10 or minutes < 20 or status != "active" or sure < OVER_AT:
        return None
    recent, season = sum(wins[:10]) / 10, sum(wins) / len(wins)
    if recent < .5 or season < .55:  # the season carries it; recent games only have to agree
        return None
    if over and full_strength is not None and len(full_strength) >= 5:
        if sum(v > line for v in full_strength) / len(full_strength) < .5:
            return None  # his overs came mostly while a key teammate was missing
    if not tiers or (sum(tiers) < 0 if over else sum(tiers) > 0) or (over and blowout_starter):
        return None
    if abs(projection - line) > max(3, .3 * line):
        return None  # too far from the book: it probably knows something this model does not
    color = "green" if sum(tiers) > 0 else "red" if sum(tiers) < 0 else "yellow"
    summary = (f"Last 10: {sum(wins[:10])}/10 · Season {100 * season:.0f}% · Proj {projection:.1f} · "
               f"{minutes:.0f} min · Defense {color}")
    return round((sure + .5 * recent + 1.5 * season) / 3, 3), summary


def mark_best(records, date, away):
    """Flag the strongest researched picks in one game, one per player."""
    game = {k: r for k, r in records.items() if r["date"] == date and r["away"] == away and r.get("result") is None}
    for r in game.values():
        r["best"] = False
    taken = set()
    for r in sorted((r for r in game.values() if r.get("score") and r["pick"] != "No pick"), key=lambda r: -r["score"]):
        if r["pid"] not in taken and len(taken) < BEST_PER_GAME:
            r["best"] = True
            taken.add(r["pid"])
    return records


def signals(tiers, minutes, season_minutes, games, scoring, blowout_starter, met=None, form=None, allowed=None):
    """The checks behind a line, each +1 (helps the over), 0 or -1. games: newest first."""
    defense = (sum(tiers) > 0) - (sum(tiers) < 0)
    out = [("Defense", defense, ("Tough", "Neutral", "Soft")[defense + 1])]
    change = minutes - season_minutes
    out.append(("Minutes", 1 if change >= 1 else -1 if change <= -1.5 else 0, f"{minutes:.0f} projected vs {season_minutes:.0f} usual"))
    if scoring and games:
        def shooting(part):
            tried = sum(g.get("fga") or 0 for g in part)
            return 100 * sum(g.get("fgm") or 0 for g in part) / tried if tried else None
        def shots(part):
            return sum(g.get("fga") or 0 for g in part) / len(part)
        recent, season = shooting(games[:5]), shooting(games)
        if recent is not None and season is not None:
            out.append(("FG%", 1 if recent - season >= 3 else -1 if season - recent >= 3 else 0,
                        f"{recent:.0f}% last 5 vs {season:.0f}% season"))
        recent, season = shots(games[:5]), shots(games)
        out.append(("Shots", 1 if recent - season >= 1.5 else -1 if season - recent >= 1.5 else 0,
                    f"{recent:.1f} a game last 5 vs {season:.1f} season"))
    if allowed is not None and scoring:
        per_game, rank, way = allowed
        out.append(("Shots allowed", way, f"{per_game:.1f} per player at his position (#{rank})"))
    if form is not None and form[1]:
        recent, season = form
        out.append(("Form", 1 if recent >= 1.1 * season else -1 if recent <= .9 * season else 0,
                    f"{recent:.1f} a game last 5 vs {season:.1f} season"))
    if met is not None:
        above, count = met
        if count < 3:
            out.append(("H2H", 0, f"only {count} comparable meeting(s), not counted"))
        else:
            share = above / count
            out.append(("H2H", 1 if share >= .67 else -1 if share <= .33 else 0, f"over this line in {above} of {count} meetings"))
    if blowout_starter:
        out.append(("Blowout", -1, "could sit late"))
    return out


RISKS = (("Fouls", "pf", "fouls"), ("Turnovers", "tov", "turnovers"))
BAD_NIGHT = 4  # fouls or turnovers in one game


def risk_marks(games):
    """Can fouls or turnovers cost him minutes? -1 when they can, 0 when they have not been a problem.
    games: newest first, last 20 used. High if he averages 4.5 per 36 minutes, or if in 3+ games with 4 or
    more he played at least 3 minutes less than in his other games. Cut-offs are my own judgment."""
    out = []
    for label, key, word in RISKS:
        played = [g for g in games if g.get(key) is not None and minutes(g) > 0][:20]
        if len(played) < 5:
            continue
        per36 = 36 * sum(g[key] for g in played) / sum(map(minutes, played))
        rough = [minutes(g) for g in played if g[key] >= BAD_NIGHT]
        other = [minutes(g) for g in played if g[key] < BAD_NIGHT]
        lost = sum(other) / len(other) - sum(rough) / len(rough) if rough and other else 0
        high = per36 >= 4.5 or (len(rough) >= 3 and lost >= 3)
        text = f"{'high' if high else 'low'} risk: {per36:.1f} per 36 min, {len(rough)} game(s) with {BAD_NIGHT}+"
        if len(rough) >= 3 and lost >= 3:
            text += f", about {lost:.0f} fewer min in those"
        out.append((label, -1 if high else 0, text))
    return out


def bench_mark(boost):
    return [("Blowout", 1, "bench may get extra minutes")] if boost else []


def missing_rebounders(players, hist, statuses, team_id):
    """Opponents who are not playing and usually pull 7+ rebounds in 20+ minutes (my cut-offs)."""
    out = []
    for p in players:
        if (p.get("team") or {}).get("id") != team_id or statuses.get(p["id"]) not in ("out", "long-term out", "not playing"):
            continue
        games = [g for g in hist.get(p["id"], []) if minutes(g) > 0][:10]
        if games and sum(map(minutes, games)) / len(games) >= 20 and sum(g.get("reb") or 0 for g in games) / len(games) >= 7:
            out.append(f"{p.get('first_name', '')} {p.get('last_name', '')}".strip() or "a key rebounder")
    return out


def missing_scorers(players, hist, statuses, team_id, pid):
    """His teammates ruled out tonight who usually score 18+ in 24+ minutes (my cut-offs)."""
    out = []
    for p in players:
        if (p.get("team") or {}).get("id") != team_id or p["id"] == pid or statuses.get(p["id"]) != "out":
            continue
        games = [g for g in hist.get(p["id"], []) if minutes(g) > 0][:10]
        if games and sum(map(minutes, games)) / len(games) >= 24 and sum(g.get("pts") or 0 for g in games) / len(games) >= 18:
            out.append(f"{p.get('first_name', '')} {p.get('last_name', '')}".strip() or "a key scorer")
    return out


def key_teammate_mark(players, hist, statuses, r, parts):
    """A key teammate is sitting and this player does more without him, or there is too little history to
    know. Key: 24+ minutes and 18+ points, 5+ assists or 7+ rebounds in his last 10 games (my cut-offs).
    Long absences count too, since the season numbers still include games with him."""
    me = r["player"]
    names = []
    for p in players:
        team = (p.get("team") or {}).get("id")
        if team != (me.get("team") or {}).get("id") or p["id"] == me["id"]:
            continue
        if statuses.get(p["id"]) not in ("out", "long-term out", "not playing"):
            continue
        games = [g for g in hist.get(p["id"], []) if minutes(g) > 0 and (g.get("team") or {}).get("id", team) == team][:10]
        def avg(key):
            return sum(g.get(key) or 0 for g in games) / len(games)
        if games and sum(map(minutes, games)) / len(games) >= 24 and (avg("pts") >= 18 or avg("ast") >= 5 or avg("reb") >= 7):
            names.append(f"{p.get('first_name', '')} {p.get('last_name', '')}".strip() or "a key teammate")
    if not names:
        return []
    found = [f for _, f in r.get("out_rates") or []]
    keys = [k.upper() for k in parts]
    if found and all(sum(f["without"][k] - f["with"][k] for k in keys) <= 0 for f in found):
        return []
    return [("Key teammate out", 1, f"playing without {', '.join(names)}")]


def recent_minutes_mark(games, projected):
    """He has been playing more lately than he is projected for. games: newest first."""
    last = [minutes(g) for g in games if minutes(g) > 0][:5]
    if len(last) == 5 and sum(last) / 5 >= projected + 2:
        return [("Recent minutes", 1, f"{sum(last) / 5:.0f} a game last 5, {projected:.0f} projected")]
    return []


OVER_ONLY = ("Defense L10", "Defense L5", "Shot zone")  # each can only stop an over


def over_marks(recent, zone):
    """recent: [(label, color)] for the last 10 and last 5 ranks against his position. zone: (name, color) of the
    zone where he scores most, or None. 1 green, 0 yellow, -1 red."""
    words = ("tough", "neutral", "soft")
    out = [(f"Defense {label}", color, f"{words[color + 1]} against his position") for label, color in recent]
    if zone:
        out.append(("Shot zone", zone[1], f"{words[zone[1] + 1]} in the {zone[0]}, where he scores most"))
    return out


def veto(pick, marks):
    """Soft defense suits an over and tough suits an under. Neutral is fine for an over when nothing
    else leans against it; a neutral under still needs his production behind it."""
    if pick not in ("Over", "Under"):
        return ""
    way = 1 if pick == "Over" else -1
    risky = [label.lower()[:-1] for label, value, _ in marks if label in ("Fouls", "Turnovers") and value < 0]
    if way > 0 and risky:  # an under is helped by lost minutes, an over is not
        return f"{' and '.join(risky).capitalize()} risk could cut his minutes, so the over is not recommended."
    if way < 0:
        for label, _, text in marks:
            if label == "Key teammate out":
                return f"He is {text} and could do more, so the under is not recommended."
        if any(label == "Recent minutes" for label, _, _ in marks):
            return "He has been playing more minutes lately than projected, so the under is not recommended."
        more = {label for label, value, _ in marks if label == "Blowout" and value > 0}
        if "Blowout" in more:
            return "Bench player in a likely blowout can get extra minutes, so the under is not recommended."
    if way > 0:
        bad = [label for label, value, _ in marks if label in OVER_ONLY and value < 0]
        if bad and marks[0][1] >= 0:  # a tough season rank has its own message below
            names = {"Defense L10": "the last 10", "Defense L5": "the last 5", "Shot zone": "his main shot zone"}
            return f"The defense is tough over {' and '.join(names[b] for b in bad)}, so the over is not recommended." \
                .replace("over his main", "in his main").replace("and his main shot zone", "and in his main shot zone")
    defense = marks[0][1] * way
    if defense > 0:
        return ""
    if defense < 0:
        return f"The defense is {'tough' if way > 0 else 'soft'} for this, so the {pick.lower()} is not recommended."
    # extra minutes are already in an under's projection, so they are not counted against it a second time
    others = [(label, value * way) for label, value, _ in marks[1:] if label not in OVER_ONLY and not (way < 0 and label == "Minutes" and value > 0)]
    if any(label in ("Shots", "Form") and value < 0 for label, value in others) or sum(v for _, v in others) < (0 if way > 0 else 1):
        return f"Neutral defense, and his production does not back the {pick.lower()} enough."
    return ""
