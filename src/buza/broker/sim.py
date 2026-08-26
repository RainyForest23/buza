"""KIS 없이 도는 내장 시뮬레이션 브로커.

포지션은 저널의 mode='dry' 주문 누적으로 계산한다. 지정가 주문은 즉시 체결로 간주.
"""

from buza.broker.kis import OrderResult


class SimBroker:
    def __init__(self, store, price_fn):
        self.store = store
        self.price_fn = price_fn
        self._seq = 0

    def balance(self) -> list[dict]:
        with self.store._conn() as c:
            rows = c.execute(
                "SELECT ticker, side, qty, price FROM orders "
                "WHERE mode = 'dry' AND status = 'submitted' ORDER BY id"
            ).fetchall()
        qty: dict[str, int] = {}
        cost: dict[str, float] = {}
        for r in rows:
            t = r["ticker"]
            if r["side"] == "buy":
                qty[t] = qty.get(t, 0) + r["qty"]
                cost[t] = cost.get(t, 0.0) + r["qty"] * r["price"]
            else:  # 리스크 정책상 매도는 전량 청산
                qty[t] = qty.get(t, 0) - r["qty"]
                cost[t] = 0.0
        out = []
        for t, q in qty.items():
            if q <= 0:
                continue
            avg = cost.get(t, 0.0) / q
            cur = self.price_fn(t)
            pnl = round((cur - avg) / avg * 100, 2) if avg > 0 else 0.0
            out.append({"ticker": t, "qty": q, "avg_price": round(avg, 2),
                        "cur_price": cur, "pnl_pct": pnl})
        return out

    def place_order(self, side, ticker, exchange, qty, price) -> OrderResult:
        self._seq += 1
        return OrderResult(ok=True, odno=f"SIM{self._seq:04d}", msg="simulated")
