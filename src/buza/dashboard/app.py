import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from buza.config import Settings
from buza.quotes import candles
from buza.store import Store

STATIC = Path(__file__).parent / "static"


class KillBody(BaseModel):
    on: bool


def create_app(settings: Settings, store: Store) -> FastAPI:
    app = FastAPI(title="buza")

    @app.get("/api/status")
    def status():
        # 탭 목록: 분석 종목 + 실제 매매 종목(레버리지 ETF 등) — 마커는 매매 종목 차트에 찍힘
        tabs = list(settings.tickers)
        for t in settings.trade_map.values():
            if t not in tabs:
                tabs.append(t)
        return {"mode": settings.mode, "kill_switch": store.get_kill_switch(),
                "tickers": tabs}

    # yfinance 호출이 수 초 걸리므로 60초 TTL 캐시 (탭 전환·자동 갱신 시 즉시 응답)
    candle_cache: dict[tuple[str, str], tuple[float, list]] = {}

    @app.get("/api/candles/{ticker}")
    def candles_api(ticker: str, interval: str = "1d"):
        key = (ticker, interval)
        cached = candle_cache.get(key)
        if cached and time.monotonic() - cached[0] < 60:
            data = cached[1]
        else:
            data = candles(ticker, interval)
            if data:  # 실패([])는 캐시하지 않음
                candle_cache[key] = (time.monotonic(), data)
        with store._conn() as c:
            rows = c.execute(
                "SELECT r.run_date AS time, o.side, o.price FROM orders o "
                "JOIN runs r ON o.run_id = r.id WHERE o.ticker = ?", (ticker,)).fetchall()
        return {"candles": data, "interval": interval,
                "orders": [dict(r) for r in rows]}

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
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
