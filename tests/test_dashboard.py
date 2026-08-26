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
