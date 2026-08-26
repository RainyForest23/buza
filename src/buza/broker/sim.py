"""KIS 없이 도는 내장 시뮬레이션 브로커.

포지션은 저널의 mode='dry' 주문 누적으로 계산한다(portfolio 모듈 공용 집계).
지정가 주문은 즉시 체결로 간주.
"""

from buza.broker.kis import OrderResult
from buza.portfolio import positions_from_journal


class SimBroker:
    def __init__(self, store, price_fn):
        self.store = store
        self.price_fn = price_fn
        self._seq = 0

    def balance(self) -> list[dict]:
        return positions_from_journal(self.store, self.price_fn, modes=("dry",))

    def place_order(self, side, ticker, exchange, qty, price) -> OrderResult:
        self._seq += 1
        return OrderResult(ok=True, odno=f"SIM{self._seq:04d}", msg="simulated")
