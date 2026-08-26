import yfinance as yf


def last_price(ticker: str) -> float:
    try:
        hist = yf.Ticker(ticker).history(period="5d")
        if hist.empty:
            return 0.0
        return float(hist["Close"].iloc[-1])
    except Exception:
        return 0.0


def candles(ticker: str, period: str = "6mo") -> list[dict]:
    """대시보드용 일봉: [{time, open, high, low, close, volume}]"""
    try:
        hist = yf.Ticker(ticker).history(period=period)
        return [
            {"time": idx.strftime("%Y-%m-%d"), "open": float(r["Open"]),
             "high": float(r["High"]), "low": float(r["Low"]),
             "close": float(r["Close"]), "volume": int(r["Volume"])}
            for idx, r in hist.iterrows()
        ]
    except Exception:
        return []
