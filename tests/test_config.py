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
