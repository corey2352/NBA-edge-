"""The record of recommended props: saved before tip-off, graded after, and used to correct the model."""
import json
import os
from pathlib import Path

VERSION = "v39"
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


def load(path=None):
    try:
        return clean(json.loads(Path(path or PATH).read_text()))
    except (OSError, ValueError):
        return {}


def save(records, path=None):
    path = Path(path or PATH)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(records))
    os.replace(temp, path)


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


def research(line, projection, chance, history, minutes, status, tiers, blowout_starter):
    """Is this line backed up well enough to recommend? (score, summary) or None.
    history: his values in this stat this season, newest first. tiers: matchup color per part, 1 green, 0 yellow, -1 red."""
    over = projection > line
    sure = chance if over else 1 - chance
    wins = [(v > line) if over else (v < line) for v in history]
    if len(wins) < 10 or minutes < 20 or status != "active" or sure < OVER_AT:
        return None
    recent, season = sum(wins[:10]) / 10, sum(wins) / len(wins)
    if recent < .6 or season < .5:
        return None
    if (sum(tiers) < 0 if over else sum(tiers) > 0) or (over and blowout_starter):
        return None
    if abs(projection - line) > max(3, .3 * line):
        return None  # too far from the book: it probably knows something this model does not
    color = "green" if sum(tiers) > 0 else "red" if sum(tiers) < 0 else "yellow"
    summary = (f"Last 10: {sum(wins[:10])}/10 · Season {100 * season:.0f}% · Proj {projection:.1f} · "
               f"{minutes:.0f} min · Defense {color}")
    return round((sure + recent + season) / 3, 3), summary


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
