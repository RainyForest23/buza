import json
from pathlib import Path
import pytest
from buza.config import Settings
from buza.broker.kis import KisClient
import httpx

def settings(tmp_path, mode="paper"):
    return Settings(
        mode=mode, tickers=["NVDA"], per_ticker_budget_usd=500.0,
        max_orders_per_day=6, max_total_exposure_usd=2000.0,
        kis_app_key="AK", kis_app_secret="SK", kis_cano="12345678",
        kis_acnt_prdt_cd="01", alpha_vantage_api_key="av",
        ollama_base_url="http://localhost:11434/v1",
        deep_think_llm="g", quick_think_llm="q",
        db_path=tmp_path / "t.db", dashboard_port=1, dashboard_host="127.0.0.1")

def test_token_cached(tmp_path, httpx_mock, monkeypatch):
    monkeypatch.chdir(tmp_path)
    httpx_mock.add_response(
        url="https://openapivts.koreainvestment.com:29443/oauth2/tokenP",
        json={"access_token": "TOK", "expires_in": 86400})
    c = KisClient(settings(tmp_path))
    assert c.get_token() == "TOK"
    assert c.get_token() == "TOK"  # 두 번째는 캐시 — HTTP 1회만
    assert len(httpx_mock.get_requests()) == 1

def test_token_cache_ignored_after_app_key_change(tmp_path, httpx_mock, monkeypatch):
    """앱키를 바꾸면 이전 키로 받은 캐시 토큰을 재사용하지 않는다."""
    import dataclasses
    monkeypatch.chdir(tmp_path)
    httpx_mock.add_response(
        url="https://openapivts.koreainvestment.com:29443/oauth2/tokenP",
        json={"access_token": "OLD", "expires_in": 86400})
    httpx_mock.add_response(
        url="https://openapivts.koreainvestment.com:29443/oauth2/tokenP",
        json={"access_token": "NEW", "expires_in": 86400})
    s = settings(tmp_path)
    assert KisClient(s).get_token() == "OLD"
    assert KisClient(dataclasses.replace(s, kis_app_key="AK2")).get_token() == "NEW"
    assert len(httpx_mock.get_requests()) == 2

def test_buy_order_paper_trids(tmp_path, httpx_mock, monkeypatch):
    monkeypatch.chdir(tmp_path)
    httpx_mock.add_response(
        url="https://openapivts.koreainvestment.com:29443/oauth2/tokenP",
        json={"access_token": "TOK", "expires_in": 86400})
    httpx_mock.add_response(
        url="https://openapivts.koreainvestment.com:29443/uapi/overseas-stock/v1/trading/order",
        json={"rt_cd": "0", "msg1": "OK", "output": {"ODNO": "0030087262"}})
    c = KisClient(settings(tmp_path))
    r = c.place_order("buy", "NVDA", "NASD", 2, 181.50)
    assert r.ok and r.odno == "0030087262"
    order_req = httpx_mock.get_requests()[-1]
    assert order_req.headers["tr_id"] == "VTTT1002U"
    body = json.loads(order_req.content)
    assert body["PDNO"] == "NVDA" and body["ORD_QTY"] == "2"
    assert body["OVRS_ORD_UNPR"] == "181.50" and body["ORD_DVSN"] == "00"

def test_sell_order_real_trid(tmp_path, httpx_mock, monkeypatch):
    monkeypatch.chdir(tmp_path)
    httpx_mock.add_response(
        url="https://openapi.koreainvestment.com:9443/oauth2/tokenP",
        json={"access_token": "TOK", "expires_in": 86400})
    httpx_mock.add_response(
        url="https://openapi.koreainvestment.com:9443/uapi/overseas-stock/v1/trading/order",
        json={"rt_cd": "0", "msg1": "OK", "output": {"ODNO": "1"}})
    c = KisClient(settings(tmp_path, mode="real"))
    r = c.place_order("sell", "AAPL", "NASD", 1, 200.0)
    assert r.ok
    assert httpx_mock.get_requests()[-1].headers["tr_id"] == "TTTT1006U"

def test_order_failure_returns_not_ok(tmp_path, httpx_mock, monkeypatch):
    monkeypatch.chdir(tmp_path)
    httpx_mock.add_response(
        url="https://openapivts.koreainvestment.com:29443/oauth2/tokenP",
        json={"access_token": "TOK", "expires_in": 86400})
    httpx_mock.add_response(
        url="https://openapivts.koreainvestment.com:29443/uapi/overseas-stock/v1/trading/order",
        json={"rt_cd": "1", "msg1": "주문가능금액 초과"})
    c = KisClient(settings(tmp_path))
    r = c.place_order("buy", "NVDA", "NASD", 999, 181.5)
    assert not r.ok and "초과" in r.msg

def test_token_cache_corruption(tmp_path, httpx_mock, monkeypatch):
    """Cache corruption (invalid JSON) should fall through to fresh token fetch."""
    monkeypatch.chdir(tmp_path)
    Path(".kis_token_cache.json").write_text("corrupted garbage {[")
    httpx_mock.add_response(
        url="https://openapivts.koreainvestment.com:29443/oauth2/tokenP",
        json={"access_token": "TOK", "expires_in": 86400})
    c = KisClient(settings(tmp_path))
    assert c.get_token() == "TOK"
    assert len(httpx_mock.get_requests()) == 1

def test_balance_success(tmp_path, httpx_mock, monkeypatch):
    """balance() parses inquire-balance response, filters zero-qty rows."""
    monkeypatch.chdir(tmp_path)
    httpx_mock.add_response(
        url="https://openapivts.koreainvestment.com:29443/oauth2/tokenP",
        json={"access_token": "TOK", "expires_in": 86400},
        is_reusable=True)

    def balance_callback(request):
        return httpx.Response(200, json={"output1": [
            {"ovrs_pdno": "NVDA", "ovrs_cblc_qty": "10", "pchs_avg_pric": "120.0", "now_pric2": "130.0", "evlu_pfls_rt": "8.33"},
            {"ovrs_pdno": "AAPL", "ovrs_cblc_qty": "0", "pchs_avg_pric": "150.0", "now_pric2": "150.0", "evlu_pfls_rt": "0"}
        ]})

    httpx_mock.add_callback(
        balance_callback,
        method="GET",
        url="https://openapivts.koreainvestment.com:29443/uapi/overseas-stock/v1/trading/inquire-balance",
        match_params={"CANO": "12345678", "ACNT_PRDT_CD": "01", "OVRS_EXCG_CD": "NASD", "TR_CRCY_CD": "USD", "CTX_AREA_FK200": "", "CTX_AREA_NK200": ""})
    c = KisClient(settings(tmp_path))
    result = c.balance()
    assert len(result) == 1  # zero-qty AAPL skipped
    assert result[0]["ticker"] == "NVDA"
    assert result[0]["qty"] == 10
    assert result[0]["avg_price"] == 120.0
    assert result[0]["cur_price"] == 130.0
    assert result[0]["pnl_pct"] == 8.33
    balance_req = [r for r in httpx_mock.get_requests() if "inquire-balance" in r.url.path][-1]
    assert balance_req.headers["tr_id"] == "VTTS3012R"

def test_order_invalid_json_response(tmp_path, httpx_mock, monkeypatch):
    """200 response with non-JSON body should return ok=False."""
    monkeypatch.chdir(tmp_path)
    httpx_mock.add_response(
        url="https://openapivts.koreainvestment.com:29443/oauth2/tokenP",
        json={"access_token": "TOK", "expires_in": 86400})
    httpx_mock.add_response(
        url="https://openapivts.koreainvestment.com:29443/uapi/overseas-stock/v1/trading/order",
        content=b"not json")
    c = KisClient(settings(tmp_path))
    r = c.place_order("buy", "NVDA", "NASD", 1, 100.0)
    assert not r.ok
