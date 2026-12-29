"""Mobile-first NBA Edge interface using reusable Streamlit components and shared styling."""
from datetime import datetime
import streamlit as st
from core import STATS, parse_games
from data_edge import teams, roster, logs, defensive_logs, ProviderError, get, TEAM_BY_NAME, clear_provider_cache
from engine import project_team, game_favors_detail, defensive_profile, position, market_probability

NAV = ['Today', 'Players', 'Matchups', 'Injuries', 'Scenarios', 'Results', 'Settings', 'Slip checker']

CSS = r"""
<style>
:root{--bg:#070d1a;--panel:#101b30;--panel2:#142440;--line:#263957;--blue:#2388ff;--green:#20c997;--red:#ff5c70;--yellow:#f4bd4f;--muted:#9aabc4}
.stApp{background:radial-gradient(ellipse at 50% -20%,#172b4d 0%,#080f1d 48%,#060b15 100%);color:#edf4ff}
.block-container{max-width:900px;padding:1rem .75rem 2rem!important}
[data-testid="stHeader"]{background:transparent}
[data-testid="stToolbar"]{right:.5rem}
h1,h2,h3{letter-spacing:-.025em;color:#f3f7ff!important}
h1{font-size:1.55rem!important}h2{font-size:1.18rem!important}h3{font-size:1rem!important}
p,li,span,label{line-height:1.38}
[data-testid="stVerticalBlockBorderWrapper"]{background:linear-gradient(145deg,rgba(19,34,59,.97),rgba(12,22,40,.97));border:1px solid #273b5d!important;border-radius:15px!important}
[data-testid="stMetric"]{background:#0b1629;border:1px solid #263957;border-radius:11px;padding:9px 10px}
[data-testid="stMetricLabel"]{font-size:.69rem!important;color:#a9b9d0!important}
[data-testid="stMetricValue"]{font-size:1.18rem!important;color:#f2f7ff!important}
[data-testid="stMetricDelta"]{font-size:.7rem!important}
.stButton>button{border-radius:10px;border:1px solid #304767;background:#142440;color:#eaf2ff;min-height:2.35rem;font-weight:650}
.stButton>button[kind="primary"]{background:linear-gradient(100deg,#1267d5,#2358c7);border:0;color:white}
.stSelectbox>div>div,.stTextInput>div>div,.stNumberInput>div>div{background:#0d192c;border:1px solid #304461;border-radius:10px}
.stTabs [data-baseweb="tab-list"]{gap:5px;background:#0b1527;padding:5px;border-radius:12px}
.stTabs [data-baseweb="tab"]{border-radius:9px;padding:7px 10px}
.stDataFrame{border:1px solid #263957;border-radius:12px;overflow:hidden}
small,.muted{color:var(--muted)}
.edge-card{background:linear-gradient(145deg,#142440,#0d192c);border:1px solid #2b4265;border-radius:14px;padding:13px;margin:7px 0 11px}
.edge-kicker{font-size:.68rem;letter-spacing:.09em;color:#9db2d0;font-weight:750}
.edge-team{font-weight:800;font-size:1.04rem;color:#f4f7ff}
.edge-pill{display:inline-block;border-radius:20px;padding:3px 8px;font-size:.68rem;font-weight:750;background:#203653;color:#d9e8ff;margin:2px 3px 2px 0}
.edge-green{color:#35d6a0}.edge-red{color:#ff7181}.edge-yellow{color:#ffd06a}
.edge-stat{background:#0a1629;border:1px solid #263957;border-radius:10px;padding:8px 6px;text-align:center}
.edge-stat b{display:block;font-size:1.03rem;color:#f2f7ff}.edge-stat small{font-size:.64rem;color:#a6b7cf}
.edge-rule{height:1px;background:#2b3e5d;margin:10px 0}
@media(max-width:430px){.block-container{padding-left:.62rem!important;padding-right:.62rem!important;padding-bottom:2rem!important}.edge-card{padding:10px}.edge-stat{padding:7px 3px}[data-testid="stMetricValue"]{font-size:1rem!important}.stButton>button{font-size:.76rem;padding-left:.25rem;padding-right:.25rem}}
</style>
"""


def _name(p): return f"{p.get('first_name','')} {p.get('last_name','')}".strip() or f"Player {p.get('id')}"
def _fmt(v): return '—' if v is None else f'{v:.1f}'
def _card(html): st.markdown(f'<div class="edge-card">{html}</div>', unsafe_allow_html=True)
def _safe(s): return str(s).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')

def _position_group(player):
    raw = str(player.get('position') or '').upper()
    if raw in ('PG','SG') or raw == 'G' or 'GUARD' in raw: return 'Guards'
    if raw in ('SF','PF') or raw == 'F' or 'FORWARD' in raw: return 'Wings'
    if raw == 'C' or 'CENTER' in raw: return 'Bigs'
    return 'Unknown'


def render(events, today, page):
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown('## 🏀 NBA EDGE AI')
    st.caption('ADVANCED PROJECTIONS  •  SMARTER DECISIONS')
    if page == 'Settings':
        _settings(); return
    if page == 'Results':
        st.subheader('Results & model tracking')
        st.info('Projection history and postgame evaluation need durable storage and scheduled snapshots. The storage adapter and validated backtest are not present in this project yet.')
        st.markdown('**Metrics planned:** MAE, bias, sample size, baseline vs full model, scenario performance and data coverage.')
        return
    if not events:
        st.warning('No NBA schedule records were returned for this date. This is a data-source result, not an empty projection board.')
        st.caption('Check the selected date and provider diagnostics in Settings. The schedule is independent of sportsbook odds.')
        return
    labels = {f"{e['away_team']} at {e['home_team']}": e for e in events}
    label_list = list(labels)
    default = st.session_state.get('edge_game')
    if page == 'Today':
        st.subheader("TODAY'S GAMES")
        st.caption(f"{len(events)} scheduled matchup(s) found. Sportsbook lines are shown only when the odds provider supplies them.")
        for label, scheduled_event in labels.items():
            parsed = parse_games([scheduled_event], today)
            info = parsed[0] if parsed else {}
            start = info.get('start')
            time_label = start.strftime('%I:%M %p CT') if start else 'Time unavailable'
            line_label = (f"Spread {_fmt(info.get('spread'))} · Total {_fmt(info.get('total'))}"
                          if info.get('spread') is not None or info.get('total') is not None
                          else 'Sportsbook lines unavailable')
            selection_tag = 'SELECTED' if label == default else 'NBA'
            _card(f'<div style="display:flex;justify-content:space-between;gap:8px;align-items:center"><div><b>{_safe(scheduled_event["away_team"])} @ {_safe(scheduled_event["home_team"])}</b><div class="edge-kicker">{time_label} · {_safe(line_label)}</div></div><span class="edge-pill">{selection_tag}</span></div>')
            if st.button(f"OPEN · {scheduled_event['away_team']} at {scheduled_event['home_team']}", key=f"edge_schedule_open_{scheduled_event.get('id', label)}", use_container_width=True):
                st.session_state.edge_game = label
                st.session_state.edge_game_picker = label
                st.session_state.edge_detail_id = None
                st.rerun()
    if default not in labels:
        # Clear stale game/player context when the selected date no longer contains that matchup.
        st.session_state.edge_game = label_list[0]
        st.session_state.edge_game_picker = label_list[0]
        st.session_state.edge_detail_id = None
        default = label_list[0]
    selected = st.selectbox('SELECT GAME', label_list, index=label_list.index(default), key='edge_game_picker')
    previous_game = st.session_state.get('edge_last_game')
    if previous_game is not None and previous_game != selected:
        st.session_state.edge_detail_id = None
        st.session_state.edge_selected_player = None
    st.session_state.edge_last_game = selected
    st.session_state.edge_game = selected
    event = labels[selected]
    game_list = parse_games([event], today)
    game = game_list[0] if game_list else {}
    season = today.year if today.month >= 10 else today.year - 1
    try:
        allteams = teams()
        mapping = {t['full_name']: t['id'] for t in allteams}
        missing = [name for name in (event['away_team'], event['home_team']) if name not in mapping]
        if missing:
            raise ProviderError("team_mapping", "NBA.com team directory did not match: " + ", ".join(missing))
        tids = [mapping[event['away_team']], mapping[event['home_team']]]
        players = roster(tuple(tids), season)
        if not players:
            _game_header(event, game)
            st.warning('NBA.com returned no roster players for either team. Check NBA.com endpoint availability and selected season.')
            return
    except ProviderError as exc:
        _game_header(event, game)
        st.error(f'Player roster unavailable: {exc}')
        if exc.category == 'blocked':
            st.info("NBA.com may be blocking requests from this Streamlit Cloud host. No Ball Don't Lie API key or subscription is used by this data source.")
        return
    except Exception as exc:
        _game_header(event, game)
        st.error(f'Player roster could not be loaded ({type(exc).__name__}). Check the provider connection and team mapping.')
        return

    # Keep roster visibility even if NBA.com historical stats are blocked.
    try:
        hist = logs(tuple(p['id'] for p in players), season)
        stats_status = 'Historical player logs loaded.'
    except ProviderError as exc:
        hist = {}
        stats_status = f'Historical player statistics unavailable: {exc}'
    try:
        opp_logs, league_logs = defensive_logs(tuple(tids), season)
    except ProviderError as exc:
        opp_logs, league_logs = {}, {}
        defense_status = f'Defensive position sample unavailable: {exc}'
    else:
        defense_status = 'NBA-wide defense-versus-position dataset is not connected yet; matchup grades are withheld rather than fabricated.'
    statuses = {p['id']: st.session_state.get(f'edge_status_{p["id"]}', 'active') for p in players}
    restrictions = {p['id']: st.session_state.get(f'edge_cap_{p["id"]}', 48) for p in players}
    team_rows = {}
    for idx, tid in enumerate(tids):
        team_players = [p for p in players if (p.get('team') or {}).get('id') == tid]
        opponent_id = tids[1-idx]
        defense = defensive_profile(opp_logs.get(opponent_id, {}), league_logs)
        spread = game.get('spread')
        if spread is not None and idx == 0: spread = -spread
        team_rows[tid] = project_team(team_players, hist, statuses, restrictions, defense, spread, game.get('total'))
    all_rows = [r for tid in tids for r in team_rows[tid]]
    _game_header(event, game)
    st.caption(f"Schedule: {event.get('schedule_source', 'The Odds API')} · {event.get('schedule_status', 'status unavailable')} · Roster records: {len(players)} · {stats_status}")
    if defense_status.startswith(('Defensive position sample unavailable', 'NBA-wide')):
        st.caption(defense_status)
    if page == 'Today': _today(event, game, team_rows, tids)
    elif page == 'Players': _players(all_rows, event)
    elif page == 'Matchups': _matchups(event, tids, team_rows, opp_logs, league_logs)
    elif page == 'Injuries': _injuries(players, team_rows, statuses, restrictions)
    elif page == 'Scenarios': _scenarios(players, team_rows, statuses, restrictions)


def _game_header(event, game):
    _card(f'''<div class="edge-kicker">GAME CENTER · {game.get('start').strftime('%a, %b %d · %I:%M %p CT') if game.get('start') else 'SCHEDULED'}</div>
    <div style="display:flex;justify-content:space-between;gap:8px;margin:7px 0"><span class="edge-team">{_safe(event['away_team'])}</span><span class="edge-kicker">AT</span><span class="edge-team">{_safe(event['home_team'])}</span></div>
    <div class="edge-kicker" style="margin:5px 0">{_safe(str(event.get('schedule_status') or 'STATUS UNAVAILABLE'))} · SCORE {event.get('away_score') if event.get('away_score') is not None else '—'} – {event.get('home_score') if event.get('home_score') is not None else '—'}{(' · '+_safe(str(event.get('venue'))) ) if event.get('venue') else ''}</div>
    <div class="edge-rule"></div><div style="display:grid;grid-template-columns:repeat(3,1fr);gap:7px">
    <div class="edge-stat"><small>HOME SPREAD</small><b>{_fmt(game.get('spread'))}</b></div><div class="edge-stat"><small>GAME TOTAL</small><b>{_fmt(game.get('total'))}</b></div><div class="edge-stat"><small>AWAY / HOME</small><b>{_fmt(game.get('away_implied'))} / {_fmt(game.get('home_implied'))}</b></div></div>
    <div class="edge-kicker" style="margin-top:8px">{_safe(event.get('schedule_source','Schedule source unavailable'))} · SPORTSBOOK LINES {'AVAILABLE' if game.get('total') is not None or game.get('spread') is not None else 'NOT AVAILABLE'}</div>''')


def _today(event, game, team_rows, tids):
    st.subheader('GAME FAVORS')
    for idx, tid in enumerate(tids):
        team = event['away_team'] if idx == 0 else event['home_team']
        favors = game_favors_detail(team_rows[tid])
        _card(f'''<div class="edge-team">{_safe(team)}</div><div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:9px">
        <div><div class="edge-kicker">STARTERS</div><b>{_safe(favors['starters'])}</b></div><div><div class="edge-kicker">BENCH</div><b>{_safe(favors['bench'])}</b></div></div>
        <div class="edge-rule"></div><small>{_safe(favors['reason'])}</small>''')
    st.caption('Game environment is not an individual player-vs-line recommendation. Starter roles are inferred from recent minutes, not confirmed lineups.')
    if st.button('OPEN COMPLETE PLAYER BREAKDOWN', type='primary', use_container_width=True, key='edge_open_all_players'):
        st.session_state.edge_nav = 'Players'; st.rerun()
    st.subheader('TEAM PLAYER COVERAGE')
    st.write(f"{sum(len(x) for x in team_rows.values())} players returned by the current roster provider across both teams.")


def _players(rows, event):
    if st.session_state.get('edge_detail_id') is not None:
        detail = next((r for r in rows if r['player']['id'] == st.session_state.edge_detail_id), None)
        if detail:
            if st.button('← BACK TO PLAYERS', key=f"edge_back_player_{st.session_state.edge_detail_id}"): st.session_state.edge_detail_id = None; st.rerun()
            _player_detail(detail, event); return
        st.session_state.edge_detail_id = None
    st.subheader('PLAYER ROTATION')
    options = ['All players','Home team','Away team','Starters','Bench','Guards','Wings','Bigs','Active','Out','Returning','Questionable']
    filt = st.selectbox('FILTER PLAYERS', options, key='edge_player_filter')
    visible = rows
    if filt == 'Starters': visible = [r for r in rows if r['starter']]
    elif filt == 'Bench': visible = [r for r in rows if not r['starter']]
    elif filt == 'Guards': visible = [r for r in rows if _position_group(r['player']) == 'Guards']
    elif filt == 'Wings': visible = [r for r in rows if _position_group(r['player']) == 'Wings']
    elif filt == 'Bigs': visible = [r for r in rows if _position_group(r['player']) == 'Bigs']
    elif filt in ('Active','Out','Returning','Questionable'): visible = [r for r in rows if r['status'] == filt.lower()]
    elif filt in ('Home team','Away team'):
        team = event['home_team'] if filt == 'Home team' else event['away_team']; visible = [r for r in rows if (r['player'].get('team') or {}).get('full_name') == team]
    st.caption('Projected roles are based on recent historical minutes. Players with no logs remain listed but have no projection.')
    for r in visible:
        p = r['player']; name = _safe(_name(p)); role = 'PROJECTED STARTER' if r['starter'] else 'ROTATION / UNKNOWN'
        status = _safe(r['status'].upper()); m = _fmt(r['minutes']) if r['base']['n'] else '—'
        _card(f'''<div style="display:flex;justify-content:space-between;gap:8px;align-items:center"><div><b>{name}</b><div class="edge-kicker">{_safe(r['position'])} · {role} · {status}</div></div><div class="edge-pill">{m} MIN</div></div>
        <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:5px;margin-top:9px">{''.join(f'<div class="edge-stat"><small>{s}</small><b>{_fmt(r["stats"].get(s)) if r["base"]["n"] else "—"}</b></div>' for s in ('PTS','REB','AST','PRA'))}</div>''')
        if st.button(f'VIEW PLAYER · {_name(p)}', key=f"edge_open_player_{p['id']}", use_container_width=True):
            st.session_state.edge_detail_id = p['id']; st.rerun()


def _player_detail(r, event):
    p, b = r['player'], r['base']; st.subheader(_name(p))
    st.caption(f"{r['position']} · {'Projected starter' if r['starter'] else 'Rotation / unknown'} · {r['status'].upper()} · {b['n']} recent games")
    st.markdown('### PLAYER PROJECTIONS')
    # Lines are deliberately unavailable until the user explicitly loads market data.
    st.caption('Sportsbook lines: not loaded. Historical baseline and final estimates are shown separately.')
    cols = st.columns(4)
    for col, stat in zip(cols, ('PTS','REB','AST','PRA')): col.metric(stat, _fmt(r['stats'][stat] if b['n'] else None), 'model estimate' if b['n'] else 'no data')
    cols = st.columns(3)
    for col, stat in zip(cols, ('PR','PA','RA')): col.metric(stat, _fmt(r['stats'][stat] if b['n'] else None))
    st.markdown('### LINE & PROBABILITY CHECK')
    market = st.selectbox('MARKET', list(STATS), key=f"edge_market_{p['id']}")
    use_line = st.checkbox('Calculate against a custom line', key=f"edge_use_line_{p['id']}")
    if use_line:
        custom_line = st.number_input('Sportsbook / custom line', value=20.5, step=0.5,
                                      key=f"edge_line_{p['id']}_{market}")
        probability = market_probability(b['splits'].get('Season', []), market, custom_line, r['stats'][market])
        if probability is None:
            st.info('Probability unavailable: at least five usable historical games are required.')
        else:
            pc = st.columns(2)
            pc[0].metric('MODEL OVER', f"{probability['over']*100:.1f}%")
            pc[1].metric('MODEL UNDER', f"{probability['under']*100:.1f}%")
            st.caption(f"Custom line · n={probability['n']} · SD {probability['sd']:.2f} · {probability['method']}")
    else:
        st.caption('No sportsbook line loaded. Enable the custom-line check to evaluate a line you enter.')
    st.markdown('### SCENARIO COMPARISON')
    table = []
    for stat in STATS:
        table.append({'STAT':stat,'BASE':round(sum(b['rates'][x] * b['minutes'] for x in STATS[stat]),1) if b['n'] else '—',
                      'FINAL':round(r['stats'][stat],1) if b['n'] else '—','COLD':round(r['scenarios']['cold'][stat],1) if b['n'] else '—',
                      'BLOWOUT':round(r['scenarios']['blowout'][stat],1) if b['n'] else '—','COMBINED':round(r['scenarios']['combined'][stat],1) if b['n'] else '—'})
    st.dataframe(table, hide_index=True, use_container_width=True)
    st.markdown('### OPPORTUNITY BREAKDOWN')
    cols = st.columns(3)
    cols[0].metric('Baseline minutes', _fmt(b['minutes'] if b['n'] else None)); cols[1].metric('Final minutes', _fmt(r['minutes'] if b['n'] else None), f"{r['minutes']-b['minutes']:+.1f}" if b['n'] else 'no data'); cols[2].metric('Blowout minutes', _fmt(r['blow_minutes'] if b['n'] else None))
    cols = st.columns(3)
    cols[0].metric('FGA', _fmt(b['fga'] if b['n'] else None)); cols[1].metric('3PA', _fmt(b['fg3a'] if b['n'] else None)); cols[2].metric('FTA', _fmt(b['fta'] if b['n'] else None))
    cols = st.columns(3)
    cols[0].metric('2PA', _fmt(b['two_pa'] if b['n'] else None)); cols[1].metric('FG%', _fmt(b['fg_pct']*100 if b['fg_pct'] is not None else None)); cols[2].metric('3P%', _fmt(b['fg3_pct']*100 if b['fg3_pct'] is not None else None))
    st.markdown('### HISTORICAL SPLITS')
    split_rows=[]
    for label, games in b['splits'].items():
        if games:
            split_rows.append({'SAMPLE':label,'GAMES':len(games),'PTS':round(sum(g.get('pts',0) for g in games)/len(games),1),'REB':round(sum(g.get('reb',0) for g in games)/len(games),1),'AST':round(sum(g.get('ast',0) for g in games)/len(games),1)})
    if split_rows: st.dataframe(split_rows, hide_index=True, use_container_width=True)
    else: st.info('No usable historical game logs.')
    st.markdown('### WHY THIS PROJECTION?')
    st.write(f"The baseline uses the player's recent per-minute production rates across {b['n']} games, weighted recent minutes, then applies the modeled rotation minutes, a conservative injury opportunity proxy, a capped positional adjustment when available, and a small game-total environment adjustment.")
    st.warning(f"Cold/hot efficiency scenarios use this player's observed scoring-efficiency variability (cold {b['cold_factor']*100:.1f}% / hot {b['hot_factor']*100:.1f}%). If the historical sample cannot estimate variability, no artificial efficiency shock is applied. Blowout minutes remain role-based heuristics; teammate on/off splits, touches, potential assists, rebound chances and confirmed lineup data are not currently available.")


def _matchups(event, tids, team_rows, opp_logs, league_logs):
    st.subheader('DEFENSE VS POSITION')
    st.warning('The current provider sample is not a complete NBA-wide league baseline. Values are labeled as a reference sample and must not be interpreted as true league averages.')
    for idx, tid in enumerate(tids):
        team = event['away_team'] if idx == 0 else event['home_team']; oppid=tids[1-idx]
        prof=defensive_profile(opp_logs.get(tid,{}),league_logs)
        st.markdown(f'**{team} defensive profile**')
        matrix=[]
        for pos in ('PG','SG','SF','PF','C'):
            m=prof.get(pos,{})
            matrix.append({'POS':pos,**{s:(f"{m[s]['pct']:+.1f}%" if s in m and m[s]['pct'] is not None else '—') for s in ('PTS','REB','AST','PRA','PR','PA','RA')}})
        st.dataframe(matrix,hide_index=True,use_container_width=True)
        for pos in ('PG','SG','SF','PF','C'):
            if pos in prof:
                with st.expander(f'{pos} · detailed comparison'):
                    st.dataframe([{'STAT':s,'ALLOW':round(v['allowed'],1),'REFERENCE':round(v['league'],1),'DIFF':round(v['difference'],1),'DIFF %':round(v['pct'],1),'N':v['n'],'REF N':v['league_n']} for s,v in prof[pos].items()],hide_index=True,use_container_width=True)


def _injuries(players, team_rows, statuses, restrictions):
    st.subheader('INJURY & AVAILABILITY OVERRIDES')
    st.caption('Manual scenario controls. These are not an official injury report. Every change reruns the team allocation and player projections.')
    for p in players:
        pid=p['id']; c1,c2=st.columns([2,1])
        c1.selectbox(f"{_name(p)} · availability",['active','questionable','out','returning'],key=f'edge_status_{pid}')
        c2.number_input(f"Minutes cap · {pid}",0,48,48,key=f'edge_cap_{pid}')
    if st.button('RECALCULATE TEAM',type='primary',use_container_width=True,key='edge_recalculate_team'): st.rerun()
    _team_table(team_rows)


def _scenarios(players, team_rows, statuses, restrictions):
    st.subheader('TEAM SCENARIO LAB')
    st.caption('Set player availability and minute caps in Injuries. This page recalculates from cached historical logs; it does not request new odds.')
    scenario = st.selectbox('SCENARIO VIEW', ['normal','cold','hot','blowout','combined','injury_adjusted','fully_combined'], key='edge_scenario_view')
    for tid, rows in team_rows.items():
        st.markdown('**Team scenario projections**')
        st.dataframe([{'PLAYER':_name(r['player']),'STATUS':r['status'],'MIN':round(r['minutes'],1) if r['base']['n'] else '—',
                       'PTS':round(r['scenarios'][scenario]['PTS'],1) if r['base']['n'] else '—','REB':round(r['scenarios'][scenario]['REB'],1) if r['base']['n'] else '—',
                       'AST':round(r['scenarios'][scenario]['AST'],1) if r['base']['n'] else '—','PRA':round(r['scenarios'][scenario]['PRA'],1) if r['base']['n'] else '—'}
                      for r in rows],hide_index=True,use_container_width=True)
        st.caption(f"Scenario: {scenario}. Cold/hot efficiency estimates are based on observed player-level variation; blowout is a role-based minute heuristic.")
        st.markdown('**Largest modeled opportunity changes**')
        ranked=sorted(rows,key=lambda r:r['minutes']-r['base']['minutes'],reverse=True)
        st.dataframe([{'PLAYER':_name(r['player']),'BASE MIN':round(r['base']['minutes'],1),'FINAL MIN':round(r['minutes'],1),'MIN Δ':round(r['minutes']-r['base']['minutes'],1) if r['base']['n'] else '—','PTS':round(r['stats']['PTS'],1) if r['base']['n'] else '—','PRA':round(r['stats']['PRA'],1) if r['base']['n'] else '—'} for r in ranked[:8]],hide_index=True,use_container_width=True)


def _team_table(team_rows):
    for tid, rows in team_rows.items():
        st.dataframe([{'PLAYER':_name(r['player']),'POS':r['position'],'STATUS':r['status'],'MIN':round(r['minutes'],1) if r['base']['n'] else '—','PTS':round(r['stats']['PTS'],1) if r['base']['n'] else '—','REB':round(r['stats']['REB'],1) if r['base']['n'] else '—','AST':round(r['stats']['AST'],1) if r['base']['n'] else '—','PRA':round(r['stats']['PRA'],1) if r['base']['n'] else '—'} for r in rows],hide_index=True,use_container_width=True)
        st.caption(f"Allocated minutes: {sum(r['minutes'] for r in rows):.1f} / 240 (available historical rotation only)")


def _settings():
    st.subheader('SETTINGS & DATA COVERAGE')
    for key, label in [("ODDS_API_KEY", "The Odds API markets (optional)"), ("ANTHROPIC_API_KEY", "Slip image reading (optional)")]:
        try:
            configured = bool(str(st.secrets.get(key, '')).strip())
        except Exception:
            configured = False
        st.write(f"**{label}:** {'Configured' if configured else 'Not configured'}")
    st.markdown("#### Provider status & diagnostics")
    st.caption("Schedule uses ESPN first and NBA.com ScoreboardV3 as fallback. Roster and historical player logs are independent NBA.com requests; failures do not block the schedule interface.")
    if st.button('TEST SCHEDULE PROVIDERS', key='edge_test_nba_access', use_container_width=True):
        try:
            from datetime import date
            try:
                odds_key = str(st.secrets.get("ODDS_API_KEY", "") or "").strip()
            except Exception:
                odds_key = ""
            rows = __import__('data_edge').games_for_date(date.today().isoformat(), odds_key)
            st.success(f'Schedule provider returned {len(rows)} game(s).')
        except ProviderError as exc:
            st.error(f'Schedule unavailable ({exc.category}): {exc}')
        try:
            directory = teams()
            st.success(f'Static NBA team directory ready: {len(directory)} teams.')
        except Exception as exc:
            st.warning(f'Team directory unavailable: {type(exc).__name__}.')
    diagnostics = __import__('data_edge').provider_diagnostics()
    if diagnostics:
        st.dataframe([{"PROVIDER":v.get("provider"),"OK":v.get("ok"),"HTTP":v.get("status_code") or "—",
                       "LAST UPDATE":v.get("updated"),"DETAIL":v.get("message")} for v in diagnostics.values()],
                     hide_index=True, use_container_width=True)
    else:
        st.info('No provider requests have run in this session yet.')
    st.markdown('[Official NBA injury report](https://www.nba.com/players/injury-report)')
    st.info('Automatic structured injury/news ingestion is not implemented. Manual availability overrides remain available. Usage rate and opportunity fields such as rebound chances, potential assists, touches and drives are not supplied by the current historical-log adapter and are shown as unavailable rather than inferred.')
    st.write('Cache TTLs: ESPN/NBA schedule 5 min; rosters 1 hour; player game logs 6 hours; team directory 24 hours.')
    if st.button('CLEAR CACHED DATA', key='edge_clear_cache'):
        clear_provider_cache()
        st.cache_data.clear()
        st.success('Provider and application caches cleared.')
