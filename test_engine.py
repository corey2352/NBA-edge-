from engine import allocate, baseline, project_team, defensive_profile, game_favors

def test_budget():
    a=allocate({i:20 for i in range(10)},240)
    assert abs(sum(a.values())-240)<1e-6 and max(a.values())<=48

def test_scenarios_and_combos():
    players=[{'id':i,'position':'PG'} for i in range(10)]
    row={'min':'30:00','pts':20,'reb':5,'ast':5,'fga':15,'fg3a':5,'fta':4}
    logs={i:[row]*10 for i in range(10)}
    out=project_team(players,logs,{0:'out'})
    assert out[0]['minutes']==0
    assert abs(sum(r['minutes'] for r in out)-240)<1e-6
    r=out[1]
    assert abs(r['stats']['PRA']-sum(r['stats'][s] for s in ('PTS','REB','AST')))<1e-6
    assert r['scenarios']['cold']['REB']==r['stats']['REB']
    assert r['scenarios']['cold']['PTS']<r['stats']['PTS']
    assert 'Starters' in game_favors(out)

def test_defense_direction():
    g={'pts':30,'reb':5,'ast':5}; l={'pts':20,'reb':5,'ast':5}
    d=defensive_profile({'PG':[g]*10},{'PG':[l]*20})
    assert d['PG']['PTS']['pct']==50 and d['PG']['PTS']['factor']>0

def test_empty_baseline():
    assert baseline([])['n']==0
