"""The record of recommended props: saved before tip-off, graded after, and used to correct the model."""
import json
import os
from pathlib import Path

VERSION = "v38"
PATH = Path(__file__).with_name("picks.json")
OVER_AT, UNDER_AT = .58, .42
LEARN_AFTER = 30  # graded players needed before a correction is used
LEARN_LIMIT = .05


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
