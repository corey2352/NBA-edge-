"""Usage, rest, opponent-defense adjustment, confidence and backtest."""
from datetime import date
from statistics import mean, pstdev
from core import STATS, minutes
from engine import baseline

MAIN = ("pts", "reb", "ast")


def usage(logs, team_ids):
    """Usage % from box scores. Team totals are summed from the loaded roster."""
    team = {}
    for pid in team_ids:
        for g in logs.get(pid, []):
            t = team.setdefault(g["game"]["id"], [0.0, 0.0])
            t[0] += g["fga"] + .44 * g["fta"] + g["tov"]
            t[1] += minutes(g)
    out = {}
    for pid in team_ids:
        top = bottom = 0.0
        for g in logs.get(pid, []):
            plays, mins = team[g["game"]["id"]]
            if minutes(g) > 0 and mins >= 200:  # skip games with most teammates missing from the roster
                top += (g["fga"] + .44 * g["fta"] + g["tov"]) * mins / 5
                bottom += minutes(g) * plays
        out[pid] = 100 * top / bottom if bottom else None
    return out


def rest(games, day):
    """(days since last game, factor from this player's own back-to-back history, shrunk)."""
    played = sorted((g for g in games if minutes(g) > 0 and g["game"]["date"] < day.isoformat()),
                    key=lambda g: g["game"]["date"])
    if not played:
        return None, 1.0
    days = (day - date.fromisoformat(played[-1]["game"]["date"])).days
    short, other = [], []
    for before, g in zip(played, played[1:]):
        gap = (date.fromisoformat(g["game"]["date"]) - date.fromisoformat(before["game"]["date"])).days
        (short if gap <= 1 else other).append(sum(g[k] for k in MAIN))
    if days > 1 or not short or not other or not mean(other):
        return days, 1.0
    factor = 1 + len(short) / (len(short) + 10) * (mean(short) / mean(other) - 1)
    return days, max(.92, min(1.08, factor))


def defense_factor(ranks, position, opponent, stat):
    """Opponent's allowance against the league, half weight, capped at 10%."""
    letters = str(position).upper()
    group = "C" if letters == "C" else "G" if "G" in letters else "F"
    teams = (ranks or {}).get(group, {})
    if opponent not in teams:
        return 1.0
    average = mean(v[stat][0] for v in teams.values())
    return max(.9, min(1.1, 1 + .5 * (teams[opponent][stat][0] / average - 1))) if average else 1.0


def adjust(rows, ranks, opponent, day):
    for r in rows:
        days, rest_factor = rest(r["base"]["splits"]["Season"], day)
        factors = {s: rest_factor * defense_factor(ranks, r["player"].get("position"), opponent, s)
                   for s in ("PTS", "REB", "AST")}
        r["rest_days"], r["pts_adjust"] = days, r["stats"]["PTS"] * (factors["PTS"] - 1)
        for block in [r["stats"], *r["scenarios"].values()]:
            for s in factors:
                block[s] *= factors[s]
            for combo, keys in STATS.items():
                block[combo] = sum(block[k.upper()] for k in keys)
    return rows


def confidence(games):
    """0-100 data quality: sample size and steadiness of minutes. Not a win chance."""
    mins = [minutes(g) for g in games if minutes(g) > 0][:15]
    if not mins:
        return 0
    steady = max(0.0, 1 - pstdev(mins) / mean(mins))
    return round(50 * min(len(mins), 15) / 15 + 50 * steady)


def backtest(logs, last=10):
    """Walk forward: each game is predicted only from earlier games."""
    errors = {s: ([], []) for s in ("PTS", "REB", "AST", "PRA")}
    for games in logs.values():
        played = [g for g in games if minutes(g) > 0]  # newest first
        for i in range(min(last, len(played) - 5)):
            past = played[i + 1:]
            base = baseline(past)
            for s, (model_error, naive_error) in errors.items():
                actual = sum(played[i][k] for k in STATS[s])
                guess = sum(base["rates"][k.upper()] for k in STATS[s]) * base["minutes"]
                model_error.append(guess - actual)
                naive_error.append(mean(sum(g[k] for k in STATS[s]) for g in past) - actual)
    return [{"Stat": s, "Model avg miss": round(mean(map(abs, m)), 2), "Season-average miss": round(mean(map(abs, n)), 2),
             "Bias": round(mean(m), 2), "Tests": len(m)} for s, (m, n) in errors.items() if m]


def _totals(games):
    mins = sum(minutes(g) for g in games)
    return {k: sum(g[k] for g in games) / mins for k in (*MAIN, "fga")}


def with_without(logs, team_ids, player, out):
    """One teammate's games with and without the players in `out`. None if the sample is too small."""
    games = [g for g in logs.get(player, []) if minutes(g) > 0]
    missed = []
    for pid in out:
        ids = {g["game"]["id"] for g in logs.get(pid, []) if minutes(g) > 0}
        if not ids:
            return None
        missed.append({g["game"]["id"] for g in games if g["game"]["id"] not in ids})
    absent = set.intersection(*missed) if missed else set()
    a = [g for g in games if g["game"]["id"] in absent]
    b = [g for g in games if g["game"]["id"] not in absent]
    if len(a) < 3 or len(b) < 3:
        return None
    result = {"games": len(a), "with_games": len(b)}
    for label, group in (("without", a), ("with", b)):
        ids = {g["game"]["id"] for g in group}
        subset = {p: [g for g in logs.get(p, []) if g["game"]["id"] in ids] for p in team_ids}
        result[label] = {"MIN": mean(map(minutes, group)), "Usage": usage(subset, team_ids)[player],
                         **{k.upper(): sum(g[k] for g in group) / len(group) for k in ("fga", *MAIN)}}
        result[label + "_rate"] = _totals(group)
    return result


def teammate_out(rows, logs, team_ids, out):
    """Swap the generic injury estimate for each player's real history when there is one."""
    out = [p for p in out if p in team_ids]
    for r in rows:
        pid = r["player"]["id"]
        r["splits_out"], r["out_effect"] = None, {}
        if not out or pid in out or not r["minutes"]:
            continue
        found = with_without(logs, team_ids, pid, out)
        if found:
            found_list = [found]
            r["splits_out"] = found
        else:  # never missed together: average the single-player effects, so games are not counted twice
            found_list = [f for f in (with_without(logs, team_ids, pid, [o]) for o in out) if f]
        if not found_list:
            continue
        for stat in ("PTS", "REB", "AST"):
            key = stat.lower()
            # small samples are pulled toward "no change"
            change = mean(f["games"] / (f["games"] + 8) * (f["without_rate"][key] - f["with_rate"][key])
                          for f in found_list) * r["minutes"]
            old = r["stats"][stat]
            new = max(0.0, old - r["adjustments"][stat]["injury_proxy"] + change)
            r["out_effect"][stat] = change
            for block in r["scenarios"].values():
                block[stat] *= new / old if old else 0
            r["stats"][stat] = new
        for block in [r["stats"], *r["scenarios"].values()]:
            for combo, keys in STATS.items():
                block[combo] = sum(block[k.upper()] for k in keys)
    return rows
