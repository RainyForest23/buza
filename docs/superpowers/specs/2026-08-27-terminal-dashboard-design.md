# buza 터미널 대시보드 재설계 스펙

날짜: 2026-08-27 / 상태: 승인됨 (사용자 확인)

## 목표
대시보드를 트레이딩 터미널 스타일(현대적 분석 디자인)로 재구성.
기능 4종 추가: 포트폴리오 패널, 워치리스트 시세표, 수익률 커브, 기술 지표(MA20/60, RSI14).

## 접근
바닐라 JS + CSS Grid 유지 (프레임워크·빌드 도구 없음). lightweight-charts 계속 사용.

## 레이아웃 (3컬럼 그리드, 모바일은 세로 스택)
- 좌: 워치리스트 테이블 — 탭 전체 종목(분석 9 + 레버리지 5)의 현재가·전일 대비 등락률·최신 판단 액션. 행 클릭 시 차트 전환. 레버리지 ETF 행은 원종목 판단을 표시
- 중앙: 메인 차트(캔들+MA20/60 오버레이+거래량) + RSI(14) 서브차트(높이 ~100px, 시간축 동기화) + 인터벌 버튼
- 우: 포트폴리오 패널(포지션 목록: 수량·평단·현재가·평가손익, 총 평가액, 노출/한도 게이지) + 수익률 커브 미니 라인차트 + 킬스위치·모드 뱃지
- 하단: 판단 기록 (기존 토론 뷰어 유지)

## 디자인 언어
기존 TradingView 다크 팔레트(#131722/#1e222d/#26a69a/#ef5350) 유지, 밀도 상향.
숫자는 tabular-nums 모노스페이스, 등락 배지 색 일관, 얇은 패널 보더. 그라데이션·이모지 없음.

## 백엔드
- `store.py`: `snapshots(run_date UNIQUE, total_value)` 테이블 + `add_snapshot`(UPSERT)/`snapshots()` 메서드
- `portfolio.py` (신규): 주문 저널 집계 헬퍼
  - `positions_from_journal(store, price_fn, modes)` — submitted 주문 누적으로 포지션 계산 (SimBroker.balance가 이를 재사용)
  - `equity_from_journal(store, settings, price_fn)` — 현금(초기자본 max_total_exposure_usd − Σ매수 + Σ매도) + 평가액 = 총자산
- `app.py` 신규 엔드포인트 (모두 60초 캐시):
  - `GET /api/watchlist` → [{ticker, price, change_pct, action}] (전일 대비, 최신 판단; ETF는 원종목 판단 역매핑)
  - `GET /api/portfolio` → {positions, total_value, exposure, cap} — KIS 키가 실키면 broker.balance() 우선, 실패/플레이스홀더 시 저널 집계 폴백
  - `GET /api/equity` → [{date, value}] 스냅샷 시계열
  - `GET /` 에 Cache-Control: no-cache (배포 즉시 반영)
- `pipeline.py`: run_daily 말미에 당일 equity 스냅샷 기록 (실패해도 run 결과에 영향 없음)

## 프론트 지표 계산
- MA20/60: 캔들 close 단순이동평균, 라인 시리즈 오버레이 (앞쪽 미충족 구간은 생략)
- RSI(14): Wilder 방식, 서브차트 라인 + 30/70 기준선. 메인 차트와 visible range 상호 동기화

## 에러 처리
- 시세 실패 종목은 워치리스트에 "—" 표시, 나머지 정상 렌더
- 포트폴리오/워치리스트/에쿼티 API는 실패 시 빈 값 반환 (대시보드는 콘솔 로그만)

## 테스트
- store: 스냅샷 UPSERT/조회
- portfolio: 저널 → 포지션/총자산 계산 (매수·매도·실패주문 제외)
- app: watchlist/portfolio/equity 엔드포인트 (quotes monkeypatch)
- pipeline: run_daily 후 스냅샷 1건 기록
