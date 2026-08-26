import logging
import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from buza.config import Settings
from buza.portfolio import equity_from_journal
from buza.quotes import candles
from buza.store import Store

STATIC = Path(__file__).parent / "static"
logger = logging.getLogger("buza.dashboard")


class KillBody(BaseModel):
    on: bool


def _looks_like_real_kis_key(key: str) -> bool:
    return len(key) > 20  # 실제 KIS 앱키는 30자 이상, 플레이스홀더("pending" 등)와 구분


def create_app(settings: Settings, store: Store) -> FastAPI:
    app = FastAPI(title="buza")

    all_tabs = list(settings.tickers)
    for t in settings.trade_map.values():
        if t not in all_tabs:
            all_tabs.append(t)
    # 레버리지 ETF → 원종목 (워치리스트에 원종목 판단을 표시하기 위한 역매핑)
    reverse_map = {v: k for k, v in settings.trade_map.items()}

    # yfinance 호출이 수 초 걸리므로 60초 TTL 캐시
    _cache: dict = {}

    def cached(key, ttl, fn):
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < ttl:
            return hit[1]
        value = fn()
        if value:
            _cache[key] = (time.monotonic(), value)
        return value

    def cached_candles(ticker: str, interval: str) -> list[dict]:
        return cached(("candles", ticker, interval), 60, lambda: candles(ticker, interval))

    def journal_price(ticker: str) -> float:
        data = cached_candles(ticker, "1d")
        return float(data[-1]["close"]) if data else 0.0

    @app.get("/api/status")
    def status():
        return {"mode": settings.mode, "kill_switch": store.get_kill_switch(),
                "tickers": all_tabs}

    @app.get("/api/candles/{ticker}")
    def candles_api(ticker: str, interval: str = "1d"):
        return {"candles": cached_candles(ticker, interval), "interval": interval,
                "orders": store.orders_for_ticker(ticker)}

    @app.get("/api/watchlist")
    def watchlist():
        actions = store.latest_decisions_by_ticker()
        rows = []
        for t in all_tabs:
            data = cached_candles(t, "1d")
            if len(data) >= 2:
                price, prev = data[-1]["close"], data[-2]["close"]
                change = round((price - prev) / prev * 100, 2) if prev else None
            elif data:
                price, change = data[-1]["close"], None
            else:
                price, change = None, None
            rows.append({"ticker": t, "price": price, "change_pct": change,
                         "action": actions.get(reverse_map.get(t, t)),
                         "underlying": reverse_map.get(t)})
        return rows

    @app.get("/api/portfolio")
    def portfolio():
        def compute():
            if settings.mode != "dry" and _looks_like_real_kis_key(settings.kis_app_key):
                try:
                    from buza.broker.kis import KisClient
                    positions = KisClient(settings).balance()
                    market_value = sum(p["qty"] * p["cur_price"] for p in positions)
                    return {"positions": positions, "market_value": round(market_value, 2),
                            "total_value": None, "cash": None,
                            "exposure": round(market_value, 2), "source": "kis"}
                except Exception as e:
                    logger.warning("KIS 잔고 조회 실패 — 저널 집계로 폴백: %s", e)
            eq = equity_from_journal(store, settings, journal_price)
            eq["source"] = "journal"
            return eq
        result = cached(("portfolio",), 30, compute)
        result["cap"] = settings.max_total_exposure_usd
        return result

    @app.get("/api/equity")
    def equity():
        return store.snapshots()

    @app.get("/api/decisions")
    def decisions():
        return store.decisions_recent(50)

    @app.get("/api/decisions/{decision_id}/messages")
    def messages(decision_id: int):
        return store.messages_for(decision_id)

    @app.post("/api/kill")
    def kill(body: KillBody):
        store.set_kill_switch(body.on)
        return {"kill_switch": store.get_kill_switch()}

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
