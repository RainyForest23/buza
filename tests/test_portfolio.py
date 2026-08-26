from buza.portfolio import equity_from_journal, positions_from_journal
from buza.store import Store
from tests.test_kis import settings


def seeded(tmp_path):
    st = Store(tmp_path / "pf.db"); st.init_db()
    rid = st.start_run("2026-08-27")
    st.record_order(rid, "NVDL", "buy", 8, 32.0, "dry", "SIM1", "submitted")
    st.record_order(rid, "TSLL", "buy", 10, 8.8, "dry", "SIM2", "submitted")
    st.record_order(rid, "TSLL", "sell", 10, 9.0, "dry", "SIM3", "submitted")
    st.record_order(rid, "JOBY", "buy", 5, 7.0, "dry", None, "failed: boom")  # 제외돼야 함
    return st


def test_positions_exclude_failed_and_sold(tmp_path):
    st = seeded(tmp_path)
    pos = positions_from_journal(st, price_fn=lambda t: 40.0, modes=("dry",))
    assert pos == [{"ticker": "NVDL", "qty": 8, "avg_price": 32.0,
                    "cur_price": 40.0, "pnl_pct": 25.0}]


def test_equity_cash_and_market_value(tmp_path):
    st = seeded(tmp_path)
    s = settings(tmp_path)  # max_total_exposure_usd=2000
    eq = equity_from_journal(st, s, price_fn=lambda t: 40.0, modes=("dry",))
    # 현금 = 2000 - 256(NVDL) - 88(TSLL매수) + 90(TSLL매도) = 1746
    assert eq["cash"] == 1746.0
    assert eq["market_value"] == 320.0  # NVDL 8주 × 40
    assert eq["total_value"] == 2066.0
