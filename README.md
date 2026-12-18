# buza — TradingAgents 기반 미국주식 자동투자 에이전트

## 프로젝트 개요

**buza**는 로컬 Ollama LLM을 활용한 미국주식 자동투자 에이전트입니다. 매일 정해진 시간에 1회 판단 사이클을 실행하여 종목별 투자 신호를 생성하고, 리스크 게이트를 통해 손실을 제어한 후, KIS(한국투자증권) 주문 API로 실행하며, 판단과 결과를 SQLite에 기록합니다. 다크모드 웹 대시보드에서 포지션·판단 히스토리를 실시간 조회하고, 긴급 상황에 킬스위치를 통해 거래를 중단할 수 있습니다.

**버전**: Phase 1 — 데일리 사이클, 리스크 게이트, 메모리 시스템(L1, L2는 모듈만 존재), 모의/실전 전환 기능

---

## 아키텍처

```
┌─────────────────────────────────────────────────────────┐
│                                                           │
│  systemd timer (Mon-Fri 23:35 KST)                      │
│            ↓                                              │
│  ┌────────────────────────────────────────────┐         │
│  │  LLM Trading Engine (Ollama gemma4)        │         │
│  │  └─ 종목별 판단 생성 (buy/hold/sell)      │         │
│  │     (Memory L1 저널 기록; L2 교훈 연동은 Phase 2) │         │
│  └────────────┬─────────────────────────────┘         │
│               ↓                                          │
│  ┌────────────────────────────────────────────┐         │
│  │  Risk Gate                                  │         │
│  │  • 킬스위치                                │         │
│  │  • 1일 최대 주문 횟수                      │         │
│  │  • 종목당 예산                             │         │
│  │  • 총 노출 한도 (당일 제출 매수 포함)     │         │
│  │  • 이미 보유 종목 추가매수 금지            │         │
│  │  • 가격 이상(0/NaN) 시 거부                │         │
│  │  • 판단/주문 실패 시 무거래                │         │
│  └────────────┬─────────────────────────────┘         │
│               ↓                                          │
│  ┌────────────────────────────────────────────┐         │
│  │  KIS Order API (Broker)                    │         │
│  │  └─ 모의/실전 주문 실행                   │         │
│  └────────────┬─────────────────────────────┘         │
│               ↓                                          │
│  ┌────────────────────────────────────────────┐         │
│  │  SQLite Store                              │         │
│  │  • Decisions (판단 기록)                   │         │
│  │  • Orders (주문 기록)                      │         │
│  │  • MemoryL1/L2 (저널/교훈)                │         │
│  └────────────────────────────────────────────┘         │
│               ↑                                          │
│  ┌────────────┴────────────────────────────┐           │
│  │  Web Dashboard (포트 8654, 다크모드)    │           │
│  │  ┌──────────────────────────────────┐  │           │
│  │  │ • 포지션 조회 (실시간)           │  │           │
│  │  │ • 판단 히스토리 (최근 N건)       │  │           │
│  │  │ • 주문 기록 (필터링)             │  │           │
│  │  │ • 킬스위치 (거래 중단 on/off)    │  │           │
│  │  └──────────────────────────────────┘  │           │
│  └────────────────────────────────────────┘           │
│                                                           │
└─────────────────────────────────────────────────────────┘
```

---

## 설치

### 요구사항

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) 패키지 관리자
- Ollama (로컬 실행, 포트 11434)
- 한국투자증권 API 인증서 (모의 또는 실전)
- Alpha Vantage API 키 (필수)

### 단계별 설치

1. **저장소 클론**
   ```bash
   git clone https://github.com/RainyForest23/buza.git
   cd buza
   ```

2. **의존성 설치**
   ```bash
   uv sync
   ```

3. **환경 설정**
   ```bash
   # .env 파일 생성 (또는 .env.example 복사)
   cp .env.example .env
   ```

   `.env` 파일에 다음 항목을 작성합니다:
   - `KIS_PAPER_APP_KEY` / `KIS_PAPER_APP_SECRET`: 모의투자 앱 키·시크릿
   - `KIS_PAPER_CANO` / `KIS_PAPER_ACNT_PRDT_CD`: 모의투자 계좌번호 앞 8자리 / 뒤 2자리
   - `KIS_REAL_APP_KEY` / `KIS_REAL_APP_SECRET` / `KIS_REAL_CANO` / `KIS_REAL_ACNT_PRDT_CD`: 실전 계좌 (선택)
   - 두 세트를 함께 둬도 `config.toml`의 `mode`가 고른 쪽만 쓰입니다. 접두어 없는 예전 이름(`KIS_APP_KEY` 등)도 대체값으로 읽습니다.
   - `ALPHA_VANTAGE_API_KEY`: AlphaVantage API 키 (필수)
   - `OLLAMA_BASE_URL`: Ollama 서버 주소 (기본값: `http://localhost:11434/v1` — 경로 `/v1` 필수)

4. **설정 파일 확인**
   ```bash
   cat config.toml
   ```

   주요 설정 항목:
   - `mode`: "paper" (모의투자) 또는 "real" (실전)
   - `tickers`: 투자 대상 종목 (예: ["AAPL", "MSFT", "GOOGL"])
   - `per_ticker_budget_usd`: 종목당 최대 투입 금액
   - `max_orders_per_day`: 1일 최대 주문 횟수
   - `max_total_exposure_usd`: 총 노출 한도 (당일 제출 매수 포함)
   - `dashboard_host`: 대시보드 바인딩 주소 (기본 `0.0.0.0`으로 LAN 공개 — 실전 전환 전 `127.0.0.1` + SSH 터널 권장)
   - `dashboard_port`: 대시보드 포트

---

## 사용법

### 데일리 사이클 수동 실행
```bash
uv run buza run-daily
```
- 모든 종목에 대해 LLM 판단 생성, 리스크 게이트 적용, 주문 실행
- SQLite에 판단 및 주문 기록 저장
- **체결 확인 관련 주의**: 여기서 기록되는 주문 상태는 "제출됨(submitted)"이며 실제 체결(fill)을 의미하지 않습니다. 제출과 체결은 별개이며, 체결 여부를 조회해 반영하는 리컨실 로직은 Phase 2 예정입니다.

### 대시보드 시작
```bash
uv run buza dashboard
```
- 웹 서버 시작 (기본 포트: 8654)
- 브라우저: `http://localhost:8654`
- 실시간 포지션, 판단 히스토리, 킬스위치 UI 제공

### 킬스위치 제어
```bash
# 거래 중단
uv run buza kill on

# 거래 재개
uv run buza kill off
```

### 테스트 실행
```bash
# 단위/통합 테스트 (모의 모드)
uv run pytest

# KIS 실전 통합 테스트 (설정에 따라 모의/실전 구분)
uv run pytest -m live
```

---

## 메모리 시스템

- **L1 (판단 저널)**: 각 판단의 근거(rationale)와 에이전트 메시지가 SQLite `decisions`/`agent_messages` 테이블에 기록되어 대시보드에서 조회됩니다. 데일리 파이프라인에 연결되어 실제로 사용됩니다.
- **L2 (교훈 메모리, `src/buza/memory.py`)**: 청산된 거래의 상황과 손익을 요약해 교훈을 저장/조회하는 모듈(`reflect_on_closed_trade`, `lessons_context`)은 구현·테스트되어 있지만, 현재 `run_daily` 파이프라인에서 자동 호출되지 않습니다. 즉 LLM 판단에 과거 교훈이 자동으로 주입되지 않으며, 파이프라인 연결은 Phase 2로 예정되어 있습니다.

---

## 배포 (alienware 서버)

### 자동 배포

```bash
bash deploy/deploy.sh
```

이 스크립트는 다음을 자동으로 수행합니다:
1. 대상 서버에 `uv` 설치
2. `~/buza` 저장소 클론 또는 업데이트
3. Python 3.12 설치
4. 의존성 동기화 (`uv sync`)
5. systemd 유닛 파일 복사
6. systemd 재로드 및 타이머/대시보드 서비스 활성화
7. 타이머 상태 확인

### 서버 환경 설정

**중요**: 서버의 `.env` 파일은 **수동으로 생성**해야 합니다 (보안상 git에 미포함).

배포 후:
```bash
ssh alienware
# 서버 접속 후
vi ~/buza/.env
# 환경 변수 수동 작성
```

필요한 환경 변수는 `deploy/deploy.sh` 실행 전에 미리 준비해 두어야 합니다 (스크립트 자체는 `.env` 값을 입력받지 않습니다).

**참고**: `deploy/deploy.sh`는 원격 서버의 systemd 유닛 설치를 위해 `sudo`를 사용하므로 실행 중 서버의 sudo 비밀번호 프롬프트가 뜰 수 있습니다 (`ssh -t`로 TTY를 할당해 처리). 또한 이 스크립트는 원격 저장소의 기본 브랜치(main)를 `git pull`로 가져와 배포하므로, 실행 전 로컬 변경 사항을 main에 머지·푸시해야 합니다.

### systemd 타이머 설정

- **스케줄**: 평일(월-금) 23:35 KST (미국장 개장 직후)
- **서비스**: `buza-daily.service` (한 번 실행 후 종료)
- **대시보드**: `buza-dashboard.service` (지속 실행, 실패 시 자동 재시작)

상태 확인:
```bash
ssh alienware
systemctl list-timers buza-daily.timer
systemctl status buza-dashboard.service
```

---

## 모의 ↔ 실전 전환 절차

### 모의투자 모드 (기본)

1. `.env`의 `KIS_PAPER_*`에 **모의투자 앱키·모의 계좌** 입력
2. `config.toml`에서 `mode = "paper"` 설정
3. 충분한 기간 동안 성과 검증 (손실률, 승률, 드로우다운 등)

```bash
uv run pytest -m live
# 모의 통합 테스트로 파이프라인 검증
```

### 실전 모드 전환

**주의**: 이 작업은 실제 자본 손실을 초래할 수 있습니다. 반드시 아래 절차를 따릅니다.

1. **성과 검증**: 모의 모드에서 최소 4주(20 거래일) 이상 운영하여 성과 확인
2. **실전 키 확인**: `.env`에 `KIS_REAL_*` 4개 값이 들어 있는지 확인 (모의 키는 그대로 둬도 됨)
3. **설정 업데이트**:
   ```bash
   ssh alienware 'cd ~/buza && git pull'
   # 또는 수동 편집
   sed -i 's/mode = "paper"/mode = "real"/' ~/buza/config.toml
   ```
4. **대시보드 확인**: 대시보드에서 실전 모드 표시 확인 후 시작
5. **첫 거래 모니터링**: 첫 사이클 후 주문 확인 및 포지션 검증

---

## 면책 문구

**본 소프트웨어는 투자 자문(investment advice)이 아닙니다.**

이 프로젝트의 거래 결정은 자동화된 알고리즘에 기반하며, 시장 변동성, 예측 불가능한 뉴스 이벤트, 및 LLM의 판단 한계로 인해 손실을 초래할 수 있습니다.

**투자 손실에 대한 책임은 사용자 본인에게 있습니다.** 본 소프트웨어 제작자 및 배포자는 직접 또는 간접적 손해에 대해 책임을 지지 않습니다.

투자 결정 전에 자격 있는 금융 자문가와 상담하시기 바랍니다.

---

## 스펙 및 계획 문서

- **설계 문서**: [`docs/superpowers/specs/2026-08-26-buza-design.md`](docs/superpowers/specs/2026-08-26-buza-design.md)
- **Phase 1 계획**: [`docs/superpowers/plans/2026-08-26-phase1-daily-pipeline.md`](docs/superpowers/plans/2026-08-26-phase1-daily-pipeline.md)

---

## 기여 및 라이선스

이 프로젝트는 개인 연구 프로젝트입니다. 이슈 및 기여는 검토 후 수용됩니다.
