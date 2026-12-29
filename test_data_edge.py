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
    sys.modules["streamlit"] = types.SimpleNamespace(cache_data=_cache_data, session_state={})

import data_edge


class FakeResponse:
    def __init__(self, status=200, payload=None):
        self.status_code = status
        self.ok = 200 <= status < 300
        self._payload = payload or {"data": [], "meta": {}}
        self.headers = {}

    def json(self):
        return self._payload


def test_bdl_get_success_uses_authorization_header(monkeypatch):
    seen = {}
    monkeypatch.setattr(data_edge, "_api_key", lambda: "abc123")
    def fake_get(url, **kwargs):
        seen.update(kwargs)
        return FakeResponse(payload={"data": [{"id": 1}]})
    monkeypatch.setattr(data_edge._SESSION, "get", fake_get)
    assert data_edge.get("teams")["data"][0]["id"] == 1
    assert seen["headers"]["Authorization"] == "abc123"
    assert seen["timeout"] == (5, 25)


def test_bdl_401_is_classified_without_leaking_key(monkeypatch):
    monkeypatch.setattr(data_edge, "_api_key", lambda: "do-not-leak")
    monkeypatch.setattr(data_edge._SESSION, "get", lambda *a, **k: FakeResponse(status=401))
    with pytest.raises(data_edge.ProviderError) as err:
        data_edge.get("players/active")
    assert err.value.status_code == 401
    assert err.value.category == "unauthorized_or_tier"
    assert "do-not-leak" not in str(err.value)


def test_pagination_follows_cursor_and_deduplicates(monkeypatch):
    payloads = [
        {"data": [{"id": 1}, {"id": 2}], "meta": {"next_cursor": 2}},
        {"data": [{"id": 2}, {"id": 3}], "meta": {}},
    ]
    calls = []
    def fake_get(path, **params):
        calls.append(params)
        return payloads.pop(0)
    monkeypatch.setattr(data_edge, "get", fake_get)
    rows = data_edge.pages("players")
    assert [r["id"] for r in rows] == [1, 2, 3]
    assert calls[1]["cursor"] == 2


def test_roster_falls_back_to_free_players_directory(monkeypatch):
    calls = []
    def fake_pages(path, **params):
        calls.append(path)
        if path == "players/active":
            raise data_edge.ProviderError("unauthorized_or_tier", "401", 401)
        return [
            {"id": 11, "team": {"id": 1}},
            {"id": 12, "team": {"id": 2}},
            {"id": 13, "team": {"id": 3}},
        ]
    monkeypatch.setattr(data_edge, "pages", fake_pages)
    data_edge.roster.clear()
    rows = data_edge.roster((1, 2))
    assert calls == ["players/active", "players"]
    assert {p["id"] for p in rows} == {11, 12}

@pytest.mark.parametrize(
    "status,category",
    [(403, "forbidden"), (404, "not_found"), (429, "rate_limited"), (503, "provider_outage")],
)
def test_bdl_http_status_categories(monkeypatch, status, category):
    monkeypatch.setattr(data_edge, "_api_key", lambda: "safe-test-key")
    monkeypatch.setattr(data_edge._SESSION, "get", lambda *a, **k: FakeResponse(status=status))
    with pytest.raises(data_edge.ProviderError) as err:
        data_edge.get("players")
    assert err.value.category == category


def test_bdl_invalid_response_schema(monkeypatch):
    monkeypatch.setattr(data_edge, "_api_key", lambda: "safe-test-key")
    monkeypatch.setattr(data_edge._SESSION, "get", lambda *a, **k: FakeResponse(payload={"unexpected": True}))
    with pytest.raises(data_edge.ProviderError) as err:
        data_edge.get("players")
    assert err.value.category == "invalid_schema"


def test_bdl_empty_data_is_valid(monkeypatch):
    monkeypatch.setattr(data_edge, "_api_key", lambda: "safe-test-key")
    monkeypatch.setattr(data_edge._SESSION, "get", lambda *a, **k: FakeResponse(payload={"data": [], "meta": {}}))
    assert data_edge.get("players")["data"] == []


def test_bdl_timeout_is_safe(monkeypatch):
    import requests
    monkeypatch.setattr(data_edge, "_api_key", lambda: "safe-test-key")
    def timeout(*args, **kwargs):
        raise requests.Timeout("private transport detail")
    monkeypatch.setattr(data_edge._SESSION, "get", timeout)
    with pytest.raises(data_edge.ProviderError) as err:
        data_edge.get("stats")
    assert err.value.category == "timeout"
    assert "private transport detail" not in str(err.value)
