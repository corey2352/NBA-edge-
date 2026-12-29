import streamlit as st
from engine import project_team, game_favors, defensive_profile
from data_edge import teams, roster, logs, defensive_logs
from core import STATS
from props import MARKETS, fetch_props
from core import parse_props


def name(p): return f"{p.get('first_name','')} {p.get('last_name','')}".strip()

def fmt(v): return '—' if v is None else f'{v:.1f}'

def render(events, today, page):
    st.title('NBA Edge')
    season=today.year if today.month>=10 else today.year-1
    if not events: st.info('No games with odds available.'); return
    labels={f"{e['away_team']} at {e['home_team']}":e for e in events}
    selected=st.selectbox('Game',list(labels),index=list(labels).index(st.session_state.get('edge_game')) if st.session_state.get('edge_game') in labels else 0)
    st.session_state.edge_game=selected; event=labels[selected]
    st.caption('Central time · provider data and estimates are distinct · no calibrated probabilities')
    if page=='Today':
        for label,e in labels.items():
            with st.container(border=True):
                st.subheader(label)
                if st.button('View players',key=e['id']):
                    st.session_state.edge_game=label; st.session_state.edge_nav='Players'; st.rerun()
        st.caption('Select a game above to see its environment below.')
    if 'BDL_API_KEY' not in st.secrets:
        st.warning('BDL_API_KEY is required for roster and statistical projections. Odds can still load separately.'); return
    try:
        allteams=teams(); mapping={t['full_name']:t['id'] for t in allteams}; tids=[mapping[event['away_team']],mapping[event['home_team']]]
        players=roster(tids)
        if not players: st.warning('Roster provider returned no matching active players. Verify endpoint, team filters and season.'); return
        hist=logs(tuple(p['id'] for p in players),season)
    except Exception as exc:
        st.error(f'Roster/statistics unavailable: {exc}'); return
    if not any(hist.values()): st.warning('No player logs returned; projections cannot be calculated.'); return
    statuses={}; restrictions={}
    if page in ('Injuries','Scenarios'):
        st.subheader('Hypothetical availability and minutes caps')
        st.caption('Manual overrides only; not an official injury feed. Returning players use historical baseline, not a medically verified ramp.')
        for p in players:
            pid=p['id']; a,b=st.columns([2,1]); statuses[pid]=a.selectbox(name(p),['active','out','returning'],key=f'status{pid}'); restrictions[pid]=b.number_input('Cap',0,48,48,key=f'cap{pid}')
    # Retain overrides across tabs and reruns.
    statuses={p['id']:st.session_state.get(f"status{p['id']}",'active') for p in players}
    restrictions={p['id']:st.session_state.get(f"cap{p['id']}",48) for p in players}
    if page in ('Matchups','Players','Today','Scenarios','Injuries'):
        try:
            opp,league=defensive_logs(tuple(tids),season)
        except Exception:
            opp,league={},{}
    else: opp,league={},{}
    rows=[]
    for idx,tid in enumerate(tids):
        opponent=tids[1-idx]; subset=[p for p in players if p['team']['id']==tid]
        profile=defensive_profile(opp.get(opponent,{}),league)
        # Game market context parsed from selected event only.
        from core import parse_games
        g=parse_games([event],today)
        game=g[0] if g else {}
        spread=game.get('spread'); spread=spread if idx==1 or spread is None else -spread
        teamrows=project_team(subset,hist,statuses,restrictions,profile,spread,game.get('total')); rows.extend(teamrows)
        if page=='Today':
            st.markdown(f"**{event['away_team'] if idx==0 else event['home_team']}** — {game_favors(teamrows)}")
            st.caption('Production environment relative to historical baseline; not an individual over/under or validated betting signal.')
    if page=='Matchups':
        st.subheader('Defense vs listed position')
        st.caption('Recent raw opponent player-game allowances; league comparison is the pooled sample from these two opponents, not a full-league average. No pace adjustment.')
        for idx,tid in enumerate(tids):
            profile=defensive_profile(opp.get(tid,{}),league)
            st.markdown(f"**{event['away_team'] if idx==0 else event['home_team']} allows**")
            for pos,metrics in profile.items():
                st.markdown(f'**{pos}**')
                st.dataframe([{'Stat':s,'Allowed':round(v['allowed'],1),'Reference':round(v['league'],1),'Difference %':round(v['pct'],1),'Sample':v['n']} for s,v in metrics.items()],hide_index=True)
        return
    if page=='Today': return
    if page not in ('Players','Injuries','Scenarios'): return
    st.caption('Rotation is projected by recent minutes; not confirmed starters. Players without logs are listed but not projected.')
    filt=st.selectbox('Filter',['All','Starters','Bench','Guards','Wings','Bigs','Active','Out','Returning'])
    def keep(r):
        return {'All':True,'Starters':r['starter'],'Bench':not r['starter'],'Guards':r['position'] in ('PG','SG'),'Wings':r['position'] in ('SF','PF'),'Bigs':r['position']=='C','Active':r['status']=='active','Out':r['status']=='out','Returning':r['status']=='returning'}[filt]
    visible=[r for r in rows if keep(r)]
    table=[]
    for r in visible:
        table.append({'Player':name(r['player']),'Role':'Projected starter' if r['starter'] else 'Bench/unknown','Min':round(r['minutes'],1),**{s:round(r['stats'][s],1) for s in ('PTS','REB','AST','PRA')}})
    st.dataframe(table,hide_index=True)
    if not visible: return
    chosen=st.selectbox('Open player',[r['player']['id'] for r in visible],format_func=lambda k:name(next(r['player'] for r in visible if r['player']['id']==k)))
    r=next(r for r in visible if r['player']['id']==chosen)
    st.subheader(name(r['player']))
    st.caption(f"{r['position']} · {r['status']} · {r['base']['n']} historical games · {r['minutes']:.1f} minutes · {r['base']['fga']*r['minutes']:.1f} estimated FGA")
    lines={}
    if st.button('Load all available prop lines (uses odds credits)'):
        try:
            for s,m in MARKETS.items(): lines[s]=parse_props(fetch_props(st.secrets['ODDS_API_KEY'],event['id'],m),m).get(name(r['player']))
            st.session_state[f'lines{event["id"]}']=lines
        except Exception as exc: st.warning(f'Lines unavailable: {exc}')
    lines=st.session_state.get(f'lines{event["id"]}',{})
    st.dataframe([{'Stat':s,'Line':fmt(lines.get(s)),'Projection':fmt(r['stats'][s]) if r['base']['n'] else 'No logs','Diff':fmt(r['stats'][s]-lines[s]) if lines.get(s) is not None and r['base']['n'] else '—','Cold':fmt(r['scenarios']['cold'][s]),'Blowout':fmt(r['scenarios']['blowout'][s]),'Combined':fmt(r['scenarios']['combined'][s])} for s in STATS],hide_index=True)
    with st.expander('Why this projection?'):
        for s,parts in r['adjustments'].items(): st.write(s,{k:round(v,2) for k,v in parts.items()})
        st.caption('Injury allocation is a heuristic share of missing production, not historical on/off usage. Defense and game environment are conservative heuristic adjustments. Cold shooting reduces points 18%; blowout redistributes minutes by role.')
    with st.expander('Defensive matchup'):
        if not r['defense']: st.info('Insufficient positional data.')
        for s,v in r['defense'].items(): st.write(f"{s}: {v['allowed']:.1f} allowed vs {v['league']:.1f} pooled reference ({v['pct']:+.1f}%, n={v['n']})")
    if page in ('Injuries','Scenarios'):
        st.subheader('Team-wide scenario')
        st.dataframe([{'Player':name(x['player']),'Baseline min':round(x['base']['minutes'],1),'Scenario min':round(x['minutes'],1),'PTS':round(x['stats']['PTS'],1),'REB':round(x['stats']['REB'],1),'AST':round(x['stats']['AST'],1)} for x in rows],hide_index=True)
    st.caption('Experimental estimates. No historical calibration or live-provider validation performed.')
