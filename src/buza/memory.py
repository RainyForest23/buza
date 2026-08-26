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
