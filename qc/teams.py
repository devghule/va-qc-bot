"""Build and send the Microsoft Teams message (Adaptive Card) for one client."""
import time

import requests

MAX_SHOWN = 10          # Teams limits message size; list the first N, summarise the rest


def build_card(client_name: str, findings: list[dict]) -> dict:
    """findings: dicts with id, rule, lead_id, va_name, evidence. Returns the webhook payload."""
    shown = findings[:MAX_SHOWN]
    body: list[dict] = [
        {"type": "TextBlock", "size": "Medium", "weight": "Bolder",
         "text": f"QC report: {client_name}"},
        {"type": "TextBlock", "wrap": True,
         "text": f"{len(findings)} open finding(s) need attention."},
    ]
    for f in shown:
        body.append({"type": "Container", "separator": True, "items": [
            {"type": "TextBlock", "weight": "Bolder", "wrap": True,
             "text": f"F-{f['id']} · {f['rule']} · Lead {f['lead_id']} ({f['va_name']})"},
            {"type": "TextBlock", "wrap": True, "isSubtle": True, "text": f["evidence"]},
        ]})
    if len(findings) > MAX_SHOWN:
        body.append({"type": "TextBlock", "wrap": True,
                     "text": f"+{len(findings) - MAX_SHOWN} more in the dashboard."})
    body.append({"type": "TextBlock", "wrap": True, "separator": True,
                 "text": "Disagree? Reply with the finding ID (e.g. F-12) and your proof."})
    return {"type": "message", "attachments": [{
        "contentType": "application/vnd.microsoft.card.adaptive",
        "content": {"$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard", "version": "1.4", "body": body}}]}


def post_card(url: str, card: dict, tries: int = 3) -> None:
    """POST with exponential backoff. Raises after the last failed attempt."""
    for n in range(1, tries + 1):
        try:
            r = requests.post(url, json=card, timeout=10)
            r.raise_for_status()
            return
        except requests.RequestException:
            if n == tries:
                raise
            time.sleep(2 ** n)
