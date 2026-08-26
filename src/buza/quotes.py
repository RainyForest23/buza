import yfinance as yf


def last_price(ticker: str) -> float:
    try:
        hist = yf.Ticker(ticker).history(period="5d")
        if hist.empty:
            return 0.0
        return float(hist["Close"].iloc[-1])
    except Exception:
        return 0.0


# yfinance 무료 데이터 한계에 맞춘 봉주기별 조회 범위 (1분봉은 최근 7일까지만 제공)
INTERVAL_PERIOD = {"1m": "5d", "5m": "1mo", "1h": "3mo", "1d": "6mo"}


def candles(ticker: str, interval: str = "1d") -> list[dict]:
    """대시보드용 봉 데이터: [{time, open, high, low, close, volume}].

    time은 일봉이면 "YYYY-MM-DD", 분/시간봉이면 UNIX 타임스탬프(초) —
    lightweight-charts가 요구하는 형식.
    """
    if interval not in INTERVAL_PERIOD:
        interval = "1d"
    try:
        hist = yf.Ticker(ticker).history(period=INTERVAL_PERIOD[interval], interval=interval)
        out = []
        for idx, r in hist.iterrows():
            t = idx.strftime("%Y-%m-%d") if interval == "1d" else int(idx.timestamp())
            out.append({"time": t, "open": float(r["Open"]),
                        "high": float(r["High"]), "low": float(r["Low"]),
                        "close": float(r["Close"]), "volume": int(r["Volume"])})
        return out
    except Exception:
        return []
