"""Usage, rest, opponent-defense adjustment, confidence and backtest."""
from math import erf
from datetime import date
from statistics import mean, pstdev
from core import STATS, minutes, name_key, blowout_chance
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


TOUGH_RANK, SOFT_RANK = 10, 21  # rank 1 allows the least of the 30 teams


def matchup(rank):
    """The one color rule, used by every chart and by the projection: 1 green, 0 yellow, -1 red."""
    if rank is None:
        return 0
    return -1 if rank <= TOUGH_RANK else 1 if rank >= SOFT_RANK else 0


ROLES = {"PG": "point guards", "SG": "shooting guards", "SF": "small forwards", "PF": "power forwards",
         "C": "centers", "G": "guards", "F": "forwards"}


def position_key(ranks, position):
    """His exact spot when the defense table has it, otherwise guard, forward or center."""
    letters = str(position or "").upper()
    if letters in ("PG", "SG", "SF", "PF") and letters in (ranks or {}):
        return letters
    return "C" if letters == "C" else "G" if "G" in letters else "F"


def by_color(factor, rank):
    """Yellow changes nothing, green can only raise, red can only lower."""
    tier = matchup(rank)
    return max(1.0, factor) if tier > 0 else min(1.0, factor) if tier < 0 else 1.0


def defense_factor(ranks, position, opponent, stat):
    """Opponent's allowance against the league, half weight, capped at 6%."""
    group = position_key(ranks, position)
    teams = (ranks or {}).get(group, {})
    if opponent not in teams:
        return 1.0
    average = mean(v[stat][0] for v in teams.values())
    if not average:
        return 1.0
    allowed, rank = teams[opponent][stat]
    return by_color(max(.94, min(1.06, 1 + .5 * (allowed / average - 1))), rank)  # never past the matchup limit


def line_fix(ranks, position, opponent, stats, factors):
    """Combo lines follow the defense's own rank for that line type: a yellow PRA matchup leaves PRA alone,
    even if rebounds alone are tough. Returns the multiplier to apply to each combo."""
    group = position_key(ranks, position)
    found = (ranks or {}).get(group, {}).get(opponent, {})
    out = {}
    for combo, keys in STATS.items():
        before = sum(stats[k.upper()] for k in keys)
        if len(keys) < 2 or combo not in found or not before:
            continue
        ratio = sum(stats[k.upper()] * factors[k.upper()] for k in keys) / before
        out[combo] = by_color(ratio, found[combo][1]) / ratio
    return out


def adjust(rows, ranks, opponent, day):
    for r in rows:
        position = r["player"].get("exact") or r["player"].get("position")
        days, rest_factor = rest(r["base"]["splits"]["Season"], day)
        factors = {s: rest_factor * defense_factor(ranks, position, opponent, s)
                   for s in ("PTS", "REB", "AST")}
        r["defense_factors"] = {s: defense_factor(ranks, position, opponent, s) for s in factors}
        r["rest_days"], r["pts_adjust"] = days, r["stats"]["PTS"] * (factors["PTS"] - 1)
        r["line_fix"] = line_fix(ranks, position, opponent, r["stats"], r["defense_factors"])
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


TUNE_STEPS = (0, -.5, -.25, .25, .5, .75)  # below zero means trust recent form more


def tune(logs, skip=0, depth=15):
    """For each stat, how far to pull recent form toward (or away from) the season average, judged on past games.
    `skip` leaves out the newest games so the choice can be checked on games it has not seen."""
    samples = {s: [] for s in ("MIN", "PTS", "REB", "AST")}
    for games in logs.values():
        played = [g for g in games if minutes(g) > 0]
        for i in range(skip, min(skip + depth, len(played) - 5)):
            past = played[i + 1:]
            base = baseline(past)
            for s, found in samples.items():
                if s == "MIN":
                    found.append((base["minutes"], mean(map(minutes, past)), minutes(played[i])))
                else:
                    found.append((base["rates"][s] * base["minutes"], mean(g[s.lower()] for g in past), played[i][s.lower()]))
    return {s: min(TUNE_STEPS, key=lambda w: sum(abs(r + w * (avg - r) - actual) for r, avg, actual in found))
            if len(found) >= 60 else 0 for s, found in samples.items()}


def backtest(logs, last=10, blend=None):
    """Walk forward: each game is predicted only from earlier games."""
    errors = {s: ([], []) for s in ("PTS", "REB", "AST", "PRA")}
    for games in logs.values():
        played = [g for g in games if minutes(g) > 0]  # newest first
        for i in range(min(last, len(played) - 5)):
            past = played[i + 1:]
            base = baseline(past, blend)
            for s, (model_error, naive_error) in errors.items():
                actual = sum(played[i][k] for k in STATS[s])
                guess = sum(base["rates"][k.upper()] for k in STATS[s]) * base["minutes"]
                model_error.append(guess - actual)
                naive_error.append(mean(sum(g[k] for k in STATS[s]) for g in past) - actual)
    return [{"Stat": s, "Model avg miss": round(mean(map(abs, m)), 2), "Season-average miss": round(mean(map(abs, n)), 2),
             "Bias": round(mean(m), 2), "Tests": len(m)} for s, (m, n) in errors.items() if m]


def backtest_detail(logs, last=10, blend=None):
    """One row per tested player game: error by stat plus the situation it was played in."""
    teams = {}
    for pid, games in logs.items():
        for g in games:
            if minutes(g) > 0:
                t = teams.setdefault(g["team"].get("id"), {})
                t.setdefault(pid, {})[g["game"]["id"]] = minutes(g)
    keys = {team: sorted((p for p in group if len(group[p]) >= 5),
                         key=lambda p: -sum(group[p].values()) / len(group[p]))[:3] for team, group in teams.items()}
    out = []
    for pid, games in logs.items():
        played = [g for g in games if minutes(g) > 0]
        for i in range(min(last, len(played) - 5)):
            game, past = played[i], played[i + 1:]
            base = baseline(past, blend)
            team = game["team"].get("id")
            row = {"date": game["game"]["date"],
                   "rest": (date.fromisoformat(game["game"]["date"]) - date.fromisoformat(past[0]["game"]["date"])).days,
                   "star_out": any(game["game"]["id"] not in teams[team][p] for p in keys.get(team, []) if p != pid)}
            for s in ("PTS", "REB", "AST", "PRA"):
                row[s] = sum(base["rates"][k.upper()] for k in STATS[s]) * base["minutes"] - sum(game[k] for k in STATS[s])
            row["MIN"] = base["minutes"] - minutes(game)
            out.append(row)
    return out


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
        r["splits_out"], r["out_effect"], r["out_minutes"], r["out_rates"] = None, {}, 0.0, []
        if not out or pid in out or not r["minutes"]:
            continue
        found = with_without(logs, team_ids, pid, out)
        if found:
            found_list = [found]
            r["splits_out"] = found
            r["out_rates"] = [(list(out), found)]
        else:  # never missed together: average the single-player effects, so games are not counted twice
            singles = [([o], with_without(logs, team_ids, pid, [o])) for o in out]
            r["out_rates"] = [(ids, f) for ids, f in singles if f]
            found_list = [f for _, f in r["out_rates"]]
        if not found_list:
            continue
        # Only the games played WITH them need correcting, weighted the way the projection weights games
        # (season 40%, last 20 30%, last 10 20%, last 5 10%). Someone out for weeks still counts through the season share.
        mine = [g["game"]["id"] for g in logs.get(pid, []) if minutes(g) > 0]
        theirs = {g["game"]["id"] for o in out for g in logs.get(o, []) if minutes(g) > 0}
        def share(ids):
            return sum(g in theirs for g in ids) / len(ids)
        unseen = .4 * share(mine) + .3 * share(mine[:20]) + .2 * share(mine[:10]) + .1 * share(mine[:5]) if mine else 1.0
        def blend(effects):
            """Small samples are pulled toward "no change". When the absent players never sat together,
            two absences are worth at least as much as the bigger one."""
            shrunk = [games / (games + 4) * value for games, value in effects]
            return max(shrunk) if max(shrunk) > 0 else mean(shrunk)

        # his minutes in the games they missed: take that if it is more than the shared-out estimate (never add both)
        extra = blend([(f["games"], f["without"]["MIN"] - f["with"]["MIN"]) for f in found_list]) * unseen
        usual = (r.get("base") or {}).get("minutes") or r["minutes"]
        target = min(usual + min(8.0, extra), 42.0)
        if target > r["minutes"]:
            factor = target / r["minutes"]
            r["out_minutes"], r["minutes"] = target - r["minutes"], target
            for block in [r["stats"], *r["scenarios"].values()]:
                for stat in block:
                    block[stat] *= factor
        for stat in ("PTS", "REB", "AST"):
            key = stat.lower()
            change = blend([(f["games"], f["without_rate"][key] - f["with_rate"][key]) for f in found_list]) * r["minutes"] * unseen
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


def stale(logs, ids, team_id):
    """Players who have not appeared in any of this team's last five games."""
    dates = sorted({g["game"]["date"] for p in ids for g in logs.get(p, []) if g["team"].get("id") == team_id}, reverse=True)
    if len(dates) < 5:
        return set()
    return {p for p in ids if max((g["game"]["date"] for g in logs.get(p, []) if minutes(g) > 0), default="") < dates[4]}


def _usual(games):
    played = [minutes(g) for g in games if minutes(g) > 0]
    return mean(played[:10]) if played else 0


def games_missed(logs, ids, pid, team_id):
    """Team games in a row, most recent first, that he did not appear in. 0 if he never played for this team."""
    def dates(p):
        return {g["game"]["date"] for g in logs.get(p, []) if g["team"].get("id") == team_id and minutes(g) > 0}
    mine = dates(pid)
    if not mine:
        return 0
    return sum(d > max(mine) for d in set().union(*(dates(p) for p in ids)))


def returners(players, logs, statuses):
    """{player id: games missed} for players who may play again after sitting."""
    out = {}
    for p in players:
        pid, team_id = p["id"], p["team"]["id"]
        status = statuses.get(pid)
        if status in ("returning", "questionable"):
            absent = games_missed(logs, [q["id"] for q in players if q["team"]["id"] == team_id], pid, team_id)
            if status == "returning" or absent >= 2:
                out[pid] = absent
    return out


def return_minutes(logs, pid, absent):
    """Minutes ceiling for a first game back. My assumption, not a team's announced restriction."""
    share = .75 if absent >= 10 else .93 if 2 <= absent < 5 else .85
    return round(_usual(logs.get(pid, [])) * share, 1)


def teammate_back(rows, logs, team_ids, back, present=()):
    """Teammates' recent numbers were built without him, so move them toward their games with him.
    present: key teammates playing tonight who missed some recent games. They can only lower a number."""
    for r in rows:
        pid = r["player"]["id"]
        r["back_effect"] = None
        if pid in back or not r["minutes"]:
            continue
        extra = [p for p in present if p != pid and p not in back]
        recent = [g["game"]["id"] for g in logs.get(pid, []) if minutes(g) > 0][:10]
        mins, rate = 0.0, {"PTS": 0.0, "REB": 0.0, "AST": 0.0}
        for other in [*back, *extra]:
            found = with_without(logs, team_ids, pid, [other]) if other in team_ids else None
            if not found or not recent:
                continue
            played = {g["game"]["id"] for g in logs.get(other, []) if minutes(g) > 0}
            weight = sum(g not in played for g in recent) / len(recent) * found["games"] / (found["games"] + 8)
            mins += min(0.0, weight * (found["with"]["MIN"] - found["without"]["MIN"]))
            for s in rate:
                change = weight * (found["with_rate"][s.lower()] - found["without_rate"][s.lower()])
                rate[s] += min(0.0, change) if other in extra else change
        mins = max(-4.0, mins)  # several teammates must not stack into a huge cut
        if not mins and not any(rate.values()):
            continue
        old_minutes, before = r["minutes"], r["stats"]["PTS"]
        r["minutes"] = max(0.0, old_minutes + mins)
        for s in rate:
            old = r["stats"][s]
            new = max(0.0, old * r["minutes"] / old_minutes + rate[s] * r["minutes"])
            if not back:
                new = max(new, old * .85)
            for block in r["scenarios"].values():
                block[s] *= new / old if old else 0
            r["stats"][s] = new
        for block in [r["stats"], *r["scenarios"].values()]:
            for combo, keys in STATS.items():
                block[combo] = sum(block[k.upper()] for k in keys)
        r["back_effect"] = {"MIN": r["minutes"] - old_minutes, "PTS": r["stats"]["PTS"] - before}
    return rows


def apply_injuries(players, logs, report, manual):
    """Statuses from the injury report and recent games. The user's own settings win."""
    statuses, notes = {}, {}
    for team_id in {p["team"]["id"] for p in players}:
        group = [p for p in players if p["team"]["id"] == team_id]
        missing = stale(logs, [p["id"] for p in group], team_id)
        listed = report.get(group[0]["team"].get("full_name"), {})
        for p in group:
            pid = p["id"]
            entry = listed.get(name_key(f"{p['first_name']} {p['last_name']}"))
            if entry:
                notes[pid] = entry["note"]
                statuses[pid] = "long-term out" if entry["status"] == "out" and pid in missing else entry["status"]
                if pid not in statuses or statuses[pid] != "questionable":
                    continue
            absent, usual = games_missed(logs, [p["id"] for p in group], pid, team_id), _usual(logs.get(pid, []))
            if entry:
                continue
            if report and ((2 <= absent < 5 and usual >= 15) or (pid in missing and usual >= 20)):
                statuses[pid] = "returning"
                notes[pid] = f"Missed the last {absent} team games and is not on the injury report, so he may be back."
            elif pid in missing:
                statuses[pid] = "not playing"
    return {**statuses, **manual}, notes


def projected_starters(rows, last_game):
    """Last game's starters who are available, filled up to five by expected minutes."""
    available = {r["player"]["id"]: r["minutes"] for r in rows if r["minutes"] > 0}
    picked = [p for p in last_game if p in available][:5]
    for pid in sorted(available, key=available.get, reverse=True):
        if len(picked) >= 5:
            break
        if pid not in picked:
            picked.append(pid)
    return picked


FAST_PACE, SLOW_PACE = 101.0, 98.0  # fixed cut-offs, an assumption


def pace_factor(own, other):
    """Tonight's pace is taken as the two teams' average. Half weight, capped at 4%."""
    if not own or not other:
        return 1.0
    return max(.96, min(1.04, 1 + .5 * ((own + other) / 2 / own - 1)))


def apply_pace(rows, factor):
    for r in rows:
        r["pace_factor"] = factor
        for block in [r["stats"], *r["scenarios"].values()]:
            for stat in block:
                block[stat] *= factor
    return rows


def starter_call(expected_pace, change):
    """'good', 'bad' or 'mixed' for a team's starter overs. change is their average PRA % vs season."""
    if change is None or expected_pace is None:
        return "mixed"
    if (expected_pace >= FAST_PACE and change >= 0) or (expected_pace > SLOW_PACE and change >= 3):
        return "good"
    if (expected_pace <= SLOW_PACE and change <= 0) or change <= -3:
        return "bad"
    return "mixed"


def injury_loss(players_points):
    """Estimated points a team loses. players_points: (status, usual points). A quarter of a missing
    player's scoring is treated as not replaced. Long-term absences count zero: the team and the
    sportsbook have already adjusted to them. Capped at 10."""
    weight = {"out": 1.0, "questionable": .5}
    return min(10.0, sum(.25 * points * weight.get(status, 0) for status, points in players_points))


def expected_margin(home_spread, home_loss, away_loss):
    """Home team's expected margin, or None. With a posted spread the injury gap gets half weight,
    because the book may already include it. Without one, assume 2.5 points of home court."""
    if home_spread is None:
        return 2.5 + away_loss - home_loss if home_loss or away_loss else None
    return -home_spread + .5 * (away_loss - home_loss)


FOUL_TROUBLE_MINUTES = .75  # assumption: a foul-trouble night costs about a quarter of his minutes


def foul_profile(games, opp_fta, league_fta):
    """Foul risk from his last 20 games and how often tonight's opponent gets to the line.
    His averages already include normal foul trouble, so the minutes factor only reflects the matchup:
    foul-prone players lose a little against teams that draw many free throws (at most 5%)."""
    played = [g for g in games if minutes(g) > 0 and g.get("pf") is not None][:20]
    total = sum(minutes(g) for g in played)
    if len(played) < 5 or not total:
        return None
    per36 = 36 * sum(g["pf"] for g in played) / total
    prone = max(0.0, min(1.0, (per36 - 3) / 2))
    draw = opp_fta / league_fta if opp_fta and league_fta else 1.0
    factor = 1 - max(-.05, min(.05, .3 * prone * (draw - 1)))
    score = per36 * draw
    return {"per_game": sum(g["pf"] for g in played) / len(played), "per36": per36,
            "trouble": round(100 * sum(g["pf"] >= 5 for g in played) / len(played)), "games": len(played),
            "draw": draw, "factor": factor, "level": "High" if score >= 4.5 else "Medium" if score >= 3.5 else "Low"}


def apply_fouls(rows, logs, opp_fta, league_fta):
    for r in rows:
        r["foul"] = found = foul_profile(logs.get(r["player"]["id"], []), opp_fta, league_fta)
        if not found:
            continue
        r["minutes"] *= found["factor"]
        r["blow_minutes"] *= found["factor"]
        for block in [r["stats"], *r["scenarios"].values()]:
            for stat in block:
                block[stat] *= found["factor"]
    return rows


def zone_factor(player_points, opp_zones, league_zones):
    """Do the zones he scores from match where this defense is soft or tough? 30% weight, capped at 5%.
    Yellow zones count as neutral."""
    total = sum(player_points.values())
    if total < 30 or not opp_zones:
        return 1.0
    ratio = sum(points / total * (by_color(opp_zones[z][0] / league_zones[z], opp_zones[z][1]) if league_zones.get(z) else 1)
                for z, points in player_points.items())
    return max(.95, min(1.05, 1 + .3 * (ratio - 1)))


def apply_zones(rows, points_by_player, opp_zones, league_zones):
    """Scoring only."""
    for r in rows:
        r["zone_factor"] = factor = zone_factor(points_by_player.get(r["player"]["id"], {}), opp_zones, league_zones)
        for block in [r["stats"], *r["scenarios"].values()]:
            block["PTS"] *= factor
            for combo, keys in STATS.items():
                block[combo] = sum(block[k.upper()] for k in keys)
    return rows


BIG_SPREAD = 9.0  # my cut-off for "heavily favored", not a proven number


MAJOR_SPREAD = 13.0  # my cut-off for a major mismatch
SMALL_CUT = 1.5      # most minutes a starter loses when the mismatch is not major


def apply_blowout_risk(rows, spread):
    """Heavily favored games: starters on both sides are likely to sit late, so trim their minutes
    (up to 4). Only a spread of 13+ rules out their overs; 9 to 12.5 is warned. The bench picks some of it up."""
    for r in rows:
        r["blowout"], r["blowout_trim"], r["blowout_boost"] = False, 0.0, 0.0
        r["no_over"] = bool(r.get("starter")) and spread is not None and abs(spread) >= MAJOR_SPREAD
    if spread is None or abs(spread) < BIG_SPREAD:
        return rows
    trim = min(4.0, (abs(spread) - 6) * .35)

    def shift(r, change):
        factor = (r["minutes"] + change) / r["minutes"]
        r["minutes"] += change
        for block in (r["stats"], r["scenarios"].get("normal"), r["scenarios"].get("injury_adjusted")):
            for stat in block or {}:
                block[stat] = block[stat] * factor if block is r["stats"] else r["stats"][stat]

    starters = [r for r in rows if r["starter"] and r["minutes"] > trim]
    bench = [r for r in rows if not r["starter"] and r["minutes"] >= 8]
    chance = blowout_chance(spread)
    taken = 0.0
    for r in starters:
        loss = (r.get("base") or {}).get("blowout_loss")
        own = trim if loss is None else min(4.0, max(0.0, loss) * chance)  # his own habit when we know it
        own = min(own, r["minutes"], SMALL_CUT if abs(spread) < MAJOR_SPREAD else 4.0)
        shift(r, -own)
        r["blowout"], r["blowout_trim"] = True, own
        taken += own
    for r in bench:
        r["blowout_boost"] = min(3.0, taken / len(bench))
        shift(r, r["blowout_boost"])
    return rows


def before_game(logs, players, event_id):
    """Split logs into what was known before one finished game, and what each player then did.
    Returns (history, {player id: actual row}, {player id: status}). Who sat is known only afterwards,
    so it stands in for the pregame injury report."""
    actual = {pid: g for pid, games in logs.items() for g in games if g["game"]["id"] == event_id and minutes(g) > 0}
    if not actual:
        return logs, {}, {}
    cutoff = min(g["game"]["date"] for g in actual.values())
    history = {pid: [g for g in games if g["game"]["date"] < cutoff] for pid, games in logs.items()}
    statuses = {}
    for p in players:
        pid, team_id = p["id"], p["team"]["id"]
        absent = games_missed(history, [q["id"] for q in players if q["team"]["id"] == team_id], pid, team_id)
        if pid not in actual:
            statuses[pid] = "not playing" if absent >= 2 else "out"
        elif absent >= 2:
            statuses[pid] = "returning"
    return history, actual, statuses


MATCHUP_LIMIT = .06  # defense, pace, zones, rest and fouls together; my choice, so they cannot pile up


def limit_matchup(rows, before):
    """Keep all matchup adjustments combined within the limit. before: {player id: stats} taken ahead of them."""
    for r in rows:
        start = before.get(r["player"]["id"])
        if not start:
            continue
        for stat in ("PTS", "REB", "AST"):
            now, base = r["stats"][stat], start[stat]
            kept = max(base * (1 - MATCHUP_LIMIT), min(base * (1 + MATCHUP_LIMIT), now))
            if now and kept != now:
                for block in r["scenarios"].values():
                    block[stat] *= kept / now
                r["stats"][stat] = kept
        for block in [r["stats"], *r["scenarios"].values()]:
            for combo, keys in STATS.items():
                block[combo] = sum(block[k.upper()] for k in keys)
    return rows


def over_chance(history, projected, line):
    """(chance of going over, low, high) from how far his recent games swung around their own average.
    history: his values, newest first. None with fewer than 8 games. An estimate, not a tested probability."""
    values = history[:20]
    if len(values) < 8 or projected is None:
        return None
    swings = sorted(v - mean(values) for v in values)
    # Each game counts as a soft bump rather than a single point, so every step of the line moves the number.
    deviation = (sum(s * s for s in swings) / len(swings)) ** .5
    width = max(.6, .4 * deviation)
    chance = (sum(.5 * (1 + erf((projected + s - line) / (width * 2 ** .5))) for s in swings) + 2) / (len(swings) + 4)
    quarter = len(swings) // 4
    return chance, max(0.0, projected + swings[quarter]), max(0.0, projected + swings[-quarter - 1])


def under_reasons(line, past, expected_minutes, margin):
    """What the box score shows about a game that fell short. [(category, detail)].
    line: the actual row. past: his earlier games. margin: final points difference."""
    out, played = [], minutes(line)
    short = played <= expected_minutes - 4
    if short:
        detail = f"{played:.0f} of {expected_minutes:.0f} expected min"
        if (line.get("pf") or 0) >= 5:
            out.append(("Foul trouble", f"{line['pf']:.0f} fouls, {detail}"))
        elif margin >= 15:
            out.append(("Blowout", f"{margin}-point game, {detail}"))
        else:
            out.append(("Fewer minutes", f"{detail}; box score doesn't say why"))
    tried = sum(g.get("fga") or 0 for g in past)
    fga, fgm = line.get("fga") or 0, line.get("fgm") or 0
    if tried and past:
        usual = sum(g.get("fgm") or 0 for g in past) / tried
        if fga >= 6 and fgm / fga <= usual - .10:
            out.append(("Cold shooting", f"{fgm:.0f}-{fga:.0f} (usually {100 * usual:.0f}%)"))
        per_minute = tried / max(1.0, sum(map(minutes, past)))
        if played and fga < .75 * per_minute * played:
            out.append(("Fewer shots", f"{fga:.0f} shots in {played:.0f} min (usual pace {per_minute * played:.0f})"))
        if (line.get("fta") or 0) <= mean((g.get("fta") or 0) for g in past) - 3:
            out.append(("Few free throws", f"{line.get('fta') or 0:.0f} attempts"))
    return out or [("Normal swing", "nothing in the box score stands out")]


def cold_nights(games):
    """How often he has shot badly (FG% 10+ points under his own mark), and what came before. Newest first.
    Returns None with under 10 usable games."""
    played = [g for g in games if minutes(g) > 0 and (g.get("fga") or 0) >= 6]
    if len(played) < 10:
        return None
    usual = sum(g.get("fgm") or 0 for g in played) / sum(g["fga"] for g in played)
    cold = [(g.get("fgm") or 0) / g["fga"] <= usual - .10 for g in played]
    rate = lambda flags: (sum(flags), len(flags))
    second = []
    for i in range(len(played) - 1):
        now, before = played[i].get("game", {}).get("date"), played[i + 1].get("game", {}).get("date")
        if now and before and (date.fromisoformat(now) - date.fromisoformat(before)).days == 1:
            second.append(cold[i])
    bad = [g["pts"] for g, c in zip(played, cold) if c]
    return {"usual": usual, "all": rate(cold), "after_cold": rate([cold[i] for i in range(len(cold) - 1) if cold[i + 1]]),
            "back_to_back": rate(second), "points": mean(bad) if bad else None}


def shot_line(games):
    """Per-game shots taken and made, FG% and points. None with no games."""
    if not games:
        return None
    fga = sum(g.get("fga") or 0 for g in games)
    fgm = sum(g.get("fgm") or 0 for g in games)
    return {"games": len(games), "fga": fga / len(games), "fgm": fgm / len(games),
            "pct": 100 * fgm / fga if fga else None, "pts": mean(g["pts"] for g in games)}


def shots_without(games, mate_games):
    """(his line when the teammate played, his line when the teammate sat), for one team's games."""
    played = {g["game"]["id"] for g in mate_games if minutes(g) > 0}
    mine = [g for g in games if minutes(g) > 0]
    return (shot_line([g for g in mine if g["game"]["id"] in played]),
            shot_line([g for g in mine if g["game"]["id"] not in played]))


H2H_MEETINGS, H2H_LIMIT = 3, .03


def meetings(games, opponent, usual):
    """His games against tonight's team where he played close to his usual minutes."""
    return [g for g in games if opponent in (g["game"].get("home_team_id"), g["game"].get("visitor_team_id"))
            and g["team"].get("id") != opponent and minutes(g) >= .8 * usual]


def apply_h2h(rows, logs, previous, opponent):
    """A small nudge from past meetings: at most 3%, and nothing with fewer than 3 of them."""
    for r in rows:
        pid = r["player"]["id"]
        current = [g for g in logs.get(pid, []) if minutes(g) > 0]
        r["h2h"] = []
        usual = _usual(current)
        if not current or not usual:
            continue
        r["h2h"] = found = meetings(current + list(previous.get(pid, [])), opponent, usual)
        if len(found) < H2H_MEETINGS:
            continue
        for stat in ("PTS", "REB", "AST"):
            key = stat.lower()
            normal = sum(g[key] for g in current) / sum(map(minutes, current))
            here = sum(g[key] for g in found) / sum(map(minutes, found))
            change = max(-H2H_LIMIT, min(H2H_LIMIT, (here / normal - 1) * len(found) / (len(found) + 5))) if normal else 0.0
            for block in [r["stats"], *r["scenarios"].values()]:
                block[stat] *= 1 + change
        for block in [r["stats"], *r["scenarios"].values()]:
            for combo, keys in STATS.items():
                block[combo] = sum(block[k.upper()] for k in keys)
    return rows
