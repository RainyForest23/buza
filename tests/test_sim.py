import dataclasses

from buza.broker.sim import SimBroker
from buza.engine import Decision
from buza.pipeline import run_daily
from buza.store import Store
from tests.test_kis import settings


def make(tmp_path):
    st = Store(tmp_path / "sim.db")
    st.init_db()
    return st, SimBroker(st, price_fn=lambda t: 100.0)


def test_place_order_always_ok(tmp_path):
    _, b = make(tmp_path)
    r = b.place_order("buy", "NVDA", "NASD", 2, 100.0)
    assert r.ok and r.odno.startswith("SIM")


def test_balance_from_recorded_dry_orders(tmp_path):
    st, b = make(tmp_path)
    rid = st.start_run("2026-08-26")
    st.record_order(rid, "NVDA", "buy", 3, 90.0, "dry", "SIM0001", "submitted")
    pos = b.balance()
    assert pos == [{"ticker": "NVDA", "qty": 3, "avg_price": 90.0, "cur_price": 100.0, "pnl_pct": 11.11}]


def test_balance_ignores_failed_and_sold(tmp_path):
    st, b = make(tmp_path)
    rid = st.start_run("2026-08-26")
    st.record_order(rid, "NVDA", "buy", 3, 90.0, "dry", "SIM0001", "submitted")
    st.record_order(rid, "NVDA", "sell", 3, 95.0, "dry", "SIM0002", "submitted")
    st.record_order(rid, "AAPL", "buy", 1, 90.0, "dry", None, "failed: boom")
    assert b.balance() == []


def test_dry_run_pipeline_end_to_end(tmp_path):
    st = Store(tmp_path / "sim.db")
    st.init_db()
    s = dataclasses.replace(settings(tmp_path), mode="dry")
    b = SimBroker(st, price_fn=lambda t: 100.0)
    res = run_daily(s, st, b,
                    decide_fn=lambda s_, t, d: Decision("BUY", "근거", []),
                    price_fn=lambda t: 100.0, today="2026-08-26")
    assert res[0]["approved"] is True
    # 다음 날 잔고에 반영되어 추가매수 거부
    res2 = run_daily(s, st, b,
                     decide_fn=lambda s_, t, d: Decision("BUY", "근거", []),
                     price_fn=lambda t: 100.0, today="2026-08-27")
    assert res2[0]["approved"] is False and "보유" in res2[0]["order_status"]
