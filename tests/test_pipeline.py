import dataclasses

from buza.engine import Decision
from buza.broker.kis import OrderResult
from buza.pipeline import run_daily
from buza.store import Store
from tests.test_kis import settings

class FakeBroker:
    def __init__(self):
        self.orders = []
    def balance(self):
        return []
    def place_order(self, side, ticker, exchange, qty, price):
        self.orders.append((side, ticker, qty, price))
        return OrderResult(ok=True, odno="0001", msg="OK")

def test_buy_flow_places_order(tmp_path):
    st = Store(tmp_path / "p.db"); st.init_db()
    b = FakeBroker()
    res = run_daily(settings(tmp_path), st, b,
                    decide_fn=lambda s, t, d: Decision("BUY", "근거", [(0, "trader", "trader", "가자")]),
                    price_fn=lambda t: 180.0, today="2026-08-26")
    assert res[0]["approved"] is True
    assert b.orders == [("buy", "NVDA", 2, 180.0)]
    assert len(st.orders_on("2026-08-26")) == 1
    assert st.decisions_recent()[0]["action"] == "BUY"

def test_hold_flow_no_order(tmp_path):
    st = Store(tmp_path / "p.db"); st.init_db()
    b = FakeBroker()
    res = run_daily(settings(tmp_path), st, b,
                    decide_fn=lambda s, t, d: Decision("HOLD", "관망", []),
                    price_fn=lambda t: 180.0, today="2026-08-26")
    assert res[0]["approved"] is False and b.orders == []

def test_rerun_same_day_no_duplicate_buy(tmp_path):
    st = Store(tmp_path / "p.db"); st.init_db()
    b = FakeBroker()
    kwargs = dict(decide_fn=lambda s, t, d: Decision("BUY", "근거", []),
                  price_fn=lambda t: 180.0, today="2026-08-26")
    run_daily(settings(tmp_path), st, b, **kwargs)
    run_daily(settings(tmp_path), st, b, **kwargs)  # 재실행
    # 같은 날 같은 종목 매수 주문은 1건만
    assert len([o for o in b.orders if o[0] == "buy"]) == 1

def test_engine_error_never_orders(tmp_path):
    st = Store(tmp_path / "p.db"); st.init_db()
    b = FakeBroker()
    def boom(s, t, d):
        raise RuntimeError("engine crash")
    res = run_daily(settings(tmp_path), st, b, decide_fn=boom,
                    price_fn=lambda t: 180.0, today="2026-08-26")
    assert b.orders == [] and res[0]["approved"] is False


class RaisingPlaceOrderBroker:
    def balance(self):
        return []
    def place_order(self, side, ticker, exchange, qty, price):
        raise RuntimeError("broker exploded")

def test_broker_raising_never_crashes(tmp_path):
    st = Store(tmp_path / "p.db"); st.init_db()
    b = RaisingPlaceOrderBroker()
    res = run_daily(settings(tmp_path), st, b,
                    decide_fn=lambda s, t, d: Decision("BUY", "근거", []),
                    price_fn=lambda t: 180.0, today="2026-08-26")
    assert res[0]["order_status"].startswith("failed:")


class RaisingBalanceBroker:
    def __init__(self):
        self.orders = []
    def balance(self):
        raise RuntimeError("balance unavailable")
    def place_order(self, side, ticker, exchange, qty, price):
        self.orders.append((side, ticker, qty, price))
        return OrderResult(ok=True, odno="0001", msg="OK")

def test_balance_failure_blocks_all_trading(tmp_path):
    st = Store(tmp_path / "p.db"); st.init_db()
    b = RaisingBalanceBroker()
    res = run_daily(settings(tmp_path), st, b,
                    decide_fn=lambda s, t, d: Decision("BUY", "근거", []),
                    price_fn=lambda t: 180.0, today="2026-08-26")
    assert all(r["approved"] is False and r["order_status"] == "잔고 조회 실패" for r in res)
    assert b.orders == []


def test_exposure_cap_enforced_across_tickers(tmp_path):
    st = Store(tmp_path / "p.db"); st.init_db()
    b = FakeBroker()
    s = dataclasses.replace(settings(tmp_path), tickers=["NVDA", "AAPL", "TSLA"],
                             max_total_exposure_usd=1000.0)
    res = run_daily(s, st, b,
                    decide_fn=lambda s, t, d: Decision("BUY", "근거", []),
                    price_fn=lambda t: 400.0, today="2026-08-26")
    # 400 + 400 = 800 (승인), 800 + 400 = 1200 > 1000 (거부) — 당일 제출 매수가 노출에 반영되어야 함
    assert len([o for o in b.orders if o[0] == "buy"]) == 2
    assert res[2]["approved"] is False


def test_trade_map_routes_orders_to_leveraged_ticker(tmp_path):
    import dataclasses
    st = Store(tmp_path / "p.db"); st.init_db()
    b = FakeBroker()
    s = dataclasses.replace(settings(tmp_path), tickers=["NVDA", "JOBY"],
                            trade_map={"NVDA": "NVDL"}, exchanges={"JOBY": "NYSE"})
    captured = []
    class ExchBroker(FakeBroker):
        def place_order(self, side, ticker, exchange, qty, price):
            captured.append((ticker, exchange))
            return super().place_order(side, ticker, exchange, qty, price)
    b = ExchBroker()
    prices = {"NVDL": 32.0, "JOBY": 7.0}
    res = run_daily(s, st, b,
                    decide_fn=lambda s_, t, d: Decision("BUY", "근거", []),
                    price_fn=lambda t: prices[t], today="2026-08-27")
    # 분석은 NVDA/JOBY, 주문은 NVDL(NASD)/JOBY(NYSE)
    assert captured == [("NVDL", "NASD"), ("JOBY", "NYSE")]
    assert res[0]["ticker"] == "NVDA" and res[0]["trade_ticker"] == "NVDL"
    tickers_in_db = {o["ticker"] for o in st.orders_on("2026-08-27")}
    assert tickers_in_db == {"NVDL", "JOBY"}


def test_run_daily_records_equity_snapshot(tmp_path):
    st = Store(tmp_path / "p.db"); st.init_db()
    b = FakeBroker()
    run_daily(settings(tmp_path), st, b,
              decide_fn=lambda s, t, d: Decision("BUY", "근거", []),
              price_fn=lambda t: 180.0, today="2026-08-27")
    snaps = st.snapshots()
    assert len(snaps) == 1 and snaps[0]["run_date"] == "2026-08-27"
