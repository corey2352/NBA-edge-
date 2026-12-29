import pytest
import sys
import types

try:
    import streamlit  # noqa: F401
except ModuleNotFoundError:
    def _cache_data(*args, **kwargs):
        def decorate(fn):
            fn.clear = lambda: None
            return fn
        return decorate
    sys.modules["streamlit"] = types.SimpleNamespace(cache_data=_cache_data)

import data_edge


def test_team_directory_has_30_unique_teams():
    rows = data_edge.teams()
    assert len(rows) == 30
    assert len({x['id'] for x in rows}) == 30
    assert data_edge.TEAM_BY_NAME['Charlotte Hornets'] == 1610612766


def test_nba_result_set_rows_are_mapped():
    payload = {'resultSets':[{'name':'CommonTeamRoster','headers':['PLAYER','PLAYER_ID','POSITION'],
                              'rowSet':[['Test Player',123,'Guard']]}]}
    assert data_edge._result_rows(payload, 'CommonTeamRoster') == [
        {'PLAYER':'Test Player','PLAYER_ID':123,'POSITION':'Guard'}]


def test_nba_result_set_invalid_schema():
    with pytest.raises(data_edge.ProviderError) as err:
        data_edge._result_rows({'foo':'bar'})
    assert err.value.category == 'invalid_schema'


def test_nba_api_request_headers_and_no_api_key(monkeypatch):
    seen = {}
    class Response:
        status_code=200
        ok=True
        def json(self): return {'resultSets':[{'name':'X','headers':['A'],'rowSet':[[1]]}]}
    def fake_get(url, **kwargs):
        seen.update({'url':url, **kwargs})
        return Response()
    monkeypatch.setattr(data_edge._SESSION, 'get', fake_get)
    payload = data_edge.get('scoreboardv3', GameDate='2026-12-29', LeagueID='00')
    assert payload['resultSets'][0]['rowSet'][0][0] == 1
    assert seen['url'] == 'https://stats.nba.com/stats/scoreboardv3'
    assert seen['headers']['Referer'] == 'https://www.nba.com/'
    assert 'Authorization' not in seen['headers']


@pytest.mark.parametrize('status,category', [(401,'blocked'),(403,'blocked'),(404,'not_found'),(429,'rate_limited'),(503,'provider_outage')])
def test_nba_http_status_categories(monkeypatch, status, category):
    class Response:
        status_code=status
        ok=False
        def json(self): return {}
    monkeypatch.setattr(data_edge._SESSION, 'get', lambda *a, **k: Response())
    with pytest.raises(data_edge.ProviderError) as err:
        data_edge.get('scoreboardv3')
    assert err.value.category == category


def test_normalize_nba_player_game_log():
    row = {'PLAYER_ID':7,'PLAYER_NAME':'Test Player','TEAM_ID':1610612738,'TEAM_ABBREVIATION':'BOS',
           'TEAM_NAME':'Boston Celtics','GAME_ID':'0022600001','GAME_DATE':'2026-12-28','MATCHUP':'BOS vs. NYK',
           'MIN':'34:30','PTS':22,'REB':6,'AST':5,'FGA':17,'FGM':8,'FG3A':7,'FG3M':3,'FTA':4,'FTM':3}
    out = data_edge._normalize_log(row)
    assert out['player']['id'] == 7
    assert out['team']['full_name'] == 'Boston Celtics'
    assert out['min'] == '34:30'
    assert out['pts'] == 22 and out['reb'] == 6 and out['ast'] == 5
    assert out['game']['home_team_id'] == 1610612738


def test_season_label_conversion():
    assert data_edge._season_label(2026) == '2026-27'
    assert data_edge._season_label('2025-26') == '2025-26'
