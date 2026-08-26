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
