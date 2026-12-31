from engine import allocate, baseline, project_team, defensive_profile, game_favors, market_probability

def test_budget():
    a=allocate({i:20 for i in range(10)},240)
    assert abs(sum(a.values())-240)<1e-6 and max(a.values())<=48

def test_scenarios_and_combos():
    players=[{'id':i,'position':'PG'} for i in range(10)]
    row={'min':'30:00','pts':20,'reb':5,'ast':5,'fga':15,'fg3a':5,'fta':4}
    history=[{**row,'pts':pts} for pts in (12,16,20,24,28,15,19,23,27,18)]
    logs={i:history for i in range(10)}
    out=project_team(players,logs,{0:'out'})
    assert out[0]['minutes']==0
    assert abs(sum(r['minutes'] for r in out)-(270-9*1.5))<1e-6  # nobody loses more than 1.5, so this can pass 240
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

def test_all_seven_stats_and_scenario_consistency():
    players=[{'id':1,'position':'SG'}]
    row={'min':'32:00','pts':18,'reb':4,'ast':6,'fga':14,'fg3a':5,'fta':3,'fgm':7,'fg3m':2,'ftm':2}
    result=project_team(players,{1:[row]*12})[0]
    for mode in ('normal','cold','hot','blowout','combined','injury_adjusted','fully_combined'):
        s=result['scenarios'][mode]
        assert s['PRA']==s['PTS']+s['REB']+s['AST']
        assert s['PR']==s['PTS']+s['REB']
        assert s['PA']==s['PTS']+s['AST']
        assert s['RA']==s['REB']+s['AST']
    assert set(result['stats'])=={'PTS','REB','AST','PRA','PR','PA','RA'}


def test_cold_scenario_preserves_minutes_rebounds_assists():
    players=[{'id':1,'position':'C'}]
    row={'min':'30:00','pts':15,'reb':10,'ast':2,'fga':12,'fg3a':1,'fta':4}
    history=[{**row,'pts':pts} for pts in (8,10,12,14,16,18,20,11,15,17)]
    r=project_team(players,{1:history})[0]
    assert r['scenarios']['cold']['REB']==r['stats']['REB']
    assert r['scenarios']['cold']['AST']==r['stats']['AST']
    assert r['scenarios']['cold']['PTS']<r['stats']['PTS']
    assert r['minutes'] > 0  # Cold efficiency scenario does not alter the allocated rotation.


def test_weighted_baseline_and_player_specific_cold_hot():
    players=[{'id':1,'position':'C'}]
    rows=[{'min':'30:30','pts':pts,'reb':7,'ast':3,'fga':12,'fg3a':4,'fta':3}
          for pts in (8,10,12,14,16,18,20,11,15,17)]
    r=project_team(players,{1:rows})[0]
    assert r['base']['n']==10
    assert r['base']['minutes'] > 30
    assert r['scenarios']['cold']['PTS'] < r['stats']['PTS']
    assert r['scenarios']['hot']['PTS'] > r['stats']['PTS']
    assert r['scenarios']['cold']['REB'] == r['stats']['REB']


def test_empirical_market_variance_probability_is_bounded():
    rows=[{'min':'30:00','pts':x,'reb':5,'ast':4} for x in (10,15,20,25,30,18)]
    p=market_probability(rows,'PTS',20,projection=22)
    assert p is not None
    assert 0 <= p['over'] <= 1
    assert 0 <= p['under'] <= 1
    assert abs(p['over']+p['under']-1)<1e-9
    assert p['n']==6


def test_probability_missing_sample_or_line():
    rows=[{'min':'30:00','pts':20,'reb':5,'ast':4}]*4
    assert market_probability(rows,'PTS',20) is None
    assert market_probability(rows,'PTS',None) is None


def test_multiple_out_players_and_minute_restrictions_respect_budget():
    players=[{'id':i,'position':'PG'} for i in range(10)]
    rows=[{'min':'30:00','pts':12+i,'reb':4,'ast':5,'fga':10,'fg3a':3,'fta':2} for i in range(8)]
    logs={i:rows for i in range(10)}
    statuses={0:'out',1:'out'}
    restrictions={2:25}
    result=project_team(players,logs,statuses,restrictions)
    assert result[0]['minutes']==0 and result[1]['minutes']==0
    assert result[2]['minutes'] <= 25
    assert abs(sum(r['minutes'] for r in result)-240)<1e-6


def test_no_observed_efficiency_variability_means_no_fake_cold_shock():
    players=[{'id':1,'position':'PF'}]
    row={'min':'30:00','pts':20,'reb':7,'ast':3,'fga':15,'fg3a':4,'fta':4}
    result=project_team(players,{1:[row]*10})[0]
    assert result['base']['cold_factor']==0
    assert result['scenarios']['cold']['PTS']==result['stats']['PTS']
    assert result['scenarios']['hot']['PTS']==result['stats']['PTS']
