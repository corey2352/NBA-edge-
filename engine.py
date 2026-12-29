"""NBA Edge scenario model. Heuristic estimates, not calibrated betting probabilities."""
from core import STATS, minutes


def average(xs, default=0):
    return sum(xs) / len(xs) if xs else default


def value(row, stat):
    return sum(float(row.get(k) or 0) for k in STATS[stat])


def position(p):
    s = str(p.get('position') or '').upper().replace(' ', '')
    for x in ('PG','SG','SF','PF','C'):
        if x in s:
            return x
    return 'UNK'


def baseline(logs):
    played = [g for g in logs if minutes(g) > 0]
    recent = played[:15]
    if not recent:
        return {'minutes': 0, 'rates': {s: 0 for s in ('PTS','REB','AST')}, 'n': 0, 'fga': 0, 'fg3a': 0, 'fta': 0}
    m = average([minutes(g) for g in recent[:5]]) * .6 + average([minutes(g) for g in recent]) * .4
    total = sum(minutes(g) for g in recent)
    rates = {s: sum(value(g,s) for g in recent)/total for s in ('PTS','REB','AST')}
    def per(k): return sum(float(g.get(k) or 0) for g in recent)/total
    return {'minutes': m, 'rates': rates, 'n': len(recent), 'fga': per('fga'), 'fg3a': per('fg3a'), 'fta': per('fta')}


def defensive_profile(opponent_logs, league_logs, min_sample=5):
    """Raw per-game allowances by listed position; no pace adjustment or matchup tracking."""
    out = {}
    for pos in ('PG','SG','SF','PF','C','UNK'):
        opp = opponent_logs.get(pos, [])
        league = league_logs.get(pos, [])
        if len(opp) < min_sample or not league:
            continue
        row = {}
        for s in STATS:
            a = average([value(g,s) for g in opp]); l = average([value(g,s) for g in league])
            # Shrink recent allowance toward league mean; cap applied effect, not displayed raw difference.
            shrunk = (len(opp)*a + 15*l)/(len(opp)+15)
            row[s] = {'allowed':a, 'league':l, 'difference':a-l, 'pct':100*(a-l)/l if l else 0, 'factor':max(-.08,min(.08,(shrunk/l-1)*.5)) if l else 0, 'n':len(opp)}
        out[pos] = row
    return out


def allocate(raw, target):
    """Proportional team minute budget with 48-minute player cap."""
    result = {k: 0.0 for k in raw}; remaining = min(target,48*len(raw)); active = {k:max(0,v) for k,v in raw.items()}
    while active and remaining > 1e-8:
        total = sum(active.values())
        weights = {k:(v/total if total else 1/len(active)) for k,v in active.items()}
        proposed = {k:remaining*w for k,w in weights.items()}
        capped = [k for k,v in proposed.items() if v >= 48]
        if not capped:
            for k,v in proposed.items(): result[k] += v
            break
        for k in capped:
            result[k] = 48; remaining -= 48; del active[k]
    return result


def project_team(players, logs, statuses=None, restrictions=None, defense=None, spread=None, total=None):
    statuses = statuses or {}; restrictions = restrictions or {}; defense = defense or {}
    bases = {p['id']:baseline(logs.get(p['id'],[])) for p in players}
    active = [p for p in players if statuses.get(p['id'],'active') != 'out']
    raw = {p['id']:min(restrictions.get(p['id'],48),bases[p['id']]['minutes']) for p in active if bases[p['id']]['minutes'] > 0}
    normal = allocate(raw,240)
    # Restrictions are hard caps: allocate remaining budget among uncapped players.
    for _ in range(10):
        excess = 0
        for k in normal:
            cap = min(48,restrictions.get(k,48))
            if normal[k] > cap:
                excess += normal[k]-cap; normal[k]=cap
        eligible = [k for k in normal if normal[k] < min(48,restrictions.get(k,48))]
        if not excess or not eligible: break
        for k in eligible: normal[k] += min(excess/len(eligible), min(48,restrictions.get(k,48))-normal[k])
    # Historical minutes rank is a proxy, not a confirmed lineup.
    rank = sorted(active,key=lambda p:bases[p['id']]['minutes'],reverse=True)
    starters = {p['id'] for p in rank[:5] if bases[p['id']]['n']}
    risk = min(.45,max(.08,.08+max(0,abs(spread or 0)-3)*.025)) if spread is not None else None
    blow_raw = {k:max(0,m-(5 if k in starters else -3)) for k,m in normal.items()}
    blow = allocate(blow_raw,sum(normal.values()))
    # Missing-player opportunity pool; only historically observed rates, no synthetic replacement stats.
    missing = [p['id'] for p in players if statuses.get(p['id']) == 'out']
    pool = {s:sum(bases[k]['rates'][s]*bases[k]['minutes'] for k in missing)*.55 for s in ('PTS','REB','AST')}
    result = []
    for p in players:
        k=p['id']; b=bases[k]; m=normal.get(k,0); bm=blow.get(k,0); pos=position(p)
        share = (b['minutes']/sum(bases[j]['minutes'] for j in normal)) if normal and sum(bases[j]['minutes'] for j in normal) else 0
        stats={}; scenarios={}; adjustments={}
        for s in ('PTS','REB','AST'):
            base=b['rates'][s]*b['minutes']; minute_effect=b['rates'][s]*(m-b['minutes']); injury=pool[s]*share if k in normal else 0
            d=defense.get(pos,{}).get(s,{}).get('factor',0); defensive=(base+minute_effect+injury)*d
            # Small environment effect centered at 230; not a market prediction.
            env=(base+minute_effect+injury+defensive)*max(-.06,min(.06,((total or 230)-230)/300))
            final=max(0,base+minute_effect+injury+defensive+env) if k in normal else 0
            cold=final*.82 if s=='PTS' else final
            blowval=final*bm/m if m else 0
            stats[s]=final; scenarios[s]={'cold':cold,'blowout':blowval,'combined':blowval*.82 if s=='PTS' else blowval}; adjustments[s]={'baseline':base,'minutes':minute_effect,'injury_proxy':injury,'defense':defensive,'environment':env}
        def combos(d): return {s:sum(d[x.upper()] for x in keys) for s,keys in STATS.items()}
        result.append({'player':p,'base':b,'position':pos,'starter':k in starters,'status':statuses.get(k,'active'),'minutes':m,'blow_minutes':bm,'stats':combos(stats),'scenarios':{mode:combos({s:scenarios[s][mode] for s in stats}) for mode in ('cold','blowout','combined')},'adjustments':adjustments,'defense':defense.get(pos,{}),'risk':risk})
    return result


def game_favors(rows):
    if not rows or not any(r['base']['n'] for r in rows): return 'Insufficient projection data'
    labels=[]
    for starter in (True,False):
        group=[r for r in rows if r['starter']==starter and r['minutes']>0]
        changes=[r['stats']['PTS']+r['stats']['REB']+r['stats']['AST']-sum(r['adjustments'][s]['baseline'] for s in ('PTS','REB','AST')) for r in group]
        delta=average(changes)
        labels.append(('Starters' if starter else 'Bench')+(': production up' if delta>1 else ': production down' if delta< -1 else ': mixed / neutral'))
    return ' · '.join(labels)
