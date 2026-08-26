from fastapi.testclient import TestClient
from buza.dashboard.app import create_app
from buza.store import Store
from tests.test_kis import settings

def client(tmp_path):
    st = Store(tmp_path / "d.db"); st.init_db()
    return TestClient(create_app(settings(tmp_path), st)), st

def test_status(tmp_path):
    c, _ = client(tmp_path)
    body = c.get("/api/status").json()
    assert body["mode"] == "paper" and body["kill_switch"] is False

def test_kill_toggle(tmp_path):
    c, st = client(tmp_path)
    c.post("/api/kill", json={"on": True})
    assert st.get_kill_switch() is True
    assert c.get("/api/status").json()["kill_switch"] is True

def test_decisions_and_messages(tmp_path):
    c, st = client(tmp_path)
    rid = st.start_run("2026-08-26")
    did = st.record_decision(rid, "NVDA", "BUY", "근거")
    st.record_agent_message(did, 0, "trader", "trader", "발언")
    assert c.get("/api/decisions").json()[0]["ticker"] == "NVDA"
    assert c.get(f"/api/decisions/{did}/messages").json()[0]["speaker"] == "trader"

def test_index_served(tmp_path):
    c, _ = client(tmp_path)
    r = c.get("/")
    assert r.status_code == 200 and "buza" in r.text


def test_watchlist_and_portfolio_and_equity(tmp_path, monkeypatch):
    import dataclasses
    from buza.dashboard import app as app_mod
    from buza.store import Store as S
    monkeypatch.setattr(app_mod, "candles", lambda t, iv="1d": [
        {"time": "2026-08-26", "open": 1, "high": 1, "low": 1, "close": 100.0, "volume": 1},
        {"time": "2026-08-27", "open": 1, "high": 1, "low": 1, "close": 110.0, "volume": 1},
    ])
    st = S(tmp_path / "w.db"); st.init_db()
    rid = st.start_run("2026-08-27")
    st.record_decision(rid, "NVDA", "BUY", "r")
    st.record_order(rid, "NVDL", "buy", 2, 100.0, "dry", "SIM1", "submitted")
    s = dataclasses.replace(settings(tmp_path), tickers=["NVDA"], trade_map={"NVDA": "NVDL"})
    c = TestClient(create_app(s, st))

    wl = c.get("/api/watchlist").json()
    assert [r["ticker"] for r in wl] == ["NVDA", "NVDL"]
    assert wl[0]["change_pct"] == 10.0
    assert wl[1]["action"] == "BUY" and wl[1]["underlying"] == "NVDA"  # ETF 행에 원종목 판단

    pf = c.get("/api/portfolio").json()
    assert pf["source"] == "journal"  # 플레이스홀더 키 → 저널 집계
    assert pf["positions"][0]["ticker"] == "NVDL"
    assert pf["exposure"] == 220.0  # 2주 × 110

    st.add_snapshot("2026-08-27", 2020.0)
    eq = c.get("/api/equity").json()
    assert eq == [{"run_date": "2026-08-27", "total_value": 2020.0}]
