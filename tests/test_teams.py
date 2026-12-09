from qc.teams import MAX_SHOWN, build_card


def finding(i):
    return {"id": i, "rule": "R1", "lead_id": i, "va_name": "Asha", "evidence": f"late {i}"}


def test_card_is_adaptive_card_payload():
    card = build_card("Acme", [finding(1)])
    att = card["attachments"][0]
    assert card["type"] == "message"
    assert att["contentType"] == "application/vnd.microsoft.card.adaptive"
    assert att["content"]["type"] == "AdaptiveCard"


def test_card_mentions_finding_id_and_evidence():
    text = str(build_card("Acme", [finding(7)]))
    assert "F-7" in text and "late 7" in text


def test_card_caps_findings_and_summarises_rest():
    text = str(build_card("Acme", [finding(i) for i in range(1, 16)]))
    assert f"F-{MAX_SHOWN}" in text and f"F-{MAX_SHOWN + 1}" not in text
    assert "+5 more" in text
