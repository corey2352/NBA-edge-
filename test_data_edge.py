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


def test_espn_event_normalizes_home_away_status_score_and_venue():
    event = {
        "id": "401810001", "date": "2026-12-29T01:30:00Z",
        "competitions": [{
            "venue": {"fullName": "Madison Square Garden"},
            "status": {"type": {"state": "in", "detail": "3rd Quarter", "completed": False}},
            "competitors": [
                {"homeAway": "home", "score": "61", "team": {"id": "9", "name": "Knicks", "displayName": "New York Knicks", "abbreviation": "NYK"}},
                {"homeAway": "away", "score": "58", "team": {"id": "10", "name": "Celtics", "displayName": "Boston Celtics", "abbreviation": "BOS"}},
            ],
        }],
    }
    row = data_edge._normalize_espn_event(event)
    assert row["id"] == "401810001"
    assert row["homeTeam"]["teamName"] == "New York Knicks"
    assert row["awayTeam"]["teamTricode"] == "BOS"
    assert row["home_score"] == "61" and row["away_score"] == "58"
    assert row["gameStatusText"] == "3rd Quarter"
    assert row["venue"] == "Madison Square Garden"


def test_games_for_date_uses_espn_first_and_does_not_call_nba(monkeypatch):
    monkeypatch.setattr(data_edge, "_espn_games", lambda day: [{"id": "espn1", "source": "ESPN"}])
    monkeypatch.setattr(data_edge, "get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("NBA fallback called")))
    rows = data_edge.games_for_date("2026-12-29")
    assert rows[0]["id"] == "espn1"


def test_games_for_date_falls_back_to_nba_when_espn_fails(monkeypatch):
    def fail(day):
        raise data_edge.ProviderError("timeout", "ESPN timeout")
    monkeypatch.setattr(data_edge, "_espn_games", fail)
    monkeypatch.setattr(data_edge, "get", lambda *a, **k: {"scoreboard": {"games": [{
        "gameId": "nba1", "gameTimeUTC": "2026-12-29T23:00:00Z",
        "homeTeam": {"teamName": "Lakers"}, "awayTeam": {"teamName": "Suns"},
        "gameStatusText": "Scheduled"}]}})
    rows = data_edge.games_for_date("2026-12-29")
    assert rows[0]["id"] == "nba1"
    assert rows[0]["schedule_source"] == "NBA.com ScoreboardV3"


def test_games_for_date_reports_all_providers_failed(monkeypatch):
    monkeypatch.setattr(data_edge, "_espn_games", lambda day: (_ for _ in ()).throw(data_edge.ProviderError("timeout", "ESPN timeout")))
    monkeypatch.setattr(data_edge, "get", lambda *a, **k: (_ for _ in ()).throw(data_edge.ProviderError("blocked", "NBA blocked", 403)))
    with pytest.raises(data_edge.ProviderError) as err:
        data_edge.games_for_date("2026-12-29")
    assert err.value.category == "all_providers_failed"


def test_espn_request_uses_date_param_and_bounded_timeout(monkeypatch):
    seen = {}
    class Response:
        status_code = 200
        ok = True
        def json(self): return {"events": []}
    def fake_get(url, **kwargs):
        seen.update({"url": url, **kwargs})
        return Response()
    monkeypatch.setattr(data_edge.requests, "get", fake_get)
    payload = data_edge._espn_request("2026-12-29")
    assert payload == {"events": []}
    assert seen["params"]["dates"] == "20261229"
    assert seen["timeout"] == (3, 8)


def test_espn_timeout_is_reported_without_retry(monkeypatch):
    import requests
    monkeypatch.setattr(data_edge.requests, "get", lambda *a, **k: (_ for _ in ()).throw(requests.Timeout()))
    with pytest.raises(data_edge.ProviderError) as err:
        data_edge._espn_request("2026-12-29")
    assert err.value.category == "timeout"


def test_odds_api_event_normalizes_as_schedule_and_keeps_market_id(monkeypatch):
    event = {
        'id': 'odds-123', 'home_team': 'Boston Celtics', 'away_team': 'New York Knicks',
        'commence_time': '2026-12-30T01:00:00Z', 'bookmakers': [
            {'key': 'testbook', 'markets': [
                {'key': 'spreads', 'last_update': '2026-12-29T12:00:00Z', 'outcomes': [
                    {'name': 'Boston Celtics', 'point': -4.5}, {'name': 'New York Knicks', 'point': 4.5}]},
                {'key': 'totals', 'last_update': '2026-12-29T12:00:00Z', 'outcomes': [
                    {'name': 'Over', 'point': 221.5}, {'name': 'Under', 'point': 221.5}]}
            ]}
        ]
    }
    class Response:
        status_code = 200
        ok = True
        headers = {'x-requests-remaining': '499'}
        def json(self): return [event]
    monkeypatch.setattr(data_edge.requests, 'get', lambda *a, **k: Response())
    rows = data_edge.odds_events_for_date('2026-12-29', 'test-secret')
    assert rows[0]['id'] == 'odds-123'
    assert rows[0]['odds_api_event_id'] == 'odds-123'
    assert rows[0]['bookmakers'][0]['markets'][0]['key'] == 'spreads'


def test_attach_odds_to_espn_event_matches_clippers_alias():
    schedule = [{
        'id': 'espn-1',
        'homeTeam': {'teamName': 'Los Angeles Clippers'},
        'awayTeam': {'teamName': 'Boston Celtics'},
    }]
    odds = [{
        'id': 'odds-1', 'home_team': 'LA Clippers', 'away_team': 'Boston Celtics',
        'bookmakers': [{'key': 'book', 'markets': []}],
    }]
    result = data_edge._attach_odds_markets(schedule, odds)
    assert result[0]['id'] == 'espn-1'
    assert result[0]['odds_api_event_id'] == 'odds-1'
    assert result[0]['odds_source'] == 'The Odds API'


def test_games_for_date_uses_odds_api_fallback_before_nba(monkeypatch):
    monkeypatch.setattr(data_edge, '_espn_games', lambda day: (_ for _ in ()).throw(data_edge.ProviderError('timeout', 'ESPN timeout')))
    monkeypatch.setattr(data_edge, 'odds_events_for_date', lambda day, key: [{
        'id': 'odds-9', 'home_team': 'Boston Celtics', 'away_team': 'New York Knicks',
        'commence_time': '2026-12-30T01:00:00Z', 'bookmakers': []
    }])
    monkeypatch.setattr(data_edge, 'get', lambda *a, **k: (_ for _ in ()).throw(AssertionError('NBA fallback should not be called')))
    rows = data_edge.games_for_date('2026-12-29', 'test-key')
    assert rows[0]['id'] == 'odds-9'
    assert rows[0]['homeTeam']['teamTricode'] == 'BOS'


def test_games_for_date_error_reports_all_providers(monkeypatch):
    monkeypatch.setattr(data_edge, '_espn_games', lambda day: (_ for _ in ()).throw(data_edge.ProviderError('timeout', 'ESPN timed out')))
    monkeypatch.setattr(data_edge, 'odds_events_for_date', lambda day, key: (_ for _ in ()).throw(data_edge.ProviderError('unauthorized', 'Bad key', 401)))
    monkeypatch.setattr(data_edge, 'get', lambda *a, **k: (_ for _ in ()).throw(data_edge.ProviderError('blocked', 'NBA blocked', 403)))
    with pytest.raises(data_edge.ProviderError) as err:
        data_edge.games_for_date('2026-12-29', 'bad-key')
    assert 'ESPN: timeout' in str(err.value)
    assert 'The Odds API: unauthorized' in str(err.value)
    assert 'NBA.com: blocked' in str(err.value)


def test_normalize_nba_game_preserves_odds_provider_event_id_and_markets():
    row = {
        'id': 'espn-1', 'gameTimeUTC': '2026-12-30T01:00:00Z',
        'homeTeam': {'teamName': 'Boston Celtics', 'teamTricode': 'BOS'},
        'awayTeam': {'teamName': 'New York Knicks', 'teamTricode': 'NYK'},
        'odds_api_event_id': 'odds-1', 'bookmakers': [{'key': 'book', 'markets': []}],
    }
    normalized = __import__('core').normalize_nba_game(row)
    assert normalized['id'] == 'espn-1'
    assert normalized['odds_api_event_id'] == 'odds-1'
    assert normalized['bookmakers'][0]['key'] == 'book'


def test_odds_schedule_used_when_espn_returns_valid_but_empty_slate(monkeypatch):
    monkeypatch.setattr(data_edge, '_espn_games', lambda day: [])
    monkeypatch.setattr(data_edge, 'odds_events_for_date', lambda day, key: [{
        'id': 'odds-empty-fallback', 'home_team': 'Boston Celtics', 'away_team': 'New York Knicks',
        'commence_time': '2026-12-30T01:00:00Z', 'bookmakers': []
    }])
    rows = data_edge.games_for_date('2026-12-29', 'test-key')
    assert len(rows) == 1
    assert rows[0]['id'] == 'odds-empty-fallback'
    assert rows[0]['schedule_source'] == 'The Odds API'


def test_normalize_nba_game_does_not_mistake_espn_id_for_odds_id():
    row = {
        'id': 'espn-only-1', 'gameTimeUTC': '2026-12-30T01:00:00Z',
        'homeTeam': {'teamName': 'Boston Celtics', 'teamTricode': 'BOS'},
        'awayTeam': {'teamName': 'New York Knicks', 'teamTricode': 'NYK'},
    }
    normalized = __import__('core').normalize_nba_game(row)
    assert normalized['id'] == 'espn-only-1'
    assert normalized['odds_api_event_id'] is None


@pytest.mark.parametrize("event", [None, "bad-event", {}, {"competitions": [None]},
                                    {"competitions": [{"competitors": [None]}]},
                                    {"competitions": [{"competitors": [
                                        {"homeAway": "home", "team": "bad"},
                                        {"homeAway": "away", "team": {}}
                                    ]}]}])
def test_malformed_espn_events_are_skipped(event):
    assert data_edge._normalize_espn_event(event) is None


def test_espn_event_with_malformed_optional_status_and_venue_is_safe():
    event = {"id": "safe1", "date": "2026-12-29T23:00:00Z",
             "competitions": [{"competitors": [
                 {"homeAway": "home", "team": {"abbreviation": "BOS", "displayName": "Boston Celtics"}},
                 {"homeAway": "away", "team": {"abbreviation": "NYK", "displayName": "New York Knicks"}}
             ], "status": "bad", "venue": "bad"}]}
    row = data_edge._normalize_espn_event(event)
    assert row and row["id"] == "safe1"
    assert row["gameStatusText"] == "Scheduled"
