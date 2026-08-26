import datetime
import logging

from buza.config import Settings
from buza.engine import Decision, decide
from buza.quotes import last_price
from buza.risk import evaluate
from buza.store import Store

logger = logging.getLogger("buza.pipeline")


def run_daily(settings: Settings, store: Store, broker,
              decide_fn=decide, price_fn=last_price, today: str | None = None) -> list[dict]:
    run_date = today or datetime.date.today().isoformat()
    run_id = store.start_run(run_date)
    already = {(o["ticker"], o["side"]) for o in store.orders_on(run_date)}
    try:
        positions = broker.balance()
    except Exception as e:
        logger.error("잔고 조회 실패 — 전 종목 거래 중단: %s", e)
        positions, balance_ok = [], False
    else:
        balance_ok = True

    results = []
    for ticker in settings.tickers:
        try:
            decision = decide_fn(settings, ticker, run_date)
        except Exception as e:
            decision = Decision("HOLD", f"engine error: {e}", [])
        did = store.record_decision(run_id, ticker, decision.action, decision.rationale)
        for seq, speaker, role, content in decision.messages:
            store.record_agent_message(did, seq, speaker, role, content)

        # 분석은 원종목(ticker), 주문·포지션·한도는 매매 종목(trade_ticker) 기준
        trade_ticker = settings.trade_map.get(ticker, ticker)
        exchange = settings.exchanges.get(trade_ticker, "NASD")
        price = price_fn(trade_ticker)
        if not balance_ok:
            results.append({"ticker": ticker, "action": decision.action,
                            "approved": False, "order_status": "잔고 조회 실패"})
            continue
        verdict = evaluate(settings, store, run_date, decision.action, trade_ticker, price, positions)
        if verdict.approved and (trade_ticker, verdict.side) in already:
            verdict.approved = False
            verdict.reason = "당일 동일 주문 이미 존재 (중복 방지)"

        status = verdict.reason
        if verdict.approved:
            try:
                result = broker.place_order(verdict.side, trade_ticker, exchange, verdict.qty, price)
            except Exception as e:
                logger.error("주문 실행 실패 (%s %s): %s", verdict.side, trade_ticker, e)
                status = f"failed: {e}"
                store.record_order(run_id, trade_ticker, verdict.side, verdict.qty, price,
                                   settings.mode, None, status)
            else:
                status = "submitted" if result.ok else f"failed: {result.msg}"
                store.record_order(run_id, trade_ticker, verdict.side, verdict.qty, price,
                                   settings.mode, result.odno, status)
            already.add((trade_ticker, verdict.side))
        results.append({"ticker": ticker, "trade_ticker": trade_ticker, "action": decision.action,
                        "approved": verdict.approved, "order_status": status})
        logger.info("%s(%s): %s → %s", ticker, trade_ticker, decision.action, status)

    try:  # 수익률 커브용 당일 자산 스냅샷 — 실패해도 run 결과에는 영향 없음
        from buza.portfolio import equity_from_journal
        equity = equity_from_journal(store, settings, price_fn)
        store.add_snapshot(run_date, equity["total_value"])
    except Exception as e:
        logger.warning("자산 스냅샷 기록 실패: %s", e)
    return results
