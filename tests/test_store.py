from buza.store import Store

def make_store(tmp_path):
    s = Store(tmp_path / "t.db")
    s.init_db()
    return s

def test_run_idempotent(tmp_path):
    s = make_store(tmp_path)
    a = s.start_run("2026-08-26")
    b = s.start_run("2026-08-26")
    assert a == b

def test_decision_and_messages(tmp_path):
    s = make_store(tmp_path)
    rid = s.start_run("2026-08-26")
    did = s.record_decision(rid, "NVDA", "BUY", "근거 요약")
    s.record_agent_message(did, 0, "bull_researcher", "researcher", "강세 논거")
    s.record_agent_message(did, 1, "bear_researcher", "researcher", "약세 논거")
    msgs = s.messages_for(did)
    assert [m["speaker"] for m in msgs] == ["bull_researcher", "bear_researcher"]
    assert s.decisions_recent()[0]["action"] == "BUY"

def test_orders_on_date(tmp_path):
    s = make_store(tmp_path)
    rid = s.start_run("2026-08-26")
    s.record_order(rid, "NVDA", "buy", 3, 100.0, "paper", "12345", "submitted")
    assert len(s.orders_on("2026-08-26")) == 1
    assert s.orders_on("2026-08-27") == []

def test_kill_switch_default_off(tmp_path):
    s = make_store(tmp_path)
    assert s.get_kill_switch() is False
    s.set_kill_switch(True)
    assert s.get_kill_switch() is True

def test_lessons(tmp_path):
    s = make_store(tmp_path)
    s.add_lesson("NVDA", "상황", "교훈A", -3.2, None)
    s.add_lesson("NVDA", "상황", "교훈B", 5.0, None)
    got = s.lessons_for("NVDA", limit=1)
    assert got[0]["lesson"] == "교훈B"
