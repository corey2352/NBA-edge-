"""Cached BDL adapter; credentials stay in Streamlit secrets."""
import requests
import streamlit as st

BASE='https://api.balldontlie.io/v1/'

def get(path, **params):
    r=requests.get(BASE+path,headers={'Authorization':st.secrets['BDL_API_KEY']},params=params,timeout=25)
    if not r.ok: raise RuntimeError(f'BDL {path}: HTTP {r.status_code}; verify endpoint and subscription.')
    return r.json()

def pages(path, **params):
    rows=[]; cursor=None
    for _ in range(30):
        q={**params,'per_page':100}
        if cursor: q['cursor']=cursor
        payload=get(path,**q); rows.extend(payload.get('data',[])); cursor=payload.get('meta',{}).get('next_cursor')
        if not cursor: break
    return rows

@st.cache_data(ttl=86400)
def teams(): return get('teams')['data']

@st.cache_data(ttl=3600)
def roster(team_ids):
    # Active-player endpoint and team filter require provider verification against the account.
    rows=pages('players/active',**{'team_ids[]':list(team_ids)})
    return [p for p in rows if (p.get('team') or {}).get('id') in team_ids]

@st.cache_data(ttl=3600)
def logs(ids, season):
    result={i:[] for i in ids}
    for start in range(0,len(ids),10):
        for g in pages('stats',**{'player_ids[]':list(ids[start:start+10]),'seasons[]':season}):
            pid=(g.get('player') or {}).get('id')
            if pid in result: result[pid].append(g)
    for v in result.values(): v.sort(key=lambda g:g.get('game',{}).get('date',''),reverse=True)
    return result

@st.cache_data(ttl=3600)
def defensive_logs(team_ids, season, limit=15):
    # Pull recent opponent box scores through game IDs. Requires game/stats access.
    from collections import defaultdict
    from engine import position
    result={t:defaultdict(list) for t in team_ids}; league=defaultdict(list)
    for tid in team_ids:
        games=pages('games',**{'team_ids[]':tid,'seasons[]':season})
        finished=[g for g in games if str(g.get('status','')).lower() in ('final','final/ot') or g.get('status')=='Final']
        finished.sort(key=lambda g:g.get('date',''),reverse=True)
        for game in finished[:limit]:
            rows=pages('stats',**{'game_ids[]':game['id']})
            for row in rows:
                if (row.get('team') or {}).get('id')==tid: continue
                if not row.get('min'): continue
                pos=position(row.get('player',{})); result[tid][pos].append(row); league[pos].append(row)
    return dict(result),dict(league)
