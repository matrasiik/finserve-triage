"""
FinServe — ticket auto-dispatch logic.

Rules:
- AUTO-SEND:   LOW priority + positive/neutral sentiment + category on safe list
- HUMAN REVIEW: HIGH priority, angry/frustrated, complaint, fee dispute, account_management
"""

from datetime import datetime

# Categories eligible for auto-send (only when other conditions are also met)
AUTO_SEND_CATEGORIES = {
    "early_repayment",
    "documentation_required",
    "disbursement",
    "payment_repayment",
    "loan_application_status",
}

# Categories that always require a human agent
HUMAN_REQUIRED_CATEGORIES = {
    "complaint",
    "fees_interest",
    "account_management",
}


def decide_dispatch(result: dict) -> dict:
    """
    Returns a dict with:
      - action: 'auto_send' | 'human_review'
      - reason: why this decision was made
    """
    priority = result.get("priority", "")
    sentiment = result.get("sentiment", "")
    category = result.get("category", "")

    # Always escalate to human review
    if priority == "high":
        return {"action": "human_review", "reason": f"HIGH priority — requires agent review"}

    if sentiment in ("angry", "frustrated"):
        return {"action": "human_review", "reason": f"Client is {sentiment} — escalation risk"}

    if category in HUMAN_REQUIRED_CATEGORIES:
        return {"action": "human_review", "reason": f"Category '{category}' always requires an agent"}

    # Auto-send: low priority + positive/neutral sentiment + safe category
    if priority == "low" and sentiment in ("positive", "neutral") and category in AUTO_SEND_CATEGORIES:
        return {"action": "auto_send", "reason": f"Standard enquiry — LOW/{sentiment}/{category}"}

    # Medium priority — human review to be safe
    return {"action": "human_review", "reason": f"MEDIUM priority — agent review recommended"}


def mock_send_email(result: dict) -> dict:
    """
    Simulates sending an email to the client.
    In production: SMTP / SendGrid / Gmail API.
    """
    sent_at = datetime.utcnow().isoformat()
    print(f"  [AUTO-SEND] -> {result.get('sender_email')} | {result.get('original_subject')[:50]}")
    return {
        "sent": True,
        "sent_at": sent_at,
        "to": result.get("sender_email"),
        "method": "mock_smtp"
    }


def dispatch(result: dict) -> dict:
    """
    Main function: makes the dispatch decision and executes the action.
    Returns the result dict with an added 'dispatch' field.
    """
    decision = decide_dispatch(result)

    if decision["action"] == "auto_send":
        send_result = mock_send_email(result)
        result["dispatch"] = {**decision, **send_result, "status": "sent"}
    else:
        result["dispatch"] = {**decision, "status": "pending_review", "sent": False}

    return result
