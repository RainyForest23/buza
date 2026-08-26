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
        # NOTE: the installed tradingagents version (see task-5-report.md) has no
        # "online_tools" flag; DEFAULT_CONFIG's data_vendors already default to
        # yfinance (online) sources, so there is nothing to set here.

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
