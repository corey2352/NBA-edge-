"""Mobile-first NBA Edge interface using reusable Streamlit components and shared styling."""
import json
import os
from collections import Counter
from datetime import datetime, timedelta
import altair as alt
import streamlit as st
import cards
import picks
import player
import shots
import model
from core import CT
from props import fetch_props, MARKETS
from core import STATS, blowout_chance, minutes, game_started, parse_games, parse_props, name_key
from engine import OUT
from data_edge import kalshi_props, depth_positions, pick_spot, final_games, live_scores, team_pace, todays_starters, game_starters, injury_report, teams, roster, logs, ProviderError, clear_provider_cache
from engine import project_team, baseline

VERSION = "v91"
NAV = ['Today', 'Players', 'Check list', 'Best spots', 'Favorites', 'Matchups', 'Injuries', 'Scenarios', 'Results', 'Settings', 'Slip checker']
MAIN = ('PTS', 'REB', 'AST', 'PRA')
GREEN, RED, AMBER, BLUE, MUTED = '#2ee66b', '#ff4d5e', '#f5c518', '#3b9bff', '#8fa3c4'

CSS = r"""
<style>
.stApp,[data-testid="stHeader"]{background:#050b18;color:#f8fafc}
.block-container{padding-top:4rem!important}
.stApp p,.stApp label,.stApp h1,.stApp h2,.stApp h3,.stApp h4{color:#f8fafc}
.stApp button,[data-baseweb="select"]>div,[data-baseweb="input"],[data-baseweb="base-input"],.stApp input,[data-testid="stExpander"] details{background:#0f1a30!important;border-color:#24365a!important;color:#f8fafc!important}
.stApp button[kind="primary"],[data-testid="stBaseButton-primary"],.stApp button[data-variant="segmented_control"][data-selected="true"]{background:#5531d6!important;border-color:#7c5cff!important;color:#fff!important}
[data-testid="stPopoverBody"]{background:#0b1426!important}
.nx{background:linear-gradient(160deg,#111d36,#0b1426);border:1px solid #223457;border-radius:14px;padding:12px;margin:2px 0;color:#f8fafc}
.nx small{color:#8fa3c4}
.nx table{width:100%;border-collapse:collapse;font-size:.82rem}
.nx th{color:#8fa3c4;font-weight:600;text-align:right;border:0;padding:5px 3px}
.nx td{text-align:right;border:0;border-top:1px solid #1b2a47;padding:6px 3px;white-space:nowrap}
.nx th:first-child,.nx td:first-child{text-align:left}
.nx{max-width:100%;box-sizing:border-box;overflow-x:auto}
.nx td:first-child{white-space:normal}
.nx th{padding-left:3px}
.nx.kv td{white-space:normal;vertical-align:top;overflow-wrap:anywhere}
.nx.kv td:first-child{width:52%;padding-right:10px}
.g4{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}
.g3{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}
.tile{background:#101c35;border:1px solid #223457;border-radius:12px;padding:8px 3px;text-align:center;line-height:1.35}
.row{display:grid;align-items:center;gap:4px;background:#0c162b;border:1px solid #1d2d4d;border-radius:12px;padding:6px 8px;color:#f8fafc}
.face{border-radius:10px;object-fit:cover;object-position:top;background:#17233d}
.pill{background:#16b84e;color:#fff;border-radius:16px;padding:5px 9px;font-weight:700;font-size:.85rem;white-space:nowrap;text-align:center}
.dot{width:24px;height:24px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:.72rem;font-weight:800;color:#04110a}
[class*="st-key-row_"]{flex-wrap:nowrap!important;gap:6px!important}
[class*="st-key-row_"]>div:first-child{min-width:0;flex:1 1 0!important}
[class*="st-key-row_"] [data-testid="stMarkdownContainer"]{margin-bottom:0!important}
.stApp [class*="st-key-row_"] button{min-width:40px;min-height:54px;padding:0;border-radius:12px;font-size:1.5rem;background:#5531d6!important;border-color:#7c5cff!important}

/* header and menu */
.stApp [class*="st-key-row_"] [class*="st-key-star_"] button{background:transparent!important;border:1px solid #2b3d66!important;min-height:30px;height:30px}
.stApp [class*="st-key-row_"] [class*="st-key-star_"] button p{color:#ffd24a!important;font-size:1.3rem;line-height:1}
.stApp [class*="st-key-row_"] [class*="st-key-stack_"] [class*="st-key-tap_"] button{min-height:34px;height:34px}
[class*="st-key-row_"] [class*="st-key-stack_"]{gap:3px!important}
[class*="st-key-row_"] [class*="st-key-stack_"]{flex:0 0 auto!important;width:auto!important}
.st-key-topbar{position:relative;padding-bottom:10px;border-bottom:1px solid #1b2a47}
.brand{display:flex;gap:11px;align-items:center;line-height:1.2}
.brand b{font-size:1.2rem;letter-spacing:.04em}.brand b span{color:#9b7bff}.brand small{color:#8fa3c4}
.ball{width:40px;height:40px;border-radius:50%;background:radial-gradient(circle at 32% 30%,#ffb15c,#f26b1d 55%,#a83c06);position:relative;overflow:hidden;box-shadow:0 0 18px #f26b1d55;flex:none}
.ball:before,.ball:after{content:"";position:absolute;inset:0;background:linear-gradient(#3a1602,#3a1602) 50% 0/2px 100% no-repeat,linear-gradient(#3a1602,#3a1602) 0 50%/100% 2px no-repeat}
.ball:after{background:none;inset:-4px -17px;border-left:2px solid #3a1602;border-right:2px solid #3a1602;border-radius:50%}
.st-key-topbar [data-testid="stPopover"] button{min-width:52px;min-height:46px;border-radius:14px;font-size:1.35rem}
.st-key-topbar [data-testid="stPopover"] button [data-testid="stIconMaterial"]:last-child:not(:first-child){display:none}
[data-testid="stPopoverBody"]{border:1px solid #27406b!important;border-radius:18px!important;box-shadow:0 18px 50px #000a!important;animation:drop .22s ease-out}
[data-testid="stPopoverBody"] button{justify-content:flex-start!important;min-height:42px;border-radius:12px;background:#0f1a30;border-color:#24365a}
[data-testid="stPopoverBody"] button[data-testid="stBaseButton-primary"]{background:#5531d6;border-color:#7c5cff}
[data-testid="stPopoverBody"]{max-height:80vh!important}
[data-testid="stPopoverBody"] [data-testid="stVerticalBlock"]{gap:.45rem}
[data-testid="stPopoverBody"] button>div{justify-content:flex-start!important}

/* login */
.login{text-align:center;padding:5vh 0 6px;animation:rise .6s ease-out}
.login .ball{width:96px;height:96px;margin:0 auto;animation:bounce 1.6s cubic-bezier(.45,0,.55,1) infinite;box-shadow:0 0 46px #f26b1d77}
.login .ball:after{inset:-8px -40px;border-width:4px}.login .ball:before{background-size:4px 100%,100% 4px}
.login .shadow{width:66px;height:10px;margin:10px auto 14px;border-radius:50%;background:#000;filter:blur(5px);animation:shade 1.6s cubic-bezier(.45,0,.55,1) infinite}
.barbtn{flex:1;min-width:34px;display:flex;flex-direction:column;align-items:center;background:none;border:0;padding:0;color:inherit;font:inherit;cursor:pointer}
.gamepop{width:min(330px,90vw);background:#101c35;color:#fff;border:1px solid #7c5cff;border-radius:16px;padding:14px;box-shadow:0 18px 50px rgba(0,0,0,.6)}
.gamepop::backdrop{background:rgba(0,0,0,.55)}
.login [data-testid="stHeaderActionElements"]{display:none;}
.login h1{font-size:2.1rem;letter-spacing:.06em;margin:0;padding:0}
.login h1 span{background:linear-gradient(90deg,#9b7bff,#3b9bff,#9b7bff);background-size:200% auto;-webkit-background-clip:text;background-clip:text;color:transparent;animation:shine 3s linear infinite}
.login small{color:#8fa3c4;letter-spacing:.14em;text-transform:uppercase}
.login-foot{text-align:center;color:#8fa3c4;font-size:.8rem}
[data-testid="stForm"]{background:linear-gradient(160deg,#111d36,#0b1426);border:1px solid #27406b!important;border-radius:20px;padding:20px;box-shadow:0 20px 60px #0008;animation:rise .7s .1s ease-out backwards;max-width:420px;margin:0 auto}
[data-testid="stTextInputRootElement"]{background:#0a1224!important;border:1px solid #2b4170!important;border-radius:12px!important;overflow:hidden}
[data-testid="stTextInputRootElement"]:focus-within{border-color:#7c5cff!important;box-shadow:0 0 0 3px #7c5cff33}
[data-testid="stTextInputRootElement"] *{background:transparent!important;border-color:transparent!important}
.stApp input::placeholder{color:#8fa3c4!important;opacity:1}
[data-testid="stForm"] button{min-height:48px;border-radius:12px;font-weight:700}
.stApp [data-testid="stForm"] button[data-testid="stBaseButton-primaryFormSubmit"]{background:linear-gradient(90deg,#5531d6,#3b6fff)!important;border:0!important}

/* motion */
.nx,.tile,.row,[data-testid="stAlert"]{animation:rise .45s ease-out backwards}
.g4 .tile:nth-child(2),.g3 .tile:nth-child(2){animation-delay:.07s}.g4 .tile:nth-child(3),.g3 .tile:nth-child(3){animation-delay:.14s}.g4 .tile:nth-child(4){animation-delay:.21s}
.row,.stApp button{transition:transform .15s ease,border-color .2s ease,box-shadow .2s ease}
[class*="st-key-row_"]:hover .row{border-color:#7c5cff;box-shadow:0 6px 22px #5531d644}
[class*="st-key-row_"]:active .row,.stApp button:active{transform:scale(.97)}
.bar{transform-origin:bottom;animation:grow .7s cubic-bezier(.2,.8,.2,1) backwards}
.court{animation:rise .6s ease-out backwards}
.ring{animation:spin .8s cubic-bezier(.2,.8,.2,1) backwards}
.live{animation:pulse 1.8s ease-in-out infinite}
@keyframes rise{from{opacity:0;transform:translateY(12px)}}
@keyframes drop{from{opacity:0;transform:translateY(-10px) scale(.97)}}
@keyframes grow{from{transform:scaleY(0)}}
@keyframes spin{from{opacity:0;transform:rotate(-160deg) scale(.6)}}
@keyframes bounce{50%{transform:translateY(-22px) rotate(18deg)}}
@keyframes shade{50%{transform:scale(.6);opacity:.45}}
@keyframes shine{to{background-position:200% center}}
@keyframes pulse{50%{box-shadow:0 0 0 7px #16b84e00}0%,100%{box-shadow:0 0 0 0 #16b84e88}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>
"""


LOGIN = ('<div class="login"><div class="ball"></div><div class="shadow"></div><h1>COREY’S <span>PICKS</span></h1>'
         '<small>Projections · Matchups · Injuries</small></div>')


def _name(p): return f"{p.get('first_name','')} {p.get('last_name','')}".strip() or f"Player {p.get('id')}"
def _short(p): return f"{p.get('first_name','')[:1]}. {p.get('last_name','')}"
def _safe(s): return str(s).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')
def _html(body): st.markdown(body, unsafe_allow_html=True)
def _box(body, style=''): _html(f'<div class="nx" style="{style}">{body}</div>')
def _abbr(p): return (p.get('team') or {}).get('abbreviation') or ''
def _face(pid, size=44): return f'<img class="face" src="{cards.photo_url(pid)}" width="{size}" height="{size}">'
def _season(day): return day.year if day.month >= 10 else day.year - 1


def _table(head, rows, highlight=False):
    """Cells are ready HTML; callers escape names."""
    out = '<table><tr>' + ''.join(f'<th>{h}</th>' for h in head) + '</tr>'
    for i, row in enumerate(rows):
        out += f'<tr style="{"background:#0d4fb0" if highlight and i == 0 else ""}">' + ''.join(f'<td>{c}</td>' for c in row) + '</tr>'
    return out + '</table>'


def _signed(v, digits=1):
    return f'<span style="color:{GREEN if v >= 0 else RED}">{v:+.{digits}f}</span>'


def _dot(status):
    letter, color = ('O', RED) if status in OUT else ('Q', AMBER) if status in ('questionable', 'returning') else ('H', GREEN)
    return f'<span class="dot" style="background:{color}">{letter}</span>'


def _star(key, day, pid, game, name):
    on = any(f['pid'] == pid for f in picks.favorites(day))
    if st.button('★' if on else '☆', key=f'star_{key}', width='content'):
        picks.toggle_favorite(day, pid, game, name)
        st.rerun()


def _tap_row(key, html, fav=None):
    """A card with a visible open button beside it (works in iPhone Safari)."""
    with st.container(horizontal=True, vertical_alignment='center', gap='small', key=f'row_{key}'):
        st.markdown(html, unsafe_allow_html=True, width='stretch')
        if fav is None:
            return st.button('›', key=f'tap_{key}', width='content')
        with st.container(width='content', gap='small', key=f'stack_{key}'):
            tapped = st.button('›', key=f'tap_{key}', width='content')
            _star(key, *fav)
        return tapped


def _open(pid):
    st.session_state.edge_detail_id = pid
    st.session_state.edge_nav = 'Players'
    st.rerun()


def _season_average(r, stat):
    games = r['base']['splits']['Season']
    if not games:
        return '—'
    values = [player.value(g, stat) for g in games]
    return f'{sum(values) / len(values):.1f} this season, {sum(values[:5]) / len(values[:5]):.1f} last 5'


def _average(r, stat):
    games = r['base']['splits']['Season']
    return sum(g.get(k, 0) for g in games for k in STATS[stat]) / len(games) if games else 0


def _statuses(players, hist):
    try:
        report, checked = injury_report()
        st.session_state.edge_checked = f'Injury report: ESPN, checked {checked:%I:%M %p} CT.'
    except ProviderError as exc:
        report = {}
        st.session_state.edge_checked = ''
        st.error(f'Injuries NOT included in these projections. {exc}')
    return model.apply_injuries(players, hist, report, st.session_state.setdefault('edge_status', {}))


def _build(ctx, statuses, restrictions, total=None, spread=None):
    """Projected rows per team, with real teammate-out history, rest and defense applied."""
    game = dict(ctx['game'])
    if total is not None: game['total'] = total
    if spread is not None: game['spread'] = spread
    losses = []
    for tid in ctx['tids']:
        missing = []
        for p in ctx['players']:
            if (p.get('team') or {}).get('id') == tid and statuses.get(p['id']) in ('out', 'questionable'):
                base = baseline(ctx['hist'].get(p['id'], []))
                missing.append((statuses[p['id']], base['rates']['PTS'] * base['minutes']))
        losses.append(model.injury_loss(missing))
    margin = model.expected_margin(game.get('spread'), losses[1], losses[0])
    ctx['closeness'] = {'margin': margin, 'away_loss': losses[0], 'home_loss': losses[1]} if statuses == ctx.get('statuses') else ctx.get('closeness')
    if margin is not None:
        game['spread'] = -margin
    everyone = ctx.get('back') or {}
    back = {p: n for p, n in everyone.items() if statuses.get(p) in ('returning', 'questionable')}
    limits = {p: model.return_minutes(ctx['hist'], p, n) for p, n in back.items()}
    restrictions = {**limits, **restrictions}
    out = {}
    for idx, tid in enumerate(ctx['tids']):
        roster_rows = [p for p in ctx['players'] if (p.get('team') or {}).get('id') == tid]
        line = game.get('spread')
        if line is not None and idx == 0: line = -line
        out[tid] = project_team(roster_rows, ctx['hist'], statuses, restrictions, {}, line, game.get('total'), blend=ctx.get('blend'))
        steps = {}
        def note(label, rows=out[tid]):
            for r in rows:
                steps.setdefault(r['player']['id'], []).append((label, {s: r['stats'][s] for s in MAIN[:3]}, r['minutes']))
        note('His own rates and minutes, with the game total')
        ids = [p['id'] for p in roster_rows]
        team_hist = {p: [g for g in ctx['hist'].get(p, []) if g['team'].get('id') == tid] for p in ids}
        # long-term absences matter too when he played big minutes: the season average still includes games with him
        sitting = [p for p in ids if statuses.get(p) == 'out'
                   or (statuses.get(p) in ('long-term out', 'not playing') and team_hist[p]
                       and sum(map(minutes, team_hist[p][:10])) / len(team_hist[p][:10]) >= 24)]
        model.teammate_out(out[tid], team_hist, ids, sitting)
        note('Teammates who are out')
        recent = sorted({g['game']['date'] for p in ids for g in team_hist[p]}, reverse=True)[:10]
        present = [p for p in ids if statuses.get(p, 'active') == 'active' and p not in back and len(team_hist[p]) >= 3
                   and sum(map(minutes, team_hist[p][:10])) / len(team_hist[p][:10]) >= 24
                   and len({g['game']['date'] for g in team_hist[p]} & set(recent)) < len(recent)]
        model.teammate_back(out[tid], team_hist, ids, [p for p in ids if p in back], present)
        note('Teammates coming back')
        for r in out[tid]:
            pid = r['player']['id']
            r['back'] = (back[pid], limits[pid]) if pid in back else None
        before = {r['player']['id']: dict(r['stats']) for r in out[tid]}
        model.adjust(out[tid], ctx['ranks'], ctx['tids'][1 - idx], ctx['day'])
        note('Defense vs position and rest')
        paces = ctx.get('pace') or {}
        model.apply_pace(out[tid], model.pace_factor(paces.get(tid), paces.get(ctx['tids'][1 - idx])))
        note('Pace')
        drawn = ctx.get('fta') or {}
        model.apply_fouls(out[tid], ctx['hist'], drawn.get(ctx['tids'][1 - idx]),
                          sum(drawn.values()) / len(drawn) if drawn else None)
        note('Foul risk')
        zones = ctx.get('zones') or {}
        if zones:
            averages = {z: sum(t[z][0] for t in zones.values()) / len(zones) for z in shots.ZONES}
            model.apply_zones(out[tid], ctx.get('zone_points') or {}, zones.get(ctx['tids'][1 - idx]), averages)
            note('Shot zones')
        model.apply_h2h(out[tid], ctx['hist'], ctx.get('previous') or {}, ctx['tids'][1 - idx])
        note('Head to head')
        model.limit_matchup(out[tid], before)
        note('Cap on matchup changes')
        model.apply_blowout_risk(out[tid], game.get('spread'))
        note('Blowout minutes')
        for r in out[tid]:
            r['learned'] = learned = {s: (ctx.get('learned') or {}).get(s, 0.0) for s in MAIN[:3]}
            for block in [r['stats'], *r['scenarios'].values()]:
                for s, change in learned.items():
                    block[s] *= 1 + change
                for combo, keys in STATS.items():
                    block[combo] = sum(block[k.upper()] for k in keys) * r.get('line_fix', {}).get(combo, 1)
        note('Learned from past results')
        for r in out[tid]:
            r['steps'] = steps.get(r['player']['id'], [])
        rates = model.usage(team_hist, ids)
        for r in out[tid]:
            r['usage'] = rates.get(r['player']['id'])
    return out


@st.cache_resource
def _pregame_odds():
    """Last spread and total seen before tip-off, so a started game keeps them until the app restarts."""
    return {}


def _position(r):
    return r['player'].get('exact') or r['position']


def _load(event, today, with_defense=True, finished=None):
    season = _season(today)
    mapping = {t['full_name']: t['id'] for t in teams()}
    missing = [n for n in (event['away_team'], event['home_team']) if n not in mapping]
    if missing:
        raise ProviderError("team_mapping", "Team directory did not match: " + ", ".join(missing))
    tids = [mapping[event['away_team']], mapping[event['home_team']]]
    with st.spinner('Loading rosters and player history'):
        players = roster(tuple(tids), season)
        if not players:
            raise ProviderError("empty", "ESPN returned no roster players for either team.")
        hist = logs(tuple(p['id'] for p in players), season)
    try:
        previous = logs(tuple(p['id'] for p in players), season - 1)
    except ProviderError:
        previous = {}  # head-to-head then uses this season only
    exact = depth_positions(tuple(tids))
    for p in players:
        p['exact'] = pick_spot(exact.get(p['id']), p.get('position'), _name(p))
    full, actual, sat = hist, {}, {}
    if finished:  # grading a past game: nothing from that game or later may feed the projection
        hist, actual, sat = model.before_game(hist, players, finished)
    ranks, drawn, zones, zone_points = None, {}, {}, {}
    recent_ranks, window, season_ranks, trial = {}, 'season', {}, {}
    try:
        with st.spinner('Loading what every team allows (about a minute the first time)'):
            table = shots.league(today.isoformat())
            ranks, drawn, zones = table['positions'], table.get('fta', {}), table.get('zones', {})
            recent_ranks, window = table.get('positions_recent', {}), table.get('window', 'season')
            season_ranks = table.get('positions_season', {})
            trial = table.get('trial', {})
            margins = table.get('margins', {})
            for games in hist.values():  # mark how lopsided each past game was, for the minutes projection
                for g in games:
                    g['margin'] = margins.get(str(g['game']['id']))
            last_games = set()
            for tid in tids:
                recent = {g['game']['id']: g['game']['date'] for games in hist.values() for g in games if g['team'].get('id') == tid}
                last_games.update(sorted(recent, key=recent.get, reverse=True)[:10])
            zone_points = shots.points_by_zone(last_games)
    except ProviderError as exc:
        st.warning(f'Defense not applied. {exc}')
    game = (parse_games([event], datetime.fromisoformat(event['commence_time'].replace('Z', '+00:00')).astimezone(CT).date()) or [{}])[0]
    pace = {}
    with st.spinner('Checking both teams\' pace'):
        for tid in tids:
            recent = {g['game']['id']: g['game']['date'] for games in hist.values() for g in games if g['team'].get('id') == tid}
            pace[tid] = team_pace(tuple(sorted(recent, key=recent.get, reverse=True)[:10]))
    odds_keys = ('spread', 'total', 'home_implied', 'away_implied')
    if game_started(event):  # live spreads and totals would distort pace, total and blowout estimates
        game = {**game, **dict.fromkeys(odds_keys), **_pregame_odds().get(event['id'], {})}
    elif game.get('spread') is not None or game.get('total') is not None:
        _pregame_odds()[event['id']] = {k: game.get(k) for k in odds_keys}
    return {'full_hist': full, 'actual': actual, 'sat': sat, 'event': event, 'game': game, 'tids': tids, 'players': players, 'hist': hist, 'previous': previous, 'recent_ranks': recent_ranks, 'trial': trial, 'season_ranks': season_ranks, 'window': window, 'ranks': ranks, 'pace': pace, 'fta': drawn, 'zones': zones, 'zone_points': zone_points, 'blend': model.tune(hist),
            'day': today, 'season': season}


def _scores(day):
    try:
        return live_scores(day.isoformat())
    except ProviderError:
        return None


@st.fragment(run_every=30)
def _live_card(event, day):
    """Refreshes itself every 30 seconds while the main page is open."""
    scores = _scores(day)
    if scores is None:
        _box('Live score could not be loaded right now.')
        return
    game = scores.get((event['away_team'], event['home_team']))
    if not game:
        return
    live = game['state'] == 'in'

    def side(key):
        return (f'<div style="text-align:center">{cards.logo(event.get(key + "_team_abbreviation"), 46)}<br>'
                f'<b style="font-size:2rem">{_safe(game[key])}</b></div>')
    _box('<div style="display:grid;grid-template-columns:1fr 1.2fr 1fr;align-items:center">' + side('away')
         + f'<div style="text-align:center"><b style="color:{RED if live else GREEN}">{"● LIVE" if live else "FINAL"}</b><br>'
         f'<small>{_safe(game["clock"])}</small></div>' + side('home') + '</div>', f'border-color:{RED if live else GREEN}')


def _prepare(event, today):
    """Everything the screens need for one game."""
    ctx = _load(event, today)
    statuses, notes = _statuses(ctx['players'], ctx['hist'])
    restrictions = dict(st.session_state.setdefault('edge_caps', {}))
    ctx.update(statuses=statuses, notes=notes, restrictions=restrictions,
               back=model.returners(ctx['players'], ctx['hist'], statuses))
    record = picks.load().values()
    ctx['learned'] = {s: picks.correction(record, s) for s in ('PTS', 'REB', 'AST')}
    team_rows = _build(ctx, statuses, restrictions)
    ctx['lineups'] = _lineups(ctx, team_rows)
    ctx['rows'] = [r for tid in ctx['tids'] for r in team_rows[tid]]
    return ctx, team_rows


def _insight(ctx):
    rows = ctx['rows']
    if any(r.get('no_over') for r in rows):
        return 'Heavily favored game. Starters may sit late, so no starter overs.'
    gains = [r for r in rows if r['status'] not in OUT and (r.get('out_effect') or {}).get('PTS', 0) >= 1]
    if gains:
        best = max(gains, key=lambda r: r['out_effect']['PTS'])
        return f"{_name(best['player'])} scores more when tonight's missing teammates sit ({best['out_effect']['PTS']:+.1f} PTS)."
    out = [_name(r['player']) for r in rows if r['status'] == 'out' and r['base']['minutes'] >= 25]
    if out:
        return f"Key players out: {', '.join(out[:3])}."
    pace = [ctx['pace'].get(t) for t in ctx['tids']]
    if all(pace) and sum(pace) / 2 >= model.FAST_PACE:
        return 'Fast-paced matchup, which helps volume.'
    return 'Nothing major is moving this game.'


def _card_picks(event, ctx):
    """This game's best players on both sides, up to three each, with a star on the ones that pass."""
    if not ctx.get('day'):
        return ''
    out, taken, lines = '', set(), False
    for want, color in (('Over', GREEN), ('Under', RED)):
        saved, found = _side_rows(ctx, ctx['rows'], want)
        lines = lines or bool(saved)
        top = [b for b in found if b['r']['player']['id'] not in taken][:TOP_PER_GAME]
        if not top:
            continue
        out += f'<div style="margin-top:8px"><b style="color:{color}">Best {want.lower()}s</b></div>'
        for b in top:
            taken.add(b['r']['player']['id'])
            note = '' if b['passes'] else ' · ' + (b['blocked'] or 'Lean only, not recommended')
            if _warned(b['r'], want):
                note += ' · ⚠️ Blowout risk'
            out += (f'<div style="padding:6px 0;border-bottom:1px solid #1b2a47">{"⭐ " if b["passes"] else ""}'
                    f'<b>{_safe(_name(b["r"]["player"]))}</b> · <b style="color:{color}">{want} {b["line"]:g}</b> '
                    f'<small>{b["stat"]}</small> · <b>{100 * b["chance"]:.0f}%</b><br><small>Proj {b["r"]["stats"][b["stat"]]:.1f} · '
                    f'{b["r"]["minutes"]:.0f} min{_safe(note)}</small></div>')
    if not out:
        out = '<br><small>No saved line leans either way.</small>' if lines else (
            '<br><small>No lines loaded yet. Open ☰ → Players → Best overs to load them.</small>')
    return f'<div style="margin-top:8px"><b style="font-size:.85rem">Best Players</b>{out}</div>'


HIGH_TOTAL, LOW_TOTAL = 232, 222  # my cut-offs for a high or low game total


def best_for(ctx):
    """(headline, reasons): what kind of pick this game suits, from blowout risk, total and pace."""
    game, rows = ctx.get('game') or {}, ctx.get('rows') or []
    spread, total = game.get('spread'), game.get('total')
    paces = [(ctx.get('pace') or {}).get(t) for t in ctx['tids']]
    pace = sum(paces) / len(paces) if paces and all(paces) else None
    reasons, score = [], 0
    if total is not None:
        level = 1 if total >= HIGH_TOTAL else -1 if total <= LOW_TOTAL else 0
        score += level
        reasons.append(f'{("Low", "Average", "High")[level + 1]} total {total:g}')
    if pace is not None:
        level = 1 if pace >= model.FAST_PACE else -1 if pace <= model.SLOW_PACE else 0
        score += level
        reasons.append(f'{("Slow", "Average", "Fast")[level + 1]} pace {pace:.0f}')
    if any(r.get('no_over') for r in rows) or (spread is not None and abs(spread) >= model.MAJOR_SPREAD):
        return 'Starter unders and bench overs', ['Heavy favorite: starters may sit'] + reasons
    if spread is not None and abs(spread) >= model.BIG_SPREAD:
        return 'Starter unders', [f'Blowout risk, spread {abs(spread):g}'] + reasons
    if spread is not None:
        score += abs(spread) <= 5
        reasons.insert(0, f'{"Close game" if abs(spread) <= 5 else "Could pull away"}, spread {abs(spread):g}')
    if total is None and pace is None:
        return 'Not enough information yet', reasons
    headline = ('Starter overs' if score >= 2 else 'Leans starter overs' if score == 1 else
                'Starter unders' if score <= -2 else 'Leans starter unders' if score == -1 else 'No clear edge')
    return headline, reasons


def _best_for_html(ctx):
    headline, reasons = best_for(ctx)
    color = GREEN if headline.endswith('overs') and 'unders' not in headline else RED if 'unders' in headline else AMBER
    found = [x for x in matchup_spots(ctx) if any(starter for _, starter in x['players'])]
    lines = ''
    for kind, label, part_color in (('good', 'Soft', GREEN), ('bad', 'Tough', RED)):
        part = sorted((x for x in found if x['kind'] == kind), key=lambda x: x['average'], reverse=kind == 'good')
        names = ' · '.join(f'{_safe(next(n for n, starter in x["players"] if starter))} {SPOT_STATS[x["stat"]]}' for x in part[:3])
        lines += f'<br><b style="color:{part_color}">{label} starter matchups ({len(part)}):</b> {names or "none"}'
    return (f'<div style="border-top:1px solid #2b3d66;margin-top:8px;padding-top:8px;text-align:center">'
            f'<small>BEST FOR</small><br><b style="color:{color};font-size:1.15rem">{headline}</b><br>'
            f'<small>{_safe(" · ".join(reasons))}</small></div><div style="padding-top:6px;font-size:.8rem">{lines[4:]}</div>')


def _slate_card(event, game, scores, ctx=None):
    start, spread, total = game.get('start'), game.get('spread'), game.get('total')
    home, away = event.get('home_team_abbreviation'), event.get('away_team_abbreviation')
    live = (scores or {}).get((event['away_team'], event['home_team']))

    def side(code, key):
        implied = game.get(f'{key}_implied')
        under = f'{implied:.1f} implied' if implied is not None else ''
        score = f'<br><b style="font-size:1.5rem">{_safe(live[key])}</b>' if live else ''
        return f'<div style="text-align:center">{cards.logo(code, 46)}<br><b>{_safe(code)}</b>{score}<br><small>{under}</small></div>'
    middle = start.strftime('%I:%M %p CT').lstrip('0') if start else 'Time TBD'
    if live:
        middle = f'<b style="color:{RED if live["state"] == "in" else GREEN}">{"● LIVE" if live["state"] == "in" else "FINAL"}</b><br>{_safe(live["clock"])}'
    line = '—' if spread is None else f'{home} {spread:+g}' if spread <= 0 else f'{away} {-spread:+g}'
    if spread is None:
        pill = ''
    else:
        text, color = (('Competitive Game', '#16b84e') if abs(spread) <= 5 else ('Could Pull Away', '#b7791f') if abs(spread) < model.BIG_SPREAD
                       else ('Blowout Risk', '#d33a4a'))
        pill = (f'<span class="pill" style="background:{color}">{text}</span><br>'
                f'<small>{100 * blowout_chance(spread):.0f}% chance of a 20+ point finish</small>')
    html = ('<div style="display:grid;grid-template-columns:1fr 1.5fr 1fr;align-items:center">' + side(away, 'away')
            + f'<div style="text-align:center"><small>{middle}</small><br><b>{_safe(line)} | O/U {f"{total:g}" if total is not None else "—"}</b><br>{pill}</div>'
            + side(home, 'home') + '</div>')
    if ctx is None:
        return html + '<div style="text-align:center;padding-top:6px"><small>Loading game analysis…</small></div>'
    if ctx and not game_started(event):
        html += _best_for_html(ctx)
    return html


def _slate_analysis(event, ctx):
    """Under each game card: four boxes that open their players, then the insight and saved best picks."""
    _html('<b style="font-size:.85rem">Game Analysis</b>')
    _insights(_groups(ctx['rows']), ctx)
    _box(f'<small>💡 <b style="color:{AMBER}">Key Insight:</b> {_safe(_insight(ctx))}</small>' + _card_picks(event, ctx))


def _slate(events, today):
    """Every game on one scrolling page."""
    scores = _scores(today)
    _save_slate(events, today)
    waiting = []
    with st.expander('What to check in PickFinder'):
        st.markdown('''**For an over**, look for all of these:
1. Defense vs position: season, L10 and L5 not red or orange
2. Shooting: his biggest zone not red or orange (points only)
3. Hit rate: at least 60% over your number for L10 and the season
4. Minutes: steady or rising in his last 5
5. Injuries: nobody returning who takes his minutes or shots

**For an under**, want the opposite on 1 to 3, steady or falling minutes, and no key teammate out.

This is a checklist, not a proven winner.''')
    for event in events:
        day = datetime.fromisoformat(event['commence_time'].replace('Z', '+00:00')).astimezone(CT).date()
        game = (parse_games([event], day) or [{}])[0]
        if game_started(event):
            game = {**game, **dict.fromkeys(('spread', 'total', 'home_implied', 'away_implied')), **_pregame_odds().get(event['id'], {})}
        slot = st.empty()
        with slot.container():
            _box(_slate_card(event, game, scores), 'border-color:#2f5d9e')
        label = f"Open {event.get('away_team_abbreviation')} at {event.get('home_team_abbreviation')}"
        if st.button(label, key=f"open_game_{event['id']}", width='stretch'):
            st.session_state.edge_picked = f"{event['away_team']} at {event['home_team']}"
            st.session_state.edge_open_game = True
            st.session_state.edge_detail_id = None
            st.rerun()
        waiting.append((slot, event, game))
    st.caption('Overs and unders count players projected 3% or more above or below their own season average (points + rebounds + assists). '
               'It is not a win percentage. Loading every game can take a few minutes the first time.')
    for slot, event, game in waiting:  # filled in one at a time, so the list is usable right away
        try:
            ctx, _ = _prepare(event, today)
        except Exception as exc:
            with slot.container():
                _box(_slate_card(event, game, scores, {}) + f'<small>Analysis unavailable ({type(exc).__name__}).</small>',
                     'border-color:#2f5d9e')
            continue
        with slot.container():
            _box(_slate_card(event, ctx['game'], scores, ctx), 'border-color:#2f5d9e')
            _slate_analysis(event, ctx)


def render(events, today, page):
    _connect_store()
    st.markdown(CSS, unsafe_allow_html=True)
    if page == 'Settings':
        _settings(); return
    if not events:
        return
    labels = {f"{e['away_team']} at {e['home_team']}": e for e in events}
    names = list(labels)
    if page == 'Favorites':
        _html('<b style="font-size:1.1rem">★ Favorites for the day</b>')
        _favorites_list(events, today)
        return
    if page == 'Best spots':
        _best_spots(events, today)
        return
    if page == 'Check list':
        _check_list(events, today)
        return
    if page == 'Today' and not (st.session_state.get('edge_open_game') and st.session_state.get('edge_picked') in names):
        _slate(events, today)
        return
    if page == 'Players' and not st.session_state.get('edge_detail_id'):
        # the choice is kept separately so it is still there after opening a player and going back
        options = ['By game', 'Best overs', 'Best unders', PASSES, EASIER]
        want = st.segmented_control('Show', options, default=st.session_state.get('edge_side') if st.session_state.get('edge_side') in options else 'By game',
                                    key='edge_want', label_visibility='collapsed') or 'By game'
        st.session_state.edge_side = want
        if want == EASIER:
            _easy_finder(events, today)
            return
        if want != 'By game':
            _side_finder(events, today, {'Best overs': 'Over', 'Best unders': 'Under'}.get(want))
            return
    picked = st.session_state.get('edge_picked')
    if picked not in names:
        picked = st.session_state.edge_picked = names[0]
        st.session_state.edge_detail_id = None
    if st.button('‹ All games', key='edge_all_games'):
        st.session_state.edge_open_game = False
        st.session_state.edge_nav = 'Today'
        st.session_state.edge_detail_id = None
        st.rerun()
    event = labels[picked]
    if page != 'Today':
        st.markdown(f'**{picked}**')
    if game_started(event):
        st.warning('This game has started. Live odds are hidden. Projections are pregame estimates and do not follow the live score.')
    try:
        ctx, team_rows = _prepare(event, today)
    except ProviderError as exc:
        st.error(f'Player data unavailable. {exc}')
        return
    except Exception as exc:
        st.error(f'Player data could not be loaded ({type(exc).__name__}).')
        return
    rows = ctx['rows']
    if page == 'Today': _today(ctx, rows)
    elif page == 'Players': _players(ctx, rows)
    elif page == 'Matchups': _matchups(event, ctx['tids'], team_rows, {}, {})
    elif page == 'Injuries': _injuries(ctx, team_rows, _build(ctx, {}, {}))
    elif page == 'Scenarios': _scenarios(ctx, team_rows)
    st.caption(st.session_state.get('edge_checked', ''))


def _lineups(ctx, team_rows):
    """{team id: (confirmed?, five player ids)}. Also marks starters on the projected rows."""
    event = ctx['event']
    codes = [event.get('away_team_abbreviation'), event.get('home_team_abbreviation')]
    try:
        posted = todays_starters(ctx['day'].isoformat(), codes[1])
    except ProviderError:
        posted = {}
    out = {}
    for tid, code in zip(ctx['tids'], codes):
        rows = team_rows[tid]
        ids = {r['player']['id'] for r in rows}
        confirmed = [p for p in posted.get(code, []) if p in ids]
        if len(confirmed) == 5:
            out[tid] = (True, confirmed)
        else:
            games = [g for p in ids for g in ctx['hist'].get(p, []) if g['team'].get('id') == tid]
            last = []
            if games:
                try:
                    last = game_starters(max(games, key=lambda g: g['game']['date'])['game']['id']).get(code, [])
                except ProviderError:
                    pass
            out[tid] = (False, model.projected_starters(rows, last))
        for r in rows:
            r['starter'] = r['player']['id'] in out[tid][1]
    return out


def _lineup_card(ctx, rows):
    by_id = {r['player']['id']: r for r in rows}
    order = {'PG': 0, 'G': 1, 'SG': 2, 'SF': 3, 'F': 4, 'PF': 5, 'C': 6}
    codes = [ctx['event'].get('away_team_abbreviation'), ctx['event'].get('home_team_abbreviation')]
    _html('<b>Starting Lineups</b>')
    for tid, code in zip(ctx['tids'], codes):
        confirmed, ids = ctx['lineups'][tid]
        faces = ''.join(f'<div style="text-align:center;font-size:.72rem;overflow:hidden">{_face(p, 54)}<br><b>{_safe(_short(by_id[p]["player"]))}</b>'
                        f'<br><small>{_position(by_id[p])}</small></div>'
                        for p in sorted(ids, key=lambda p: order.get(_position(by_id[p]), 9)))
        tag = (f'<span class="pill live" style="background:#16b84e">CONFIRMED</span>' if confirmed
               else '<span class="pill" style="background:#9a6b00">PROJECTED</span>')
        _box(f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">'
             f'<b>{cards.logo(code, 26)} {code}</b>{tag}</div><div style="display:grid;grid-template-columns:repeat(5,1fr);gap:3px">{faces}</div>')
    st.caption('Confirmed comes from ESPN once it posts the lineup, which can be as late as tip-off. Projected is the last '
               'game\'s starters minus players who are out. Check official news before betting.')


def _injury_card(ctx, rows):
    _html('<b>Injury Report</b>')
    listed = [r for r in rows if r['status'] != 'active']
    if not st.session_state.get('edge_checked'):
        st.warning('The injury report did not load, so this list is incomplete.')
    elif not listed:
        _box('No one in this game is listed.')
    body = ''
    for r in sorted(listed, key=lambda r: (r['status'] not in OUT, -r['base']['minutes'])):
        p = r['player']
        color = RED if r['status'] in OUT else AMBER
        body += ('<div style="display:flex;gap:8px;align-items:center;padding:6px 0;border-bottom:1px solid #1b2a47">'
                 f'{_face(p["id"], 40)}<div><b>{_safe(_name(p))}</b> {cards.logo(_abbr(p), 18)} '
                 f'<b style="color:{color}">{r["status"].upper()}</b><br><small>{_safe(ctx["notes"].get(p["id"], "")[:120])}</small></div></div>')
    if body:
        _box(body)


def _leaders_card(ctx, team_id, highlight=None):
    found = player.leaders(ctx['players'], ctx['hist'], team_id)
    if not found:
        return
    code = _abbr(found[0]['player'])
    for key, title in (('reb', 'Who grabs the most rebounds'), ('ast', 'Who hands out the most assists')):
        body = []
        for row in sorted(found, key=lambda x: -x[key])[:5]:
            p = row['player']
            mark = '▶ ' if p['id'] == highlight else ''
            body.append([f'<span style="display:inline-flex;gap:6px;align-items:center">{_face(p["id"], 28)}{mark}{_safe(_short(p))}</span>',
                         f'{row[key]:.1f}', f'{row[key + "_share"]:.0f}%'])
        _box(f'<b>{title}</b> {cards.logo(code, 20)}' + _table(['Player', 'Per game', 'Team share'], body))


def _game_card(event, game):
    def side(code, implied):
        points = f'<br><small>Implied {implied:.1f}</small>' if implied is not None else ''
        return f'<div style="text-align:center">{cards.logo(code, 62)}<br><b>{_safe(code)}</b>{points}</div>'
    start = game.get('start')
    spread, total = game.get('spread'), game.get('total')
    home, away = event.get('home_team_abbreviation'), event.get('away_team_abbreviation')
    favorite = '—' if spread is None else f'{home} {spread:+.1f}' if spread <= 0 else f'{away} {-spread:+.1f}'
    return ('<div style="display:grid;grid-template-columns:1fr 1.4fr 1fr;align-items:center">'
            f'{side(away, game.get("away_implied"))}<div style="text-align:center"><small>{start.strftime("%I:%M %p CT") if start else "Time TBD"}</small><br>'
            f'<b style="font-size:1.35rem">{_safe(favorite)}</b><br><b>O/U {f"{total:g}" if total is not None else "—"}</b></div>'
            f'{side(home, game.get("home_implied"))}</div>')


def _groups(rows):
    """Average projected PRA change vs season average for starters/bench over and under."""
    out = []
    for title, starter, over in (('Starters<br>Overs', True, True), ('Bench<br>Overs', False, True),
                                 ('Starters<br>Unders', True, False), ('Bench<br>Unders', False, False)):
        group = [r for r in rows
                 if r['starter'] == starter and r['minutes'] >= 10 and r['status'] not in OUT and _average(r, 'PRA') >= 5]
        changes = [100 * (r['stats']['PRA'] / _average(r, 'PRA') - 1) for r in group]
        if starter and over and any(r.get('no_over') for r in rows):
            changes = [min(c, 0) for c in changes]
        moved = sorted(((c, r) for c, r in zip(changes, group) if (c >= 3 if over else c <= -3)),
                       key=lambda x: -abs(x[0]))
        picked = [c for c, _ in moved]
        out.append((title, sum(picked) / len(picked) if picked else None, len(picked), len(changes), over,
                    [(_name(r['player']), c, r['stats']['PRA'], _average(r, 'PRA'), r['minutes'], r['player']['id']) for c, r in moved]))
    return out


def _banner(game, rows):
    groups = _groups(rows)
    # A side is only "favored" when at least half of that group moves 3% or more that way.
    scored = [(n / total, abs(avg), title.replace('<br>', ' ')) for title, avg, n, total, *_ in groups if avg is not None and total and n / total >= .5]
    favors = max(scored)[2] if scored else 'Nothing clearly'
    total, spread = game.get('total'), game.get('spread')
    pace = '—' if total is None else 'High' if total >= 233 else 'Low' if total <= 221 else 'Average'
    risk = next((r['risk'] for r in rows if r['risk'] is not None), None)
    if any(r.get('no_over') for r in rows):
        _box(f'<b style="color:{AMBER}">Heavily favored game: no starter overs.</b> Their minutes are trimmed for sitting late.')
    _box(f'<div style="text-align:center">⭐ <b>Game Favors: {favors}</b><br><small style="color:#cfe9d8">Total: {f"{total:g}" if total is not None else "—"}'
         f' | Scoring: {pace} | Blowout Risk: {f"{round(100 * risk)}%" if risk is not None else "—"}</small></div>',
         'background:linear-gradient(90deg,#0b3a24,#0f5132);border-color:#1f9d57')
    out = [_short(r['player']) for r in rows if r['status'] in OUT and r['base']['minutes'] >= 15]
    st.caption('Based on: '
               + ('total not available, ' if total is None else f'total {total:g}, ')
               + ('spread not available, ' if spread is None else f'spread {abs(spread):g}, ')
               + (f"out: {', '.join(out)}." if out else 'no key players listed out.'))
    return groups


def _pick_notes(ctx):
    """What the saved lines say about one player on one side, so a count is never mistaken for a pick."""
    cache = {}

    def note(name, over):
        want = 'Over' if over else 'Under'
        if want not in cache:
            lines, found = _side_rows(ctx, ctx['rows'], want) if ctx.get('day') else ([], [])
            cache[want] = (bool(lines), {_name(b['r']['player']): b for b in found})
        loaded, found = cache[want]
        if not loaded:
            return 'No sportsbook lines loaded.'
        b = found.get(name)
        if not b:
            return f'None of his lines leans {want.lower()}.'
        pick = f'{want} {b["line"]:g} {b["stat"]} · {100 * b["chance"]:.0f}%'
        return f'⭐ **Recommended:** {pick}' if b['passes'] else f'Not a pick: {pick}. {_why_not(ctx, b, want)}'
    return note


def _why_not(ctx, b, want):
    """The first thing that keeps a lean from being a pick, in plain words."""
    r, stat, line, over = b['r'], b['stat'], b['line'], want == 'Over'
    if b['blocked']:
        return b['blocked']
    values = [player.value(g, stat) for g in r['base']['splits']['Season'] if minutes(g) > 0]
    hits = [v > line if over else v < line for v in values]
    checks = [(b['chance'] >= picks.OVER_AT, f'Chance is under {100 * picks.OVER_AT:.0f}%.'),
              (len(values) >= 10, 'Fewer than 10 games.'),
              (r['minutes'] >= 20, 'Under 20 projected minutes.'),
              (r['status'] == 'active', 'He has an injury tag.'),
              (not (over and r.get('no_over')), 'Starter in a likely blowout.'),
              ((r['stats'][stat] > line) == over, 'The projection is on the other side.'),
              (abs(r['stats'][stat] - line) <= max(3, .3 * line), 'The projection is too far from the line.')]
    if len(hits) >= 10:
        checks += [(sum(hits[:10]) >= 5, 'Last 10 games do not back it.'),
                   (sum(hits) / len(hits) >= .55, 'Season hit rate does not back it.')]
    return next((text for ok, text in checks if not ok), 'Defense or teammate checks do not back it.')


def _insights(groups, ctx):
    """Four boxes that open a player list; tapping outside the list closes it."""
    note, event = _pick_notes(ctx), ctx['event']
    for title, avg, n, total, over, names in groups:
        title = title.replace('<br>', ' ')
        dot = '⚪' if not n else '🟢' if over else '🔴'
        value = '' if avg is None else f' · {avg:+.1f}%'
        with st.popover(f'{dot} {title}: {n} of {total}{value}', width='stretch'):
            st.markdown(f'**{title}**')
            if not names:
                st.caption(f'No one is projected 3% or more {"above" if over else "below"} his season average.')
            for name, change, proj, usual, mins, pid in names:
                st.markdown(f'**{name}**  \n{proj:.1f} PRA vs {usual:.1f} season ({change:+.0f}%) · {mins:.0f} min'
                            + f'  \n{note(name, over)}')
                if st.button(f'Open {name} ›', key=f'go_{event["id"]}_{title}_{pid}', width='stretch'):
                    st.session_state.edge_picked = f"{event['away_team']} at {event['home_team']}"
                    st.session_state.edge_open_game = True
                    _open(pid)
    st.caption('Tap a box to see the players. The counts compare projections with season averages. Only ⭐ is a recommendation.')


def _pace_card(ctx, rows):
    codes = [ctx['event'].get('away_team_abbreviation'), ctx['event'].get('home_team_abbreviation')]
    paces = [ctx['pace'].get(t) for t in ctx['tids']]
    expected = sum(paces) / 2 if all(paces) else None
    _html('<b>Pace and Starter Overs</b>')
    if expected is None:
        _box('Pace could not be read for both teams, so it is not included.')
    label = '—' if expected is None else 'Fast' if expected >= model.FAST_PACE else 'Slow' if expected <= model.SLOW_PACE else 'Average'
    tiles = ''.join(f'<div class="tile"><small>{cards.logo(c, 18)} {c} pace</small><br><b style="font-size:1.25rem">{f"{p:.1f}" if p else "—"}</b></div>'
                    for c, p in zip(codes, paces))
    _html(f'<div class="g3">{tiles}<div class="tile"><small>Expected</small><br><b style="font-size:1.25rem">{f"{expected:.1f}" if expected else "—"}</b><br><small>{label}</small></div></div>')
    for tid, code in zip(ctx['tids'], codes):
        changes = [100 * (r['stats']['PRA'] / _average(r, 'PRA') - 1) for r in rows
                   if r['starter'] and r['status'] not in OUT and (r['player'].get('team') or {}).get('id') == tid and _average(r, 'PRA') >= 5]
        change = sum(changes) / len(changes) if changes else None
        call = 'bad' if any(r.get('no_over') for r in rows) else model.starter_call(expected, change)
        text, color = {'good': ('GOOD for overs', GREEN), 'bad': ('NOT good for overs', RED), 'mixed': ('No clear lean', AMBER)}[call]
        _box(f'<div style="display:flex;justify-content:space-between;align-items:center"><b>{cards.logo(code, 22)} {code} starters</b>'
             f'<b style="color:{color}">{text}</b></div><small>Projected PRA {"—" if change is None else f"{change:+.1f}%"} vs their season average, pace included.</small>')
    st.caption('Pace is possessions per game over each team\'s last 10. 101 or more counts as fast, 98 or less as slow.')


def _close_card(ctx, rows):
    close = ctx.get('closeness') or {}
    margin = close.get('margin')
    _html('<b>How Close Will It Be?</b>')
    if margin is None:
        _box('No spread is posted and no injuries change the picture, so there is no estimate.')
        return
    home, away = ctx['event'].get('home_team_abbreviation'), ctx['event'].get('away_team_abbreviation')
    posted = ctx['game'].get('spread')
    def side(value):
        return 'Even' if abs(value) < .5 else f'{home if value > 0 else away} by {abs(value):.1f}'
    size = abs(margin)
    label, color = ('Close game', GREEN) if size <= 5 else ('Could pull away', AMBER) if size <= 10 else ('Lopsided', RED)
    risk = next((r['risk'] for r in rows if r['risk'] is not None), None)
    _html('<div class="g3">'
          f'<div class="tile"><small>Posted spread</small><br><b>{side(-posted) if posted is not None else "—"}</b></div>'
          f'<div class="tile"><small>With injuries</small><br><b>{side(margin)}</b></div>'
          f'<div class="tile"><small>Blowout risk</small><br><b>{f"{round(100 * risk)}%" if risk is not None else "—"}</b></div></div>')
    _box(f'<div style="text-align:center"><b style="color:{color};font-size:1.1rem">{label}</b><br>'
         f'<small>Estimated scoring lost to injuries: {away} {close["away_loss"]:.1f}, {home} {close["home_loss"]:.1f}</small></div>')
    st.caption('An estimate, for information only. Projected minutes use the posted spread, which already reflects injury news. '
               'Players out long term count as zero.')


def _today(ctx, rows):
    event, game = ctx['event'], ctx['game']
    if game_started(event):
        _live_card(event, ctx['day'])
    _box(_game_card(event, game))
    groups = _banner(game, rows)
    _picks_card(ctx, rows)
    _close_card(ctx, rows)
    _pace_card(ctx, rows)
    _lineup_card(ctx, rows)
    _injury_card(ctx, rows)
    _takeover(ctx, {tid: [r for r in rows if (r['player'].get('team') or {}).get('id') == tid] for tid in ctx['tids']})
    _html('<b>Key Insights</b>')
    _insights(groups, ctx)
    st.caption('Players whose projected PRA is 3% or more above or below their own season average. Not a sportsbook edge.')

    _html('<b>Top Player Projections</b>')
    top = sorted((r for r in rows if r['base']['n'] and r['status'] not in OUT), key=lambda r: -r['stats']['PRA'])[:5]
    lines = {}
    flag = f"edge_lines_{event['id']}"
    if st.session_state.get(flag):
        for r in top:
            lines[r['player']['id']] = _book_line(event, _name(r['player']), 'PTS')[0]
    for r in top:
        p, s = r['player'], r['stats']
        line = lines.get(p['id'])
        pill = (f'<span class="pill" style="background:{"#16b84e" if s["PTS"] > line else "#d33a4a"}">{"O" if s["PTS"] > line else "U"} {line:g}</span>'
                if line is not None else f'<span class="pill" style="background:#24406e">PRA {s["PRA"]:.1f}</span>')
        if _tap_row(f'top_{p["id"]}', '<div class="row" style="grid-template-columns:56px 1fr auto">'
                    f'{_face(p["id"], 52)}<div><b>{_safe(_name(p))}</b> {cards.logo(_abbr(p), 18)}<br><small>{_position(r)} • {_abbr(p)}</small><br>'
                    f'<span style="font-size:.8rem">{r["minutes"]:.0f} MIN | {s["PTS"]:.1f} PTS | {s["REB"]:.1f} REB | {s["AST"]:.1f} AST</span></div>{pill}</div>'):
            _open(p['id'])
    if not st.session_state.get(flag) and st.button('Show sportsbook point lines (1 odds credit)', key='edge_top_lines', width='stretch'):
        st.session_state[flag] = True
        st.rerun()


def _side_rows(ctx, rows, want):
    """Best player-and-stat for one side from saved lines, rechecked against the current numbers."""
    event, day = ctx['event'], ctx['day'].isoformat()
    saved = [x for x in picks.load().values() if x['date'] == day and x['away'] == event['away_team']]
    by_id = {r['player']['id']: r for r in rows}
    best = {}
    for x in saved:
        r, stat, line = by_id.get(x['pid']), x['stat'], x['line']
        if not r or r['status'] in OUT or stat not in STATS:
            continue
        parts = STATS[stat]
        history = [player.value(g, stat) for g in r['base']['splits']['Season'] if minutes(g) > 0]
        odds = model.over_chance(history, r['stats'][stat], line)
        if odds is None:
            continue
        chance = odds[0] if want == 'Over' else 1 - odds[0]
        if chance < .5:
            continue
        marks = _signals(ctx, r, stat, line)
        blocked = picks.veto(want, marks)
        found = picks.research(line, r['stats'][stat], odds[0], history, r['minutes'], r['status'], _tiers(ctx, r, parts),
                               r.get('no_over', False), _full_strength(ctx, r, parts))
        passes = bool(found) and not blocked and (r['stats'][stat] > line) == (want == 'Over')
        way = 1 if want == 'Over' else -1
        net = sum(v for label, v, _ in marks if label not in picks.OVER_ONLY) * way
        score = (passes, not blocked, chance + .03 * net)
        if x['pid'] not in best or score > best[x['pid']]['score']:
            best[x['pid']] = {'score': score, 'r': r, 'stat': stat, 'line': line, 'chance': chance, 'marks': marks,
                              'passes': passes, 'blocked': blocked}
    return saved, sorted(best.values(), key=lambda b: b['score'], reverse=True)


TOP_PER_GAME = 3
PASSES = '⭐ Passes every check'
EASIER = 'Kalshi lines'


def _warned(r, side):
    """A starter over in a game that could get lopsided, but not so likely that it is ruled out."""
    return bool(side == 'Over' and r.get('starter') and r.get('blowout') and not r.get('no_over'))


def _find_card(b, n, want):
    r, p = b['r'], b['r']['player']
    color = GREEN if want == 'Over' else RED
    dots = ''.join(f'<div><span style="color:{(RED, AMBER, GREEN)[v + 1]}">●</span> <b>{label}</b> {_safe(text)}</div>'
                   for label, v, text in b['marks'])
    games = [g for g in r['base']['splits']['Season'] if minutes(g) > 0][:5]
    taken = sum(g.get('fga') or 0 for g in games) / len(games) if games else 0
    verdict = (f'<b style="color:{GREEN}">⭐ Passes every check</b>' if b['passes'] else
               f'<span style="color:{AMBER}">{_safe(b["blocked"] or "Lean only: not enough behind it")}</span>')
    if _warned(r, want):
        verdict += f'<br><b style="color:{AMBER}">⚠️ Blowout risk</b>'
    return (f'<div class="row" style="display:block"><div style="display:flex;gap:8px;align-items:center">{_face(p["id"], 40)}'
            f'<div><b>{n}. {_safe(_name(p))}</b><br><small>{cards.logo(_abbr(p), 14)} {_position(r)} · {r["minutes"]:.0f} min · '
            f'{taken:.1f} shots last 5</small></div></div>'
            f'<div style="margin:6px 0"><b style="color:{color};font-size:1.1rem">{want} {b["line"]:g} {b["stat"]}</b> · '
            f'<b>{100 * b["chance"]:.0f}%</b> <small>(projects {r["stats"][b["stat"]]:.1f})</small><br><small>{verdict}</small></div>'
            f'<div style="font-size:.75rem">{dots}</div></div>')


def _side_finder(events, today, want):
    """The best overs or unders from every game on the date. want=None: every ⭐ pick, both sides."""
    if want:
        color = GREEN if want == 'Over' else RED
        _box(f'<b style="color:{color}">Best {want.lower()}s from every game</b><br>'
             f'<small>Up to {TOP_PER_GAME} players a game. ⭐ means every check passed.</small>')
    else:
        _box(f'<b style="color:{AMBER}">⭐ Passes every check</b><br>'
             f'<small>Every ⭐ pick from every game, <b style="color:{GREEN}">overs</b> and <b style="color:{RED}">unders</b>. '
             'A ⭐ can still lose.</small>')
    saved = picks.load().values()
    missing = []
    for e in events:
        day = datetime.fromisoformat(e['commence_time'].replace('Z', '+00:00')).astimezone(CT).date().isoformat()
        if not game_started(e) and e.get('odds_api_event_id') and not any(
                x['date'] == day and x['away'] == e['away_team'] for x in saved):
            missing.append(e)
    if missing:
        chosen = None
        st.caption(f'{len(missing)} game(s) have no lines loaded yet.')
        if st.button(f'Load all four stats ({4 * len(missing)} credits)', key='edge_find_all', width='stretch', type='primary'):
            chosen = MARKET_STATS
        if st.button(f'Points lines only ({len(missing)} credits)', key='edge_find_pts', width='stretch'):
            chosen = ('PTS',)
        if chosen:
            count = failed = 0
            bar = st.progress(0.0, 'Loading lines')
            for n, e in enumerate(missing, 1):
                try:
                    ctx, _ = _prepare(e, today)
                    count += _save_picks(ctx, ctx['rows'], chosen)
                except Exception:
                    failed += 1
                bar.progress(n / len(missing), 'Loading lines')
            if count and not failed:
                st.rerun()
            st.warning(f'Loaded {count} player lines. {failed} game(s) failed; some may have no lines posted yet.')
    for e in events:
        away, home = e.get('away_team_abbreviation'), e.get('home_team_abbreviation')
        _html(f'<div style="margin-top:8px"><b>{_safe(away)} at {_safe(home)}</b></div>')
        try:
            ctx, _ = _prepare(e, today)
            found = []
            for side in ([want] if want else ['Over', 'Under']):
                lines, ranked = _side_rows(ctx, ctx['rows'], side)
                found += [(side, b) for b in (ranked[:TOP_PER_GAME] if want else ranked) if want or b['passes']]
        except Exception as exc:
            st.caption(f'This game could not be loaded ({type(exc).__name__}).')
            continue
        spread, total = ctx['game'].get('spread'), ctx['game'].get('total')
        if spread is not None:
            st.caption(f'{home} {spread:+g}' + (f' · Total {total:g}' if total is not None else '')
                       + (' · No starter overs' if abs(spread) >= model.MAJOR_SPREAD else ' · Blowout risk' if abs(spread) >= model.BIG_SPREAD else ''))
        if not lines:
            st.caption('No lines loaded for this game.' if not game_started(e) else 'Started, and no lines were saved.')
        if lines and not found:
            st.caption(f'No saved line in this game leans {want.lower()}.' if want else 'Nothing in this game passes every check.')
        for n, (side, b) in enumerate(found, 1):
            p = b['r']['player']
            if _tap_row(f'find_{side}_{p["id"]}', _find_card(b, n, side),
                        (ctx['day'].isoformat(), p['id'], f"{e['away_team']} at {e['home_team']}", _name(p))):
                st.session_state.edge_picked = f"{e['away_team']} at {e['home_team']}"
                _open(p['id'])
    st.caption('Green helps the over, red helps the under, yellow is neutral. Lines are the ones last loaded, so compare '
               'with your book before betting. Chances are estimates.')


SPOT_STATS = {'PTS': 'points', 'REB': 'rebounds', 'AST': 'assists', '3PM': 'threes'}
SPOTS_SHOWN = 5  # per list in one game


def matchup_spots(ctx):
    """Every position and stat in one game, for each offense: season, last 10 and last 5 ranks and who plays there.
    'good' = no rank tough and they average soft; 'bad' = no rank soft and they average tough."""
    codes = {(r['player'].get('team') or {}).get('id'): _abbr(r['player']) for r in ctx['rows']}
    recent = ctx.get('recent_ranks') or {}
    out = []
    for team_id in ctx['tids']:
        opponent = next(t for t in ctx['tids'] if t != team_id)
        playing = [r for r in ctx['rows'] if (r['player'].get('team') or {}).get('id') == team_id
                   and r['status'] not in OUT and r['minutes'] >= 20]
        for spot in ('PG', 'SG', 'SF', 'PF', 'C'):
            who = sorted((r for r in playing if _position(r) == spot), key=lambda r: (not r.get('starter'), -r['minutes']))
            if not who:
                continue
            for stat in SPOT_STATS:
                ranks = []
                for table in (ctx.get('ranks'), recent.get('L10'), recent.get('L5')):
                    found = (table or {}).get(spot, {}).get(opponent, {}).get(stat)
                    ranks.append(found[1] if found else None)
                if ranks[0] is None:
                    continue
                known = [x for x in ranks if x is not None]
                average = sum(known) / len(known)
                colors = [model.matchup(x) for x in known]
                kind = ('good' if min(colors) >= 0 and model.matchup(round(average)) > 0 else
                        'bad' if max(colors) <= 0 and model.matchup(round(average)) < 0 else '')
                out.append({'kind': kind, 'average': average, 'ranks': ranks, 'spot': spot, 'stat': stat,
                            'team': codes.get(team_id, ''), 'opponent': codes.get(opponent, ''),
                            'players': [(_name(r['player']), bool(r.get('starter'))) for r in who]})
    return out


def zone_spots(ctx):
    """Zones where a defense is soft, and the players on the other team who score most there."""
    codes = {(r['player'].get('team') or {}).get('id'): _abbr(r['player']) for r in ctx['rows']}
    out = []
    for team_id in ctx['tids']:
        opponent = next(t for t in ctx['tids'] if t != team_id)
        for zone, (_, rank) in ((ctx.get('zones') or {}).get(opponent) or {}).items():
            if zone not in shots.ZONES or model.matchup(rank) <= 0:
                continue
            who = []
            for r in ctx['rows']:
                mine = (ctx.get('zone_points') or {}).get(r['player']['id'])
                if ((r['player'].get('team') or {}).get('id') == team_id and r['status'] not in OUT and r['minutes'] >= 20
                        and mine and any(mine.values()) and max(mine, key=mine.get) == zone):
                    who.append(_name(r['player']))
            if who:
                out.append({'zone': zone, 'rank': rank, 'team': codes.get(team_id, ''),
                            'opponent': codes.get(opponent, ''), 'players': who})
    return sorted(out, key=lambda z: -z['rank'])


def _spot_row(x):
    color = GREEN if x['kind'] == 'good' else RED
    names = ', '.join(f'<b>{_safe(n)}</b>' if starter else _safe(n) for n, starter in x['players'])
    ranks = ' · '.join(f'{label} #{rank}' for label, rank in zip(('SZN', 'L10', 'L5'), x['ranks']) if rank is not None)
    return (f'<div style="padding:6px 0;border-bottom:1px solid #1b2a47"><b style="color:{color}">'
            f'{_safe(x["team"])} {x["spot"]} {SPOT_STATS[x["stat"]]}</b> <small>vs {_safe(x["opponent"])}</small><br>'
            f'{names}<br><small>{ranks}</small></div>')


def _best_spots(events, today):
    """Which game is good for what, so players can be researched by hand. Uses no odds credits."""
    _box('<b style="font-size:1.1rem">Best spots</b><br><small>Where each defense is softest and toughest by position and '
         'shooting zone. #1 is toughest, #30 softest. <b>Bold</b> names are projected starters. Games with the most '
         'soft spots come first.</small>')
    games, failed = [], []
    bar = st.progress(0.0, 'Checking every game') if events else None
    for n, e in enumerate(events, 1):
        game = f"{e.get('away_team_abbreviation')} at {e.get('home_team_abbreviation')}"
        try:
            ctx, _ = _prepare(e, today)
            games.append((game, ctx['game'], matchup_spots(ctx), zone_spots(ctx)))
        except Exception as exc:
            failed.append(f'{game} ({type(exc).__name__})')
        bar.progress(n / len(events), 'Checking every game')
    if bar:
        bar.empty()
    games.sort(key=lambda g: -sum(x['kind'] == 'good' for x in g[2]))
    for game, info, found, zones in games:
        good = sorted((x for x in found if x['kind'] == 'good'), key=lambda x: -x['average'])
        bad = sorted((x for x in found if x['kind'] == 'bad'), key=lambda x: x['average'])
        spread, total = info.get('spread'), info.get('total')
        head = f'<b style="font-size:1.05rem">{_safe(game)}</b> <small>· {len(good)} good · {len(bad)} tough'
        head += (f' · Spread {abs(spread):g}' if spread is not None else '') + (f' · Total {total:g}' if total is not None else '')
        with st.container():
            _html(f'<div style="margin-top:10px">{head}</small></div>')
            for label, part in ((f'✅ Good for overs ({len(good)})', good), (f'⛔ Tough, look at unders ({len(bad)})', bad)):
                with st.expander(label):
                    _html(''.join(map(_spot_row, part[:SPOTS_SHOWN])) or '<small>None in this game.</small>')
            with st.expander(f'🎯 Soft shooting zones ({len(zones)})'):
                _html(''.join(f'<div style="padding:6px 0;border-bottom:1px solid #1b2a47"><b style="color:{GREEN}">'
                              f'{_safe(z["zone"])} #{z["rank"]}</b> <small>{_safe(z["team"])} vs {_safe(z["opponent"])}</small><br>'
                              f'{_safe(", ".join(z["players"]))}</div>' for z in zones)
                      or '<small>No player’s main zone is soft in this game.</small>')
    if failed:
        st.caption(f"Could not load: {', '.join(failed)}.")


def _check_entry(ctx, side, b):
    """One recommended pick with what is needed to look it up somewhere else."""
    r, stat = b['r'], b['stat']
    team_id = (r['player'].get('team') or {}).get('id')
    opponent_id = next((t for t in ctx['tids'] if t != team_id), None)
    sides = (ctx['event'].get('away_team_abbreviation'), ctx['event'].get('home_team_abbreviation'))
    opponent = next((code for code in sides if code != _abbr(r['player'])), '')
    group = model.position_key(ctx.get('ranks'), r['player'].get('exact') or r['player'].get('position'))
    def rank(table):
        found = (table or {}).get(group, {}).get(opponent_id, {}).get(stat)
        return f'#{found[1]}' if found else '—'
    recent = ctx.get('recent_ranks') or {}
    return {'side': side, 'name': _name(r['player']), 'pos': _position(r), 'team': _abbr(r['player']), 'opponent': opponent,
            'group': group, 'stat': stat, 'line': b['line'], 'projection': r['stats'][stat], 'chance': b['chance'],
            'minutes': r['minutes'],
            'ranks': f"SZN {rank(ctx.get('ranks'))} · L10 {rank(recent.get('L10'))} · L5 {rank(recent.get('L5'))}"}


def check_line(x):
    """Plain text for one pick, to copy."""
    return (f"{x['name']} ({x['pos']}, {x['team']} vs {x['opponent']}) {x['side']} {x['line']:g} {x['stat']} | "
            f"proj {x['projection']:.1f} | {100 * x['chance']:.0f}% | {x['minutes']:.0f} min | "
            f"DvP {x['ranks'].replace(' · ', ' ')}")


def _check_list(events, today):
    """Every ⭐ pick on the date in one short list, to research somewhere else."""
    _box('<b style="font-size:1.1rem">Check list</b><br><small>Every ⭐ pick from every game with its projection. '
         'Defense rank: #1 is toughest, #30 softest, against his position for that stat.</small>')
    want = st.segmented_control('Side', ['All', 'Overs', 'Unders'], default='All', key='edge_check_side',
                                label_visibility='collapsed') or 'All'
    sides = {'All': ['Over', 'Under'], 'Overs': ['Over'], 'Unders': ['Under']}[want]
    text, empty, failed = [], [], []
    for e in events:
        game = f"{e.get('away_team_abbreviation')} at {e.get('home_team_abbreviation')}"
        try:
            with st.spinner(f'Checking {game}'):
                ctx, _ = _prepare(e, today)
                found, saved = [], []
                for side in sides:
                    saved, ranked = _side_rows(ctx, ctx['rows'], side)
                    found += [_check_entry(ctx, side, b) for b in ranked if b['passes']]
        except Exception as exc:
            failed.append(f'{game} ({type(exc).__name__})')
            continue
        if not saved:
            empty.append(game)
            continue
        _html(f'<div style="margin-top:8px"><b>{_safe(game)}</b></div>')
        if not found:
            st.caption('Nothing passes every check.')
            continue
        text.append(game)
        for x in found:
            color = GREEN if x['side'] == 'Over' else RED
            _box(f'<b>{_safe(x["name"])}</b> <small>{_safe(x["pos"])} · {_safe(x["team"])}</small><br>'
                 f'<b style="color:{color};font-size:1.1rem">{x["side"]} {x["line"]:g} {x["stat"]}</b> · '
                 f'<b>proj {x["projection"]:.1f}</b><br><small>{100 * x["chance"]:.0f}% · {x["minutes"]:.0f} min<br>'
                 f'{_safe(x["opponent"])} vs {_safe(x["group"])}: {x["ranks"]}</small>')
            text.append(check_line(x))
    if text:
        st.caption('Copy the whole list with the copy button at the top right of the box.')
        st.code('\n'.join(text), language=None, wrap_lines=True)
    if empty:
        st.caption(f"No lines loaded for: {', '.join(empty)}. Open ☰ → Players → ⭐ Passes every check to load them.")
    if failed:
        st.caption(f"Could not load: {', '.join(failed)}.")


def kalshi_pick(history, projection, offers, side, target):
    """The toughest Kalshi number on one side that both the estimate and his last 10 games still reach
    `target`. history: newest first. offers: that player's lines for one stat. None if nothing does."""
    last = history[:10]
    if len(last) < 8:
        return None
    for o in sorted(offers, key=lambda o: o['need'], reverse=side == 'Yes'):
        price = o['yes' if side == 'Yes' else 'no']
        if price is None or price > .92:  # nothing offered, or it would pay next to nothing
            continue
        line = o['need'] - .5
        odds = model.over_chance(history, projection, line)
        if odds is None:
            continue
        chance = odds[0] if side == 'Yes' else 1 - odds[0]
        hits = sum(v > line if side == 'Yes' else v < line for v in last)
        if chance >= target and hits / len(last) >= target:
            return {'need': o['need'], 'price': price, 'chance': chance, 'hits': hits, 'games': len(last)}
    return None


def kalshi_big(history, projection, offers, side, payout):
    """A number that pays `payout` times or more while the projection is still on the winning side of it.
    Returns the one the estimate likes most, or None."""
    last = history[:10]
    if len(last) < 8:
        return None
    best = None
    for o in offers:
        price = o['yes' if side == 'Yes' else 'no']
        if price is None or not .05 <= price <= 1 / payout + 1e-9:
            continue
        line = o['need'] - .5
        if not (projection >= o['need'] if side == 'Yes' else projection <= o['need'] - 1):
            continue
        odds = model.over_chance(history, projection, line)
        if odds is None:
            continue
        chance = odds[0] if side == 'Yes' else 1 - odds[0]
        hits = sum(v > line if side == 'Yes' else v < line for v in last)
        if chance > price and (best is None or chance - price > best['chance'] - best['price']):
            best = {'need': o['need'], 'price': price, 'chance': chance, 'hits': hits, 'games': len(last)}
    return best


def _kalshi_rows(ctx, rows, offers, side, target, payout=None):
    """One Kalshi line per player, the ones with nothing leaning against them first."""
    by_player = {}
    for o in offers:
        by_player.setdefault((name_key(o['name']), o['stat']), []).append(o)
    want = 'Over' if side == 'Yes' else 'Under'
    day, away = ctx['day'].isoformat(), ctx['event']['away_team']
    posted = {(x['pid'], x['stat']): x['line'] for x in picks.load().values() if x['date'] == day and x['away'] == away}
    best, listed = {}, 0
    for r in rows:
        if r['status'] in OUT or not r['base']['n'] or not r['minutes']:
            continue
        for stat in STATS:
            mine = by_player.get((name_key(_name(r['player'])), stat))
            if not mine:
                continue
            listed += 1
            history = [player.value(g, stat) for g in r['base']['splits']['Season'] if minutes(g) > 0]
            found = (kalshi_big(history, r['stats'][stat], mine, side, payout) if payout
                     else kalshi_pick(history, r['stats'][stat], mine, side, target))
            if not found:
                continue
            blocked = picks.veto(want, _signals(ctx, r, stat, found['need'] - .5))
            score = (not blocked, min(found['chance'], found['hits'] / found['games']) - found['price'])
            pid = r['player']['id']
            if pid not in best or score > best[pid]['score']:
                best[pid] = {**found, 'score': score, 'r': r, 'stat': stat, 'blocked': blocked,
                             'posted': posted.get((pid, stat)), 'history': history}
    return listed, sorted(best.values(), key=lambda b: b['score'] if payout else (b['score'][0], b['chance']), reverse=True)


def _kalshi_card(b, n, side):
    r, p = b['r'], b['r']['player']
    color = GREEN if side == 'Yes' else RED
    line = b['need'] - .5
    season = sum(v > line if side == 'Yes' else v < line for v in b['history'])
    note = f'<br><small style="color:{AMBER}">{_safe(b["blocked"])}</small>' if b['blocked'] else ''
    if _warned(r, 'Over' if side == 'Yes' else 'Under'):
        note += f'<br><small style="color:{AMBER}">⚠️ Blowout risk</small>'
    posted = f', standard line {b["posted"]:g}' if b['posted'] is not None else ''
    return (f'<div class="row" style="display:block"><div style="display:flex;gap:8px;align-items:center">{_face(p["id"], 40)}'
            f'<div><b>{n}. {_safe(_name(p))}</b><br><small>{cards.logo(_abbr(p), 14)} {_position(r)} · {r["minutes"]:.0f} min</small></div></div>'
            f'<div style="margin:6px 0"><b style="color:{color};font-size:1.1rem">{side} on {b["need"]}+ {b["stat"]}</b><br>'
            f'Price {100 * b["price"]:.0f}¢ · App estimate {100 * b["chance"]:.0f}%<br>'
            f'$10 returns about ${10 / b["price"]:.0f} if it wins, before fees<br>'
            f'<small>Last 10: {b["hits"]}/{b["games"]} · Season: {season}/{len(b["history"])} · '
            f'Projects {r["stats"][b["stat"]]:.1f}{posted}</small>{note}</div></div>')


def _easy_finder(events, today):
    """Kalshi numbers: bigger payouts with the projection past them, or safer ones. Uses no odds credits."""
    _box(f'<b style="color:{AMBER}">Kalshi lines</b><br><small>The price is what Kalshi charges per $1 contract, before fees, '
         'and shows what the market thinks the chance is. When the app is higher than the price, that is not proof the app '
         'is right. Any line can lose.</small>')
    side = st.segmented_control('Side', ['Yes', 'No'], default='Yes', key='edge_easy_side') or 'Yes'
    kind = st.segmented_control('Kind', ['Big payout', 'Safer'], default='Big payout', key='edge_easy_kind') or 'Big payout'
    target, payout = .7, None
    if kind == 'Big payout':
        times = st.segmented_control('Pays at least', ['1.5x', '2x', '3x'], default='2x', key='edge_easy_pays') or '2x'
        payout = float(times[:-1])
        st.caption('The projection is past the number but the price is low, so the market disagrees with the app. '
                   'These lose often, and the market may well be right.')
    else:
        level = st.segmented_control('Hits at least', ['70%', '80%', '90%'], default='70%', key='edge_easy_level') or '70%'
        target = int(level[:2]) / 100
    if st.button('Refresh Kalshi prices', key='edge_kalshi_refresh', width='stretch'):
        kalshi_props.clear()
    days = {datetime.fromisoformat(e['commence_time'].replace('Z', '+00:00')).astimezone(CT).date() for e in events}
    offers, seen, example, failed = {}, 0, '', set()
    for day in days:
        offers[day], count, sample, bad = kalshi_props(day.strftime('%y%b%d').upper())
        seen, example = seen + count, example or sample
        failed.update(bad)
    if failed:
        st.warning(f'Kalshi did not answer for: {", ".join(sorted(failed))}. Tap Refresh in a minute.')
    if not any(offers.values()):
        st.info('No Kalshi player lines were found for this date.' if not seen else
                f'Kalshi answered, but no lines matched this date. Screenshot this to get it fixed: {example}')
        return
    st.caption('Prices can be up to 2 minutes old. Check Kalshi before buying.')
    for e in events:
        _html(f'<div style="margin-top:8px"><b>{_safe(e.get("away_team_abbreviation"))} at {_safe(e.get("home_team_abbreviation"))}</b></div>')
        if game_started(e):
            st.caption('Started. These estimates are pregame only, so live prices are not shown.')
            continue
        try:
            ctx, _ = _prepare(e, today)
            listed, ranked = _kalshi_rows(ctx, ctx['rows'], offers.get(ctx['day'], []), side, target, payout)
        except Exception as exc:
            st.caption(f'This game could not be loaded ({type(exc).__name__}).')
            continue
        if not listed:
            st.caption('No Kalshi player lines for this game yet.')
        elif not ranked:
            st.caption('Nothing in this game fits that choice.' if payout else 'No player in this game meets that level.')
        for n, b in enumerate(ranked[:TOP_PER_GAME], 1):
            p = b['r']['player']
            if _tap_row(f'easy_{side}_{p["id"]}', _kalshi_card(b, n, side),
                        (ctx['day'].isoformat(), p['id'], f"{e['away_team']} at {e['home_team']}", _name(p))):
                st.session_state.edge_picked = f"{e['away_team']} at {e['home_team']}"
                _open(p['id'])


def _players(ctx, rows):
    detail = next((r for r in rows if r['player']['id'] == st.session_state.get('edge_detail_id')), None)
    if detail:
        if st.button('‹ Back', key='edge_back'):
            st.session_state.edge_detail_id = None
            st.rerun()
        _player_detail(ctx, detail)
        return
    event = ctx['event']
    away, home = event.get('away_team_abbreviation'), event.get('home_team_abbreviation')
    _html(f'<div style="text-align:center"><b style="font-size:1.1rem">{away} vs {home}</b><br><small>All Player Projections · tap › to open a player</small></div>')
    side = st.segmented_control('Team', [away, home, 'All'], default=away, key=f'edge_team_tab_{event["id"]}', label_visibility='collapsed') or 'All'
    grid = 'grid-template-columns:36px minmax(0,1fr) 30px 28px 28px 32px 24px;text-align:right;font-size:.8rem'
    _html(f'<div class="row" style="{grid};background:none;border:0;padding-bottom:0;margin-right:46px"><div></div><small style="text-align:left">Player</small>'
          '<small>PTS</small><small>REB</small><small>AST</small><small>PRA</small><small></small></div>')
    for r in sorted((r for r in rows if side == 'All' or _abbr(r['player']) == side), key=lambda r: (-r['minutes'], -r['base']['minutes'])):
        p = r['player']
        cells = ''.join(f'<div>{r["stats"][s]:.1f}</div>' if r['base']['n'] and r['status'] not in OUT else '<div>—</div>' for s in MAIN)
        if _tap_row(f'p_{p["id"]}', f'<div class="row" style="{grid}">{_face(p["id"], 36)}'
                    f'<div style="text-align:left;overflow:hidden"><b>{_safe(_name(p))}</b><br><small>{cards.logo(_abbr(p), 14)} {_position(r)} · {"—" if r["status"] in OUT else f"{r['minutes']:.0f} min"}</small></div>'
                    f'{cells}{_dot(r["status"])}</div>',
                    (ctx['day'].isoformat(), p['id'], f"{event['away_team']} at {event['home_team']}", _name(p))):
            _open(p['id'])


def _consistency(r):
    values = [sum(g[k] for k in STATS['PRA']) for g in r['base']['splits']['Season'][:15]]
    if len(values) < 3 or not sum(values):
        return None
    mean = sum(values) / len(values)
    spread = (sum((v - mean) ** 2 for v in values) / len(values)) ** .5
    return round(max(0, min(100, 100 * (1 - spread / mean))))


def _inputs(r):
    games = r['base']['splits']['Season']
    def fg(rows):
        tried = sum(g.get('fga') or 0 for g in rows)
        return f"{100 * sum(g.get('fgm') or 0 for g in rows) / tried:.0f}%" if tried else '—'
    def mean(rows):
        return sum(minutes(g) for g in rows) / len(rows)
    change = lambda f: f'{100 * (f - 1):+.1f}%'
    defense = r.get('defense_factors') or {}
    made, tried = (sum(g.get(k) or 0 for g in games) for k in ('fgm', 'fga'))
    scored = sum(g['pts'] for g in games)
    volume = r['stats']['PTS'] * tried / scored if scored else None
    return [['Expected minutes', f"{r['minutes']:.1f}"],
            ['Expected shots / makes', '—' if volume is None or not tried else f"{volume:.1f} / {volume * made / tried:.1f}"],
            ['Minutes: season / last 5', f"{mean(games):.1f} / {mean(games[:5]):.1f}"],
            ['Usage rate', f"{r['usage']:.1f}%" if r['usage'] else '—'],
            ['FG%: season / last 5', f"{fg(games)} / {fg(games[:5])}"],
            ['Defense vs position', '<br>'.join(f'{s} {change(defense.get(s, 1))}' for s in ('PTS', 'REB', 'AST'))],
            ['Shot zones (points)', change(r.get('zone_factor', 1))],
            ['Pace', change(r.get('pace_factor', 1))],
            ['Foul risk', change(r['foul']['factor'] if r.get('foul') else 1)],
            *([['Blowout risk', f"-{r['blowout_trim']:.1f} min{' (no overs)' if r.get('no_over') else ''}"]] if r.get('blowout') else []),
            *([['Coming back', f"Missed {r['back'][0]}. About {r['back'][1]:.0f} min max (estimate)"]] if r.get('back') else []),
            *([['Teammate back: MIN / PTS', f"{r['back_effect']['MIN']:+.1f} / {r['back_effect']['PTS']:+.1f}"]] if r.get('back_effect') else [])]


def _shots_card(ctx, r):
    """Shots per game lately, what he makes on them, and what changes when tonight's missing teammates sit."""
    pid, team = r['player']['id'], (r['player'].get('team') or {}).get('id')
    games = [g for g in r['base']['splits']['Season'] if minutes(g) > 0]
    if not games:
        return

    def cells(label, line):
        if not line:
            return [label, '—', '—', '—', '—']
        return [f'{label} <small>({line["games"]}g)</small>', f'{line["fga"]:.1f}', f'{line["fgm"]:.1f}',
                '—' if line['pct'] is None else f'{line["pct"]:.0f}%', f'{line["pts"]:.1f}']
    head = ['', 'FGA', 'Made', 'FG%', 'PTS']
    spans = [cells('Last 5', model.shot_line(games[:5])), cells('Last 10', model.shot_line(games[:10])),
             cells('Season', model.shot_line(games))]
    _box('<b>Shots and Makes</b> <small>per game</small>' + _table(head, spans))
    recent = ''
    for g in games[:5]:
        made, tried = g.get('fgm') or 0, g.get('fga') or 0
        pct = f'{100 * made / tried:.0f}%' if tried else '—'
        recent += (f'<tr><td>{g["game"]["date"][5:].replace("-", "/")}</td><td>{made:.0f}-{tried:.0f}</td><td>{pct}</td>'
                   f'<td>{g["pts"]:.0f}</td><td>{minutes(g):.0f}</td></tr>')
    _box('<b>Last 5 games</b><table><tr><th>Date</th><th>Made-Shots</th><th>FG%</th><th>PTS</th><th>MIN</th></tr>' + recent + '</table>')

    mates = [p for p in ctx['players'] if p['id'] != pid and (p.get('team') or {}).get('id') == team
             and ctx['statuses'].get(p['id']) in OUT]
    def usual_minutes(p):
        mine = [minutes(g) for g in ctx['hist'].get(p['id'], []) if minutes(g) > 0]
        return sum(mine) / len(mine) if mine else 0
    own = [g for g in games if g['team'].get('id') == team]
    shown = 0
    for p in sorted(mates, key=usual_minutes, reverse=True):
        theirs = [g for g in ctx['hist'].get(p['id'], []) if g['team'].get('id') == team]
        if shown == 3 or usual_minutes(p) < 15 or not theirs:
            continue
        shown += 1
        with_him, without = model.shots_without(own, theirs)
        if not with_him or not without:
            note = 'Not enough games both with and without him to compare.'
        else:
            change = without['fga'] - with_him['fga']
            note = (f'{"More" if change > 0 else "Fewer"} shots without him: {change:+.1f} a game.' if abs(change) >= 1
                    else 'His shot count barely changes without him.')
            if min(with_him['games'], without['games']) < 5:
                note += ' Small sample.'
        _box(f'<b>{_safe(_name(p))} is out</b>'
             + _table(head, [cells('He played', with_him), cells('He sat', without)]) + f'<small>{note}</small>')
    if not shown:
        st.caption('No key teammate is listed as out, so there is no with-and-without comparison.')


def _minutes_card(ctx, r):
    """Minutes come first: every stat line is minutes times what he does per minute."""
    if r['status'] in OUT:
        return
    games = [g for g in r['base']['splits']['Season'] if minutes(g) > 0]
    def mean(n):
        part = games[:n] if n else games
        return f'{sum(map(minutes, part)) / len(part):.1f}' if part else '—'
    proj, spread = r['minutes'], ctx['game'].get('spread')
    tiles = ''.join(f'<div class="tile"><small>{k}</small><br><b style="font-size:1.25rem">{v}</b></div>'
                    for k, v in (('Projected MIN', f'{proj:.1f}'), ('Last 5 avg', mean(5)), ('Season avg', mean(None))))
    trim = r.get('blowout_trim') or 0
    if spread is None:
        note, color = 'No pregame spread loaded, so blowout risk is NOT included.', AMBER
    elif r.get('blowout') and trim:
        note, color = f'Blowout: spread is {abs(spread):g}, so {trim:.1f} minutes were taken off for sitting late.', RED
    elif r.get('blowout'):
        note, color = f'Blowout: spread is {abs(spread):g}, but no minutes were taken off: he has not sat early in past blowouts.', AMBER
    elif abs(spread) >= model.BIG_SPREAD:
        note, color = f'Blowout: spread is {abs(spread):g}. Bench players can pick up late minutes.', AMBER
    else:
        note, color = f'Spread is {abs(spread):g}, so no blowout minutes were taken off (that starts at {model.BIG_SPREAD:g}).', GREEN
    math = ''
    if proj:
        math = '<br>'.join(f'{s}: {proj:.1f} min × {r["stats"][s] / proj:.2f} per min = <b>{r["stats"][s]:.1f}</b>' for s in ('PTS', 'REB', 'AST'))
    free = ''
    tries, rate = r['base'].get('fta') or 0, r['base'].get('ft_pct')
    if tries and rate is not None and r['base']['minutes'] and proj:
        tries *= proj / r['base']['minutes']
        free = (f'<br><small>About {tries * rate:.1f} of those points are free throws: an average of {tries:.1f} tries at '
                f'{100 * rate:.0f}%. Expected, not guaranteed.</small>')
    deeper = ''
    if r['starter'] and r['blow_minutes'] < proj and proj:
        deeper = (f'<br><small>If it turns into a rout: about {r["blow_minutes"]:.1f} min and '
                  f'{r["stats"]["PTS"] * r["blow_minutes"] / proj:.1f} PTS.</small>')
    if (r.get('out_minutes') or 0) >= .5:
        deeper = f'<br><small>Includes {r["out_minutes"]:+.1f} minutes from how much he played when tonight\'s missing teammates sat.</small>' + deeper
    by_id = {p['id']: p for p in ctx.get('players') or []}
    for ids, f in reversed(r.get('out_rates') or []):
        names = ' and '.join(_safe(_name(by_id[i])) for i in ids if i in by_id) or 'them'
        low, high = f['with_rate'], f['without_rate']
        deeper = (f'<br><small><b>Without {names}</b> ({f["games"]} games): {high["pts"]:.2f} PTS, {high["reb"]:.2f} REB, '
                  f'{high["ast"]:.2f} AST per min in {f["without"]["MIN"]:.0f} min. <b>With</b> ({f["with_games"]} games): '
                  f'{low["pts"]:.2f}, {low["reb"]:.2f}, {low["ast"]:.2f} in {f["with"]["MIN"]:.0f} min.</small>') + deeper
    skipped = r['base'].get('blowouts_skipped') or 0
    if skipped:
        deeper = f'<br><small>{skipped} past blowout game(s), decided by 20+, are left out of his normal minutes.</small>' + deeper
    if r['starter']:
        loss, count = r['base'].get('blowout_loss'), r['base'].get('blowout_games') or 0
        habit = (f'Only {count} past blowout game(s), so the standard blowout cut is used.' if loss is None else
                 f'His habit: {abs(loss):.1f} {"fewer" if loss >= 0 else "more"} minutes in {count} blowouts than in closer games.')
        deeper = f'<br><small>{habit}</small>' + deeper
    _box(f'<b>Minutes</b><div class="g3" style="margin:6px 0">{tiles}</div><small style="color:{color}">{note}</small>{deeper}'
         f'<div style="border-top:1px solid #223457;margin:8px 0 6px"></div><small>{math}</small>{free}')


def _per_minute_card(r):
    """Every stat per minute, so the projection can be checked by hand."""
    games = [g for g in r['base']['splits']['Season'] if minutes(g) > 0]
    if r['status'] in OUT or not games or not r['minutes']:
        return
    def rate(key, part):
        rows = [g for g in part if g.get(key) is not None]
        total = sum(map(minutes, rows))
        return f'{sum(g[key] for g in rows) / total:.2f}' if total else '—'
    body = []
    for label, key in (('PTS', 'pts'), ('REB', 'reb'), ('AST', 'ast'), ('3PM', 'fg3m'), ('Shots', 'fga'),
                       ('3PT tries', 'fg3a'), ('FT tries', 'fta'), ('STL', 'stl'), ('BLK', 'blk'), ('TO', 'tov')):
        used = f'<b>{r["stats"][label] / r["minutes"]:.2f}</b>' if label in MAIN[:3] else '—'
        body.append([label, used, rate(key, games), rate(key, games[:10]), rate(key, games[:5])])
    sums = ' · '.join(f'{s} {r["stats"][s] / r["minutes"]:.2f} × {r["minutes"]:.1f} = <b>{r["stats"][s]:.1f}</b>' for s in MAIN[:3])
    _box('<b>Per minute</b>' + _table(['Stat', 'Tonight', 'Season', 'L10', 'L5'], body)
         + f'<small>{sums}<br>PRA = <b>{r["stats"]["PRA"]:.1f}</b>. "Tonight" includes matchup and teammate changes; the '
           'other columns are his raw numbers.</small>')


def _steps_card(r):
    """Where the number came from, one adjustment at a time."""
    steps = r.get('steps') or []
    if r['status'] in OUT or not steps:
        return
    body, last = [], None
    for label, stats, mins in steps:
        if last is None:
            body.append([label] + [f'{stats[s]:.1f}' for s in MAIN[:3]])
        else:
            change = [stats[s] - last[0][s] for s in MAIN[:3]]
            if any(abs(c) >= .05 for c in change):
                body.append([label] + [f'{c:+.1f}' if abs(c) >= .05 else '·' for c in change])
        last = (stats, mins)
    body.append(['<b>Projection</b>'] + [f'<b>{r["stats"][s]:.1f}</b>' for s in MAIN[:3]])
    _box('<b>How this projection was built</b>' + _table(['Step', 'PTS', 'REB', 'AST'], body))


def _teammate_note(ctx, r):
    """Say right beside the projection what the missing teammates changed."""
    if r['status'] in OUT:
        return
    team = (r['player'].get('team') or {}).get('id')
    scorers = picks.missing_scorers(ctx.get('players') or [], ctx.get('hist') or {}, ctx.get('statuses') or {},
                                    team, r['player']['id'])
    by_id = {p['id']: p for p in ctx.get('players') or []}
    ids = sorted({i for group, _ in r.get('out_rates') or [] for i in group})
    names = [_safe(_name(by_id[i])) for i in ids if i in by_id]
    if not names:
        if scorers:
            _box(f'<b style="color:{AMBER}">⚠ Out: {_safe(", ".join(scorers))}</b><br><small>Not enough games without them to measure '
                 'his change (3 with and 3 without are needed), so the projection may be low.</small>')
        return
    change = {}
    for before, after in zip(r.get('steps') or [], (r.get('steps') or [])[1:]):
        if after[0] == 'Teammates who are out':
            change = {s: after[1][s] - before[1][s] for s in MAIN[:3]}
            change['MIN'] = after[2] - before[2]
    moved = ' · '.join(f'{s} {v:+.1f}' for s, v in change.items() if abs(v) >= .05) or 'no real change'
    _box(f'<b style="color:{GREEN}">Out: {", ".join(names)}</b><br><small>Already in the projection: {moved}</small>')


def _stat_tiles(r):
    """Projected PTS, REB, AST, PRA with the difference from his season average."""
    if r['status'] in OUT:
        return
    games = [g for g in r['base']['splits']['Season'] if minutes(g) > 0]
    tiles = ''
    for s in MAIN:
        usual = sum(player.value(g, s) for g in games) / len(games) if games else 0
        gap = r['stats'][s] - usual
        tiles += (f'<div class="tile"><small>{s}</small><br><b style="font-size:1.3rem">{r["stats"][s]:.1f}</b><br>'
                  f'<small style="color:{GREEN if gap >= 0 else RED}">({gap:+.1f})</small></div>')
    _html(f'<div class="g4">{tiles}</div>')
    st.caption('Projection, and how it compares with his season average.')


def _environment(ctx, r):
    game, codes = ctx['game'], [ctx['event'].get('away_team_abbreviation'), ctx['event'].get('home_team_abbreviation')]
    paces = [ctx['pace'].get(t) for t in ctx['tids']]
    spread, total = game.get('spread'), game.get('total')
    games = r['base']['splits']['Season']
    scale = r['minutes'] / r['base']['minutes'] if r['base']['minutes'] else 0
    env = [['Pace', f'{sum(paces) / 2:.1f}' if all(paces) else '—'],
           ['Spread', '—' if spread is None else f'{codes[1]} {spread:+g}'],
           ['Total', '—' if total is None else f'{total:g}'],
           ['Blowout risk', '—' if r.get('risk') is None else f"{100 * r['risk']:.0f}%"]]
    metrics = [['Usage', f"{r['usage']:.1f}%" if r['usage'] else '—'], ['FGA', f"{r['base']['fga'] * scale:.1f}"],
               ['3PA', f"{r['base']['fg3a'] * scale:.1f}"], ['FTA', f"{r['base']['fta'] * scale:.1f}"]]
    _html('<div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">'
          '<div class="nx kv"><b style="font-size:.85rem">Game Environment</b>' + _table(['', ''], env) + '</div>'
          '<div class="nx kv"><b style="font-size:.85rem">Key Metrics</b>' + _table(['', ''], metrics) + '</div></div>')


def _prop_compare(ctx, r):
    flag = f"edge_compare_{ctx['event']['id']}_{r['player']['id']}"
    if r['status'] in OUT or game_started(ctx['event']):
        return
    if not st.session_state.get(flag):
        if st.button('Compare all 4 lines (up to 4 odds credits)', key='edge_compare', width='stretch'):
            st.session_state[flag] = True
            st.rerun()
        return
    games = [g for g in r['base']['splits']['Season'] if minutes(g) > 0]
    body = []
    for s, label in zip(MAIN, ('Points', 'Rebounds', 'Assists', 'PRA')):
        line = _book_line(ctx['event'], _name(r['player']), s)[0]
        odds = model.over_chance([player.value(g, s) for g in games], r['stats'][s], line) if line is not None else None
        body.append([label, '—' if line is None else f'{line:g}', f"{r['stats'][s]:.1f}",
                     '—' if line is None else _signed(r['stats'][s] - line), '—' if odds is None else f'{100 * odds[0]:.0f}%'])
    _box('<b>Player Prop Comparison</b>' + _table(['Market', 'Line', 'Proj', 'Diff', 'Over %'], body))


def _defense_card(ctx, r, team_id, opponent_code):
    """What tonight's opponent allows to his position. Green helps his over, red hurts it."""
    group = model.position_key(ctx.get('ranks'), r['player'].get('exact') or r['player'].get('position'))
    opponent = next((t for t in ctx['tids'] if t != team_id), None)
    found = (ctx.get('ranks') or {}).get(group, {}).get(opponent, {})
    role = model.ROLES[group]
    if not found:
        _box(f'<b>{_safe(opponent_code)} defense vs {role}</b><br><small>Not loaded yet. Tap refresh to try again.</small>')
        return

    def place(rank):
        if rank is None:
            return '—'
        color = (RED, AMBER, GREEN)[model.matchup(rank) + 1]
        return f'<b style="color:{color}">#{rank}</b>'
    season = ctx.get('window', 'season') == 'season'
    recent = ctx.get('recent_ranks') or {}
    body = []
    for stat in ('PTS', 'REB', 'AST', '3PM', 'PRA', 'PR', 'PA', 'RA'):
        if stat not in found:
            continue
        allowed, rank = found[stat]
        label, color = (('Tough', RED), ('Neutral', AMBER), ('Soft', GREEN))[model.matchup(rank) + 1]
        later = [recent.get(n, {}).get(group, {}).get(opponent, {}).get(stat, (None, None))[1] for n in ('L10', 'L5')]
        body.append([f'<b>{stat}</b><br><small>{allowed:.1f} per player</small>', f'<b style="color:{color}">{label} #{rank}</b>', *map(place, later)])
    moves = [f'{s} {100 * (v - 1):+.1f}%' for s, v in (r.get('defense_factors') or {}).items() if s in MAIN[:3] and abs(v - 1) >= .0005]
    _box(f'<b>{cards.logo(opponent_code, 20)} {_safe(opponent_code)} defense vs {role}</b>'
         + _table(['Stat', 'SZN' if season else 'L10*', 'L10', 'L5'], body)
         + f'<small>Projection change from this: {", ".join(moves) or "none"}.<br>'
         + ('The projection goes by the season column. An over also needs L10, L5 and his main shot zone not to be tough. ' if season
            else '*The full season would not load, so this column is the last 10. ')
         + 'Rank 1 is toughest, 30 softest.'
         + (f' ESPN exact positions were not available, so this covers all {role}.' if group in ('G', 'F') else '') + '</small>')


def _cutoff_card(ctx, r):
    """The same defense with other minimum-minute cut-offs, to find the one PickFinder uses."""
    group = model.position_key(ctx.get('ranks'), r['player'].get('exact') or r['player'].get('position'))
    team_id = (r['player'].get('team') or {}).get('id')
    opponent = next((t for t in ctx['tids'] if t != team_id), None)
    body = []
    for least, table in (ctx.get('trial') or {}).items():
        found = table.get(group, {}).get(opponent, {})
        if found:
            cells = [f'{found[s][0]:.1f} #{found[s][1]}' if s in found else '—' for s in ('PTS', 'REB', 'AST', '3PM')]
            body.append([f'{least}+ min' + (' (in use)' if least == shots.MIN_PLAYED else ''), *cells])
    if not body:
        return
    with st.expander('Match PickFinder: which players count'):
        _html(_table(['Counted', 'PTS', 'REB', 'AST', '3PM'], body)
              + '<small>Average per opposing player and season rank. Find the row closest to PickFinder.</small>')


def _chance_box(ctx, r, stat, line, book):
    """Over and under chance for whatever line is in the box, next to the book's line when there is one."""
    if r['status'] in OUT:
        return
    found = _defense_of(ctx, r)
    if stat in found:
        allowed, rank = found[stat]
        label, color = (('Tough', RED), ('Neutral', AMBER), ('Soft', GREEN))[model.matchup(rank) + 1]
        _box(f'Defense vs <b>{stat}</b> lines: <b style="color:{color}">{label} · #{rank}</b> '
             f'<small>(allows {allowed:.1f} per player to {model.ROLES[model.position_key(ctx.get("ranks"), r["player"].get("exact") or r["player"].get("position"))]})</small>', f'border-color:{color}')
    projected = player.projection(r, stat)
    history = [player.value(g, stat) for g in r['base']['splits']['Season'] if minutes(g) > 0]
    odds = model.over_chance(history, projected, line)
    if odds is None:
        st.caption('No over chance for this stat.' if projected is None else 'Over chance needs at least 8 games this season.')
        return
    over = round(100 * odds[0])
    standard = ''
    if book is not None and abs(float(book) - line) > .01:
        at_book = round(100 * model.over_chance(history, projected, float(book))[0])
        standard = (f'<br><small>Book line {float(book):g}: {at_book}% over. Your line {line:g}: {over}% over '
                    f'({over - at_book:+d} points).</small>')
    tiles = ''.join(f'<div class="tile" style="border:2px solid {GREEN if v >= 58 else RED if v <= 42 else AMBER}"><small>{k} {line:g}</small><br>'
                    f'<b style="font-size:1.6rem;color:{GREEN if v >= 58 else RED if v <= 42 else AMBER}">{v}%</b></div>'
                    for k, v in (('Over', over), ('Under', 100 - over)))
    _box(f'<b>Chance at your line</b> <small>(model projects {projected:.1f})</small>'
         f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:6px">{tiles}</div>{standard}'
         '<br><small>An estimate from how much his games swing, not a proven win rate.</small>')
    if stat not in STATS:
        return
    marks = _signals(ctx, r, stat, line)
    listed = ''.join(f'<div style="padding:4px 0"><span style="color:{(RED, AMBER, GREEN)[v + 1]}">●</span> <b>{label}</b> '
                     f'<small>{_safe(text)}</small></div>' for label, v, text in marks)
    warning = picks.veto('Over' if over >= 50 else 'Under', marks) if _tiers(ctx, r, STATS[stat]) else ''

    if warning:
        listed += f'<div style="padding-top:6px;color:{AMBER}"><b>{_safe(warning)}</b></div>'
    _box(f'<b>Checks on this line</b>{listed}<small>Green helps the over, red helps the under, yellow is neutral.</small>')


def _why(ctx, r):
    reasons = []
    mates = [_name(p) for p in ctx['players'] if ctx['statuses'].get(p['id']) == 'out'
             and (p.get('team') or {}).get('id') == (r['player'].get('team') or {}).get('id')]
    if mates:
        reasons.append(f"Teammates out: {', '.join(mates)}.")
    change = r['minutes'] - r['base']['minutes']
    if abs(change) >= 1:
        reasons.append(f"Expected minutes {change:+.1f} against his usual.")
    out_effect = r.get('out_effect', {}).get('PTS')
    if out_effect:
        reasons.append(f"His games without them move points {out_effect:+.1f}.")
    if abs(r['pts_adjust']) >= .3:
        reasons.append(f"Opponent and rest move points {r['pts_adjust']:+.1f}.")
    if abs(r.get('pace_factor', 1) - 1) >= .005:
        reasons.append(f"Matchup pace moves his numbers {100 * (r['pace_factor'] - 1):+.1f}%.")
    foul = r.get('foul')
    if foul and abs(foul['factor'] - 1) >= .005:
        reasons.append(f"Foul risk moves his numbers {100 * (foul['factor'] - 1):+.1f}%.")
    total = ctx['game'].get('total')
    if total is not None:
        reasons.append(f"Game total is {total:g}.")
    return ' '.join(reasons) or 'Close to his recent and season form; nothing large is moving it.'


def _why_card(ctx, r):
    """What the saved lines say about him, and the reasons, before any of the detail."""
    if r['status'] in OUT or not ctx.get('day'):
        return
    leans = []
    for want in ('Over', 'Under'):
        saved, found = _side_rows(ctx, [r], want)
        leans += [(b['passes'], b['chance'], want, b) for b in found]
    if not leans:
        _box('<b>Why over or under</b><br><small>No saved sportsbook line leans either way for him yet. '
             'Load lines on the Players page under Best overs or Best unders.</small>')
        return
    *_, want, b = max(leans, key=lambda x: x[:2])
    color = GREEN if want == 'Over' else RED
    verdict = (f'<b style="color:{GREEN}">⭐ Recommended: passes every check</b>' if b['passes'] else
               f'<b style="color:{AMBER}">Not a pick.</b> {_safe(_why_not(ctx, b, want))}')
    if _warned(b['r'], want):
        verdict += f'<br><b style="color:{AMBER}">⚠️ Blowout risk: he could sit late.</b>'
    dots = ''.join(f'<div><span style="color:{(RED, AMBER, GREEN)[v + 1]}">●</span> <b>{label}</b> {_safe(text)}</div>'
                   for label, v, text in b['marks'])
    _box(f'<b>Why it says {want.lower()}</b><br><b style="color:{color};font-size:1.15rem">{want} {b["line"]:g} {b["stat"]}</b> · '
         f'{100 * b["chance"]:.0f}% <small>(projects {r["stats"][b["stat"]]:.1f})</small><br>{verdict}'
         f'<div style="font-size:.8rem;margin-top:6px">{dots}</div><small>Green helps the over, red helps the under, yellow is neutral.</small>')


def _favorite_button(ctx, r):
    if not ctx.get('day'):
        return
    day, pid, event = ctx['day'].isoformat(), r['player']['id'], ctx['event']
    on = any(f['pid'] == pid for f in picks.favorites(day))
    if st.button("★ In today's favorites (tap to remove)" if on else "☆ Add to today's favorites", key=f'fav_{pid}', width='stretch'):
        picks.toggle_favorite(day, pid, f"{event['away_team']} at {event['home_team']}", _name(r['player']))
        st.rerun()


def _favorites_list(events, today):
    labels = {f"{e['away_team']} at {e['home_team']}": e for e in events}
    days = {datetime.fromisoformat(e['commence_time'].replace('Z', '+00:00')).astimezone(CT).date().isoformat() for e in events}
    saved = [f for d in sorted(days) for f in picks.favorites(d) if f['game'] in labels]
    if not saved:
        _box("No favorites for this day yet. Tap the <b>☆</b> beside a player on the Players page.")
        return
    for f in saved:
        event = labels[f['game']]
        label = f"{event.get('away_team_abbreviation')} at {event.get('home_team_abbreviation')}"
        if st.button(f"★ {f['name']} · {label} ›", key=f"favopen_{f['pid']}", width='stretch'):
            st.session_state.edge_picked = f['game']
            _open(f['pid'])
    st.caption("Favorites are kept on the app's server for now; an update or restart of the app can clear them.")


def _player_detail(ctx, r):
    p, b, event, game = r['player'], r['base'], ctx['event'], ctx['game']
    pid = p['id']
    code = _abbr(p)
    opponent_code = event.get('home_team_abbreviation') if code == event.get('away_team_abbreviation') else event.get('away_team_abbreviation')
    status = r['status']
    color = RED if status in OUT else AMBER if status != 'active' else GREEN
    start = game.get('start')
    _box(_game_card(event, game))
    _favorite_button(ctx, r)
    _why_card(ctx, r)
    _insights(_banner(game, ctx['rows']), ctx)
    _box('<div style="display:flex;gap:14px;align-items:center">'
         f'<img class="face" src="{cards.photo_url(pid)}" style="width:42%;max-width:170px;aspect-ratio:1;">'
         f'<div><b style="font-size:1.3rem">{_safe(_name(p))}</b> {cards.logo(code, 28)}<br><b>{_position(r)}</b> • {code}<br>'
         f'<span style="color:{color}">● {"Healthy" if status == "active" else status.title()}</span><br>'
         f'<small>vs {opponent_code}{" • " + start.strftime("%I:%M %p CT") if start else ""}</small></div></div>')
    team_id = (p.get('team') or {}).get('id')
    _defense_card(ctx, r, team_id, opponent_code)
    _cutoff_card(ctx, r)
    confirmed, five = ctx['lineups'][team_id]
    role = ('Confirmed starter' if confirmed else 'Projected starter') if pid in five else 'Bench'
    health = 'No injury listed' if status == 'active' else status.title()
    _box(f'<b>Lineup:</b> {role}<br><b>Injury report:</b> <span style="color:{color}">{health}</span>'
         + (f'<br><small>{_safe(ctx["notes"][pid][:200])}</small>' if ctx['notes'].get(pid) else ''))
    if not b['n']:
        st.info('No games found for this player this season.')
        return
    if status in OUT:
        st.warning('He is listed as out, so there is no projection. Past games are below.')
    mapping = {t['full_name']: t['id'] for t in teams()}
    opponent = next((mapping.get(n) for n in (event['away_team'], event['home_team']) if mapping.get(n) != team_id), None)
    codes = {t['id']: t['abbreviation'] for t in teams()}
    _minutes_card(ctx, r)
    _per_minute_card(r)
    _steps_card(r)
    _teammate_note(ctx, r)
    _stat_tiles(r)
    mates = []
    for mate in sorted((m for m in ctx['players'] if m['id'] != pid and (m.get('team') or {}).get('id') == team_id),
                       key=lambda m: -len(ctx['hist'].get(m['id'], []))):
        played = {g['game']['id'] for g in ctx['hist'].get(mate['id'], []) if minutes(g) > 0}
        if played:
            mates.append((_name(mate), played))
    stat, chosen_line, line = player.hit_rates(r, ctx['season'], opponent, codes, lambda s: _book_line(event, _name(p), s), mates[:12],
                                               chance=lambda s, line_, book: _chance_box(ctx, r, s, line_, book))
    projected = player.projection(r, stat)
    st.markdown('#### Projection')
    _teammate_note(ctx, r)
    games = b['splits']['Season']
    history = [player.value(g, stat) for g in games if minutes(g) > 0]
    odds = model.over_chance(history, projected, chosen_line)
    score = None if odds is None else round(100 * odds[0])
    diff = '' if line is None or projected is None else f'<br>{_signed(projected - line)}'
    lean = '—' if score is None else 'Lean over' if score >= 58 else 'Lean under' if score <= 42 else 'Toss-up'
    shade = GREEN if lean == 'Lean over' else RED if lean == 'Lean under' else AMBER
    ring = (f'<div class="ring" style="width:62px;height:62px;margin:2px auto;border-radius:50%;background:conic-gradient({shade} {score or 0}%,#223457 0);'
            'display:flex;align-items:center;justify-content:center"><div style="width:48px;height:48px;border-radius:50%;background:#101c35;'
            f'display:flex;align-items:center;justify-content:center"><b>{"—" if score is None else f"{score}%"}</b></div></div>')
    _html('<div class="g3">'
          f'<div class="tile"><small>Posted Line</small><br><b style="font-size:1.5rem">{f"{line:g}" if line is not None else "—"}</b></div>'
          f'<div class="tile"><small>Model Projection</small><br><b style="font-size:1.5rem">{"—" if projected is None else f"{projected:.1f}"}</b>{diff}</div>'
          f'<div class="tile"><small>Over {chosen_line:g}</small>{ring}<small style="color:{shade}">{lean}</small></div></div>')
    swing = '' if odds is None else f' Half of the time, expect about {odds[1]:.0f} to {odds[2]:.0f}.'
    st.caption(f'His average in this stat: {_season_average(r, stat)}.{swing} The over chance comes from how much his last 20 games '
               'swung; it is an estimate, not a proven win rate.')
    if line is not None and projected is not None and abs(projected - line) > max(3, .3 * line):
        st.warning("This projection is far from the book's line. The book may know about news or a role change that this model doesn't.")

    scenarios = [[label] + [f"{r['scenarios'][key][s]:.1f}" for s in MAIN] + [f"{r['blow_minutes'] if key in ('blowout', 'combined') else r['minutes']:.1f}"]
                 for label, key in (('Normal', 'normal'), ('Blowout', 'blowout'), ('Cold Shooting', 'cold'), ('Both (Blowout + Cold)', 'combined'))]
    if status not in OUT:
        scenarios.append(['Foul Trouble'] + [f"{r['scenarios']['normal'][s] * model.FOUL_TROUBLE_MINUTES:.1f}" for s in MAIN]
                         + [f"{r['minutes'] * model.FOUL_TROUBLE_MINUTES:.1f}"])
    _box('<b>Projections by Scenario</b>' + _table(['', *MAIN, 'Min'], scenarios, True))
    _environment(ctx, r)
    _prop_compare(ctx, r)
    _shots_card(ctx, r)
    cold = model.cold_nights(games)
    if cold:
        def often(pair):
            hit, total = pair
            return f'{100 * hit / total:.0f}% ({hit} of {total})' if total >= 5 else f'Too few games ({total})'
        share = cold['all'][0] / cold['all'][1]
        level, shade = ('High', RED) if share >= .3 else ('Medium', AMBER) if share >= .18 else ('Low', GREEN)
        _box(f'<div style="display:flex;justify-content:space-between"><b>Cold Night Risk</b><b style="color:{shade}">{level}</b></div>'
             + '<div class="nx kv" style="border:0;padding:0;background:none;margin:0">' + _table(['', ''], [
                 [f'Shoots badly (under {100 * cold["usual"] - 10:.0f}% FG)', often(cold['all'])],
                 ['Points on those nights', '—' if cold['points'] is None else f"{cold['points']:.1f}"],
                 ['Right after a cold game', often(cold['after_cold'])],
                 ['Second night of back-to-back', often(cold['back_to_back'])]]) + '</div>'
             + '<small>This season. A history, not a prediction, and it does not change the projection.</small>')
    foul = r.get('foul')
    if foul:
        shade = {'High': RED, 'Medium': AMBER, 'Low': GREEN}[foul['level']]
        _box(f'<div style="display:flex;justify-content:space-between"><b>Foul Risk</b><b style="color:{shade}">{foul["level"]}</b></div>'
             + _table(['', ''], [['Fouls per game', f"{foul['per_game']:.1f}"], ['Fouls per 36 minutes', f"{foul['per36']:.1f}"],
                                 [f"Games with 5+ fouls (last {foul['games']})", f"{foul['trouble']}%"],
                                 [f"{opponent_code} free throws drawn vs league", f"{100 * (foul['draw'] - 1):+.0f}%"],
                                 ['Change to projection', f"{100 * (foul['factor'] - 1):+.1f}%"]]))
    else:
        st.caption('Foul risk needs at least 5 games with foul data.')

    player.shot_chart(r, ctx['day'].isoformat(), opponent, opponent_code, stat, chosen_line)
    st.markdown('#### Rebounds and assists')
    _leaders_card(ctx, team_id, pid)
    st.caption('Last 10 games. Potential assists and rebound chances are player-tracking stats that the ESPN feed does not include, so they are not shown.')
    scale = r['minutes'] / b['minutes'] if b['minutes'] else 0
    chances = [['Minutes', f"{r['minutes']:.1f}"], ['FGA', f"{b['fga'] * scale:.1f}"], ['3PA', f"{b['fg3a'] * scale:.1f}"],
               ['FTA', f"{b['fta'] * scale:.1f}"], ['Usage', f"{r['usage']:.1f}%" if r['usage'] else '—']]
    steady = _consistency(r)
    risk = None if steady is None else max(1, min(10, round((100 - steady) / 10) + (2 if status != 'active' else 0)
                                                   + (1 if (r['risk'] or 0) > .2 else 0)))
    def bar(value, width, color):
        return (f'<div style="font-weight:700">{value}</div><div style="height:7px;background:#223457;border-radius:6px">'
                f'<div style="height:7px;width:{width}%;background:{color};border-radius:6px"></div></div>')
    _html('<div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">'
          '<div class="nx"><b style="font-size:.85rem">Opportunity Breakdown</b>' + _table(['', ''], chances) + '</div>'
          '<div class="nx" style="text-align:center"><b style="font-size:.85rem">Risk &amp; Consistency</b>'
          f'<div class="tile" style="margin-top:8px"><small>Risk Score</small>{bar(f"{risk}/10" if risk else "—", (risk or 0) * 10, GREEN if (risk or 0) <= 4 else AMBER if risk <= 7 else RED)}</div>'
          f'<div class="tile" style="margin-top:8px"><small>Consistency</small>{bar(f"{steady}%" if steady is not None else "—", steady or 0, BLUE)}</div></div></div>')
    with st.expander('Why this projection?', expanded=True):
        st.write(_why(ctx, r))
        _html('<div class="nx kv">' + _table(['What went in', ''], _inputs(r)) + '</div>')

    split = r.get('splits_out')
    if split:
        lines = [[k, f"{split['with'][k]:.1f}", f"{split['without'][k]:.1f}", _signed(split['without'][k] - split['with'][k])]
                 for k in ('MIN', 'Usage', 'FGA', 'PTS', 'REB', 'AST') if split['with'][k] is not None and split['without'][k] is not None]
        _box(f"<b>When those players sit</b> <small>{split['games']} games without, {split['with_games']} with</small>"
             + _table(['', 'With', 'Without', 'Change'], lines))


def _book_line(event, name, stat):
    """(line or None, explanation). One odds credit per stat per game, cached 30 minutes."""
    if stat not in MARKETS:
        return None, 'Sportsbooks do not offer a line for this stat here.'
    if game_started(event):
        return None, 'This game has started. Books now post LIVE lines, which cannot be compared with a full-game pregame projection, so none is shown.'
    source = st.session_state.get('edge_source') or 'Sportsbooks'
    try:
        data = fetch_props(st.secrets['ODDS_API_KEY'], event['odds_api_event_id'], MARKETS[stat], player.SOURCES[source])
    except Exception:
        return None, "The Odds API: couldn't load the line. Check your usage."
    line = {name_key(k): v for k, v in parse_props(data, MARKETS[stat]).items()}.get(name_key(name))
    if line is None:
        return None, f'{source}: no line posted for this player and stat.'
    return line, 'Sportsbook line (most common among US books).' if source == 'Sportsbooks' else f'{source} standard line.'


def _matchups(event, tids, team_rows, opp_logs, league_logs):
    st.subheader('DEFENSE VS POSITION')
    season = st.session_state.get('edge_selected_date') or datetime.now(CT).date()
    try:
        with st.spinner('Ranking all 30 defenses'):
            ranks = shots.league(season.isoformat())['positions']
    except ProviderError as exc:
        st.error(str(exc))
        return
    for idx, tid in enumerate(tids):
        opponent = tids[1 - idx]
        offense, defense = (event['away_team'], event['home_team']) if idx == 0 else (event['home_team'], event['away_team'])
        st.markdown(f'**{offense} vs the {defense} defense**')
        table = []
        spots = ('PG', 'SG', 'SF', 'PF', 'C') if 'SF' in ranks else ('G', 'F', 'C')
        for group, label in ((g, model.ROLES[g].title()) for g in spots):
            for stat, (allowed, rank) in ranks.get(group, {}).get(opponent, {}).items():
                grade = ('🔴 Tough', '🟡 Neutral', '🟢 Weak')[model.matchup(rank) + 1]
                table.append({'Vs': label, 'Stat': stat, 'Per player': round(allowed, 1), 'Rank': rank, 'Grade': grade})
        if table:
            st.dataframe(table, hide_index=True, width="stretch")
        else:
            st.info('No games found for this defense.')
    st.caption('Rank 1 allows the least, 30 the most. From this season\'s box scores.')


def _volume(ctx, team_rows, full_rows):
    """Change in shots, usage and PRA for each active player because of who is out."""
    changes = []
    for tid, rows in team_rows.items():
        if not any(r['status'] in OUT for r in rows):
            continue
        before = {r['player']['id']: r for r in full_rows[tid]}
        for r in rows:
            if r['status'] in OUT or not r['base']['n'] or r['minutes'] < 8:
                continue
            split = r.get('splits_out')
            old = before[r['player']['id']]
            if split:
                fga = split['without']['FGA'] - split['with']['FGA']
                use = None if None in (split['with']['Usage'], split['without']['Usage']) else split['without']['Usage'] - split['with']['Usage']
            else:
                fga = r['base']['fga'] * (r['minutes'] - old['minutes']) / r['base']['minutes'] if r['base']['minutes'] else 0
                use = None
            changes.append({'r': r, 'fga': fga, 'use': use, 'pra': r['stats']['PRA'] - old['stats']['PRA']})
    return changes


def _out_cards(ctx, rows):
    out = [r for r in rows if r['status'] in OUT]
    if not out:
        st.info('Nobody in this game is listed as out.')
    for r in sorted(out, key=lambda r: -r['base']['minutes']):
        p = r['player']
        note = ctx['notes'].get(p['id']) or ('No games lately' if r['status'] == 'not playing' else 'Marked out')
        _box('<div style="display:grid;grid-template-columns:52px 1fr auto;gap:8px;align-items:center">'
             f'{_face(p["id"], 50)}<div><b>{_safe(_name(p))} – <span style="color:{RED}">OUT</span></b><br><small>{_safe(note[:140])}</small></div>'
             f'{cards.logo(_abbr(p), 40)}</div>', 'border-color:#5a2231')


def _takeover(ctx, team_rows):
    """For each player ruled out: who the model gives his minutes and production to."""
    for tid in ctx['tids']:
        ids = [r['player']['id'] for r in team_rows[tid]]
        history = {p: [g for g in ctx['hist'].get(p, []) if g['team'].get('id') == tid] for p in ids}
        gone = sorted((r for r in team_rows[tid] if r['status'] == 'out' and r['base']['minutes'] >= 12),
                      key=lambda r: -r['base']['minutes'])
        for missing in gone:
            oid = missing['player']['id']
            healthy = _build(ctx, {**ctx['statuses'], oid: 'active'}, ctx['restrictions'])[tid]
            before = {r['player']['id']: r for r in healthy}
            gains = []
            for r in team_rows[tid]:
                pid = r['player']['id']
                if pid == oid or r['status'] in OUT:
                    continue
                delta = [r['minutes'] - before[pid]['minutes']] + [r['stats'][s] - before[pid]['stats'][s] for s in ('PTS', 'REB', 'AST')]
                if sum(delta) > .5:
                    gains.append((sum(delta), r, delta))
            if not gains:
                continue
            body = []
            for _, r, delta in sorted(gains, key=lambda g: -g[0])[:5]:
                found = model.with_without(history, ids, r['player']['id'], [oid])
                shots_change = f"{_signed(found['without']['FGA'] - found['with']['FGA'])} <small>({found['games']}g)</small>" if found else '—'
                body.append([f'<span style="display:inline-flex;gap:5px;align-items:center">{_face(r["player"]["id"], 24)}{_safe(_short(r["player"]))}</span>',
                             *[_signed(v) for v in delta], shots_change])
            _box(f'<b>Who picks up {_safe(_name(missing["player"]))}\'s work</b> {cards.logo(_abbr(missing["player"]), 18)}'
                 + _table(['Player', 'MIN', 'PTS', 'REB', 'AST', 'Shots'], body)
                 + '<small>MIN to AST: model estimate against him playing. Shots: real change in games he missed.</small>')


def _injuries(ctx, team_rows, full_rows):
    _html('<div style="text-align:center"><b style="font-size:1.1rem">Injury &amp; Volume Tracker</b></div>')
    tab = st.segmented_control('View', ['Volume Changes', 'Injuries', 'Returns'], default='Volume Changes',
                               key='edge_injury_tab', label_visibility='collapsed') or 'Volume Changes'
    rows = [r for group in team_rows.values() for r in group]
    if tab == 'Volume Changes':
        _out_cards(ctx, [r for r in rows if r['base']['minutes'] >= 15])
        _takeover(ctx, team_rows)
        changes = _volume(ctx, team_rows, full_rows)
        for title, sign in (('Top Volume Increases', 1), ('Top Volume Decreases', -1)):
            picked = sorted((c for c in changes if sign * c['pra'] > .2), key=lambda c: -sign * c['pra'])[:4]
            if not picked:
                continue
            body = [[f'<span style="display:inline-flex;gap:5px;align-items:center">{_face(c["r"]["player"]["id"], 24)}{_safe(_short(c["r"]["player"]))}</span>',
                     _signed(c['fga']), '—' if c['use'] is None else _signed(c['use']) + '%', _signed(c['pra'])] for c in picked]
            _box(f'<b>{title}</b>' + _table(['Player', 'FGA', 'Usage', 'PRA'], body))
        if changes:
            best = max(changes, key=lambda c: c['pra'])
            _box(f'💡 <b style="color:{AMBER}">Key Insight</b><br>{_safe(_name(best["r"]["player"]))} gains the most: '
                 f'{best["pra"]:+.1f} projected PRA with those players out.')
            st.caption('FGA and usage use games actually played without them when there are at least 3; otherwise shots are scaled by minutes.')
    elif tab == 'Returns':
        back = [r for r in rows if r['status'] in ('questionable', 'returning')]
        if not back:
            st.info('Nobody is listed as questionable or returning.')
        for r in back:
            p = r['player']
            _box(f'<div style="display:flex;gap:8px;align-items:center">{_face(p["id"], 46)}<div><b>{_safe(_name(p))}</b> {cards.logo(_abbr(p), 20)}<br>'
                 f'<small>{r["status"].title()} · {_safe(ctx["notes"].get(p["id"], "")[:140])}'
                 + (f'<br>Missed {r["back"][0]} straight · minutes limited to about {r["back"][1]:.0f} (estimate)' if r.get('back') else '')
                 + '</small></div></div>')
    else:
        _out_cards(ctx, rows)
        st.markdown('**Change a status**')
        names = {p['id']: f"{_name(p)} ({_abbr(p)})" for p in ctx['players']}
        pid = st.selectbox('Player', list(names), format_func=names.get, key='edge_status_player')
        options = ['active', 'questionable', 'out', 'returning']
        st.caption('Set “returning” for anyone coming back. His minutes are limited and teammates are adjusted.')
        shown = ctx['statuses'].get(pid, 'active')
        shown = 'out' if shown in OUT else shown
        status = st.selectbox('Status', options, index=options.index(shown), key=f'w_status_{pid}_{shown}')
        cap = st.number_input('Minutes limit (your assumption)', 0, 48, int(ctx['restrictions'].get(pid, 48)), key=f'w_cap_{pid}')
        if status != shown or cap != ctx['restrictions'].get(pid, 48):
            st.session_state.edge_status[pid] = status
            if cap < 48:
                st.session_state.edge_caps[pid] = cap
            else:
                st.session_state.edge_caps.pop(pid, None)
            st.rerun()


def _scenarios(ctx, team_rows):
    _html('<div style="text-align:center"><b style="font-size:1.1rem">Scenario Simulator</b></div>')
    _box(_game_card(ctx['event'], ctx['game']))
    event_id = ctx['event']['id']
    rows = [r for group in team_rows.values() for r in group if r['base']['n']]
    key_rows = sorted(rows, key=lambda r: -r['base']['minutes'])[:6]
    st.markdown('**Adjustments**')
    statuses = dict(ctx['statuses'])
    for r in key_rows:
        p = r['player']
        was_out = ctx['statuses'].get(p['id']) in OUT
        with st.container(horizontal=True, vertical_alignment='center', key=f'adj_{p["id"]}'):
            st.markdown(f'<div style="display:flex;gap:8px;align-items:center">{_face(p["id"], 32)}<span>{_safe(_name(p))}</span>{cards.logo(_abbr(p), 18)}</div>',
                        unsafe_allow_html=True)
            out = st.toggle('OUT', value=was_out, key=f'w_sim_{p["id"]}_{was_out}')
        statuses[p['id']] = 'out' if out else ('active' if was_out else statuses.get(p['id'], 'active'))
    spread, total = ctx['game'].get('spread'), ctx['game'].get('total')
    base_risk = next((round(100 * r['risk']) for r in rows if r['risk'] is not None), 15)
    risk = st.slider('Adjust Blowout Risk (%)', 0, 100, base_risk, key=f'edge_sim_risk_{event_id}')
    new_total = st.slider('Set Game Total', 200.0, 260.0, float(min(260, max(200, total or 230))), .5, key=f'edge_sim_total_{event_id}')
    changed = _build(ctx, statuses, ctx['restrictions'], total=new_total)
    after = {r['player']['id']: r for group in changed.values() for r in group}
    choices = {r['player']['id']: _name(r['player']) for r in sorted(rows, key=lambda r: -r['stats']['PRA'])
               if statuses.get(r['player']['id']) not in OUT}
    if not choices:
        return
    pid = st.selectbox('Impact on', list(choices), format_func=choices.get, key='edge_sim_player')
    old, new = next(r for r in rows if r['player']['id'] == pid), after[pid]
    def values(r, chance):
        scale = r['minutes'] / r['base']['minutes'] if r['base']['minutes'] else 0
        mix = lambda s: (1 - chance) * r['scenarios']['normal'][s] + chance * r['scenarios']['blowout'][s]
        mins = (1 - chance) * r['minutes'] + chance * r['blow_minutes']
        share = mins / r['minutes'] if r['minutes'] else 0
        return {'Minutes': mins, 'FGA': r['base']['fga'] * scale * share, 'Points': mix('PTS'), 'Rebounds': mix('REB'),
                'Assists': mix('AST'), 'PRA': mix('PRA')}
    a, b = values(old, base_risk / 100), values(new, risk / 100)
    body = [[k, f'{a[k]:.1f}', f'{b[k]:.1f} ({_signed(b[k] - a[k])})'] for k in a]
    _box(f'<b>Impact on {_safe(choices[pid])}</b>' + _table(['', 'Normal', 'With Changes'], body))
    st.caption('Updates as you move the controls. Blowout risk and total effects are estimates.')


GRADED = (('MIN', 'Minutes'), ('PTS', 'Points'), ('REB', 'Rebounds'), ('AST', 'Assists'), ('PRA', 'PRA'))


def _pregame(mine, saved):
    """Swap the rebuilt numbers for the ones saved before the game. saved: that player's records."""
    for x in saved:
        if x.get('projected_minutes') is not None:
            mine['MIN'] = x['projected_minutes']
        mine[x['stat']] = x['projection']
    if not any(x['stat'] == 'PRA' for x in saved):
        mine['PRA'] = mine['PTS'] + mine['REB'] + mine['AST']
    return mine


def _grade(game, day):
    """[(player, projected, actual, season average)] for everyone who played in one finished game."""
    event = {**game, 'id': f"grade_{game['id']}", 'commence_time': f'{day.isoformat()}T12:00:00-06:00', 'bookmakers': []}
    ctx = _load(event, day, finished=game['id'])
    if not ctx['actual']:
        return [], ctx
    statuses = ctx['sat']
    ctx.update(statuses=statuses, notes={}, restrictions={}, back=model.returners(ctx['players'], ctx['hist'], statuses))
    out = []
    # the rebuilt projection has no pregame spread, so what was saved before the game comes first
    records = [x for x in picks.load().values() if x['date'] == day.isoformat() and x['away'] == game['away_team']]
    for rows in _build(ctx, statuses, {}).values():
        for r in rows:
            pid = r['player']['id']
            played = [g for g in ctx['hist'].get(pid, []) if minutes(g) > 0]
            if pid not in ctx['actual'] or not played:
                continue
            line = ctx['actual'][pid]
            real = {'MIN': minutes(line), 'PTS': line['pts'], 'REB': line['reb'], 'AST': line['ast']}
            mine = {'MIN': r['minutes'], **{s: r['stats'][s] for s in ('PTS', 'REB', 'AST')}}
            season = {'MIN': sum(map(minutes, played)) / len(played),
                      **{s: sum(g[s.lower()] for g in played) / len(played) for s in ('PTS', 'REB', 'AST')}}
            for group in (real, mine, season):
                group['PRA'] = group['PTS'] + group['REB'] + group['AST']
            mine = _pregame(mine, [x for x in records if x['pid'] == pid])
            home = (r['player'].get('team') or {}).get('abbreviation') == game['home_team_abbreviation']
            try:
                margin = abs(int(game['home_score']) - int(game['away_score']))
            except (KeyError, ValueError):
                margin = 0
            short = real['PTS'] <= mine['PTS'] - 4 or real['PRA'] <= mine['PRA'] - 6
            why = model.under_reasons(line, played, mine['MIN'], margin) if short else []
            out.append((r['player'], mine, real, season, why))
    return sorted(out, key=lambda x: -x[1]['MIN']), ctx


def _miss_table(rows):
    """rows: (projected, actual, season average). Only rotation players, so deep bench doesn't flatter it."""
    main = [r for r in rows if r[0]['MIN'] >= 15]
    if not main:
        return ''
    mean = lambda i, k: sum(abs(r[i][k] - r[1][k]) for r in main) / len(main)
    lean = lambda k: sum(r[0][k] - r[1][k] for r in main) / len(main)
    return _table(['Average miss', 'Model', 'Season avg', 'Model ran'],
                  [[label, f'{mean(0, k):.1f}', f'{mean(2, k):.1f}', 'even' if abs(lean(k)) < .5 else f'{abs(lean(k)):.1f} {"high" if lean(k) > 0 else "low"}']
                   for k, label in GRADED]) + \
        f'<small>{len(main)} players projected for 15+ minutes. Lower is better.</small>'


MARKET_STATS = ('PTS', 'REB', 'AST', 'PRA')


def _minute_facts(ctx, r):
    """What was known about his playing time before the game. Saved for a later check; changes no pick."""
    team = (r['player'].get('team') or {}).get('id')
    games = [g for g in r['base']['splits']['Season'] if minutes(g) > 0]  # newest first
    statuses = ctx.get('statuses') or {}
    game = ctx.get('game') or {}
    return {'recent_minutes': [round(minutes(g), 1) for g in games[:10]],
            'usual_minutes': round((r.get('base') or {}).get('minutes') or 0.0, 1),
            'starter': bool(r.get('starter')),
            'lineup_confirmed': bool((ctx.get('lineups') or {}).get(team, (False,))[0]),
            'status': r.get('status'),
            'teammates_out': {str(p['id']): statuses[p['id']] for p in ctx.get('players') or []
                              if (p.get('team') or {}).get('id') == team and p['id'] != r['player']['id']
                              and statuses.get(p['id']) not in (None, 'active')},
            'spread': game.get('spread'), 'total': game.get('total'),
            'saved_at': datetime.now(CT).isoformat(timespec='minutes')}


def _save_picks(ctx, rows, stats):
    """Save the line, projection and recommendation for every player with a posted line.
    Returns how many were saved. One odds credit per stat."""
    event = ctx['event']
    if game_started(event) or not event.get('odds_api_event_id'):
        return 0
    new = {}
    for stat in stats:
        data = fetch_props(st.secrets['ODDS_API_KEY'], event['odds_api_event_id'], MARKETS[stat], None)
        lines = {name_key(k): v for k, v in parse_props(data, MARKETS[stat]).items()}
        for r in rows:
            line = lines.get(name_key(_name(r['player'])))
            if line is None or r['status'] in OUT or not r['base']['n']:
                continue
            history = [player.value(g, stat) for g in r['base']['splits']['Season'] if minutes(g) > 0]
            odds = model.over_chance(history, r['stats'][stat], line)
            if odds is None:
                continue
            learned = r.get('learned', {})
            parts = STATS[stat]
            raw = sum(r['stats'][k.upper()] / (1 + learned.get(k.upper(), 0)) for k in parts)
            pid = r['player']['id']
            new[f"{ctx['day']}|{event['away_team']}|{pid}|{stat}"] = {
                'date': ctx['day'].isoformat(), 'game': f"{event.get('away_team_abbreviation')} at {event.get('home_team_abbreviation')}",
                'away': event['away_team'], 'home': event['home_team'], 'pid': pid, 'name': _name(r['player']), 'stat': stat,
                'line': float(line), 'projection': round(r['stats'][stat], 2), 'raw': round(raw, 2), 'chance': round(odds[0], 3),
                'projected_minutes': round(r['minutes'], 1), 'pick': picks.side(odds[0], r.get('no_over', False))}
            record = new[f"{ctx['day']}|{event['away_team']}|{pid}|{stat}"]
            found = picks.research(line, r['stats'][stat], odds[0], history, r['minutes'], r['status'],
                                   _tiers(ctx, r, parts), r.get('no_over', False),
                                   _full_strength(ctx, r, parts))
            record['score'], record['why_pick'] = found or (None, '')
            marks = _signals(ctx, r, stat, line)
            blocked = picks.veto(record['pick'], marks)
            if blocked:
                record['pick'], record['score'] = 'No pick', None
            # what missing teammates added to this projection, so it can be checked against the result
            record['out_change'] = round(sum((r.get('out_effect') or {}).get(k.upper(), 0.0) for k in parts), 2)
            record['out_minutes'] = round(r.get('out_minutes') or 0.0, 1)
            record['warned'] = _warned(r, record['pick'])
            record.update(_minute_facts(ctx, r))
            # every green (1), red (-1) and yellow (0) mark, to check later which mixes win. Changes no pick.
            record['marks'] = [[label, value] for label, value, _ in marks]
            if record['warned'] and record.get('why_pick'):
                record['why_pick'] += ' · ⚠️ Blowout risk'
    records = picks.merge(picks.load(), new)
    picks.save(picks.mark_best(records, ctx['day'].isoformat(), event['away_team']))
    return len(new)


def _defense_of(ctx, r):
    """{line type: (allowed, rank)} for tonight's opponent against his position."""
    group = model.position_key(ctx.get('ranks'), r['player'].get('exact') or r['player'].get('position'))
    team_id = (r['player'].get('team') or {}).get('id')
    opponent = next((t for t in ctx['tids'] if t != team_id), None)
    return (ctx.get('ranks') or {}).get(group, {}).get(opponent, {})


def _tiers(ctx, r, parts):
    """Matchup color for this line type: 1 green, 0 yellow, -1 red."""
    found = _defense_of(ctx, r)
    stat = next((name for name, keys in STATS.items() if keys == parts), None)
    return [model.matchup(found[stat][1])] if stat in found else []


def _full_strength(ctx, r, parts):
    """His values in games where the key teammates playing tonight also played."""
    pid, team_id = r['player']['id'], (r['player'].get('team') or {}).get('id')
    games = [g for g in r['base']['splits']['Season'] if minutes(g) > 0]
    needed = []
    for other in ctx['rows']:
        oid = other['player']['id']
        if oid != pid and other['status'] == 'active' and other['minutes'] >= 24 and (other['player'].get('team') or {}).get('id') == team_id:
            needed.append({g['game']['id'] for g in ctx['hist'].get(oid, []) if minutes(g) > 0})
    return [sum(g[k] for k in parts) for g in games if all(g['game']['id'] in played for played in needed)]


def _over_defense(ctx, r, stat, parts):
    """Last 10 and last 5 colors for this line, and the color of the zone where he scores most."""
    group = model.position_key(ctx.get('ranks'), r['player'].get('exact') or r['player'].get('position'))
    team_id = (r['player'].get('team') or {}).get('id')
    opponent = next((t for t in ctx['tids'] if t != team_id), None)
    recent = []
    for label in ('L10', 'L5'):
        found = (ctx.get('recent_ranks') or {}).get(label, {}).get(group, {}).get(opponent, {})
        if stat in found:
            recent.append((label, model.matchup(found[stat][1])))
    zone = None
    mine = (ctx.get('zone_points') or {}).get(r['player']['id'])
    allowed = (ctx.get('zones') or {}).get(opponent, {})
    if 'pts' in parts and mine and any(mine.values()):
        main = max(mine, key=mine.get)
        if main in allowed:
            zone = (main, model.matchup(allowed[main][1]))
    return recent, zone


def _signals(ctx, r, stat, line=None):
    games = [g for g in r['base']['splits']['Season'] if minutes(g) > 0]
    usual = sum(map(minutes, games)) / len(games) if games else 0
    parts = STATS.get(stat, ())
    met = None
    if line is not None and parts:
        values = [sum(g[k] for k in parts) for g in r.get('h2h') or []]
        met = (sum(v > line for v in values), len(values))
    form = None
    if parts and 'pts' not in parts and games:  # rebounds and assists have no shot numbers, so use his own trend
        values = [sum(g[k] for k in parts) for g in games]
        form = (sum(values[:5]) / len(values[:5]), sum(values) / len(values))
    faced = _defense_of(ctx, r).get('FGA')
    extra = picks.recent_minutes_mark(games, r['minutes'])
    extra += picks.key_teammate_mark(ctx.get('players') or [], ctx.get('hist') or {}, ctx.get('statuses') or {}, r, parts)
    extra += picks.over_marks(*_over_defense(ctx, r, stat, parts))
    return picks.signals(_tiers(ctx, r, parts), r['minutes'], usual, games, 'pts' in parts,
                         r.get('no_over', False), met, form,
                         (faced[0], faced[1], model.matchup(faced[1])) if faced else None) + picks.risk_marks(games) + picks.bench_mark(r.get('blowout_boost')) + extra


def _call(r):
    chance = r['chance'] if r['pick'] == 'Over' else 1 - r['chance']
    color = GREEN if r['pick'] == 'Over' else RED
    return f'<b style="color:{color}">{r["pick"]} {r["line"]:g}</b> <small>{r["stat"]}</small>', f'{100 * chance:.0f}%'


def _best_rows(records):
    out = ''
    for r in sorted((r for r in records if r.get('best')), key=lambda r: -r['score']):
        call, chance = _call(r)
        out += (f'<div style="padding:7px 0;border-bottom:1px solid #1b2a47">⭐ <b>{_safe(r["name"])}</b> · {call} · <b>{chance}</b>'
                f'<br><small>{_safe(r.get("why_pick", ""))}</small></div>')
    return out


def _picks_card(ctx, rows):
    event = ctx['event']
    day = ctx['day'].isoformat()
    saved = [r for r in picks.load().values() if r['date'] == day and r['away'] == event['away_team']]
    _html('<b>Best Picks</b>')
    if picks.status()[0] == 'error':
        st.warning(f'Picks are not reaching GitHub. {picks.status()[1]}')
    best = _best_rows(saved)
    if best:
        _box(best + '<small>Saved for the Results page. Chances are estimates, not proven.</small>')
    elif saved:
        _box('No line in this game passes every check, so nothing is recommended. Skipping is a fine call.')
    others = sorted((r for r in saved if r['pick'] != 'No pick' and not r.get('best')), key=lambda r: -abs(r['chance'] - .5))
    if others:
        with st.expander(f'Other leans, less research behind them ({len(others)})'):
            _box(_table(['Player', 'Pick', 'Proj', 'Chance'],
                        [[_safe(r['name']), _call(r)[0], f'{r["projection"]:.1f}', _call(r)[1]] for r in others[:20]]))
    if game_started(event):
        if not saved:
            st.caption('No picks were saved before this game started.')
        return
    for label, stats, key in (('Find best picks: PTS, REB, AST, PRA (4 credits)', MARKET_STATS, 'edge_save_all'),
                              ('Points only (1 credit)', ('PTS',), 'edge_save_pts')):
        if st.button(label, key=key, width='stretch'):
            try:
                count = _save_picks(ctx, rows, stats)
            except Exception:
                st.error("The Odds API: couldn't load lines. Check your usage.")
                return
            if not count:
                st.info('No player lines are posted for this game yet.')
                return
            st.rerun()
    st.caption('A best pick needs 58%+ chance, 55% of his season and half of his last 10 on that side, 20+ minutes, '
               'no injury tag, no foul or turnover risk for an over, and no 13+ point spread for a starter over. The defense must not be against the pick, '
               'and his minutes, shooting and trend must not lean the other way.')


def _save_slate(events, today):
    upcoming = [e for e in events if not game_started(e) and e.get('odds_api_event_id')]
    if not upcoming:
        return
    chosen = None
    if st.button(f'Find best picks for all games ({4 * len(upcoming)} credits)', key='edge_save_slate', width='stretch', type='primary'):
        chosen = MARKET_STATS
    if st.button(f'Points only for all games ({len(upcoming)} credits)', key='edge_save_slate_pts', width='stretch'):
        chosen = ('PTS',)
    if chosen:
        saved = failed = 0
        bar = st.progress(0.0, 'Researching every game')
        for n, event in enumerate(upcoming, 1):
            try:
                ctx, _ = _prepare(event, today)
                saved += _save_picks(ctx, ctx['rows'], chosen)
            except Exception:
                failed += 1
            bar.progress(n / len(upcoming), 'Researching every game')
        st.success(f'Saved {saved} player lines. Best picks show on each game below.'
                   + (f' {failed} game(s) could not be loaded.' if failed else ''))


def _grade_picks(records, day):
    """Fill in what each saved player actually did, for games that have finished."""
    waiting = {k: r for k, r in records.items() if r['date'] == day.isoformat() and r.get('result') is None}
    if not waiting:
        return records
    finals = {(g['away_team'], g['home_team']): g for g in final_games(day.isoformat())}
    changed = False
    for away, home in {(r['away'], r['home']) for r in waiting.values()}:
        final = finals.get((away, home))
        if not final:
            continue
        group = {k: r for k, r in waiting.items() if (r['away'], r['home']) == (away, home)}
        hist = logs(tuple(sorted({r['pid'] for r in group.values()})), _season(day))
        played = {pid: next((g for g in games if g['game']['id'] == final['id']), None) for pid, games in hist.items()}
        if not any(played.values()):
            continue  # ESPN has not posted the box score yet
        margin = abs(int(final.get('home_score') or 0) - int(final.get('away_score') or 0))
        for key, r in group.items():
            line = played.get(r['pid'])
            changed = True
            if not line or minutes(line) <= 0:
                records[key] = {**r, 'result': 'Did not play', 'why': ''}
                continue
            actual = sum(line[k] for k in STATS[r['stat']])
            found = picks.result(r['pick'], r['line'], actual)
            why = ''
            if found == 'Miss':
                past = [g for g in hist.get(r['pid'], []) if g['game']['date'] < line['game']['date'] and minutes(g) > 0]
                if r['pick'] == 'Over' and past:
                    why = ', '.join(kind for kind, _ in model.under_reasons(line, past, r['projected_minutes'], margin))
                elif r['pick'] == 'Under':
                    why = picks.miss_reason({**r, 'result': found, 'minutes': minutes(line)})
            records[key] = {**r, 'actual': actual, 'minutes': minutes(line), 'result': found, 'why': why}
    if changed:
        picks.save(records)
    return records


def _record_table(records):
    body = []
    groups = [('⭐ Best picks', [r for r in records if r.get('best')]), ('All picks (⭐ + other leans)', records)]
    groups += [('⚠️ Blowout-risk overs', [r for r in records if r.get('warned')])]
    groups += [(s, [r for r in records if r['pick'] == s]) for s in ('Over', 'Under')]
    groups += [(s, [r for r in records if r['stat'] == s]) for s in MARKET_STATS]
    for label, group in groups:
        hits, misses = picks.tally(group)
        if hits + misses:
            body.append([label, f'{hits}-{misses}', f'{100 * hits / (hits + misses):.0f}%'])
    return body


def _day_score(listed):
    """One date's hits and misses: stars, other leans, and both together."""
    rows = []
    for label, group in (('⭐ Best picks', [r for r in listed if r.get('best')]),
                         ('Other leans', [r for r in listed if not r.get('best')]), ('All together', listed)):
        hits, misses = picks.tally(group)
        rows.append([label, f'{hits}-{misses}', f'{100 * hits / (hits + misses):.0f}%' if hits + misses else '—',
                     f'{sum(r.get("result") is None for r in group)}'])
    return rows


def _pick_chance(r):
    """The chance shown before the game for the side that was picked. Saved records hold the over chance."""
    return r['chance'] if r['pick'] == 'Over' else 1 - r['chance']


def _filtered(listed, show, outcome):
    """The picks matching both Results filters, highest chance first."""
    if show != 'All':
        listed = [r for r in listed if bool(r.get('best')) == (show == '⭐ Best picks')]
    if outcome != 'All':
        listed = [r for r in listed if r.get('result') == {'Winners': 'Hit', 'Losers': 'Miss'}[outcome]]
    return sorted(listed, key=_pick_chance, reverse=True)


def _record_section(day):
    picks.load()
    _store_box()
    records = picks.load()
    try:
        records = _grade_picks(records, day)
    except ProviderError as exc:
        st.error(f'Saved picks could not be graded yet. {exc}')
    _html('<b>Best Picks</b>')
    listed = sorted((r for r in records.values() if r['date'] == day.isoformat() and r['pick'] != 'No pick'),
                    key=_pick_chance, reverse=True)
    if listed:
        _box('<b>This date</b>' + _table(['', 'Hit-Miss', 'Rate', 'Waiting'], _day_score(listed)))

    def table(group):
        body = []
        for r in group:
            found = r.get('result') or 'Waiting'
            color = GREEN if found == 'Hit' else RED if found == 'Miss' else AMBER
            got = '—' if r.get('actual') is None else f'{r["actual"]:g}'
            why = picks.miss_reason(r)  # also corrects the note on nights graded earlier
            note = f'<br><small>{_safe(why)}</small>' if why else ''
            body.append([f'{_safe(r["name"])}<br><small>{_safe(r["game"])}</small>',
                         f'{"⭐ " if r.get("best") else ""}{r["pick"]} {r["line"]:g} <small>{r["stat"]}</small>'
                         f'<br><small>{100 * _pick_chance(r):.0f}% before game</small>',
                         f'<b style="color:{color}">{got}</b>', f'<b style="color:{color}">{found}</b>{note}'])
        _box(_table(['Player', 'Pick', 'Got', 'Result'], body))
    if not listed:
        _box('No picks were saved for this date. Find them BEFORE tip-off; past lines cannot be loaded afterwards.')
    else:
        show = st.segmented_control('Show', ['⭐ Best picks', 'Other leans', 'All'], default='⭐ Best picks',
                                    key='edge_results_show') or '⭐ Best picks'
        outcome = st.segmented_control('Result', ['All', 'Winners', 'Losers'], default='All', key='edge_results_outcome') or 'All'
        shown = _filtered(listed, show, outcome)
        averages = [f'{label} averaged {100 * sum(map(_pick_chance, group)) / len(group):.0f}% ({len(group)})'
                    for label, group in (('Winners', [r for r in shown if r.get('result') == 'Hit']),
                                         ('Losers', [r for r in shown if r.get('result') == 'Miss'])) if group]
        if averages:
            st.caption('Chance shown before the game: ' + ' · '.join(averages))
        if shown:
            table(shown)
        else:
            _box('Nothing matches that filter on this date.')
    overall = _record_table(list(records.values()))
    if overall:
        _box('<b>Your record, all dates</b>' + _table(['', 'Hit-Miss', 'Rate'], overall))
    learning = []
    for stat in ('PTS', 'REB', 'AST'):
        count = sum(1 for r in records.values() if r['stat'] == stat and r.get('actual') is not None and (r.get('minutes') or 0) >= 15)
        change = picks.correction(records.values(), stat)
        learning.append([stat, f'{count}', f'{100 * change:+.1f}%' if count >= picks.LEARN_AFTER else f'Needs {picks.LEARN_AFTER - count} more'])
    _box('<b>What the model has learned</b>' + _table(['Stat', 'Results', 'Correction'], learning)
         + '<small>If projections keep running high or low, this nudges them, never more than 5%.</small>')
    with st.expander('Back up or restore your record'):
        st.caption('Only needed if automatic saving is off: the server erases its copy when the app reboots or updates.')
        st.download_button('Download my record', json.dumps(records), 'coreys_picks_record.json', 'application/json',
                           key='edge_record_down', width='stretch')
        upload = st.file_uploader('Restore a saved record', type=['json'], key='edge_record_up')
        if upload is not None and st.button('Restore it', key='edge_record_restore', width='stretch'):
            try:
                restored = picks.clean(json.loads(upload.getvalue().decode()))
            except ValueError:
                restored = {}
            if restored:
                picks.save(picks.merge(records, restored))
                st.rerun()
            st.error('That file is not a saved record.')


def _connect_store():
    """Secrets first, then the environment. The key is never shown."""
    def value(name, default=''):
        try:
            found = st.secrets.get(name)
        except Exception:
            found = None
        return found or os.environ.get(name) or default
    picks.configure(value('GITHUB_TOKEN'), value('GITHUB_REPO', 'corey2352/NBA-edge-'))


def _store_box():
    state, reason = picks.status()
    if state == 'on':
        _box(f'<b style="color:{GREEN}">✓ Your record saves automatically</b><br><small>It survives reboots and updates.</small>')
    elif state == 'error':
        _box(f'<b style="color:{RED}">Automatic saving is not working</b><br><small>{_safe(reason)} '
             'Download your record below so nothing is lost.</small>')
    else:
        _box(f'<b style="color:{AMBER}">Automatic saving is off</b><br><small>Add GITHUB_TOKEN in Streamlit Secrets to turn it on. '
             'Until then, download your record before any reboot or update.</small>')
    if state != 'off' and st.button('Test automatic saving', key='edge_store_test', width='stretch'):
        problem = picks.check()
        if problem:
            st.error(problem)
        else:
            st.success('It works. A test file was saved to GitHub.')


def results(today):
    """Grade finished games. Uses ESPN only, so it works after a game leaves the odds schedule."""
    _connect_store()
    st.markdown(CSS, unsafe_allow_html=True)
    _html('<div style="text-align:center"><b style="font-size:1.1rem">Past Results</b><br><small>Projection vs what really happened</small></div>')
    day = st.date_input('GAME DATE', value=today - timedelta(days=1), max_value=today, key='edge_grade_date')
    _record_section(day)
    _html('<b>Model check on any finished game</b>')
    try:
        games = final_games(day.isoformat())
    except ProviderError as exc:
        st.error(f'Finished games could not be loaded. {exc}')
        return
    if not games:
        st.info('No finished games on this date. Pick an earlier day.')
        return
    names = {g['id']: f"{g['away_team_abbreviation']} {g['away_score']} – {g['home_team_abbreviation']} {g['home_score']}" for g in games}
    picked = st.selectbox('FINISHED GAME', list(names), format_func=names.get, key=f'edge_grade_game_{day}')
    if st.button('Grade this game', key='edge_grade_go', width='stretch', type='primary'):
        st.session_state.edge_grading = picked
    if st.session_state.get('edge_grading') != picked:
        return
    try:
        rows, ctx = _grade(next(g for g in games if g['id'] == picked), day)
        st.caption('Where a line was saved, the number before the arrow is what the app showed before the game. '
                   'The rest are rebuilt afterward without the pregame spread.')
    except ProviderError as exc:
        st.error(f'Player data unavailable. {exc}')
        return
    if not rows:
        st.info('Player box scores for this game are not available yet. Try again later.')
        return
    graded = st.session_state.setdefault('edge_graded', {})
    graded[picked] = [r[1:] for r in rows]
    _box('<b>How far off this game</b>' + _miss_table(graded[picked]))
    if len(graded) > 1:
        _box(f'<b>All {len(graded)} games you graded</b>' + _miss_table([r for group in graded.values() for r in group]))
    def cell(mine, real):
        color = RED if real < round(mine) else GREEN
        return f'{mine:.0f} → <b style="color:{color}">{real:.0f}</b>'
    body = [[f'<span style="color:{RED}">{_safe(_short(p))}</span>' if why else _safe(_short(p))]
            + [cell(mine[k], real[k]) for k in ('MIN', 'PTS', 'REB', 'AST')] for p, mine, real, _, why in rows]
    _box('<b>Each player</b> <small>projected → actual · red fell short</small>' + _table(['Player', 'MIN', 'PTS', 'REB', 'AST'], body))
    missed = [r for r in rows if r[4]]
    if missed:
        cards_html = ''.join(
            f'<div style="padding:7px 0;border-bottom:1px solid #1b2a47"><b style="color:{RED}">{_safe(_name(p))}</b> '
            f'<small>PTS {mine["PTS"]:.0f} → {real["PTS"]:.0f}, PRA {mine["PRA"]:.0f} → {real["PRA"]:.0f}</small><br>'
            + ''.join(f'<small>• <b>{_safe(kind)}:</b> {_safe(detail)}</small><br>' for kind, detail in why) + '</div>'
            for p, mine, real, _, why in missed)
        _box('<b>Why they went under</b>' + cards_html, f'border-color:{RED}')
        tally = Counter(kind for group in graded.values() for r in group for kind, _ in r[3])
        _box(f'<b>Most common causes</b> <small>{len(graded)} game(s) graded</small>'
             + _table(['Cause', 'Times'], [[kind, n] for kind, n in tally.most_common()]))
    st.caption('Rebuilt using only games before this one. It treats players who sat as known ahead of time, and has no betting spread, '
               'so it is not exactly what the app showed before tip-off.')
    with st.expander('Longer test on these two teams (last 10 games)'):
        _accuracy({**ctx, 'hist': ctx['full_hist']})


def _accuracy(ctx):
    _html('<div style="text-align:center"><b style="font-size:1.1rem">Model Performance</b></div>')
    tab = st.segmented_control('View', ['Overall', 'By Stat', 'By Situation'], default='Overall',
                               key='edge_result_tab', label_visibility='collapsed') or 'Overall'
    tests = model.backtest_detail(ctx['hist'], blend=ctx.get('blend'))
    if not tests:
        st.info('Not enough games to test yet.')
        return
    mae = lambda group, s: sum(abs(t[s]) for t in group) / len(group)
    if tab == 'Overall':
        unseen = model.tune(ctx['hist'], skip=5)
        before, after = model.backtest_detail(ctx['hist'], 5), model.backtest_detail(ctx['hist'], 5, unseen)
        if before:
            body = [[label, f'{mae(before, k):.2f}', f'{mae(after, k):.2f}']
                    for k, label in (('MIN', 'Minutes'), ('PTS', 'Points'), ('REB', 'Rebounds'), ('AST', 'Assists'), ('PRA', 'PRA'))]
            _box('<b>Did the tuning help?</b>' + _table(['Average miss', 'Before', 'After'], body)
                 + '<small>Lower is better. Tuned on older games, then checked on the last 5 it had not seen.</small>')
        misses = [abs(t['MIN']) for t in tests]
        _box(f'<div style="text-align:center"><b>Minutes are off by {sum(misses) / len(misses):.1f} on average</b><br>'
             f'<small>Within 4 minutes in {100 * sum(m <= 4 for m in misses) / len(misses):.0f}% of {len(misses)} tested games</small></div>')
        _html('<div class="g4">' + ''.join(f'<div class="tile"><small>{s} MAE</small><br><b style="font-size:1.35rem">{mae(tests, s):.1f}</b></div>'
                                           for s in MAIN) + '</div>')
        dates = sorted({t['date'] for t in tests})[-6:]
        trend = [{'Date': d[5:], 'Stat': s, 'Average miss': round(mae([t for t in tests if t['date'] == d], s), 2)}
                 for d in dates for s in ('PTS', 'PRA')]
        st.markdown('**Accuracy Trend** (average miss, lower is better)')
        st.altair_chart(alt.Chart(alt.Data(values=trend)).mark_line(point=True).encode(
            x=alt.X('Date:N', sort=None, title=None), y=alt.Y('Average miss:Q', title=None),
            color=alt.Color('Stat:N', scale=alt.Scale(range=['#ff9d2e', BLUE]), legend=alt.Legend(orient='top', title=None))), width='stretch')
    elif tab == 'By Stat':
        body = [[r['Stat'], r['Model avg miss'], r['Season-average miss'], r['Bias'], r['Tests']] for r in model.backtest(ctx['hist'], blend=ctx.get('blend'))]
        _box(_table(['Stat', 'Model', 'Season avg', 'Bias', 'Tests'], body))
    else:
        body = []
        for label, test in (('With a key teammate out', lambda t: t['star_out']), ('Full strength', lambda t: not t['star_out']),
                            ('Back-to-back', lambda t: t['rest'] == 1), ('Rested', lambda t: t['rest'] is not None and t['rest'] > 1)):
            group = [t for t in tests if test(t)]
            body.append([label, f"{mae(group, 'PRA'):.1f}" if group else '—', len(group)])
        _box('<b>Performance by Situation</b>' + _table(['Situation', 'PRA MAE', 'Tests'], body))
    st.caption('Apart from the tuning check, these include games used to tune, so they can look a bit better than real life. '
               'Each of the last 10 games is predicted from earlier games only. Tests the recent-form model, not injury, defense or blowout adjustments.')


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
    st.info('Injuries come from ESPN\'s report and you can override them on the Injuries screen. Usage rate and opportunity fields such as rebound chances, potential assists, touches and drives are not supplied by the current historical-log adapter and are shown as unavailable rather than inferred.')
    st.write('Cache TTLs: Odds API schedule 10 min; rosters 1 hour; player game logs 1 hour; team directory 24 hours.')
    if st.button('CLEAR CACHED DATA', key='edge_clear_cache'):
        clear_provider_cache()
        st.cache_data.clear()
        st.success('Provider and application caches cleared.')
