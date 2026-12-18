import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from buza.config import Settings

DOMAINS = {
    "real": "https://openapi.koreainvestment.com:9443",
    "paper": "https://openapivts.koreainvestment.com:29443",
}
ORDER_TR = {  # (mode, side) -> tr_id  (미국 전용)
    ("real", "buy"): "TTTT1002U",
    ("real", "sell"): "TTTT1006U",
    ("paper", "buy"): "VTTT1002U",
    ("paper", "sell"): "VTTT1001U",
}
BALANCE_TR = {"real": "TTTS3012R", "paper": "VTTS3012R"}
TOKEN_CACHE = Path(".kis_token_cache.json")


@dataclass
class OrderResult:
    ok: bool
    odno: str | None
    msg: str


class KisClient:
    def __init__(self, settings: Settings):
        self.s = settings
        self.base = DOMAINS[settings.mode]

    def _key_id(self) -> str:
        """앱키 식별용 해시 — 키를 바꾸면 이전 키로 받은 캐시 토큰을 쓰지 않도록."""
        return hashlib.sha256(self.s.kis_app_key.encode()).hexdigest()[:16]

    def get_token(self) -> str:
        if TOKEN_CACHE.exists():
            try:
                cached = json.loads(TOKEN_CACHE.read_text())
                if (cached.get("base") == self.base and cached.get("key_id") == self._key_id()
                        and cached.get("expires_at", 0) > time.time() + 60):
                    return cached["token"]
            except (ValueError, OSError):
                pass  # treat cache corruption/read errors as cache miss, fall through to fetch
        resp = httpx.post(
            f"{self.base}/oauth2/tokenP",
            json={"grant_type": "client_credentials",
                  "appkey": self.s.kis_app_key, "appsecret": self.s.kis_app_secret},
            timeout=10)
        resp.raise_for_status()
        data = resp.json()
        token = data["access_token"]
        TOKEN_CACHE.write_text(json.dumps({
            "base": self.base, "key_id": self._key_id(), "token": token,
            "expires_at": time.time() + int(data.get("expires_in", 86400))}))
        return token

    def _headers(self, tr_id: str) -> dict:
        return {
            "content-type": "application/json; charset=utf-8",
            "authorization": f"Bearer {self.get_token()}",
            "appkey": self.s.kis_app_key,
            "appsecret": self.s.kis_app_secret,
            "tr_id": tr_id,
            "custtype": "P",
        }

    def place_order(self, side: str, ticker: str, exchange: str, qty: int, price: float) -> OrderResult:
        tr_id = ORDER_TR[(self.s.mode, side)]
        body = {
            "CANO": self.s.kis_cano,
            "ACNT_PRDT_CD": self.s.kis_acnt_prdt_cd,
            "OVRS_EXCG_CD": exchange,
            "PDNO": ticker,
            "ORD_QTY": str(qty),
            "OVRS_ORD_UNPR": f"{price:.2f}",
            "ORD_SVR_DVSN_CD": "0",
            "ORD_DVSN": "00",  # 지정가 (모의투자는 지정가만 지원)
        }
        try:
            resp = httpx.post(
                f"{self.base}/uapi/overseas-stock/v1/trading/order",
                headers=self._headers(tr_id), json=body, timeout=10)
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as e:
            return OrderResult(ok=False, odno=None, msg=str(e))
        if data.get("rt_cd") != "0":
            return OrderResult(ok=False, odno=None, msg=data.get("msg1", "unknown error"))
        return OrderResult(ok=True, odno=data.get("output", {}).get("ODNO"), msg=data.get("msg1", ""))

    def balance(self) -> list[dict]:
        """Fetch balance of overseas holdings. Raises httpx.HTTPError on network/API failures; callers must handle."""
        params = {
            "CANO": self.s.kis_cano, "ACNT_PRDT_CD": self.s.kis_acnt_prdt_cd,
            "OVRS_EXCG_CD": "NASD", "TR_CRCY_CD": "USD",
            "CTX_AREA_FK200": "", "CTX_AREA_NK200": "",
        }
        resp = httpx.get(
            f"{self.base}/uapi/overseas-stock/v1/trading/inquire-balance",
            headers=self._headers(BALANCE_TR[self.s.mode]), params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        out = []
        for row in data.get("output1", []):
            qty = int(float(row.get("ovrs_cblc_qty", "0") or 0))
            if qty <= 0:
                continue
            out.append({
                "ticker": row.get("ovrs_pdno", ""),
                "qty": qty,
                "avg_price": float(row.get("pchs_avg_pric", "0") or 0),
                "cur_price": float(row.get("now_pric2", "0") or 0),
                "pnl_pct": float(row.get("evlu_pfls_rt", "0") or 0),
            })
        return out
