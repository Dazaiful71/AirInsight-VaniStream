"""Public-deployment behaviour: admin access behind a proxy, chat limits, bounded sessions, remote audio."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

import config
import ratelimit
import vector_store

PROXY = {"X-Forwarded-For": "8.8.4.4"}


@pytest.fixture
def client(corpus, monkeypatch):
    import chatbot_api
    monkeypatch.setattr(config, "LIVE_STREAM_URL", "")
    monkeypatch.setattr(chatbot_api, "_chat_limiter", ratelimit.RateLimiter(3, 5))
    with TestClient(chatbot_api.app) as c:
        yield c


# --- admin / control access -------------------------------------------------------------------------------

def test_proxied_request_is_not_treated_as_local(client, monkeypatch):
    """A reverse proxy connects from 127.0.0.1 but adds X-Forwarded-For: without a token, deny."""
    monkeypatch.setattr(config, "INGEST_ADMIN_TOKEN", "")
    assert client.post("/stream/check", json={}, headers=PROXY).status_code == 403
    assert client.post("/stream/start", json={"url": "https://evil.example/x.mp3"}, headers=PROXY).status_code == 403
    assert client.post("/ai/check", headers=PROXY).status_code == 403
    assert client.post("/stream/check", json={}).status_code == 200  # direct local client (development)


def test_admin_token_works_remotely(corpus, monkeypatch):
    import chatbot_api
    monkeypatch.setattr(config, "INGEST_ADMIN_TOKEN", "s3cret")
    monkeypatch.setattr(config, "LIVE_STREAM_URL", "")
    with TestClient(chatbot_api.app, client=("203.0.113.9", 5000)) as c:
        assert c.post("/stream/check", json={}).status_code == 401
        assert c.post("/stream/check", json={}, headers={"X-Admin-Token": "wrong"}).status_code == 401
        assert c.post("/stream/check", json={}, headers={"X-Admin-Token": "s3cret"}).status_code == 200
        assert c.post("/ingest/run", json={}, headers={"X-Admin-Token": "nope", **PROXY}).status_code == 401


# --- chat limits --------------------------------------------------------------------------------------------

def test_chat_rejects_empty_and_overlong_messages(client, monkeypatch):
    monkeypatch.setattr(config, "CHAT_MAX_CHARS", 50)
    assert client.post("/chat", json={"message": "   "}).status_code == 400
    r = client.post("/chat", json={"message": "x" * 51})
    assert r.status_code == 400 and "50 characters" in r.json()["error"]


def test_chat_is_rate_limited_per_client(client):
    for _ in range(3):
        assert client.post("/chat", json={"message": "cricket"}).status_code == 200
    r = client.post("/chat", json={"message": "cricket"})
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1
    assert "wait" in r.json()["error"]


def test_rate_limiter_windows_and_global_cap():
    rl = ratelimit.RateLimiter(per_minute=2, per_day=3, global_per_day=4)
    t = 1_000_000.0
    assert rl.check("a", t) is None and rl.check("a", t + 1) is None
    assert rl.check("a", t + 2) is not None          # per minute
    assert rl.check("a", t + 61) is None             # window moved on
    assert rl.check("a", t + 122) is not None        # per day (3 used)
    assert rl.check("b", t + 123) is None            # 4th overall
    assert rl.check("c", t + 124) is not None        # global cap
    assert rl.check("c", t + 86400 + 1) is None      # next day


def test_client_id_uses_proxy_address_only_when_trusted():
    assert ratelimit.client_id("10.0.0.2", "8.8.4.4", trust_proxy=False) == "10.0.0.2"
    assert ratelimit.client_id("10.0.0.2", "8.8.4.4", trust_proxy=True) == "8.8.4.4"
    # a spoofed left-most entry is ignored in favour of what the proxy appended
    assert ratelimit.client_id("10.0.0.2", "1.2.3.4, 8.8.4.4, 10.1.1.1", trust_proxy=True) == "8.8.4.4"
    assert ratelimit.client_id("10.0.0.2", "garbage", trust_proxy=True) == "10.0.0.2"


def test_sessions_expire_and_are_capped():
    s = ratelimit.SessionStore(ttl_seconds=100, max_sessions=2, max_turns=4)
    s.append("a", [{"role": "user", "content": str(i)} for i in range(6)], now=0)
    assert [t["content"] for t in s.get("a", now=1)] == ["2", "3", "4", "5"]
    s.append("b", [{"role": "user", "content": "b"}], now=2)
    s.append("c", [{"role": "user", "content": "c"}], now=3)
    assert s.get("a", now=4) == [] and len(s) == 2      # oldest evicted by the cap
    assert s.get("c", now=200) == []                     # idle timeout


# --- audio fallback -----------------------------------------------------------------------------------------

def _set_audio_url(source_file, url):
    con = sqlite3.connect(vector_store.SQLITE_DB_PATH)
    with con:
        con.execute("INSERT OR REPLACE INTO broadcasts (source_file, title, audio_url) VALUES (?, ?, ?)",
                    (source_file, "Evening News", url))
    con.close()
    vector_store._remote_audio_cache["t"] = 0.0


def test_audio_redirects_to_publisher_when_not_stored(client, corpus):
    _set_audio_url("text/y/Eve.txt", "https://newsonair.gov.in/wp-content/uploads/2026/10/eve.mp3")
    r = client.get(f"/audio/{corpus['ids'][0]}", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"].endswith("/eve.mp3")
    assert vector_store.audio_available("text/y/Eve.txt")


def test_audio_fallback_can_be_disabled(client, corpus, monkeypatch):
    _set_audio_url("text/y/Eve.txt", "https://newsonair.gov.in/x.mp3")
    monkeypatch.setattr(config, "AUDIO_REMOTE_FALLBACK", False)
    assert client.get(f"/audio/{corpus['ids'][0]}", follow_redirects=False).status_code == 404
    assert not vector_store.audio_available("text/y/Eve.txt")


def test_health_reports_public_mode(client, monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_MODE", True)
    assert client.get("/health").json()["public_mode"] is True
