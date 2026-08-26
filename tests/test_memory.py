import dataclasses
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


def test_reflect_fallback_without_llm(tmp_path):
    # Ollama가 없어도 규칙 기반 교훈이 저장되어야 한다
    s = Store(tmp_path / "m.db"); s.init_db()
    settings_with_bad_url = dataclasses.replace(settings(tmp_path), ollama_base_url="http://127.0.0.1:9")
    lesson = reflect_on_closed_trade(settings_with_bad_url, s, "NVDA", "상황요약", -3.5)
    assert lesson
    assert s.lessons_for("NVDA")[0]["pnl_pct"] == -3.5
