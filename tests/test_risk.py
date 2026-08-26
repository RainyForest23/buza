from pathlib import Path
from buza.risk import evaluate
from buza.store import Store
from tests.test_kis import settings  # Settings 팩토리 재사용

def store(tmp_path):
    s = Store(tmp_path / "r.db"); s.init_db(); return s

def test_buy_sizes_by_budget(tmp_path):
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "BUY", "NVDA", 180.0, [])
    assert v.approved and v.side == "buy" and v.qty == 2  # floor(500/180)

def test_buy_rejected_if_already_held(tmp_path):
    pos = [{"ticker": "NVDA", "qty": 3, "avg_price": 100.0, "cur_price": 180.0, "pnl_pct": 80.0}]
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "BUY", "NVDA", 180.0, pos)
    assert not v.approved

def test_sell_full_position(tmp_path):
    pos = [{"ticker": "NVDA", "qty": 3, "avg_price": 100.0, "cur_price": 180.0, "pnl_pct": 80.0}]
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "SELL", "NVDA", 180.0, pos)
    assert v.approved and v.side == "sell" and v.qty == 3

def test_hold_rejected(tmp_path):
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "HOLD", "NVDA", 180.0, [])
    assert not v.approved

def test_kill_switch_blocks(tmp_path):
    st = store(tmp_path); st.set_kill_switch(True)
    v = evaluate(settings(tmp_path), st, "2026-08-26", "BUY", "NVDA", 180.0, [])
    assert not v.approved and "kill" in v.reason.lower()

def test_daily_order_cap(tmp_path):
    st = store(tmp_path)
    rid = st.start_run("2026-08-26")
    for i in range(6):  # max_orders_per_day=6
        st.record_order(rid, "AAPL", "buy", 1, 1.0, "paper", None, "submitted")
    v = evaluate(settings(tmp_path), st, "2026-08-26", "BUY", "NVDA", 180.0, [])
    assert not v.approved

def test_exposure_cap(tmp_path):
    pos = [{"ticker": "AAPL", "qty": 10, "avg_price": 150.0, "cur_price": 190.0, "pnl_pct": 26.7}]
    # 기존 노출 1900 + 신규 360 > 2000 → 거부
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "BUY", "NVDA", 180.0, pos)
    assert not v.approved

def test_sell_rejected_if_not_held(tmp_path):
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "SELL", "NVDA", 180.0, [])
    assert not v.approved

def test_nan_price_rejected(tmp_path):
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "BUY", "NVDA", float('nan'), [])
    assert not v.approved

def test_zero_price_rejected(tmp_path):
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "BUY", "NVDA", 0.0, [])
    assert not v.approved

def test_budget_below_one_share_rejected(tmp_path):
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "BUY", "NVDA", 9999.0, [])
    assert not v.approved

def test_sell_zero_price_rejected(tmp_path):
    pos = [{"ticker": "NVDA", "qty": 3, "avg_price": 100.0, "cur_price": 180.0, "pnl_pct": 80.0}]
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "SELL", "NVDA", 0.0, pos)
    assert not v.approved
