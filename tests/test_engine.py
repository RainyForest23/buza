from buza.engine import extract_action


def test_extract_plain():
    assert extract_action("FINAL TRANSACTION PROPOSAL: **BUY**") == "BUY"


def test_extract_last_wins():
    assert extract_action("initially BUY but risks... final: SELL") == "SELL"


def test_extract_missing_defaults_hold():
    assert extract_action("시장이 불확실합니다") == "HOLD"


def test_extract_none_input():
    assert extract_action(None) == "HOLD"
