from qc.dispute import apply_policy, validate_verdict

FACTS = ["First contact after 30.0h (limit 24h).", "Reached after two attempts, wants brochure", "2026-12-07T06:18:00+00:00"]


def ok(**kw):
    base = {"verdict": "UPHELD", "reasoning": "Contact took 30h.", "evidence_quotes": ["First contact after 30.0h"]}
    return {**base, **kw}


def test_valid_upheld_is_accepted():
    v, _, _, problem = validate_verdict(ok(), FACTS)
    assert v == "UPHELD" and problem is None


def test_fabricated_quote_is_downgraded():
    v, _, _, problem = validate_verdict(ok(evidence_quotes=["VA called at 9am"]), FACTS)
    assert v == "NEEDS_HUMAN" and "not found" in problem


def test_missing_quotes_downgraded():
    assert validate_verdict(ok(evidence_quotes=[]), FACTS)[0] == "NEEDS_HUMAN"


def test_invalid_verdict_rejected():
    assert validate_verdict(ok(verdict="APPROVE"), FACTS)[0] == "NEEDS_HUMAN"


def test_garbage_is_rejected_without_crashing():
    for junk in (None, "text", [], {"verdict": "UPHELD"}):
        assert validate_verdict(junk, FACTS)[0] == "NEEDS_HUMAN"


def test_needs_human_needs_no_quotes():
    v, _, _, problem = validate_verdict(ok(verdict="NEEDS_HUMAN", evidence_quotes=[]), FACTS)
    assert v == "NEEDS_HUMAN" and problem is None


def test_injected_withdrawn_is_blocked_when_rule_still_fails():
    # Agent was tricked into WITHDRAWN with a real quote, but the data still violates the rule.
    v, _, _, _ = validate_verdict(ok(verdict="WITHDRAWN", evidence_quotes=["Reached after two attempts"]), FACTS)
    assert v == "WITHDRAWN"
    assert apply_policy(v, rule_still_fails=True)[0] == "NEEDS_HUMAN"


def test_withdrawn_allowed_when_rule_now_passes():
    assert apply_policy("WITHDRAWN", rule_still_fails=False) == ("WITHDRAWN", None)
