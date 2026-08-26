from buza.engine import extract_action
from buza.quotes import candles, last_price


def test_extract_plain():
    assert extract_action("FINAL TRANSACTION PROPOSAL: **BUY**") == "BUY"


def test_extract_last_wins():
    assert extract_action("initially BUY but risks... final: SELL") == "SELL"


def test_extract_missing_defaults_hold():
    assert extract_action("시장이 불확실합니다") == "HOLD"


def test_extract_none_input():
    assert extract_action(None) == "HOLD"


class _BoomTicker:
    def __init__(self, ticker):
        pass

    def history(self, *args, **kwargs):
        raise RuntimeError("boom")


def test_last_price_failure_returns_zero(monkeypatch):
    monkeypatch.setattr("buza.quotes.yf.Ticker", _BoomTicker)
    assert last_price("NVDA") == 0.0


def test_candles_failure_returns_empty(monkeypatch):
    monkeypatch.setattr("buza.quotes.yf.Ticker", _BoomTicker)
    assert candles("NVDA") == []


class _RecordingTicker:
    last_call = None

    def __init__(self, ticker):
        pass

    def history(self, period=None, interval=None):
        _RecordingTicker.last_call = (period, interval)
        import pandas as pd
        return pd.DataFrame()


def test_candles_interval_mapping(monkeypatch):
    from buza import quotes
    monkeypatch.setattr(quotes.yf, "Ticker", _RecordingTicker)
    assert quotes.candles("NVDA", "5m") == []
    assert _RecordingTicker.last_call == ("1mo", "5m")
    quotes.candles("NVDA", "bogus")  # 알 수 없는 주기는 일봉으로 폴백
    assert _RecordingTicker.last_call == ("6mo", "1d")


def test_extract_five_tier_ratings():
    assert extract_action("**Rating**: Overweight") == "BUY"
    assert extract_action("Underweight") == "SELL"
    assert extract_action("Rating: Neutral") == "HOLD"
    assert extract_action("initially Overweight, final call: SELL") == "SELL"
