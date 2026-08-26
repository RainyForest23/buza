import pytest
from buza.broker.kis import KisClient
from buza.config import load_settings
from buza.quotes import last_price

pytestmark = pytest.mark.live

def test_token_issued():
    c = KisClient(load_settings())
    assert len(c.get_token()) > 20

def test_balance_query():
    c = KisClient(load_settings())
    assert isinstance(c.balance(), list)

def test_paper_buy_one_share():
    s = load_settings()
    assert s.mode == "paper", "실전 모드에서 이 테스트를 돌리지 말 것"
    c = KisClient(s)
    price = last_price("AAPL")
    assert price > 0
    r = c.place_order("buy", "AAPL", "NASD", 1, round(price * 1.01, 2))
    assert r.ok, r.msg
