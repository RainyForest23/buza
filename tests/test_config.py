import re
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
    cfg.write_text(
        'mode = "yolo"\ntickers = []\nper_ticker_budget_usd = 1.0\n'
        'max_orders_per_day = 1\nmax_total_exposure_usd = 1.0\n'
        'deep_think_llm = "g"\nquick_think_llm = "q"\ndb_path = "t.db"\ndashboard_port = 1\n'
    )
    import pytest
    with pytest.raises(ValueError):
        load_settings(cfg)


def test_kis_keys_selected_by_mode(tmp_path, monkeypatch):
    """실전·모의 키를 함께 둬도 mode가 고른 쪽만 쓰인다."""
    from buza.config import load_settings
    for k in ["KIS_APP_KEY", "KIS_APP_SECRET", "KIS_CANO", "KIS_ACNT_PRDT_CD"]:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr("buza.config.load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("ALPHA_VANTAGE_API_KEY", "av")
    for prefix in ["PAPER", "REAL"]:
        monkeypatch.setenv(f"KIS_{prefix}_APP_KEY", f"{prefix}-key")
        monkeypatch.setenv(f"KIS_{prefix}_APP_SECRET", f"{prefix}-secret")
        monkeypatch.setenv(f"KIS_{prefix}_CANO", "11111111" if prefix == "PAPER" else "22222222")
        monkeypatch.setenv(f"KIS_{prefix}_ACNT_PRDT_CD", "01")
    base = (Path(__file__).resolve().parents[1] / "config.toml").read_text()
    for mode, key, cano in [("paper", "PAPER-key", "11111111"), ("real", "REAL-key", "22222222")]:
        cfg = tmp_path / f"{mode}.toml"
        cfg.write_text(re.sub(r'^mode = "\w+"', f'mode = "{mode}"', base, flags=re.M))
        s = load_settings(cfg)
        assert (s.kis_app_key, s.kis_cano) == (key, cano)


def test_kis_keys_missing_is_empty_not_crash(tmp_path, monkeypatch):
    """KIS 키가 없어도 설정 로드는 된다 (dry-run용)."""
    from buza.config import load_settings
    monkeypatch.setattr("buza.config.load_dotenv", lambda *a, **k: None)
    for k in list(__import__("os").environ):
        if k.startswith("KIS_"):
            monkeypatch.delenv(k)
    monkeypatch.setenv("ALPHA_VANTAGE_API_KEY", "av")
    s = load_settings(Path(__file__).resolve().parents[1] / "config.toml")
    assert s.kis_app_key == ""
