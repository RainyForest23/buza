"""주문 저널 기반 포지션·자산 계산.

SimBroker(드라이런 잔고)와 대시보드 포트폴리오 패널이 같은 집계를 공유한다.
매도는 전량 청산 정책(risk.py)을 전제로 원가를 0으로 리셋한다.
"""

from buza.config import Settings
from buza.store import Store

DEFAULT_MODES = ("dry", "paper", "real")


def positions_from_journal(store: Store, price_fn, modes=DEFAULT_MODES) -> list[dict]:
    qty: dict[str, int] = {}
    cost: dict[str, float] = {}
    for o in store.submitted_orders(modes):
        t = o["ticker"]
        if o["side"] == "buy":
            qty[t] = qty.get(t, 0) + o["qty"]
            cost[t] = cost.get(t, 0.0) + o["qty"] * o["price"]
        else:
            qty[t] = qty.get(t, 0) - o["qty"]
            cost[t] = 0.0
    out = []
    for t, q in qty.items():
        if q <= 0:
            continue
        avg = cost.get(t, 0.0) / q
        cur = price_fn(t)
        pnl = round((cur - avg) / avg * 100, 2) if avg > 0 else 0.0
        out.append({"ticker": t, "qty": q, "avg_price": round(avg, 2),
                    "cur_price": cur, "pnl_pct": pnl})
    return out


def equity_from_journal(store: Store, settings: Settings, price_fn,
                        modes=DEFAULT_MODES) -> dict:
    """현금 = 초기자본(max_total_exposure_usd) − Σ매수 + Σ매도, 총자산 = 현금 + 평가액."""
    cash = settings.max_total_exposure_usd
    for o in store.submitted_orders(modes):
        amount = o["qty"] * o["price"]
        cash += amount if o["side"] == "sell" else -amount
    positions = positions_from_journal(store, price_fn, modes)
    market_value = sum(p["qty"] * p["cur_price"] for p in positions)
    return {
        "cash": round(cash, 2),
        "market_value": round(market_value, 2),
        "total_value": round(cash + market_value, 2),
        "exposure": round(market_value, 2),
        "positions": positions,
    }
