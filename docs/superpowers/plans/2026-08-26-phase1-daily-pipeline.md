# buza Phase 1 (데일리 매매 파이프라인 + 메모리 + 대시보드) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** TradingAgents(로컬 Ollama LLM) 판단 → 리스크 게이트 → KIS 모의투자 주문 → SQLite 기록 → 다크모드 대시보드까지, 하루 1회 자동 실행되는 미국주식 매매 파이프라인을 완성한다.

**Architecture:** 단일 Python 패키지 `buza`. `engine`(TradingAgents 래퍼) → `risk`(하드 리밋 게이트) → `broker`(KIS REST 클라이언트) → `store`(SQLite) 순으로 데이터가 흐르고, `pipeline`이 오케스트레이션, `dashboard`(FastAPI + lightweight-charts)가 조회/킬스위치를 제공한다. alienware 서버에서 systemd timer로 매일 실행.

**Tech Stack:** Python 3.12 (uv), TradingAgents(git), Ollama(gemma4/qwen2.5:7b/nomic-embed-text), httpx, FastAPI+uvicorn, SQLite(stdlib sqlite3), yfinance, pytest, lightweight-charts(vendored JS)

## Global Constraints

- Python 3.12 고정 (`requires-python = ">=3.12"`), 패키지 관리는 uv
- LLM 호출은 전부 로컬 Ollama (`http://localhost:11434/v1`) — 외부 LLM API 사용 금지
- 기본 모드는 `paper`(모의투자). `real` 전환은 config.toml에서만 가능
- 시크릿(.env, *.db, token cache)은 절대 git에 커밋하지 않음
- 어떤 단계든 실패 시 기본 동작은 "거래 없음" (예외를 삼키고 주문하지 않는다)
- 모의투자 미국주식은 지정가(ord_dvsn="00")만 지원 → 모든 주문은 지정가로 통일
- 커밋 메시지는 conventional commits (`feat:`, `test:`, `chore:` …)

---

### Task 1: 프로젝트 스캐폴딩 + 설정 모듈

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `.env.example`, `config.toml`, `src/buza/__init__.py`, `src/buza/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `buza.config.load_settings(config_path: Path | None = None) -> Settings`
  - `Settings` 필드: `mode: str`("paper"|"real"), `tickers: list[str]`, `per_ticker_budget_usd: float`, `max_orders_per_day: int`, `max_total_exposure_usd: float`, `kis_app_key: str`, `kis_app_secret: str`, `kis_cano: str`, `kis_acnt_prdt_cd: str`, `alpha_vantage_api_key: str`, `ollama_base_url: str`, `deep_think_llm: str`, `quick_think_llm: str`, `db_path: Path`, `dashboard_port: int`

- [ ] **Step 1: uv 프로젝트 초기화 및 pyproject 작성**

```bash
cd /Users/rainyforest/Desktop/github/buza && uv init --lib --python 3.12 --name buza .
```

`pyproject.toml`을 다음 내용으로 덮어쓴다:

```toml
[project]
name = "buza"
version = "0.1.0"
description = "미국장 자동투자 에이전트 (TradingAgents + KIS)"
requires-python = ">=3.12"
dependencies = [
    "tradingagents @ git+https://github.com/TauricResearch/TradingAgents.git",
    "httpx>=0.27",
    "fastapi>=0.115",
    "uvicorn>=0.30",
    "yfinance>=0.2.40",
    "pydantic>=2.7",
    "python-dotenv>=1.0",
]

[dependency-groups]
dev = ["pytest>=8.0", "pytest-httpx>=0.30"]

[project.scripts]
buza = "buza.cli:main"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
```

`.gitignore`:

```
.env
*.db
*.db-journal
.venv/
__pycache__/
*.egg-info/
.kis_token_cache.json
results/
```

`.env.example`:

```
KIS_APP_KEY=발급받은_앱키
KIS_APP_SECRET=발급받은_시크릿
KIS_CANO=계좌번호_앞8자리
KIS_ACNT_PRDT_CD=01
ALPHA_VANTAGE_API_KEY=발급받은_키
OLLAMA_BASE_URL=http://localhost:11434/v1
```

`config.toml`:

```toml
mode = "paper"                 # "paper" | "real" — 실전 전환은 여기서만
tickers = ["NVDA", "AAPL", "TSLA"]
per_ticker_budget_usd = 500.0  # 종목당 최대 투입 금액
max_orders_per_day = 6         # 1일 최대 주문 횟수
max_total_exposure_usd = 2000.0
deep_think_llm = "gemma4"
quick_think_llm = "qwen2.5:7b"
db_path = "buza.db"
dashboard_port = 8654
```

- [ ] **Step 2: 실패하는 테스트 작성** (`tests/test_config.py`)

```python
from pathlib import Path
from buza.config import load_settings

def test_load_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("KIS_APP_KEY", "k")
    monkeypatch.setenv("KIS_APP_SECRET", "s")
    monkeypatch.setenv("KIS_CANO", "12345678")
    monkeypatch.setenv("KIS_ACNT_PRDT_CD", "01")
    monkeypatch.setenv("ALPHA_VANTAGE_API_KEY", "av")
    cfg = tmp_path / "config.toml"
    cfg.write_text(
        'mode = "paper"\ntickers = ["NVDA"]\nper_ticker_budget_usd = 100.0\n'
        'max_orders_per_day = 2\nmax_total_exposure_usd = 300.0\n'
        'deep_think_llm = "gemma4"\nquick_think_llm = "qwen2.5:7b"\n'
        'db_path = "t.db"\ndashboard_port = 1234\n'
    )
    s = load_settings(cfg)
    assert s.mode == "paper"
    assert s.tickers == ["NVDA"]
    assert s.kis_app_key == "k"
    assert s.db_path == Path("t.db")

def test_invalid_mode_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("KIS_APP_KEY", "k")
    monkeypatch.setenv("KIS_APP_SECRET", "s")
    monkeypatch.setenv("KIS_CANO", "12345678")
    monkeypatch.setenv("KIS_ACNT_PRDT_CD", "01")
    monkeypatch.setenv("ALPHA_VANTAGE_API_KEY", "av")
    cfg = tmp_path / "config.toml"
    cfg.write_text(cfg_text := 'mode = "yolo"\ntickers = []\nper_ticker_budget_usd = 1.0\n'
        'max_orders_per_day = 1\nmax_total_exposure_usd = 1.0\n'
        'deep_think_llm = "g"\nquick_think_llm = "q"\ndb_path = "t.db"\ndashboard_port = 1\n')
    import pytest
    with pytest.raises(ValueError):
        load_settings(cfg)
```

- [ ] **Step 3: 실패 확인** — Run: `uv run pytest tests/test_config.py -v` / Expected: FAIL (`ModuleNotFoundError` 또는 import error)

- [ ] **Step 4: 구현** (`src/buza/config.py`)

```python
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    mode: str
    tickers: list[str]
    per_ticker_budget_usd: float
    max_orders_per_day: int
    max_total_exposure_usd: float
    kis_app_key: str
    kis_app_secret: str
    kis_cano: str
    kis_acnt_prdt_cd: str
    alpha_vantage_api_key: str
    ollama_base_url: str
    deep_think_llm: str
    quick_think_llm: str
    db_path: Path
    dashboard_port: int


def load_settings(config_path: Path | None = None) -> Settings:
    load_dotenv()
    path = config_path or Path(__file__).resolve().parents[2] / "config.toml"
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    mode = cfg["mode"]
    if mode not in ("paper", "real"):
        raise ValueError(f"mode must be 'paper' or 'real', got {mode!r}")
    return Settings(
        mode=mode,
        tickers=list(cfg["tickers"]),
        per_ticker_budget_usd=float(cfg["per_ticker_budget_usd"]),
        max_orders_per_day=int(cfg["max_orders_per_day"]),
        max_total_exposure_usd=float(cfg["max_total_exposure_usd"]),
        kis_app_key=os.environ["KIS_APP_KEY"],
        kis_app_secret=os.environ["KIS_APP_SECRET"],
        kis_cano=os.environ["KIS_CANO"],
        kis_acnt_prdt_cd=os.environ["KIS_ACNT_PRDT_CD"],
        alpha_vantage_api_key=os.environ["ALPHA_VANTAGE_API_KEY"],
        ollama_base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
        deep_think_llm=cfg["deep_think_llm"],
        quick_think_llm=cfg["quick_think_llm"],
        db_path=Path(cfg["db_path"]),
        dashboard_port=int(cfg["dashboard_port"]),
    )
```

주의: `uv sync`가 tradingagents git 의존성 때문에 오래 걸릴 수 있다. 실패하면 `uv add "tradingagents @ git+https://github.com/TauricResearch/TradingAgents.git"`로 재시도.

- [ ] **Step 5: 통과 확인** — Run: `uv run pytest tests/test_config.py -v` / Expected: 2 PASS
- [ ] **Step 6: Commit** — `git add -A && git commit -m "feat: 프로젝트 스캐폴딩 + 설정 모듈"`

---

### Task 2: store — SQLite 스키마와 저장소

**Files:**
- Create: `src/buza/store.py`
- Test: `tests/test_store.py`

**Interfaces:**
- Produces: `buza.store.Store(db_path: Path)` 메서드:
  - `init_db() -> None`
  - `start_run(run_date: str) -> int` (run_id 반환; 같은 날짜 재호출 시 기존 run_id 반환 — 멱등)
  - `record_decision(run_id: int, ticker: str, action: str, rationale: str) -> int`
  - `record_agent_message(decision_id: int, seq: int, speaker: str, role: str, content: str) -> None`
  - `record_order(run_id: int, ticker: str, side: str, qty: int, price: float, mode: str, kis_odno: str | None, status: str) -> int`
  - `orders_on(run_date: str) -> list[dict]`
  - `get_kill_switch() -> bool` / `set_kill_switch(on: bool) -> None`
  - `add_lesson(ticker: str, situation: str, lesson: str, pnl_pct: float, embedding: bytes | None) -> None`
  - `lessons_for(ticker: str, limit: int = 5) -> list[dict]` (최신순)
  - `decisions_recent(limit: int = 50) -> list[dict]`, `messages_for(decision_id: int) -> list[dict]`

- [ ] **Step 1: 실패하는 테스트 작성** (`tests/test_store.py`)

```python
from buza.store import Store

def make_store(tmp_path):
    s = Store(tmp_path / "t.db")
    s.init_db()
    return s

def test_run_idempotent(tmp_path):
    s = make_store(tmp_path)
    a = s.start_run("2026-08-26")
    b = s.start_run("2026-08-26")
    assert a == b

def test_decision_and_messages(tmp_path):
    s = make_store(tmp_path)
    rid = s.start_run("2026-08-26")
    did = s.record_decision(rid, "NVDA", "BUY", "근거 요약")
    s.record_agent_message(did, 0, "bull_researcher", "researcher", "강세 논거")
    s.record_agent_message(did, 1, "bear_researcher", "researcher", "약세 논거")
    msgs = s.messages_for(did)
    assert [m["speaker"] for m in msgs] == ["bull_researcher", "bear_researcher"]
    assert s.decisions_recent()[0]["action"] == "BUY"

def test_orders_on_date(tmp_path):
    s = make_store(tmp_path)
    rid = s.start_run("2026-08-26")
    s.record_order(rid, "NVDA", "buy", 3, 100.0, "paper", "12345", "submitted")
    assert len(s.orders_on("2026-08-26")) == 1
    assert s.orders_on("2026-08-27") == []

def test_kill_switch_default_off(tmp_path):
    s = make_store(tmp_path)
    assert s.get_kill_switch() is False
    s.set_kill_switch(True)
    assert s.get_kill_switch() is True

def test_lessons(tmp_path):
    s = make_store(tmp_path)
    s.add_lesson("NVDA", "상황", "교훈A", -3.2, None)
    s.add_lesson("NVDA", "상황", "교훈B", 5.0, None)
    got = s.lessons_for("NVDA", limit=1)
    assert got[0]["lesson"] == "교훈B"
```

- [ ] **Step 2: 실패 확인** — Run: `uv run pytest tests/test_store.py -v` / Expected: FAIL
- [ ] **Step 3: 구현** (`src/buza/store.py`)

```python
import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY, run_date TEXT UNIQUE NOT NULL,
  created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS decisions (
  id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id),
  ticker TEXT NOT NULL, action TEXT NOT NULL, rationale TEXT,
  created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS agent_messages (
  id INTEGER PRIMARY KEY, decision_id INTEGER NOT NULL REFERENCES decisions(id),
  seq INTEGER NOT NULL, speaker TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id),
  ticker TEXT NOT NULL, side TEXT NOT NULL, qty INTEGER NOT NULL,
  price REAL NOT NULL, mode TEXT NOT NULL, kis_odno TEXT, status TEXT NOT NULL,
  created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS lessons (
  id INTEGER PRIMARY KEY, ticker TEXT NOT NULL, situation TEXT NOT NULL,
  lesson TEXT NOT NULL, pnl_pct REAL NOT NULL, embedding BLOB,
  created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class Store:
    def __init__(self, db_path: Path):
        self.db_path = db_path

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self) -> None:
        with self._conn() as c:
            c.executescript(SCHEMA)

    def start_run(self, run_date: str) -> int:
        with self._conn() as c:
            c.execute("INSERT OR IGNORE INTO runs (run_date) VALUES (?)", (run_date,))
            row = c.execute("SELECT id FROM runs WHERE run_date = ?", (run_date,)).fetchone()
            return row["id"]

    def record_decision(self, run_id: int, ticker: str, action: str, rationale: str) -> int:
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO decisions (run_id, ticker, action, rationale) VALUES (?,?,?,?)",
                (run_id, ticker, action, rationale))
            return cur.lastrowid

    def record_agent_message(self, decision_id: int, seq: int, speaker: str, role: str, content: str) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO agent_messages (decision_id, seq, speaker, role, content) VALUES (?,?,?,?,?)",
                (decision_id, seq, speaker, role, content))

    def record_order(self, run_id, ticker, side, qty, price, mode, kis_odno, status) -> int:
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO orders (run_id, ticker, side, qty, price, mode, kis_odno, status) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (run_id, ticker, side, qty, price, mode, kis_odno, status))
            return cur.lastrowid

    def orders_on(self, run_date: str) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT o.* FROM orders o JOIN runs r ON o.run_id = r.id WHERE r.run_date = ?",
                (run_date,)).fetchall()
            return [dict(r) for r in rows]

    def get_kill_switch(self) -> bool:
        with self._conn() as c:
            row = c.execute("SELECT value FROM settings WHERE key = 'kill_switch'").fetchone()
            return row is not None and row["value"] == "1"

    def set_kill_switch(self, on: bool) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO settings (key, value) VALUES ('kill_switch', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                ("1" if on else "0",))

    def add_lesson(self, ticker, situation, lesson, pnl_pct, embedding) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO lessons (ticker, situation, lesson, pnl_pct, embedding) VALUES (?,?,?,?,?)",
                (ticker, situation, lesson, pnl_pct, embedding))

    def lessons_for(self, ticker: str, limit: int = 5) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM lessons WHERE ticker = ? ORDER BY id DESC LIMIT ?",
                (ticker, limit)).fetchall()
            return [dict(r) for r in rows]

    def decisions_recent(self, limit: int = 50) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT d.*, r.run_date FROM decisions d JOIN runs r ON d.run_id = r.id "
                "ORDER BY d.id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def messages_for(self, decision_id: int) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM agent_messages WHERE decision_id = ? ORDER BY seq", (decision_id,)).fetchall()
            return [dict(r) for r in rows]
```

- [ ] **Step 4: 통과 확인** — Run: `uv run pytest tests/test_store.py -v` / Expected: 5 PASS
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: SQLite store (저널/주문/교훈/킬스위치)"`

---

### Task 3: broker — KIS API 클라이언트

**Files:**
- Create: `src/buza/broker/__init__.py`, `src/buza/broker/kis.py`
- Test: `tests/test_kis.py`

**Interfaces:**
- Consumes: `Settings` (Task 1)
- Produces: `buza.broker.kis.KisClient(settings: Settings)`:
  - `place_order(side: str, ticker: str, exchange: str, qty: int, price: float) -> OrderResult` — side는 "buy"|"sell", exchange는 "NASD"|"NYSE"|"AMEX", 지정가 전용
  - `balance() -> list[dict]` — 보유 종목 [{ticker, qty, avg_price, cur_price, pnl_pct}]
  - `OrderResult` dataclass: `ok: bool, odno: str | None, msg: str`
  - 모드별 도메인: paper `https://openapivts.koreainvestment.com:29443`, real `https://openapi.koreainvestment.com:9443`
  - TR ID: 미국 매수 실전 `TTTT1002U`/모의 `VTTT1002U`, 미국 매도 실전 `TTTT1006U`/모의 `VTTT1001U`, 잔고 실전 `TTTS3012R`/모의 `VTTS3012R`
  - 토큰: `POST /oauth2/tokenP` (grant_type=client_credentials), `.kis_token_cache.json`에 캐시(만료 1분 전 갱신). KIS는 토큰 발급을 1분 1회로 제한하므로 캐시 필수.

- [ ] **Step 1: 실패하는 테스트 작성** (`tests/test_kis.py`) — `pytest-httpx`로 HTTP 목킹

```python
import json
from pathlib import Path
import pytest
from buza.config import Settings
from buza.broker.kis import KisClient

def settings(tmp_path, mode="paper"):
    return Settings(
        mode=mode, tickers=["NVDA"], per_ticker_budget_usd=500.0,
        max_orders_per_day=6, max_total_exposure_usd=2000.0,
        kis_app_key="AK", kis_app_secret="SK", kis_cano="12345678",
        kis_acnt_prdt_cd="01", alpha_vantage_api_key="av",
        ollama_base_url="http://localhost:11434/v1",
        deep_think_llm="g", quick_think_llm="q",
        db_path=tmp_path / "t.db", dashboard_port=1)

def test_token_cached(tmp_path, httpx_mock, monkeypatch):
    monkeypatch.chdir(tmp_path)
    httpx_mock.add_response(
        url="https://openapivts.koreainvestment.com:29443/oauth2/tokenP",
        json={"access_token": "TOK", "expires_in": 86400})
    c = KisClient(settings(tmp_path))
    assert c.get_token() == "TOK"
    assert c.get_token() == "TOK"  # 두 번째는 캐시 — HTTP 1회만
    assert len(httpx_mock.get_requests()) == 1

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
```

- [ ] **Step 2: 실패 확인** — Run: `uv run pytest tests/test_kis.py -v` / Expected: FAIL
- [ ] **Step 3: 구현** (`src/buza/broker/kis.py`)

```python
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

    def get_token(self) -> str:
        if TOKEN_CACHE.exists():
            cached = json.loads(TOKEN_CACHE.read_text())
            if cached.get("base") == self.base and cached.get("expires_at", 0) > time.time() + 60:
                return cached["token"]
        resp = httpx.post(
            f"{self.base}/oauth2/tokenP",
            json={"grant_type": "client_credentials",
                  "appkey": self.s.kis_app_key, "appsecret": self.s.kis_app_secret},
            timeout=10)
        resp.raise_for_status()
        data = resp.json()
        token = data["access_token"]
        TOKEN_CACHE.write_text(json.dumps({
            "base": self.base, "token": token,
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
        except httpx.HTTPError as e:
            return OrderResult(ok=False, odno=None, msg=str(e))
        if data.get("rt_cd") != "0":
            return OrderResult(ok=False, odno=None, msg=data.get("msg1", "unknown error"))
        return OrderResult(ok=True, odno=data.get("output", {}).get("ODNO"), msg=data.get("msg1", ""))

    def balance(self) -> list[dict]:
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
```

`src/buza/broker/__init__.py`는 빈 파일.

- [ ] **Step 4: 통과 확인** — Run: `uv run pytest tests/test_kis.py -v` / Expected: 4 PASS
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: KIS 해외주식 클라이언트 (토큰캐시/주문/잔고, 모의·실전 전환)"`

**구현 노트:** 잔고 응답 필드명(`ovrs_cblc_qty` 등)은 모의투자 통합테스트(Task 8)에서 실제 응답으로 검증하고 어긋나면 그때 수정한다. 이 태스크의 단위 테스트는 주문 경로의 TR ID·바디 형식만 고정한다.

---

### Task 4: risk — 리스크 게이트

**Files:**
- Create: `src/buza/risk.py`
- Test: `tests/test_risk.py`

**Interfaces:**
- Consumes: `Settings`, `Store` (orders_on, get_kill_switch), 보유 포지션 리스트(broker.balance() 형태)
- Produces: `buza.risk.evaluate(settings, store, run_date: str, decision_action: str, ticker: str, price: float, positions: list[dict]) -> RiskVerdict`
  - `RiskVerdict` dataclass: `approved: bool, side: str | None, qty: int, reason: str`
  - 정책: BUY → 미보유 시 `floor(per_ticker_budget / price)`주 매수(0주면 거부), 보유 중이면 거부(추가매수 없음). SELL → 보유 수량 전량 매도, 미보유면 거부. HOLD/파싱불가 → 거부.
  - 하드 리밋: 킬스위치 ON 거부, 당일 주문수 ≥ max_orders_per_day 거부, (기존 노출 + 신규 매수액) > max_total_exposure_usd 거부.

- [ ] **Step 1: 실패하는 테스트 작성** (`tests/test_risk.py`)

```python
from pathlib import Path
from buza.risk import evaluate
from buza.store import Store
from tests.test_kis import settings  # Settings 팩토리 재사용

def store(tmp_path):
    s = Store(tmp_path / "r.db"); s.init_db(); return s

def test_buy_sizes_by_budget(tmp_path):
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "BUY", "NVDA", 180.0, [])
    assert v.approved and v.side == "buy" and v.qty == 2  # floor(500/180)

def test_buy_rejected_if_already_held(tmp_path):
    pos = [{"ticker": "NVDA", "qty": 3, "avg_price": 100.0, "cur_price": 180.0, "pnl_pct": 80.0}]
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "BUY", "NVDA", 180.0, pos)
    assert not v.approved

def test_sell_full_position(tmp_path):
    pos = [{"ticker": "NVDA", "qty": 3, "avg_price": 100.0, "cur_price": 180.0, "pnl_pct": 80.0}]
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "SELL", "NVDA", 180.0, pos)
    assert v.approved and v.side == "sell" and v.qty == 3

def test_hold_rejected(tmp_path):
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "HOLD", "NVDA", 180.0, [])
    assert not v.approved

def test_kill_switch_blocks(tmp_path):
    st = store(tmp_path); st.set_kill_switch(True)
    v = evaluate(settings(tmp_path), st, "2026-08-26", "BUY", "NVDA", 180.0, [])
    assert not v.approved and "kill" in v.reason.lower()

def test_daily_order_cap(tmp_path):
    st = store(tmp_path)
    rid = st.start_run("2026-08-26")
    for i in range(6):  # max_orders_per_day=6
        st.record_order(rid, "AAPL", "buy", 1, 1.0, "paper", None, "submitted")
    v = evaluate(settings(tmp_path), st, "2026-08-26", "BUY", "NVDA", 180.0, [])
    assert not v.approved

def test_exposure_cap(tmp_path):
    pos = [{"ticker": "AAPL", "qty": 10, "avg_price": 150.0, "cur_price": 190.0, "pnl_pct": 26.7}]
    # 기존 노출 1900 + 신규 360 > 2000 → 거부
    v = evaluate(settings(tmp_path), store(tmp_path), "2026-08-26", "BUY", "NVDA", 180.0, pos)
    assert not v.approved
```

- [ ] **Step 2: 실패 확인** — Run: `uv run pytest tests/test_risk.py -v` / Expected: FAIL
- [ ] **Step 3: 구현** (`src/buza/risk.py`)

```python
from dataclasses import dataclass

from buza.config import Settings
from buza.store import Store


@dataclass
class RiskVerdict:
    approved: bool
    side: str | None
    qty: int
    reason: str


def evaluate(settings: Settings, store: Store, run_date: str, decision_action: str,
             ticker: str, price: float, positions: list[dict]) -> RiskVerdict:
    action = (decision_action or "").strip().upper()
    if store.get_kill_switch():
        return RiskVerdict(False, None, 0, "kill switch ON")
    if len(store.orders_on(run_date)) >= settings.max_orders_per_day:
        return RiskVerdict(False, None, 0, "일일 주문 한도 초과")
    held = next((p for p in positions if p["ticker"] == ticker), None)

    if action == "BUY":
        if held:
            return RiskVerdict(False, None, 0, "이미 보유 중 — 추가매수 안 함")
        if price <= 0:
            return RiskVerdict(False, None, 0, "가격 정보 없음")
        qty = int(settings.per_ticker_budget_usd // price)
        if qty < 1:
            return RiskVerdict(False, None, 0, "예산으로 1주도 매수 불가")
        exposure = sum(p["qty"] * p["cur_price"] for p in positions)
        if exposure + qty * price > settings.max_total_exposure_usd:
            return RiskVerdict(False, None, 0, "총 노출 한도 초과")
        return RiskVerdict(True, "buy", qty, "매수 승인")

    if action == "SELL":
        if not held:
            return RiskVerdict(False, None, 0, "미보유 종목 매도 불가")
        return RiskVerdict(True, "sell", held["qty"], "전량 매도 승인")

    return RiskVerdict(False, None, 0, f"거래 없음 (action={action or 'N/A'})")
```

- [ ] **Step 4: 통과 확인** — Run: `uv run pytest tests/test_risk.py -v` / Expected: 7 PASS
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: 리스크 게이트 (하드리밋/킬스위치/포지션 정책)"`

---

### Task 5: engine — TradingAgents 래퍼 + quotes

**Files:**
- Create: `src/buza/engine.py`, `src/buza/quotes.py`
- Test: `tests/test_engine.py`

**Interfaces:**
- Consumes: `Settings`
- Produces:
  - `buza.engine.decide(settings, ticker: str, date: str) -> Decision` — `Decision` dataclass: `action: str`("BUY"|"SELL"|"HOLD"), `rationale: str`, `messages: list[tuple[int, str, str, str]]`(seq, speaker, role, content). **어떤 예외든 `Decision("HOLD", f"engine error: {e}", [])`로 폴백.**
  - `buza.engine.extract_action(text: str) -> str` — 판단 텍스트에서 마지막에 등장하는 BUY/SELL/HOLD 추출, 없으면 "HOLD"
  - `buza.quotes.last_price(ticker: str) -> float` — yfinance 최근 종가. 실패 시 `0.0` (risk 게이트가 가격 0을 거부하므로 안전)

- [ ] **Step 1: 파서·quotes 실패 테스트 작성** (`tests/test_engine.py`) — LLM 실행 자체는 단위 테스트 불가, 파서와 폴백만 고정

```python
from buza.engine import extract_action

def test_extract_plain():
    assert extract_action("FINAL TRANSACTION PROPOSAL: **BUY**") == "BUY"

def test_extract_last_wins():
    assert extract_action("initially BUY but risks... final: SELL") == "SELL"

def test_extract_missing_defaults_hold():
    assert extract_action("시장이 불확실합니다") == "HOLD"

def test_extract_none_input():
    assert extract_action(None) == "HOLD"
```

- [ ] **Step 2: 실패 확인** — Run: `uv run pytest tests/test_engine.py -v` / Expected: FAIL
- [ ] **Step 3: 구현**

`src/buza/quotes.py`:

```python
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
```

`src/buza/engine.py`:

```python
import re
from dataclasses import dataclass, field

from buza.config import Settings

ROLE_KEYS = [  # TradingAgents final_state에서 저널로 남길 항목 (존재하는 것만 기록)
    ("market_report", "analyst"),
    ("sentiment_report", "analyst"),
    ("news_report", "analyst"),
    ("fundamentals_report", "analyst"),
    ("investment_debate_state", "researcher"),
    ("trader_investment_plan", "trader"),
    ("risk_debate_state", "risk"),
    ("final_trade_decision", "manager"),
]


@dataclass
class Decision:
    action: str
    rationale: str
    messages: list = field(default_factory=list)


def extract_action(text) -> str:
    if not text:
        return "HOLD"
    hits = re.findall(r"\b(BUY|SELL|HOLD)\b", str(text).upper())
    return hits[-1] if hits else "HOLD"


def _flatten(value) -> str:
    if isinstance(value, dict):
        return "\n\n".join(f"[{k}]\n{_flatten(v)}" for k, v in value.items() if v)
    return str(value)


def decide(settings: Settings, ticker: str, date: str) -> Decision:
    try:
        from tradingagents.graph.trading_graph import TradingAgentsGraph
        from tradingagents.default_config import DEFAULT_CONFIG

        config = DEFAULT_CONFIG.copy()
        config["llm_provider"] = "ollama"
        config["backend_url"] = settings.ollama_base_url
        config["deep_think_llm"] = settings.deep_think_llm
        config["quick_think_llm"] = settings.quick_think_llm
        config["max_debate_rounds"] = 1
        config["online_tools"] = True

        ta = TradingAgentsGraph(debug=False, config=config)
        final_state, decision_text = ta.propagate(ticker, date)

        messages = []
        seq = 0
        for key, role in ROLE_KEYS:
            value = final_state.get(key) if isinstance(final_state, dict) else None
            if value:
                messages.append((seq, key, role, _flatten(value)))
                seq += 1
        return Decision(
            action=extract_action(decision_text),
            rationale=str(decision_text),
            messages=messages,
        )
    except Exception as e:  # 어떤 실패든 거래 없음으로
        return Decision(action="HOLD", rationale=f"engine error: {e}", messages=[])
```

- [ ] **Step 4: 통과 확인** — Run: `uv run pytest tests/test_engine.py -v` / Expected: 4 PASS
- [ ] **Step 5: DEFAULT_CONFIG 키 실물 검증** — Run: `uv run python -c "from tradingagents.default_config import DEFAULT_CONFIG; print(sorted(DEFAULT_CONFIG.keys()))"`
  Expected: `llm_provider`, `backend_url`, `deep_think_llm`, `quick_think_llm`, `max_debate_rounds` 키가 존재. **이름이 다르면 engine.py의 config 키를 실물에 맞춰 수정** (예: v0.2.0에서 `backend_url` 대신 provider별 키일 수 있음). `final_state`의 실제 키도 `ROLE_KEYS`와 대조해 수정.
- [ ] **Step 6: Commit** — `git add -A && git commit -m "feat: TradingAgents 엔진 래퍼 + yfinance quotes (실패시 HOLD 폴백)"`

---

### Task 6: memory — L2 교훈 메모리

**Files:**
- Create: `src/buza/memory.py`
- Test: `tests/test_memory.py`

**Interfaces:**
- Consumes: `Store`(add_lesson, lessons_for), `Settings`, broker 포지션
- Produces:
  - `buza.memory.reflect_on_closed_trade(settings, store, ticker: str, situation: str, pnl_pct: float) -> str` — Ollama chat API로 교훈 1~2문장 생성 후 `store.add_lesson` 저장, 교훈 텍스트 반환. LLM 실패 시 규칙 기반 폴백(`"수익률 {pnl_pct}%로 마감"`) 저장.
  - `buza.memory.lessons_context(store, ticker: str) -> str` — 최근 교훈 5개를 프롬프트 주입용 텍스트로 포맷 (없으면 빈 문자열)
- 참고: TradingAgents 내장 reflection(`reflect_and_remember`)은 그래프 인스턴스가 살아있는 동안만 유효하므로, 세션을 넘어 지속되는 교훈은 이 모듈이 담당한다.

- [ ] **Step 1: 실패하는 테스트 작성** (`tests/test_memory.py`)

```python
from buza.memory import lessons_context, reflect_on_closed_trade
from buza.store import Store
from tests.test_kis import settings

def test_lessons_context_empty(tmp_path):
    s = Store(tmp_path / "m.db"); s.init_db()
    assert lessons_context(s, "NVDA") == ""

def test_lessons_context_formats(tmp_path):
    s = Store(tmp_path / "m.db"); s.init_db()
    s.add_lesson("NVDA", "고점 매수 상황", "실적 발표 직전 신규 진입은 위험", -8.0, None)
    ctx = lessons_context(s, "NVDA")
    assert "실적 발표" in ctx and "-8.0" in ctx

def test_reflect_fallback_without_llm(tmp_path, monkeypatch):
    # Ollama가 없어도 규칙 기반 교훈이 저장되어야 한다
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:9")  # 연결 불가 주소
    s = Store(tmp_path / "m.db"); s.init_db()
    lesson = reflect_on_closed_trade(settings(tmp_path), s, "NVDA", "상황요약", -3.5)
    assert lesson
    assert s.lessons_for("NVDA")[0]["pnl_pct"] == -3.5
```

- [ ] **Step 2: 실패 확인** — Run: `uv run pytest tests/test_memory.py -v` / Expected: FAIL
- [ ] **Step 3: 구현** (`src/buza/memory.py`)

```python
import httpx

from buza.config import Settings
from buza.store import Store


def lessons_context(store: Store, ticker: str) -> str:
    lessons = store.lessons_for(ticker, limit=5)
    if not lessons:
        return ""
    lines = [f"- ({l['pnl_pct']:+.1f}%) {l['lesson']}" for l in lessons]
    return f"[{ticker} 과거 거래 교훈 — 최신순]\n" + "\n".join(lines)


def reflect_on_closed_trade(settings: Settings, store: Store, ticker: str,
                            situation: str, pnl_pct: float) -> str:
    prompt = (
        f"종목 {ticker} 거래가 수익률 {pnl_pct:+.1f}%로 종료되었다.\n"
        f"당시 판단 상황:\n{situation[:2000]}\n\n"
        "이 결과에서 다음 거래에 적용할 교훈을 한국어 1~2문장으로만 답하라."
    )
    try:
        resp = httpx.post(
            f"{settings.ollama_base_url}/chat/completions",
            json={"model": settings.quick_think_llm,
                  "messages": [{"role": "user", "content": prompt}]},
            timeout=120)
        resp.raise_for_status()
        lesson = resp.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        lesson = f"수익률 {pnl_pct:+.1f}%로 마감된 거래 (자동 기록)"
    store.add_lesson(ticker, situation[:2000], lesson, pnl_pct, None)
    return lesson
```

주의: `settings.ollama_base_url`은 Task 1에서 env로 로드되므로 test의 monkeypatch가 반영되려면 테스트에서 `settings(tmp_path)`를 env 세팅 후 생성해야 한다 — `tests/test_kis.py`의 팩토리는 `ollama_base_url`을 고정값으로 넣으므로, 이 테스트에서는 `dataclasses.replace(settings(tmp_path), ollama_base_url="http://127.0.0.1:9")`로 교체한다.

- [ ] **Step 4: 통과 확인** — Run: `uv run pytest tests/test_memory.py -v` / Expected: 3 PASS
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: L2 교훈 메모리 (반성 생성 + 프롬프트 주입 컨텍스트)"`

---

### Task 7: pipeline + CLI — 데일리 오케스트레이션

**Files:**
- Create: `src/buza/pipeline.py`, `src/buza/cli.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: 앞선 모든 모듈 (`decide`, `evaluate`, `KisClient`, `Store`, `last_price`, `lessons_context`)
- Produces:
  - `buza.pipeline.run_daily(settings, store, broker, decide_fn=decide, price_fn=last_price, today: str | None = None) -> list[dict]` — 종목별 {ticker, action, approved, order_status} 요약 반환. decide_fn/price_fn 주입은 테스트용.
  - CLI: `buza run-daily` (파이프라인 실행), `buza dashboard` (Task 8에서 연결), `buza kill on|off`

- [ ] **Step 1: 실패하는 테스트 작성** (`tests/test_pipeline.py`) — 엔진/브로커를 가짜 객체로 주입

```python
from buza.engine import Decision
from buza.broker.kis import OrderResult
from buza.pipeline import run_daily
from buza.store import Store
from tests.test_kis import settings

class FakeBroker:
    def __init__(self):
        self.orders = []
    def balance(self):
        return []
    def place_order(self, side, ticker, exchange, qty, price):
        self.orders.append((side, ticker, qty, price))
        return OrderResult(ok=True, odno="0001", msg="OK")

def test_buy_flow_places_order(tmp_path):
    st = Store(tmp_path / "p.db"); st.init_db()
    b = FakeBroker()
    res = run_daily(settings(tmp_path), st, b,
                    decide_fn=lambda s, t, d: Decision("BUY", "근거", [(0, "trader", "trader", "가자")]),
                    price_fn=lambda t: 180.0, today="2026-08-26")
    assert res[0]["approved"] is True
    assert b.orders == [("buy", "NVDA", 2, 180.0)]
    assert len(st.orders_on("2026-08-26")) == 1
    assert st.decisions_recent()[0]["action"] == "BUY"

def test_hold_flow_no_order(tmp_path):
    st = Store(tmp_path / "p.db"); st.init_db()
    b = FakeBroker()
    res = run_daily(settings(tmp_path), st, b,
                    decide_fn=lambda s, t, d: Decision("HOLD", "관망", []),
                    price_fn=lambda t: 180.0, today="2026-08-26")
    assert res[0]["approved"] is False and b.orders == []

def test_rerun_same_day_no_duplicate_buy(tmp_path):
    st = Store(tmp_path / "p.db"); st.init_db()
    b = FakeBroker()
    kwargs = dict(decide_fn=lambda s, t, d: Decision("BUY", "근거", []),
                  price_fn=lambda t: 180.0, today="2026-08-26")
    run_daily(settings(tmp_path), st, b, **kwargs)
    run_daily(settings(tmp_path), st, b, **kwargs)  # 재실행
    # 같은 날 같은 종목 매수 주문은 1건만
    assert len([o for o in b.orders if o[0] == "buy"]) == 1

def test_engine_error_never_orders(tmp_path):
    st = Store(tmp_path / "p.db"); st.init_db()
    b = FakeBroker()
    def boom(s, t, d):
        raise RuntimeError("engine crash")
    res = run_daily(settings(tmp_path), st, b, decide_fn=boom,
                    price_fn=lambda t: 180.0, today="2026-08-26")
    assert b.orders == [] and res[0]["approved"] is False
```

- [ ] **Step 2: 실패 확인** — Run: `uv run pytest tests/test_pipeline.py -v` / Expected: FAIL
- [ ] **Step 3: 구현** (`src/buza/pipeline.py`)

```python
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

        price = price_fn(ticker)
        if not balance_ok:
            results.append({"ticker": ticker, "action": decision.action,
                            "approved": False, "order_status": "잔고 조회 실패"})
            continue
        verdict = evaluate(settings, store, run_date, decision.action, ticker, price, positions)
        if verdict.approved and (ticker, verdict.side) in already:
            verdict.approved = False
            verdict.reason = "당일 동일 주문 이미 존재 (중복 방지)"

        status = verdict.reason
        if verdict.approved:
            result = broker.place_order(verdict.side, ticker, "NASD", verdict.qty, price)
            status = "submitted" if result.ok else f"failed: {result.msg}"
            store.record_order(run_id, ticker, verdict.side, verdict.qty, price,
                               settings.mode, result.odno, status)
            already.add((ticker, verdict.side))
        results.append({"ticker": ticker, "action": decision.action,
                        "approved": verdict.approved, "order_status": status})
        logger.info("%s: %s → %s", ticker, decision.action, status)
    return results
```

`src/buza/cli.py`:

```python
import argparse
import logging

from buza.broker.kis import KisClient
from buza.config import load_settings
from buza.pipeline import run_daily
from buza.store import Store


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="buza")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run-daily")
    sub.add_parser("dashboard")
    kill = sub.add_parser("kill")
    kill.add_argument("state", choices=["on", "off"])
    args = parser.parse_args()

    settings = load_settings()
    store = Store(settings.db_path)
    store.init_db()

    if args.cmd == "run-daily":
        results = run_daily(settings, store, KisClient(settings))
        for r in results:
            print(f"{r['ticker']}: {r['action']} → {r['order_status']}")
    elif args.cmd == "kill":
        store.set_kill_switch(args.state == "on")
        print(f"kill switch {args.state}")
    elif args.cmd == "dashboard":
        import uvicorn
        from buza.dashboard.app import create_app
        uvicorn.run(create_app(settings, store), host="0.0.0.0", port=settings.dashboard_port)
```

- [ ] **Step 4: 통과 확인** — Run: `uv run pytest tests/test_pipeline.py -v` / Expected: 4 PASS (dashboard import는 해당 서브커맨드 실행 시에만 일어나므로 Task 8 전에도 테스트는 통과)
- [ ] **Step 5: 전체 테스트** — Run: `uv run pytest -v` / Expected: 전부 PASS
- [ ] **Step 6: Commit** — `git add -A && git commit -m "feat: 데일리 파이프라인 + CLI (멱등 재실행, 실패시 무거래)"`

---

### Task 8: dashboard — FastAPI + lightweight-charts 다크모드 UI

**Files:**
- Create: `src/buza/dashboard/__init__.py`, `src/buza/dashboard/app.py`, `src/buza/dashboard/static/index.html`, `src/buza/dashboard/static/vendor/lightweight-charts.standalone.production.js`
- Test: `tests/test_dashboard.py`

**Interfaces:**
- Consumes: `Store`, `Settings`, `quotes.candles`
- Produces: `buza.dashboard.app.create_app(settings, store) -> FastAPI`
  - `GET /api/status` → `{mode, kill_switch, tickers}`
  - `GET /api/candles/{ticker}` → quotes.candles 결과 + 해당 종목 주문 마커 `[{time, side, price}]`
  - `GET /api/decisions` → decisions_recent(50)
  - `GET /api/decisions/{id}/messages` → 토론 전문
  - `POST /api/kill` body `{"on": true}` → 킬스위치 토글
  - `GET /` → index.html (다크모드, 캔들+거래량 차트, 판단 목록, 킬스위치 버튼)

- [ ] **Step 1: vendor JS 다운로드**

```bash
mkdir -p src/buza/dashboard/static/vendor
curl -L -o src/buza/dashboard/static/vendor/lightweight-charts.standalone.production.js \
  https://unpkg.com/lightweight-charts@4.2.0/dist/lightweight-charts.standalone.production.js
```

- [ ] **Step 2: 실패하는 API 테스트 작성** (`tests/test_dashboard.py`)

```python
from fastapi.testclient import TestClient
from buza.dashboard.app import create_app
from buza.store import Store
from tests.test_kis import settings

def client(tmp_path):
    st = Store(tmp_path / "d.db"); st.init_db()
    return TestClient(create_app(settings(tmp_path), st)), st

def test_status(tmp_path):
    c, _ = client(tmp_path)
    body = c.get("/api/status").json()
    assert body["mode"] == "paper" and body["kill_switch"] is False

def test_kill_toggle(tmp_path):
    c, st = client(tmp_path)
    c.post("/api/kill", json={"on": True})
    assert st.get_kill_switch() is True
    assert c.get("/api/status").json()["kill_switch"] is True

def test_decisions_and_messages(tmp_path):
    c, st = client(tmp_path)
    rid = st.start_run("2026-08-26")
    did = st.record_decision(rid, "NVDA", "BUY", "근거")
    st.record_agent_message(did, 0, "trader", "trader", "발언")
    assert c.get("/api/decisions").json()[0]["ticker"] == "NVDA"
    assert c.get(f"/api/decisions/{did}/messages").json()[0]["speaker"] == "trader"

def test_index_served(tmp_path):
    c, _ = client(tmp_path)
    r = c.get("/")
    assert r.status_code == 200 and "buza" in r.text
```

- [ ] **Step 3: 실패 확인** — Run: `uv run pytest tests/test_dashboard.py -v` / Expected: FAIL
- [ ] **Step 4: 앱 구현** (`src/buza/dashboard/app.py`)

```python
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
        return {"mode": settings.mode, "kill_switch": store.get_kill_switch(),
                "tickers": settings.tickers}

    @app.get("/api/candles/{ticker}")
    def candles_api(ticker: str):
        with store._conn() as c:
            rows = c.execute(
                "SELECT r.run_date AS time, o.side, o.price FROM orders o "
                "JOIN runs r ON o.run_id = r.id WHERE o.ticker = ?", (ticker,)).fetchall()
        return {"candles": candles(ticker), "orders": [dict(r) for r in rows]}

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
```

- [ ] **Step 5: index.html 구현** — 다크모드 단일 페이지. 요구사항: TradingView 다크 팔레트(배경 `#131722`, 텍스트 `#d1d4dc`, 상승 `#26a69a`, 하락 `#ef5350`), 상단에 모드 뱃지(paper/real)와 킬스위치 토글, 종목 탭, 캔들+거래량 차트(주문 시점 마커), 하단에 판단 목록(클릭 시 토론 전문 펼침).

```html
<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>buza</title>
<script src="/static/vendor/lightweight-charts.standalone.production.js"></script>
<style>
  :root { --bg:#131722; --panel:#1e222d; --text:#d1d4dc; --muted:#787b86;
          --up:#26a69a; --down:#ef5350; --accent:#2962ff; }
  * { box-sizing:border-box; margin:0; }
  body { background:var(--bg); color:var(--text); font-family:-apple-system,sans-serif; padding:16px; }
  header { display:flex; align-items:center; gap:12px; margin-bottom:16px; }
  h1 { font-size:20px; }
  .badge { padding:2px 10px; border-radius:10px; font-size:12px; background:var(--up); color:#fff; }
  .badge.real { background:var(--down); }
  .kill { margin-left:auto; background:var(--panel); color:var(--text);
          border:1px solid var(--muted); border-radius:6px; padding:6px 14px; cursor:pointer; }
  .kill.on { background:var(--down); color:#fff; border-color:var(--down); }
  .tabs { display:flex; gap:8px; margin-bottom:8px; }
  .tabs button { background:var(--panel); color:var(--muted); border:none;
                 border-radius:6px; padding:6px 14px; cursor:pointer; }
  .tabs button.active { color:var(--text); background:var(--accent); }
  #chart { height:420px; border-radius:8px; overflow:hidden; }
  h2 { font-size:15px; margin:20px 0 8px; }
  .decision { background:var(--panel); border-radius:8px; padding:10px 14px; margin-bottom:6px; cursor:pointer; }
  .decision .head { display:flex; gap:10px; align-items:center; }
  .action { font-weight:700; }
  .action.BUY { color:var(--up); } .action.SELL { color:var(--down); } .action.HOLD { color:var(--muted); }
  .date { color:var(--muted); font-size:12px; margin-left:auto; }
  .msgs { display:none; margin-top:10px; border-top:1px solid #2a2e39; padding-top:10px; }
  .decision.open .msgs { display:block; }
  .msg { margin-bottom:10px; }
  .msg .who { color:var(--accent); font-size:12px; }
  .msg pre { white-space:pre-wrap; font-family:inherit; font-size:13px; color:var(--text); }
</style>
</head>
<body>
<header>
  <h1>buza</h1>
  <span id="mode" class="badge">…</span>
  <button id="kill" class="kill">킬스위치</button>
</header>
<div class="tabs" id="tabs"></div>
<div id="chart"></div>
<h2>판단 기록</h2>
<div id="decisions"></div>
<script>
let chart, candleSeries, volumeSeries, currentTicker;

async function j(url, opts) { const r = await fetch(url, opts); return r.json(); }

function initChart() {
  chart = LightweightCharts.createChart(document.getElementById('chart'), {
    layout: { background: { color: '#131722' }, textColor: '#d1d4dc' },
    grid: { vertLines: { color: '#1e222d' }, horzLines: { color: '#1e222d' } },
    timeScale: { borderColor: '#2a2e39' }, rightPriceScale: { borderColor: '#2a2e39' },
  });
  candleSeries = chart.addCandlestickSeries({
    upColor: '#26a69a', downColor: '#ef5350', borderVisible: false,
    wickUpColor: '#26a69a', wickDownColor: '#ef5350' });
  volumeSeries = chart.addHistogramSeries({
    priceFormat: { type: 'volume' }, priceScaleId: 'vol' });
  chart.priceScale('vol').applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
}

async function loadTicker(t) {
  currentTicker = t;
  document.querySelectorAll('.tabs button').forEach(b => b.classList.toggle('active', b.textContent === t));
  const data = await j(`/api/candles/${t}`);
  candleSeries.setData(data.candles.map(c => ({ time: c.time, open: c.open, high: c.high, low: c.low, close: c.close })));
  volumeSeries.setData(data.candles.map(c => ({ time: c.time, value: c.volume,
    color: c.close >= c.open ? 'rgba(38,166,154,.5)' : 'rgba(239,83,80,.5)' })));
  candleSeries.setMarkers(data.orders.map(o => ({
    time: o.time, position: o.side === 'buy' ? 'belowBar' : 'aboveBar',
    color: o.side === 'buy' ? '#26a69a' : '#ef5350',
    shape: o.side === 'buy' ? 'arrowUp' : 'arrowDown', text: o.side.toUpperCase() })));
  chart.timeScale().fitContent();
}

async function loadDecisions() {
  const list = await j('/api/decisions');
  const el = document.getElementById('decisions');
  el.innerHTML = '';
  for (const d of list) {
    const div = document.createElement('div');
    div.className = 'decision';
    div.innerHTML = `<div class="head"><b>${d.ticker}</b>` +
      `<span class="action ${d.action}">${d.action}</span>` +
      `<span class="date">${d.run_date}</span></div><div class="msgs"></div>`;
    div.querySelector('.head').onclick = async () => {
      div.classList.toggle('open');
      const msgs = div.querySelector('.msgs');
      if (div.classList.contains('open') && !msgs.innerHTML) {
        const ms = await j(`/api/decisions/${d.id}/messages`);
        msgs.innerHTML = ms.map(m =>
          `<div class="msg"><div class="who">${m.speaker} (${m.role})</div><pre>${m.content}</pre></div>`
        ).join('') || '<div class="msg">기록 없음</div>';
      }
    };
    el.appendChild(div);
  }
}

async function refreshStatus() {
  const s = await j('/api/status');
  const mode = document.getElementById('mode');
  mode.textContent = s.mode.toUpperCase();
  mode.classList.toggle('real', s.mode === 'real');
  const kill = document.getElementById('kill');
  kill.classList.toggle('on', s.kill_switch);
  kill.textContent = s.kill_switch ? '킬스위치 ON (주문 차단중)' : '킬스위치 OFF';
  kill.onclick = async () => {
    await j('/api/kill', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                           body: JSON.stringify({ on: !s.kill_switch }) });
    refreshStatus();
  };
  const tabs = document.getElementById('tabs');
  if (!tabs.childElementCount) {
    for (const t of s.tickers) {
      const b = document.createElement('button');
      b.textContent = t; b.onclick = () => loadTicker(t);
      tabs.appendChild(b);
    }
    if (s.tickers.length) loadTicker(s.tickers[0]);
  }
}

initChart();
refreshStatus();
loadDecisions();
</script>
</body>
</html>
```

- [ ] **Step 6: 통과 확인** — Run: `uv run pytest tests/test_dashboard.py -v` / Expected: 4 PASS
- [ ] **Step 7: 수동 확인** — Run: `uv run buza dashboard` 후 브라우저에서 `http://localhost:8654` — 다크 테마·탭·차트 렌더 확인 (판단 기록은 아직 비어 있는 게 정상)
- [ ] **Step 8: Commit** — `git add -A && git commit -m "feat: 다크모드 대시보드 (lightweight-charts, 판단열람, 킬스위치)"`

---

### Task 9: KIS 모의투자 통합 테스트 (실계정 필요 — 사용자 키 준비 후)

**Files:**
- Create: `tests/integration/test_kis_live.py` (pytest 마커 `live`로 기본 제외)
- Modify: `pyproject.toml` (`[tool.pytest.ini_options] markers = ["live: 실계정 통합 테스트"]`, `addopts = "-m 'not live'"`)

**Interfaces:**
- Consumes: `.env`의 실제 모의투자 앱키 (KIS Developers에서 모의투자용으로 발급한 키)

- [ ] **Step 1: 통합 테스트 작성**

```python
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
```

- [ ] **Step 2: 미국장 시간에 실행** — Run: `uv run pytest -m live -v` (모의투자는 정규장 시간에만 체결/접수됨. 장 마감 시간대면 접수 거부 메시지를 확인하고 다음 장 시간에 재시도)
  Expected: 3 PASS. **실패 시 응답 JSON을 그대로 읽고 Task 3의 필드명/TR ID를 실물에 맞게 수정**
- [ ] **Step 3: Commit** — `git add -A && git commit -m "test: KIS 모의투자 통합 테스트 (live 마커)"`

---

### Task 10: alienware 배포 (systemd timer + 대시보드 서비스)

**Files:**
- Create: `deploy/buza-daily.service`, `deploy/buza-daily.timer`, `deploy/buza-dashboard.service`, `deploy/deploy.sh`, `README.md`

**Interfaces:**
- Consumes: 완성된 패키지 전체, alienware의 Ollama(localhost:11434)

- [ ] **Step 1: systemd 유닛 작성**

`deploy/buza-daily.service`:

```ini
[Unit]
Description=buza daily trading pipeline
After=network-online.target ollama.service

[Service]
Type=oneshot
User=rainyforest23
WorkingDirectory=/home/rainyforest23/buza
ExecStart=/home/rainyforest23/.local/bin/uv run buza run-daily
TimeoutStartSec=3600
```

`deploy/buza-daily.timer` (23:35 KST는 서머타임/표준시 모두 미국장 개장 직후):

```ini
[Unit]
Description=buza daily at 23:35 KST Mon-Fri

[Timer]
OnCalendar=Mon..Fri 23:35 Asia/Seoul
Persistent=false

[Install]
WantedBy=timers.target
```

`deploy/buza-dashboard.service`:

```ini
[Unit]
Description=buza dashboard
After=network-online.target

[Service]
User=rainyforest23
WorkingDirectory=/home/rainyforest23/buza
ExecStart=/home/rainyforest23/.local/bin/uv run buza dashboard
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

`deploy/deploy.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail
ssh alienware bash -s <<'EOF'
set -euo pipefail
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
if [ ! -d ~/buza ]; then git clone https://github.com/RainyForest23/buza.git ~/buza; fi
cd ~/buza && git pull
~/.local/bin/uv python install 3.12
~/.local/bin/uv sync
sudo cp deploy/buza-daily.service deploy/buza-daily.timer deploy/buza-dashboard.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now buza-daily.timer buza-dashboard.service
systemctl list-timers buza-daily.timer --no-pager
EOF
```

- [ ] **Step 2: README 작성** — 프로젝트 개요, 아키텍처 다이어그램(텍스트), 설치(.env 작성법 포함), `buza run-daily`/`dashboard`/`kill` 사용법, 모의→실전 전환 절차(config.toml `mode = "real"` + 실전 앱키 교체), 면책 문구. 스펙 문서 링크.
- [ ] **Step 3: 배포 실행** — Run: `bash deploy/deploy.sh` (sudo 비밀번호 필요 시 사용자에게 안내). 서버의 `~/buza/.env`는 **수동으로 작성**(시크릿은 git에 없음): `ssh alienware 'test -f ~/buza/.env'`로 존재 확인, 없으면 사용자에게 키 입력 요청.
- [ ] **Step 4: 배포 검증** — Run: `ssh alienware 'cd ~/buza && ~/.local/bin/uv run pytest -q'` → 전부 PASS. `curl -s http://alienware:8654/api/status` → JSON 응답 확인 (대시보드 포트가 방화벽에 막히면 `sudo ufw allow 8654` 안내)
- [ ] **Step 5: 수동 1회 실행** — Run: `ssh alienware 'sudo systemctl start buza-daily.service && journalctl -u buza-daily -n 50 --no-pager'` — gemma4 판단 1사이클이 끝까지 도는지 확인 (LLM 추론으로 종목당 수 분~수십 분 소요 가능)
- [ ] **Step 6: Commit & push** — `git add -A && git commit -m "chore: alienware 배포 (systemd timer/dashboard)" && git push`

---

## Self-Review 결과

- **스펙 커버리지**: 데일리 사이클(Task 5·7), 리스크 게이트 4항목(Task 4·7), 메모리 L1 저널(Task 2·7)·L2 교훈(Task 6), KIS 모의/실전 전환(Task 3), 대시보드 차트/판단열람/킬스위치(Task 8), 배포(Task 10) — Phase 1 범위 전부 매핑됨. 텐버거 트래커·캐릭터 씬은 Phase 2/3으로 스펙에서 명시적으로 제외됨. 대시보드의 "포지션·수익률 커브"는 잔고 스냅샷 누적이 필요해 Phase 1에서는 주문 마커·판단 열람까지만 구현하고 수익률 커브는 Phase 2 시작 시 잔고 스냅샷 테이블과 함께 추가한다(스펙 7절의 부분 이연 — 의도적).
- **플레이스홀더**: 외부 시스템 실물 대조가 필요한 두 곳(Task 5 Step 5의 DEFAULT_CONFIG 키, Task 9 Step 2의 잔고 필드명)은 구체적 검증 커맨드와 수정 지침으로 명시 — TBD 아님.
- **타입 일관성**: `Settings`(Task 1) ↔ 전 태스크 공유, `OrderResult`/`place_order` 시그니처(Task 3) ↔ FakeBroker(Task 7), `Decision`(Task 5) ↔ pipeline(Task 7), `Store` 메서드(Task 2) ↔ risk/pipeline/dashboard 사용처 대조 완료.
