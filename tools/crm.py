"""
FinServe — Mock CRM client lookup.
In production: API call to Salesforce / HubSpot / core banking system.
"""

# Simulated CRM database keyed by sender email
_CRM_DATABASE = {
    "m.kowalski@techsolutions.pl": {
        "client_id": "C-10041",
        "name": "Marek Kowalski",
        "company": "TechSolutions Sp. z o.o.",
        "segment": "SME",
        "tier": "standard",
        "nip": "7272123456",
        "active_contracts": ["SME-2026-0341"],
        "total_loan_value_pln": 350000,
        "account_manager": "Jan Nowicki",
        "client_since": "2024-11-01",
        "preferred_language": "pl",
        "risk_rating": "B+",
    },
    "anna.nowak@gmail.com": {
        "client_id": "C-78945",
        "name": "Anna Nowak",
        "company": None,
        "segment": "retail",
        "tier": "standard",
        "active_contracts": ["RET-2025-7894"],
        "total_loan_value_pln": 25000,
        "account_manager": None,
        "client_since": "2025-03-15",
        "preferred_language": "pl",
        "risk_rating": "A",
    },
    "p.wisniewski@budpol.com": {
        "client_id": "C-20033",
        "name": "Piotr Wiśniewski",
        "company": "BudPol Sp. z o.o.",
        "segment": "SME",
        "tier": "VIP",
        "nip": "6612345678",
        "active_contracts": ["FIN-2024-8821", "FIN-2025-1102"],
        "total_loan_value_pln": 1200000,
        "account_manager": "Monika Zielińska",
        "client_since": "2023-06-01",
        "preferred_language": "pl",
        "risk_rating": "A+",
    },
    "k.wrobel@prywatna.pl": {
        "client_id": "C-54321",
        "name": "Katarzyna Wróbel",
        "company": None,
        "segment": "retail",
        "tier": "standard",
        "active_contracts": ["RET-2025-4412"],
        "total_loan_value_pln": 18000,
        "account_manager": None,
        "client_since": "2025-07-20",
        "preferred_language": "pl",
        "risk_rating": "A",
    },
}


def get_client(email: str) -> dict | None:
    """Return client profile by email, or None if not found."""
    if not email:
        return None
    return _CRM_DATABASE.get(email.lower().strip())


def format_crm_context(client: dict | None) -> str:
    """Format CRM data for injection into Claude's system prompt."""
    if not client:
        return "CRM STATUS: Client not found — possible new prospect, spam, or unknown sender."

    lines = ["CLIENT PROFILE (from CRM — use this to personalize your response):"]
    lines.append(f"  ID: {client['client_id']} | Segment: {client['segment'].upper()} | Tier: {client.get('tier', 'standard').upper()} | Risk: {client.get('risk_rating', 'N/A')}")
    if client.get("company"):
        lines.append(f"  Company: {client['company']} (NIP: {client.get('nip', 'N/A')})")
    lines.append(f"  Client since: {client.get('client_since', 'N/A')}")
    if client.get("active_contracts"):
        lines.append(f"  Active contracts: {', '.join(client['active_contracts'])}")
    if client.get("total_loan_value_pln"):
        lines.append(f"  Total loan exposure: {client['total_loan_value_pln']:,} PLN")
    if client.get("account_manager"):
        lines.append(f"  Account manager: {client['account_manager']} (CC on complex issues)")

    # VIP escalation hint
    if client.get("tier") == "VIP":
        lines.append("  ⚠ VIP CLIENT — prioritize response, consider escalating to account manager")

    return "\n".join(lines)
