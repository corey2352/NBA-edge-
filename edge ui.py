"""Mobile-first NBA Edge interface using reusable Streamlit components and shared styling."""
from datetime import datetime
import streamlit as st
import cards
import player
import model
from slip import plain
from core import CT
from props import fetch_props
from core import STATS, parse_games, parse_props
from data_edge import teams, roster, logs, league_defense, ProviderError, clear_provider_cache
from engine import project_team, game_favors_detail, defensive_profile, position, market_probability

NAV = ['Today', 'Players', 'Matchups', 'Injuries', 'Scenarios', 'Results', 'Settings', 'Slip checker']

CSS = r"""
<style>
    .block-container{padding-top:4rem!important}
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
        if st.button('SHOW WHAT EACH GAME FAVORS', type='primary', width="stretch", key='edge_favor_all'):
            st.session_state.edge_show_favors = True
        for label, scheduled_event in labels.items():
            parsed = parse_games([scheduled_event], today)
            info = parsed[0] if parsed else {}
            start = info.get('start')
            time_label = start.strftime('%I:%M %p CT') if start else 'Time unavailable'
            line_label = (f"Spread {_fmt(info.get('spread'))} · Total {_fmt(info.get('total'))}"
                          if info.get('spread') is not None or info.get('total') is not None
                          else 'Sportsbook lines unavailable')
            st.markdown(cards.game(scheduled_event.get('away_team_abbreviation'), scheduled_event.get('home_team_abbreviation'),
                                   time_label, info.get('spread'), info.get('total'), info.get('away_implied'), info.get('home_implied')),
                        unsafe_allow_html=True)
            if st.session_state.get('edge_show_favors'):
                _favors(scheduled_event, info, today)
            if st.button(f"OPEN · {scheduled_event['away_team']} at {scheduled_event['home_team']}", key=f"edge_schedule_open_{scheduled_event.get('id', label)}", width="stretch"):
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
            raise ProviderError("team_mapping", "Team directory did not match: " + ", ".join(missing))
        tids = [mapping[event['away_team']], mapping[event['home_team']]]
        players = roster(tuple(tids), season)
        if not players:
            _game_header(event, game)
            st.warning('ESPN returned no roster players for either team. Check ESPN availability and selected season.')
            return
    except ProviderError as exc:
        _game_header(event, game)
        st.error(f'Player roster unavailable: {exc}')
        if exc.category == 'blocked':
            st.info("ESPN may be blocking requests from this Streamlit Cloud host. No Ball Don't Lie API key or subscription is used by this data source.")
        return
    except Exception as exc:
        _game_header(event, game)
        st.error(f'Player roster could not be loaded ({type(exc).__name__}). Check the provider connection and team mapping.')
        return

    # Keep roster visibility even if ESPN historical stats are blocked.
    try:
        hist = logs(tuple(p['id'] for p in players), season)
        stats_status = 'Historical player logs loaded.'
    except ProviderError as exc:
        hist = {}
        stats_status = f'Historical player statistics unavailable: {exc}'
    opp_logs, league_logs = {}, {}
    statuses = dict(st.session_state.setdefault('edge_status', {}))
    restrictions = dict(st.session_state.setdefault('edge_caps', {}))
    team_rows = _project(event, game, players, tids, hist, statuses, restrictions)
    full_rows = _project(event, game, players, tids, hist, {}, {})
    ranks = None
    if st.toggle('Include opponent defense (slow first load)', key='edge_use_dvp'):
        try:
            with st.spinner('Ranking all 30 defenses'):
                ranks = league_defense(season)
        except ProviderError as exc:
            st.warning(f'Defense not applied. {exc}')
    day = st.session_state.get('edge_selected_date') or today
    for idx, tid in enumerate(tids):
        rates = model.usage(hist, [p['id'] for p in players if p['team']['id'] == tid])
        ids = [p['id'] for p in players if p['team']['id'] == tid]
        model.teammate_out(team_rows[tid], hist, ids, [p for p in ids if statuses.get(p) == 'out'])
        for group in (team_rows, full_rows):
            model.adjust(group[tid], ranks, tids[1 - idx], day)
            for r in group[tid]:
                r['usage'] = rates.get(r['player']['id'])
    all_rows = [r for tid in tids for r in team_rows[tid]]
    _game_header(event, game)
    st.caption(f"Schedule: {event.get('schedule_source', 'The Odds API')} · {event.get('schedule_status', 'status unavailable')} · Roster records: {len(players)} · {stats_status}")
    if page == 'Today': _today(event, game, team_rows, tids)
    elif page == 'Players': _players(all_rows, event)
    elif page == 'Matchups': _matchups(event, tids, team_rows, opp_logs, league_logs)
    elif page == 'Results': _accuracy(hist)
    elif page == 'Injuries': _injuries(players, team_rows, statuses, restrictions)
    elif page == 'Scenarios': _scenarios(players, team_rows, full_rows)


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
    if st.button('OPEN COMPLETE PLAYER BREAKDOWN', type='primary', width="stretch", key='edge_open_all_players'):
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
    side = st.segmented_control('Team', ['All', event['away_team'], event['home_team']], default='All', key='edge_team_tab')
    if side and side != 'All':
        visible = [r for r in visible if (r['player'].get('team') or {}).get('full_name') == side]
    for r in sorted(visible, key=lambda r: r['minutes'], reverse=True):
        p = r['player']
        stats = {s: f"{r['stats'][s]:.1f}" if r['base']['n'] else '—' for s in ('PTS', 'REB', 'AST', 'PRA')}
        st.markdown(cards.player_row(p['id'], _name(p), f"{r['position']} • {r['status']}", stats), unsafe_allow_html=True)
        if st.button(f"View {_name(p)} ›", key=f"edge_open_player_{p['id']}", width="stretch"):
            st.session_state.edge_detail_id = p['id']; st.rerun()


def _project(event, game, players, tids, hist, statuses, restrictions):
    out = {}
    for idx, tid in enumerate(tids):
        roster_rows = [p for p in players if (p.get('team') or {}).get('id') == tid]
        spread = game.get('spread')
        if spread is not None and idx == 0: spread = -spread
        out[tid] = project_team(roster_rows, hist, statuses, restrictions, {}, spread, game.get('total'))
    return out


def _average(r, stat):
    games = r['base']['splits']['Season']
    return sum(g.get(k, 0) for g in games for k in STATS[stat]) / len(games) if games else 0


def _favors(event, game, today):
    season = today.year if today.month >= 10 else today.year - 1
    try:
        mapping = {t['full_name']: t['id'] for t in teams()}
        tids = [mapping[event['away_team']], mapping[event['home_team']]]
        with st.spinner('Analyzing game'):
            players = roster(tuple(tids), season)
            hist = logs(tuple(p['id'] for p in players), season)
    except (ProviderError, KeyError) as exc:
        st.warning(f'Could not analyze this game. {exc}')
        return
    teams_rows = _project(event, game, players, tids, hist, st.session_state.get('edge_status', {}), {})
    rows = [r for group in teams_rows.values() for r in group if r['base']['n'] and r['minutes'] >= 10]
    if not rows:
        st.info('Not enough player history yet.')
        return
    columns = []
    for title, starter, over, color in (('Starters overs', True, True, cards.GREEN), ('Bench overs', False, True, cards.BLUE),
                                        ('Starters unders', True, False, cards.RED)):
        group = [r for r in rows if r['starter'] == starter]
        hits = sorted((r for r in group if (r['stats']['PRA'] > _average(r, 'PRA')) == over),
                      key=lambda r: abs(r['stats']['PRA'] - _average(r, 'PRA')), reverse=True)
        columns.append((title, round(100 * len(hits) / len(group)) if group else 0,
                        ', '.join(r['player']['last_name'] for r in hits[:3]) or 'none', color))
    top = max(rows, key=lambda r: r['stats']['PRA'] - _average(r, 'PRA'))
    insight = f"{_name(top['player'])} projects {top['stats']['PRA'] - _average(top, 'PRA'):+.1f} PRA against his season average."
    st.markdown(cards.analysis(game.get('spread'), columns, insight), unsafe_allow_html=True)
    st.caption('Percentages compare projections with season averages, not sportsbook lines.')


def _accuracy(hist):
    st.subheader('MODEL ACCURACY')
    rows = model.backtest(hist)
    if not rows:
        st.info('Not enough games to test yet.')
        return
    st.dataframe(rows, hide_index=True, width="stretch")
    st.caption('Last 10 games for players in the selected game, each predicted from earlier games only. Lower miss is better. '
               'Tests the recent-form model, not injury, defense, rest or blowout adjustments.')


def _boxes(items, columns):
    cells = ''.join(f'<div class="edge-stat"><small>{a}</small><b>{b}</b><small>{c}</small></div>' for a, b, c in items)
    return f'<div style="display:grid;grid-template-columns:repeat({columns},1fr);gap:6px">{cells}</div>'


def _props(r, event):
    markets = {'player_points': 'PTS', 'player_rebounds': 'REB', 'player_assists': 'AST',
               'player_points_rebounds_assists': 'PRA'}
    flag = f"edge_props_{event['id']}"
    if st.button('Load prop comparison (uses odds credits)', key='edge_load_props', width="stretch"):
        st.session_state[flag] = True
    if not st.session_state.get(flag):
        return
    try:
        data = fetch_props(st.secrets['ODDS_API_KEY'], event['odds_api_event_id'], ','.join(markets))
    except Exception:
        st.error("The Odds API: couldn't load player props. Check your usage and try again.")
        return
    rows = []
    for market, stat in markets.items():
        lines = {plain(k): v for k, v in parse_props(data, market).items()}
        line = lines.get(plain(_name(r['player'])))
        if line is None:
            continue
        values = [sum(g.get(k, 0) for k in STATS[stat]) for g in r['base']['splits']['Season']]
        over = round(100 * sum(v > line for v in values) / len(values))
        rows.append([stat, f'{line:g}', f"{r['stats'][stat]:.1f}", f"{r['stats'][stat] - line:+.1f}", f'{over}%'])
    if rows:
        st.markdown(cards.table('Player prop comparison', ['Market', 'Line', 'Proj', 'Diff', 'Season over'], rows), unsafe_allow_html=True)
    else:
        st.info('No prop lines are posted for this player yet.')


def _player_detail(r, event):
    p, b = r['player'], r['base']
    team = p.get('team') or {}
    info = (parse_games([event], datetime.fromisoformat(event['commence_time']).astimezone(CT).date()) or [{}])[0]
    matchup = f"{event['away_team']} at {event['home_team']}"
    if info.get('start'):
        matchup += f" • {info['start']:%I:%M %p} CT"
    if info.get('spread') is not None and info.get('total') is not None:
        matchup += f" • {event.get('home_team_abbreviation')} {info['spread']:+.1f}, O/U {info['total']:g}"
    st.markdown(cards.player_header(p['id'], _name(p), team.get('full_name', ''), team.get('abbreviation'),
                                    r['position'], r['status'], matchup), unsafe_allow_html=True)
    if not b['n']:
        st.info('No games found for this player this season.')
        return
    main = ('PTS', 'REB', 'AST', 'PRA')
    st.markdown(cards.stat_tiles([(s, r['stats'][s], r['stats'][s] - _average(r, s)) for s in main]), unsafe_allow_html=True)
    scenarios = [[label] + [f"{r['scenarios'][key][s]:.1f}" for s in main]
                 + [f"{r['blow_minutes'] if key in ('blowout', 'combined') else r['minutes']:.1f}"]
                 for label, key in (('Normal', 'normal'), ('Blowout', 'blowout'), ('Cold shooting', 'cold'), ('Both', 'combined'))]
    st.markdown(cards.table('Projection scenarios', ['Scenario', *main, 'Min'], scenarios, True), unsafe_allow_html=True)
    split = r.get('splits_out')
    if split:
        lines = [[k, f"{split['with'][k]:.1f}", f"{split['without'][k]:.1f}", f"{split['without'][k] - split['with'][k]:+.1f}"]
                 for k in ('MIN', 'Usage', 'FGA', 'PTS', 'REB', 'AST') if split['with'][k] is not None and split['without'][k] is not None]
        st.markdown(cards.table(f"When those players sit ({split['games']} games without, {split['with_games']} with)",
                                ['Stat', 'With', 'Without', 'Change'], lines), unsafe_allow_html=True)
    why = [['Expected minutes vs usual', f"{r['minutes'] - b['minutes']:+.1f}"],
           ['Points from teammates out', f"{r.get('out_effect', {}).get('PTS', r['adjustments']['PTS']['injury_proxy']):+.1f}"],
           ['Teammate history', 'real splits' if r.get('out_effect') else 'estimate or none'],
           ['Points from game total', f"{r['adjustments']['PTS']['environment']:+.1f}"],
           ['Points from defense and rest', f"{r['pts_adjust']:+.1f}"],
           ['Days of rest', r['rest_days']],
           ['Games used', b['n']]]
    st.markdown(cards.table('Why this projection?', ['Factor', 'Effect'], why), unsafe_allow_html=True)
    metrics = [['Usage rate', f"{r['usage']:.1f}%" if r['usage'] else '—'],
               ['Confidence (data quality)', f"{model.confidence(b['splits']['Season'])}/100"],
               ['2PA', f"{b['two_pa']:.1f}"], ['FGA', f"{b['fga']:.1f}"], ['3PA', f"{b['fg3a']:.1f}"], ['FTA', f"{b['fta']:.1f}"]]
    st.markdown(cards.table('Key metrics', ['Per game', 'Value'], metrics), unsafe_allow_html=True)
    _props(r, event)
    st.markdown('#### Hit rates')
    mapping = {t['full_name']: t['id'] for t in teams()}
    mine = (p.get('team') or {}).get('id')
    opponent = next((mapping.get(n) for n in (event['away_team'], event['home_team']) if mapping.get(n) != mine), None)
    start = datetime.fromisoformat(event['commence_time']).astimezone(CT)
    player.render(r, start.year if start.month >= 10 else start.year - 1, opponent,
                  {t['id']: t['abbreviation'] for t in teams()})


def _matchups(event, tids, team_rows, opp_logs, league_logs):
    st.subheader('DEFENSE VS POSITION')
    season = st.session_state.get('edge_selected_date') or datetime.now().date()
    season = season.year if season.month >= 10 else season.year - 1
    if st.button('LOAD MATCHUP RANKS', type='primary', width="stretch", key='edge_load_dvp'):
        st.session_state.edge_dvp = True
    if not st.session_state.get('edge_dvp'):
        st.caption('Reads every team\'s game logs from ESPN, so the first load can take a few minutes. No odds credits used.')
        return
    try:
        with st.spinner('Ranking all 30 defenses'):
            ranks = league_defense(season)
    except ProviderError as exc:
        st.error(str(exc))
        return
    for idx, tid in enumerate(tids):
        opponent = tids[1 - idx]
        offense, defense = (event['away_team'], event['home_team']) if idx == 0 else (event['home_team'], event['away_team'])
        st.markdown(f'**{offense} vs the {defense} defense**')
        table = []
        for group, label in (('G', 'Guards'), ('F', 'Forwards'), ('C', 'Centers')):
            for stat, (allowed, rank) in ranks.get(group, {}).get(opponent, {}).items():
                grade = '🔴 Tough' if rank <= 10 else '🟢 Weak' if rank >= 21 else '🟡 Average'
                table.append({'Vs': label, 'Stat': stat, 'Allowed/game': round(allowed, 1), 'Rank': rank, 'Grade': grade})
        if table:
            st.dataframe(table, hide_index=True, width="stretch")
        else:
            st.info('No games found for this defense.')
    st.caption('Rank 1 allows the least, 30 the most. Counts players on current rosters, so waived players are missing.')


def _injuries(players, team_rows, statuses, restrictions):
    st.subheader('INJURY & AVAILABILITY OVERRIDES')
    st.caption('Manual scenario controls. These are not an official injury report. Every change reruns the team allocation and player projections.')
    for p in players:
        pid = p['id']; c1, c2 = st.columns([2, 1])
        options = ['active', 'questionable', 'out', 'returning']
        status = c1.selectbox(f"{_name(p)}", options, index=options.index(statuses.get(pid, 'active')), key=f'w_status_{pid}')
        cap = c2.number_input('Min cap', 0, 48, int(restrictions.get(pid, 48)), key=f'w_cap_{pid}')
        if status != statuses.get(pid, 'active') or cap != restrictions.get(pid, 48):
            st.session_state.edge_status[pid] = status
            st.session_state.edge_caps[pid] = cap
            st.rerun()
    _team_table(team_rows)


def _scenarios(players, team_rows, full_rows):
    st.subheader('SCENARIO SIMULATOR')
    store = st.session_state.edge_status
    names = {p['id']: _name(p) for p in players}
    current = [pid for pid in names if store.get(pid) == 'out']
    out = st.multiselect('Who is out?', list(names), default=current, format_func=names.get,
                         key=f"w_out_{'_'.join(str(t) for t in team_rows)}")
    if set(out) != set(current):
        for pid in names:
            if pid in out: store[pid] = 'out'
            elif store.get(pid) == 'out': store[pid] = 'active'
        st.rerun()
    view = st.radio('Game script', ['normal', 'blowout', 'cold', 'hot', 'combined'], horizontal=True, key='edge_scenario_view')
    for tid, rows in team_rows.items():
        before = {r['player']['id']: r for r in full_rows[tid]}
        st.markdown(f"**{(rows[0]['player'].get('team') or {}).get('full_name', '') if rows else ''}**")
        table = [{'Photo': cards.photo_url(r['player']['id']), 'Player': _name(r['player']), 'Pos': r['position'], 'Min': round(r['blow_minutes'] if view in ('blowout', 'combined') else r['minutes'], 1),
                  'PTS': round(r['scenarios'][view]['PTS'], 1), 'PRA': round(r['scenarios'][view]['PRA'], 1),
                  'PRA change': round(r['scenarios'][view]['PRA'] - before[r['player']['id']]['stats']['PRA'], 1)}
                 for r in rows if r['base']['n'] and r['status'] != 'out']
        st.dataframe(sorted(table, key=lambda x: -x['PRA']), hide_index=True, width="stretch",
                     column_config={'Photo': st.column_config.ImageColumn('')})
    changes = []
    for rows in team_rows.values():
        for r in rows:
            s = r.get('splits_out')
            if s and None not in (s['with']['Usage'], s['without']['Usage']):
                changes.append({'Player': _name(r['player']), 'Games': s['games'],
                                **{k: round(s['without'][k] - s['with'][k], 1) for k in ('Usage', 'FGA', 'PTS', 'REB', 'AST')}})
    if changes:
        st.markdown('**Who plays differently when they sit**')
        st.dataframe(sorted(changes, key=lambda c: -c['FGA']), hide_index=True, width="stretch")
    st.caption('Change is against the normal projection with everyone playing. Injury and blowout effects are estimates.')


def _team_table(team_rows):
    for tid, rows in team_rows.items():
        st.dataframe([{'PLAYER':_name(r['player']),'POS':r['position'],'STATUS':r['status'],'MIN':round(r['minutes'],1) if r['base']['n'] else '—','PTS':round(r['stats']['PTS'],1) if r['base']['n'] else '—','REB':round(r['stats']['REB'],1) if r['base']['n'] else '—','AST':round(r['stats']['AST'],1) if r['base']['n'] else '—','PRA':round(r['stats']['PRA'],1) if r['base']['n'] else '—'} for r in rows],hide_index=True,width="stretch")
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
    st.caption("Schedule and odds come from The Odds API. Roster and historical player logs are ESPN requests; failures do not block the schedule interface.")
    if st.button('TEST SCHEDULE PROVIDER', key='edge_test_nba_access', width="stretch"):
        try:
            from datetime import date
            try:
                odds_key = str(st.secrets.get("ODDS_API_KEY", "") or "").strip()
            except Exception:
                odds_key = ""
            rows = __import__('data_edge').games_for_date(date.today().isoformat())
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
                     hide_index=True, width="stretch")
    else:
        st.info('No provider requests have run in this session yet.')
    st.markdown('[Official NBA injury report](https://www.nba.com/players/injury-report)')
    st.info('Automatic structured injury/news ingestion is not implemented. Manual availability overrides remain available. Usage rate and opportunity fields such as rebound chances, potential assists, touches and drives are not supplied by the current historical-log adapter and are shown as unavailable rather than inferred.')
    st.write('Cache TTLs: Odds API schedule 10 min; rosters 1 hour; player game logs 1 hour; team directory 24 hours.')
    if st.button('CLEAR CACHED DATA', key='edge_clear_cache'):
        clear_provider_cache()
        st.cache_data.clear()
        st.success('Provider and application caches cleared.')
