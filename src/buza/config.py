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
    dashboard_host: str
    # 분석 종목 → 실제 주문 종목 (예: NVDA 분석 → NVDL 레버리지 매매). 없으면 동일 종목 매매
    trade_map: dict = field(default_factory=dict)
    # 주문 종목 → KIS 거래소 코드 (NASD/NYSE/AMEX). 없으면 NASD
    exchanges: dict = field(default_factory=dict)


def _kis_env(mode: str, name: str) -> str:
    """mode에 맞는 KIS 값을 읽는다: KIS_PAPER_* / KIS_REAL_* 우선, 없으면 예전 이름 KIS_*.

    실전·모의 키를 .env에 함께 둬도 config.toml의 mode가 고른 쪽만 쓰인다.
    값이 없으면 빈 문자열 — dry-run은 KIS 없이 돌아가고, KIS 호출은 인증 실패로 끝난다.
    """
    return os.environ.get(f"KIS_{mode.upper()}_{name}") or os.environ.get(f"KIS_{name}", "")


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
        kis_app_key=_kis_env(mode, "APP_KEY"),
        kis_app_secret=_kis_env(mode, "APP_SECRET"),
        kis_cano=_kis_env(mode, "CANO"),
        kis_acnt_prdt_cd=_kis_env(mode, "ACNT_PRDT_CD"),
        alpha_vantage_api_key=os.environ["ALPHA_VANTAGE_API_KEY"],
        ollama_base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
        deep_think_llm=cfg["deep_think_llm"],
        quick_think_llm=cfg["quick_think_llm"],
        db_path=Path(cfg["db_path"]),
        dashboard_port=int(cfg["dashboard_port"]),
        dashboard_host=cfg.get("dashboard_host", "127.0.0.1"),
        trade_map=dict(cfg.get("trade_map", {})),
        exchanges=dict(cfg.get("exchanges", {})),
    )
