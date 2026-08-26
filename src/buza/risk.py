import math
from dataclasses import dataclass

from buza.config import Settings
from buza.store import Store


@dataclass
class RiskVerdict:
    approved: bool
    side: str | None
    qty: int
    reason: str


def evaluate(settings: Settings, store: Store, run_date: str, decision_action: str,
             ticker: str, price: float, positions: list[dict]) -> RiskVerdict:
    action = (decision_action or "").strip().upper()
    if store.get_kill_switch():
        return RiskVerdict(False, None, 0, "kill switch ON")
    if len(store.orders_on(run_date)) >= settings.max_orders_per_day:
        return RiskVerdict(False, None, 0, "일일 주문 한도 초과")
    held = next((p for p in positions if p["ticker"] == ticker), None)

    if action == "BUY":
        if held:
            return RiskVerdict(False, None, 0, "이미 보유 중 — 추가매수 안 함")
        if price <= 0 or not math.isfinite(price):
            return RiskVerdict(False, None, 0, "가격 정보 없음")
        qty = int(settings.per_ticker_budget_usd // price)
        if qty < 1:
            return RiskVerdict(False, None, 0, "예산으로 1주도 매수 불가")
        exposure = sum(p["qty"] * p["cur_price"] for p in positions)
        exposure += sum(o["qty"] * o["price"] for o in store.orders_on(run_date) if o["side"] == "buy")
        if exposure + qty * price > settings.max_total_exposure_usd:
            return RiskVerdict(False, None, 0, "총 노출 한도 초과")
        return RiskVerdict(True, "buy", qty, "매수 승인")

    if action == "SELL":
        if not held:
            return RiskVerdict(False, None, 0, "미보유 종목 매도 불가")
        if price <= 0 or not math.isfinite(price):
            return RiskVerdict(False, None, 0, "가격 정보 없음 — 매도 보류")
        return RiskVerdict(True, "sell", held["qty"], "전량 매도 승인")

    return RiskVerdict(False, None, 0, f"거래 없음 (action={action or 'N/A'})")
