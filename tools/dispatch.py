"""
FinServe — logika auto-dispatch ticketów.

Reguły:
- AUTO-SEND:   priorytet LOW + sentiment positive/neutral + kategoria z bezpiecznej listy
- HUMAN REVIEW: priorytet HIGH, angry/frustrated, skarga, spór o opłaty, account_management
"""

from datetime import datetime

# Kategorie które mogą być auto-wysłane (tylko jeśli spełnione też inne warunki)
AUTO_SEND_CATEGORIES = {
    "early_repayment",
    "documentation_required",
    "disbursement",
    "payment_repayment",
    "loan_application_status",
}

# Kategorie zawsze wymagające człowieka
HUMAN_REQUIRED_CATEGORIES = {
    "complaint",
    "fees_interest",
    "account_management",
}


def decide_dispatch(result: dict) -> dict:
    """
    Zwraca dict z:
      - action: 'auto_send' | 'human_review'
      - reason: dlaczego
    """
    priority = result.get("priority", "")
    sentiment = result.get("sentiment", "")
    category = result.get("category", "")

    # Zawsze human review
    if priority == "high":
        return {"action": "human_review", "reason": f"Priorytet HIGH — wymaga weryfikacji agenta"}

    if sentiment in ("angry", "frustrated"):
        return {"action": "human_review", "reason": f"Klient {sentiment} — ryzyko eskalacji"}

    if category in HUMAN_REQUIRED_CATEGORIES:
        return {"action": "human_review", "reason": f"Kategoria '{category}' zawsze wymaga agenta"}

    # Auto-send: low priority + pozytywny/neutralny + bezpieczna kategoria
    if priority == "low" and sentiment in ("positive", "neutral") and category in AUTO_SEND_CATEGORIES:
        return {"action": "auto_send", "reason": f"Standardowe zapytanie — LOW/{sentiment}/{category}"}

    # Medium priority — human review dla pewności
    return {"action": "human_review", "reason": f"Priorytet MEDIUM — weryfikacja zalecana"}


def mock_send_email(result: dict) -> dict:
    """
    Symuluje wysłanie emaila do klienta.
    W produkcji: SMTP / SendGrid / Gmail API.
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
    Główna funkcja: decyduje i wykonuje akcję.
    Zwraca wynik z dodanym polem 'dispatch'.
    """
    decision = decide_dispatch(result)

    if decision["action"] == "auto_send":
        send_result = mock_send_email(result)
        result["dispatch"] = {**decision, **send_result, "status": "sent"}
    else:
        result["dispatch"] = {**decision, "status": "pending_review", "sent": False}

    return result
