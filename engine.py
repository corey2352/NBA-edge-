"""NBA Edge projection engine. Rate-based estimates with explicit heuristic scenario labels."""
from core import STATS, minutes
from statistics import median, stdev
import math

BASE_STATS = ('PTS', 'REB', 'AST')
POSITIONS = ('PG', 'SG', 'SF', 'PF', 'C')


def average(xs, default=0.0):
    return sum(xs) / len(xs) if xs else default


def value(row, stat):
    return sum(float(row.get(k) or 0) for k in STATS[stat])


def position(p):
    s = str(p.get('position') or '').upper().replace(' ', '')
    for x in POSITIONS:
        if x in s:
            return x
    return s if s in ('G', 'F') else 'UNK'


def _per_minute(rows, key):
    total_minutes = sum(minutes(g) for g in rows)
    return sum(float(g.get(key) or 0) for g in rows) / total_minutes if total_minutes else 0.0


BLOWOUT_MARGIN = 20  # my cut-off for a game that "turned out to be a blowout"


def minutes_games(played):
    """Games the minutes projection learns from. Lopsided games are left out, and tonight's blowout risk is
    added separately so it is not counted twice. Too few close games: use them all."""
    close = [g for g in played if (g.get('margin') or 0) < BLOWOUT_MARGIN]
    return close if len(close) >= 5 else played


def blowout_habit(played):
    """(minutes he loses in 20+ point games compared with closer ones, how many such games).
    None until there are 3 lopsided and 5 closer games. Negative means he plays more in them."""
    wide = [minutes(g) for g in played if (g.get('margin') or 0) >= BLOWOUT_MARGIN]
    close = [minutes(g) for g in played if g.get('margin') is not None and g['margin'] < BLOWOUT_MARGIN]
    if len(wide) < 3 or len(close) < 5:
        return None, len(wide)
    return average(close) - average(wide), len(wide)


def expected_playing_time(played):
    """Recent minutes matter most. Games cut short (under half his usual, often an injury or ejection) are skipped."""
    usual = median(minutes(g) for g in played[:15])
    full = [g for g in played if minutes(g) >= .5 * usual] or played
    return sum(w * average([minutes(g) for g in rows]) for rows, w in ((full[:5], .30), (full[:10], .30), (full, .40)))


def _shooting_plays(rows):
    return sum(float(g.get('fga') or 0) + .44 * float(g.get('fta') or 0) for g in rows)


def steady_points_rate(played, weighted, fallback):
    """Points per minute = recent shot volume x mostly season-long efficiency, so a hot week doesn't run away."""
    def efficiency(rows):
        plays = _shooting_plays(rows)
        return sum(float(g.get('pts') or 0) for g in rows) / plays if plays else None
    season, recent = efficiency(played), efficiency(played[:10])
    if season is None or recent is None:
        return fallback
    volume = weighted(lambda rows: _shooting_plays(rows) / sum(minutes(g) for g in rows))
    return volume * (.7 * season + .3 * recent)


def baseline(logs, blend=None):
    """Weighted season/recent per-minute baseline with sample-aware cold/hot ranges.

    Rates: season 40%, last 20 30%, last 10 20%, last 5 10%. Recent windows overlap the season on purpose.
    """
    played = [g for g in logs if minutes(g) > 0]
    if not played:
        return {'minutes': 0.0, 'rates': {s: 0.0 for s in BASE_STATS}, 'n': 0,
                'fga': 0.0, 'fg3a': 0.0, 'fta': 0.0, 'two_pa': 0.0,
                'fg_pct': None, 'fg2_pct': None, 'fg3_pct': None, 'ft_pct': None,
                'cold_factor': 0.0, 'hot_factor': 0.0,
                'splits': {'Last 3': [], 'Last 5': [], 'Last 10': [], 'Last 15': [], 'Season': []}}

    windows = [(played, .40), (played[:20], .30), (played[:10], .20), (played[:5], .10)]  # recent games are a trend
    available_weight = sum(w for rows, w in windows if rows)
    def weighted(fn):
        return sum(w * fn(rows) for rows, w in windows if rows) / available_weight
    def avg_minutes(rows):
        return average([minutes(g) for g in rows]) if rows else 0.0
    def rate(rows, key):
        total_mins = sum(minutes(g) for g in rows)
        return sum(float(g.get(key) or 0) for g in rows) / total_mins if total_mins else 0.0
    usable = minutes_games(played)
    loss, wide_games = blowout_habit(played)
    expected_minutes = expected_playing_time(usable)
    rates = {s: weighted(lambda rows, stat=s: sum(value(g, stat) for g in rows) / sum(minutes(g) for g in rows)) for s in BASE_STATS}
    rates['PTS'] = steady_points_rate(played, weighted, rates['PTS'])
    if blend:  # pull toward the season average by however much tested best on real games
        own_minutes = expected_minutes
        expected_minutes += blend.get('MIN', 0) * (average([minutes(g) for g in usable]) - own_minutes)
        for s in BASE_STATS:
            recent = rates[s] * own_minutes
            season = average([value(g, s) for g in played])
            total = recent + blend.get(s, 0) * (season - recent)
            rates[s] = total / expected_minutes if expected_minutes else 0.0
    fga_rate = weighted(lambda rows: rate(rows, 'fga'))
    fg3a_rate = weighted(lambda rows: rate(rows, 'fg3a'))
    fta_rate = weighted(lambda rows: rate(rows, 'fta'))
    fgm = sum(float(g.get('fgm') or 0) for g in played)
    fg3m = sum(float(g.get('fg3m') or 0) for g in played)
    ftm = sum(float(g.get('ftm') or 0) for g in played)
    total_fga = sum(float(g.get('fga') or 0) for g in played)
    total_fg3a = sum(float(g.get('fg3a') or 0) for g in played)
    total_fta = sum(float(g.get('fta') or 0) for g in played)
    two_pa = max(0.0, fga_rate * expected_minutes - fg3a_rate * expected_minutes)
    two_attempts = max(0.0, total_fga - total_fg3a)
    fg2_made = max(0.0, fgm - fg3m)
    fg2_pct = fg2_made / two_attempts if two_attempts else None
    fg_pct = fgm / total_fga if total_fga else None
    fg3_pct = fg3m / total_fg3a if total_fg3a else None
    ft_pct = ftm / total_fta if total_fta else None

    # Player-specific observed scoring-efficiency variability. No fabricated
    # cold/hot adjustment is applied if the sample cannot estimate variability.
    efficiencies = []
    for g in played:
        attempts = float(g.get('fga') or 0) + .44 * float(g.get('fta') or 0)
        if attempts > 0:
            efficiencies.append(float(g.get('pts') or 0) / attempts)
    if len(efficiencies) >= 5 and average(efficiencies) > 0:
        cv = stdev(efficiencies) / average(efficiencies)
        cold_factor = min(.20, max(0.0, .5 * cv))
        hot_factor = min(.15, max(0.0, .35 * cv))
    else:
        cold_factor = hot_factor = 0.0

    return {'minutes': expected_minutes, 'rates': rates, 'n': len(played), 'blowouts_skipped': len(played) - len(usable), 'blowout_loss': loss, 'blowout_games': wide_games,
            'fga': fga_rate * expected_minutes, 'fg3a': fg3a_rate * expected_minutes,
            'fta': fta_rate * expected_minutes, 'two_pa': two_pa,
            'fg_pct': fg_pct, 'fg2_pct': fg2_pct, 'fg3_pct': fg3_pct, 'ft_pct': ft_pct,
            'cold_factor': cold_factor, 'hot_factor': hot_factor,
            'splits': {'Last 3': played[:3], 'Last 5': played[:5], 'Last 10': played[:10],
                       'Last 15': played[:15], 'Season': played}}


def market_probability(logs, stat, line, projection=None, min_sample=5):
    """Normal approximation using the player's historical market variance.

    Combined-market variance is calculated from each game's combined result,
    preserving observed PTS/REB/AST covariance. Probabilities are uncalibrated.
    """
    if line is None:
        return None
    keys = STATS[stat]
    values = [value(g, stat) for g in logs if minutes(g) > 0 and all(g.get(k) is not None for k in keys)]
    if len(values) < min_sample:
        return None
    mean = average(values)
    variance = sum((x - mean) ** 2 for x in values) / max(1, len(values) - 1)
    sd = math.sqrt(variance)
    if sd <= 1e-9:
        over = 1.0 if (projection if projection is not None else mean) > line else 0.0
    else:
        z = (line - (projection if projection is not None else mean)) / sd
        over = .5 * (1 - math.erf(z / math.sqrt(2)))
    over = min(1.0, max(0.0, over))
    return {'over': over, 'under': 1.0 - over, 'sd': sd, 'n': len(values),
            'method': 'Normal approximation using historical game-level variance; not calibrated'}


def defensive_profile(opponent_logs, league_logs, min_sample=5):
    """Position allowances compared to the provided reference sample; caller must label its coverage."""
    out = {}
    for pos in (*POSITIONS, 'UNK'):
        opp, league = opponent_logs.get(pos, []), league_logs.get(pos, [])
        if len(opp) < min_sample or len(league) < min_sample:
            continue
        row = {}
        for s in STATS:
            a = average([value(g, s) for g in opp]); l = average([value(g, s) for g in league])
            shrunk = (len(opp) * a + 15 * l) / (len(opp) + 15)
            pct = 100 * (a - l) / l if l else None
            row[s] = {'allowed': a, 'league': l, 'difference': a-l, 'pct': pct,
                      'factor': max(-.08, min(.08, (shrunk/l-1)*.5)) if l else 0.0,
                      'n': len(opp), 'league_n': len(league)}
        out[pos] = row
    return out


def allocate(raw, target, caps=None):
    """Allocate a team minute budget proportionally, respecting per-player caps."""
    caps = caps or {}
    result = {k: 0.0 for k in raw}
    active = {k: max(0.0, min(float(v), float(caps.get(k, 48)))) for k, v in raw.items() if v > 0}
    remaining = min(max(0.0, float(target)), sum(min(48.0, float(caps.get(k, 48))) for k in active))
    while active and remaining > 1e-7:
        total = sum(active.values())
        weights = {k: (v / total if total else 1 / len(active)) for k, v in active.items()}
        proposed = {k: remaining * w for k, w in weights.items()}
        capped = [k for k, v in proposed.items() if v >= min(48.0, float(caps.get(k, 48))) - result[k]]
        if not capped:
            for k, v in proposed.items(): result[k] += v
            break
        for k in capped:
            cap = min(48.0, float(caps.get(k, 48)))
            add = max(0.0, cap - result[k]); result[k] += add; remaining -= add; active.pop(k, None)
        if not capped: break
    return result


def _combos(stats):
    return {s: sum(stats[k.upper()] for k in keys) for s, keys in STATS.items()}


OUT = ('out', 'long-term out', 'not playing')


ROTATION = 9
MOST_TAKEN = 1.5  # minutes; squeezing harder than this left bench players projected too low


def rotation_minutes(raw, vacated, caps):
    """Keep each player's usual minutes. Only minutes left by injured players are shared out,
    at most +8 each. If the rotation adds up to more than 240, the bench gives up the most, a little each."""
    result = {k: min(v, caps.get(k, 48)) for k, v in raw.items()}
    spare = min(vacated, max(0.0, 240 - sum(result.values())))
    room = {k: max(0.0, min(8.0, caps.get(k, 48) - v, max(v, 40) - v)) for k, v in result.items()}
    total_room = sum(room.values())
    if total_room:
        share = min(1.0, spare / total_room)
        for k in result:
            result[k] += room[k] * share
    # Only the regular rotation has to fit in 240. A full roster's averages add up to far more because
    # deep reserves don't all play on the same night, so they keep their usual "if he plays" minutes.
    rotation = sorted(result, key=result.get, reverse=True)[:ROTATION]
    floor = {k: max(0.0, result[k] - MOST_TAKEN) for k in rotation}
    excess = sum(result[k] for k in rotation) - 240
    while excess > 1e-9:  # bench players give up more than starters, but nobody more than MOST_TAKEN
        weights = {k: max(1.0, 36 - result[k]) for k in rotation if result[k] > floor[k] + 1e-9}
        if not weights:
            break  # usual minutes often add past 240 because not everyone plays every night
        total = sum(weights.values())
        for k, weight in weights.items():
            result[k] -= min(result[k] - floor[k], excess * weight / total)
        excess = sum(result[k] for k in rotation) - 240
    return result


def recent_share(players, logs, n=10):
    """{player id: share of his team's last n games he played in}. 1 when dates are unknown."""
    def dates(p):
        team = (p.get('team') or {}).get('id')
        return {g['game']['date'] for g in logs.get(p['id'], [])
                if (g.get('game') or {}).get('date') and (g.get('team') or {}).get('id') == team and minutes(g) > 0}
    mine = {p['id']: dates(p) for p in players}
    last = sorted(set().union(*mine.values()), reverse=True)[:n] if mine else []
    return {pid: len(d.intersection(last)) / len(last) if last else 1.0 for pid, d in mine.items()}


def project_team(players, logs, statuses=None, restrictions=None, defense=None, spread=None, total=None, blend=None):
    """Project a complete supplied roster. Injury redistribution is a labeled opportunity heuristic."""
    statuses, restrictions, defense = statuses or {}, restrictions or {}, defense or {}
    bases = {p['id']: baseline(logs.get(p['id'], []), blend) for p in players}
    active = [p for p in players if statuses.get(p['id'], 'active') not in OUT]
    raw = {p['id']: max(0.0, bases[p['id']]['minutes']) for p in active if bases[p['id']]['n']}
    caps = {p['id']: min(48.0, float(restrictions.get(p['id'], 48))) for p in active}
    # A teammate who has already been missing is already reflected in recent numbers, so only the share
    # of recent games he played in is treated as newly vacated.
    fresh = recent_share(players, logs)
    normal = rotation_minutes(raw, sum(bases[p['id']]['minutes'] * fresh[p['id']] for p in players if statuses.get(p['id']) == 'out'), caps)
    rank = sorted(active, key=lambda p: bases[p['id']]['minutes'], reverse=True)
    starters = {p['id'] for p in rank[:5] if bases[p['id']]['n']}
    missing = [p['id'] for p in players if statuses.get(p['id']) == 'out']
    missing_pool = {s: 0.0 for s in BASE_STATS}  # extra minutes already carry the extra production
    # Distribute only a conservative share, weighted by each active player's historical role/minutes.
    denom = sum(bases[k]['minutes'] for k in normal) or 1
    blow_raw = {k: max(0.0, m - (5.0 if k in starters else -2.0)) for k, m in normal.items()}
    blow = allocate(blow_raw, sum(normal.values()), caps)
    risk = min(.45, max(.08, .08 + max(0, abs(spread or 0)-3)*.025)) if spread is not None else None
    result = []
    for p in players:
        k, b = p['id'], bases[p['id']]
        m, bm = normal.get(k, 0.0), blow.get(k, 0.0)
        pos = position(p)
        stats, adjustments, scenario_raw = {}, {}, {}
        for s in BASE_STATS:
            base = b['rates'][s] * b['minutes']
            minute_effect = b['rates'][s] * (m - b['minutes'])
            injury = missing_pool[s] * (b['minutes'] / denom) if m > 0 else 0.0
            d = defense.get(pos, {}).get(s, {}).get('factor', 0.0)
            defensive = (base + minute_effect + injury) * d
            env_factor = max(-.04, min(.04, ((total or 230) - 230) / 450))
            environment = (base + minute_effect + injury + defensive) * env_factor
            final = max(0.0, base + minute_effect + injury + defensive + environment) if m else 0.0
            blow_value = final * (bm / m) if m else 0.0
            stats[s] = final
            adjustments[s] = {'baseline': base, 'minutes': minute_effect, 'injury_proxy': injury,
                              'defense': defensive, 'environment': environment}
            cold_pts = final * (1 - b['cold_factor']) if s == 'PTS' else final
            hot_pts = final * (1 + b['hot_factor']) if s == 'PTS' else final
            scenario_raw[s] = {'normal': final, 'cold': cold_pts, 'hot': hot_pts,
                               'blowout': blow_value,
                               'combined': (blow_value * (1 - b['cold_factor']) if s == 'PTS' else blow_value),
                               'injury_cold': cold_pts, 'injury_blowout': blow_value}
        # Preserve opportunity: cold scenario changes efficiency/points only, not minutes or other stats.
        scenarios = {mode: _combos({s: scenario_raw[s][mode] for s in BASE_STATS}) for mode in scenario_raw['PTS']}
        # Explicit scenario names keep the scenario contract clear; aliases share the same
        # calculated values until a provider-backed injury/return model is available.
        scenarios['injury_adjusted'] = dict(scenarios['normal'])
        scenarios['cold_plus_blowout'] = dict(scenarios['combined'])
        scenarios['hot'] = _combos({s: scenario_raw[s]['hot'] for s in BASE_STATS})
        scenarios['injury_adjusted_cold'] = dict(scenarios['injury_cold'])
        scenarios['injury_adjusted_blowout'] = dict(scenarios['injury_blowout'])
        scenarios['fully_combined'] = dict(scenarios['combined'])
        # Scenario values remain mathematically consistent for all seven combinations.
        final_stats = _combos(stats)
        result.append({'player': p, 'base': b, 'position': pos, 'starter': k in starters,
                       'status': statuses.get(k, 'active'), 'minutes': m, 'blow_minutes': bm,
                       'stats': final_stats, 'scenarios': scenarios, 'adjustments': adjustments,
                       'defense': defense.get(pos, {}), 'risk': risk,
                       'data_label': 'Historical rate + heuristic adjustments' if b['n'] else 'No historical logs'})
    return result


def game_favors_detail(rows):
    if not rows or not any(r['base']['n'] for r in rows):
        return {'starters': 'Insufficient data', 'bench': 'Insufficient data', 'reason': 'No usable player logs'}
    result = {}
    for starter in (True, False):
        group = [r for r in rows if r['starter'] == starter and r['minutes'] > 0 and r['base']['n']]
        if not group:
            label, delta = 'Insufficient data', None
        else:
            deltas = [sum(r['stats'][s] - r['adjustments'][s]['baseline'] for s in BASE_STATS) for r in group]
            delta = average(deltas)
            label = 'Overs environment' if delta > 1 else 'Unders environment' if delta < -1 else 'Mixed / neutral'
        result['starters' if starter else 'bench'] = label
        result['starters_delta' if starter else 'bench_delta'] = delta
    result['reason'] = 'Based on modeled production change versus player historical baselines; not a sportsbook-line recommendation.'
    return result


def game_favors(rows):
    detail = game_favors_detail(rows)
    return f"Starters: {detail['starters']} · Bench: {detail['bench']}"
