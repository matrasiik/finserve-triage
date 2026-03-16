"""
FinServe Support Ticket AI Triage Tool
Full pipeline:
  1. Duplicate detection     (DB query — no API cost)
  2. Auto-acknowledge        (mock email send)
  3. Spam pre-filter         (Claude Haiku — fast, cheap)
  4. CRM lookup              (in-memory mock)
  5. Sender history          (DB query)
  6. RAG context             (ChromaDB semantic search)
  7. Full triage             (Claude Haiku — category, priority, draft)
  8. Tone check              (Claude Haiku — only for auto_send candidates)
  9. Dispatch decision       (rule-based)
  10. Save to DB

Usage:
    py tools/triage_ticket.py --ticket data/sample_tickets.json --id TKT-001
    py tools/triage_ticket.py --text "Nie mogę się zalogować" --sender "Jan Kowalski"
    py tools/triage_ticket.py --ticket data/sample_tickets.json --id TKT-001 --variant empathetic
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from tools.db import save_result, get_sender_history, check_duplicate
from tools.search_kb import search_kb, search_templates
from tools.dispatch import dispatch
from tools.crm import get_client, format_crm_context

load_dotenv()

ROOT = Path(__file__).parent.parent

# ---------------------------------------------------------------------------
# A/B Prompt Variants
# ---------------------------------------------------------------------------

PROMPT_VARIANTS = {
    "default": {
        "tone_instruction": "Use a warm but professional tone. Address the client by first name.",
        "response_style": "Be concise and solution-focused. Provide clear next steps.",
    },
    "empathetic": {
        "tone_instruction": "Lead with strong empathy and understanding before moving to solutions. Acknowledge the inconvenience explicitly.",
        "response_style": "Use a conversational, personal tone. Show the client they matter, not just their issue.",
    },
    "formal": {
        "tone_instruction": "Use formal Polish business language (Szanowny Panie/Szanowna Pani). Maintain professional distance.",
        "response_style": "Structure the response with numbered points. Reference contract/case numbers explicitly.",
    },
}

# ---------------------------------------------------------------------------
# Tool schemas for Claude
# ---------------------------------------------------------------------------

SPAM_TOOL = {
    "name": "classify_spam",
    "description": "Classify whether a support ticket is spam/automated junk or a legitimate customer inquiry.",
    "input_schema": {
        "type": "object",
        "properties": {
            "is_spam": {
                "type": "boolean",
                "description": "True if spam, marketing, phishing, or automated junk. False if real customer inquiry."
            },
            "reason": {
                "type": "string",
                "description": "Brief one-sentence reason."
            }
        },
        "required": ["is_spam", "reason"]
    }
}

TRIAGE_TOOL = {
    "name": "triage_ticket",
    "description": "Classify and triage a support ticket, then draft a response.",
    "input_schema": {
        "type": "object",
        "properties": {
            "category": {
                "type": "string",
                "enum": [
                    "loan_application_status",
                    "documentation_required",
                    "payment_repayment",
                    "disbursement",
                    "fees_interest",
                    "complaint",
                    "account_management",
                    "early_repayment",
                    "other"
                ],
                "description": "The primary category of this support ticket."
            },
            "priority": {
                "type": "string",
                "enum": ["high", "medium", "low"],
                "description": "Urgency level based on client impact and regulatory risk."
            },
            "sentiment": {
                "type": "string",
                "enum": ["positive", "neutral", "frustrated", "angry"],
                "description": "Detected emotional tone of the client."
            },
            "summary": {
                "type": "string",
                "description": "One-sentence summary of the core issue."
            },
            "suggested_assignee": {
                "type": "string",
                "enum": ["credit_ops", "client_support", "finance", "compliance"],
                "description": "Which team should handle this ticket."
            },
            "estimated_resolution_time": {
                "type": "string",
                "description": "Estimated time to resolve, e.g. '2h', '24h', '3 business days'."
            },
            "kb_articles": {
                "type": "array",
                "items": {"type": "string"},
                "description": "List of relevant KB article IDs and titles."
            },
            "draft_response": {
                "type": "string",
                "description": "Complete, professional draft response. Write in the same language as the ticket."
            }
        },
        "required": [
            "category", "priority", "sentiment", "summary",
            "suggested_assignee", "estimated_resolution_time",
            "kb_articles", "draft_response"
        ]
    }
}

TONE_TOOL = {
    "name": "evaluate_tone",
    "description": "Evaluate whether a draft customer response meets FinServe quality standards.",
    "input_schema": {
        "type": "object",
        "properties": {
            "score": {
                "type": "integer",
                "minimum": 1,
                "maximum": 10,
                "description": "Quality score: 1=very poor, 10=excellent. Consider tone, empathy, clarity, actionability."
            },
            "is_ok": {
                "type": "boolean",
                "description": "True if draft is ready to send without agent review."
            },
            "issues": {
                "type": "array",
                "items": {"type": "string"},
                "description": "List of specific issues found (empty if none)."
            }
        },
        "required": ["score", "is_ok", "issues"]
    }
}

# ---------------------------------------------------------------------------
# Pipeline step: Spam check
# ---------------------------------------------------------------------------

def check_spam(ticket: dict, client) -> dict | None:
    """Quick spam pre-filter. Returns spam info if spam, None if legitimate."""
    subject = ticket.get("subject", "")
    body = ticket.get("body", "")[:600]

    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=256,
        system=(
            "You are a spam filter for FinServe, a financial services company. "
            "Your job is to filter obvious junk — NOT to block legitimate customer requests.\n\n"
            "SPAM (mark as spam): unsolicited marketing offers, commercial newsletters, recruitment emails, "
            "prize/lottery notifications, phishing attempts pretending to be FinServe, "
            "automated promotional bulk mail, completely off-topic messages.\n\n"
            "NOT SPAM (let through): any message from a real customer asking about their loan, account, payment, "
            "fees, complaints, documents, or FinServe services — even if the topic is sensitive (e.g. account "
            "number change, fraud reports, security concerns, unusual requests). "
            "If a customer is ASKING about a suspicious SMS or prize they received, that is a legitimate security "
            "inquiry — NOT spam. When in doubt, classify as NOT spam."
        ),
        tools=[SPAM_TOOL],
        tool_choice={"type": "tool", "name": "classify_spam"},
        messages=[{"role": "user", "content": f"Subject: {subject}\n\n{body}"}]
    )

    block = next(b for b in response.content if b.type == "tool_use")
    if block.input.get("is_spam"):
        return {"is_spam": True, "spam_reason": block.input.get("reason", "")}
    return None

# ---------------------------------------------------------------------------
# Pipeline step: Auto-acknowledge
# ---------------------------------------------------------------------------

def send_auto_acknowledge(ticket: dict) -> dict:
    """
    Send immediate receipt confirmation to client.
    In production: call SMTP/SendGrid API.
    """
    sender_name = (ticket.get("sender_name") or "").split()[0] or "Kliencie"
    ticket_id = ticket.get("id", "N/A")
    sender_email = ticket.get("sender_email", "")

    print(f"  [AUTO-ACK] -> {sender_email} | Ticket #{ticket_id} — potwierdzenie wysłane")
    # Production: send email with subject "Potwierdzenie przyjęcia zgłoszenia #{ticket_id}"
    return {"sent": True, "acknowledged_at": datetime.utcnow().isoformat(), "to": sender_email}

# ---------------------------------------------------------------------------
# Pipeline step: Tone check
# ---------------------------------------------------------------------------

def check_tone(draft: str, client) -> dict:
    """
    Evaluate draft quality before auto-sending.
    Returns {score, is_ok, issues}.
    Only called for auto_send candidates to avoid extra latency on human-review tickets.
    """
    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=512,
        system=(
            "You are a quality reviewer for FinServe, a Polish financial services company. "
            "Evaluate customer response drafts for: professional tone, empathy, clarity, "
            "appropriate formality, actionable next steps, no risky/legal admissions, "
            "and correct grammar. Score 1-10. Threshold for auto-send: 7+."
        ),
        tools=[TONE_TOOL],
        tool_choice={"type": "tool", "name": "evaluate_tone"},
        messages=[{"role": "user", "content": f"Evaluate this draft response:\n\n{draft}"}]
    )
    block = next(b for b in response.content if b.type == "tool_use")
    return block.input

# ---------------------------------------------------------------------------
# Pipeline step: RAG context
# ---------------------------------------------------------------------------

def build_context_from_rag(query: str) -> str:
    articles = search_kb(query, n_results=3)
    templates = search_templates(query, n_results=2)

    lines = ["RELEVANT KNOWLEDGE BASE ARTICLES (retrieved via semantic search):"]
    for a in articles:
        lines.append(f"[{a['id']}] {a['title']} (score: {a['score']})")
        lines.append(a["content"])
        lines.append("")

    lines.append("RELEVANT RESPONSE TEMPLATES (adapt to the specific situation):")
    for t in templates:
        lines.append(f"[{t['id']}] Scenario: {t['scenario']} | Tone: {t['tone']} (score: {t['score']})")
        lines.append(t["template"])
        lines.append("")

    return "\n".join(lines)

# ---------------------------------------------------------------------------
# Pipeline step: Sender history
# ---------------------------------------------------------------------------

def build_history_context(sender_email: str) -> str:
    if not sender_email:
        return ""
    history = get_sender_history(sender_email, limit=3)
    if not history:
        return ""

    lines = ["CONVERSATION HISTORY WITH THIS CLIENT (most recent first):"]
    lines.append("Use this context to understand references like 'as I mentioned' or 'I agree to your proposal'.")
    lines.append("")
    for h in history:
        lines.append(f"[{h['ticket_id']} — {h['processed_at'][:10]}]")
        lines.append(f"Subject: {h['subject']}")
        lines.append(f"Category: {h['category']} | Summary: {h['summary']}")
        if h.get("draft_response"):
            preview = h["draft_response"][:300].replace("\n", " ")
            lines.append(f"Our response (preview): {preview}...")
        lines.append("")
    return "\n".join(lines)

# ---------------------------------------------------------------------------
# Pipeline step: System prompt (with A/B variant support)
# ---------------------------------------------------------------------------

def build_system_prompt(context: str, variant: str = "default") -> str:
    v = PROMPT_VARIANTS.get(variant, PROMPT_VARIANTS["default"])
    return f"""You are an AI triage assistant for FinServe, a financial services company offering lending and credit products to SMEs and retail clients.

Your job is to:
1. Classify incoming support tickets by category and priority
2. Detect the client's emotional sentiment
3. Identify relevant knowledge base articles
4. Draft a professional, empathetic response in the same language as the ticket

TONE INSTRUCTION: {v['tone_instruction']}
RESPONSE STYLE: {v['response_style']}

{context}

PRIORITY RULES:
- high: Regulatory escalation threat (KNF, ombudsman, legal), portal access blocking imminent payment, disbursement overdue
- medium: Application status after >5 business days, unexplained fees, documentation issues
- low: General information requests, early repayment queries, non-urgent account updates

ASSIGNEE ROUTING:
- credit_ops: Application status, documentation, disbursement
- client_support: Account management, portal issues, general queries
- finance: Fee disputes, charge investigations
- compliance: Complaints with regulatory escalation

VIP CLIENT RULE: If the CRM shows tier=VIP, increase priority by one level and mention the account manager.

Always use the triage_ticket tool to return your structured analysis. Never respond with plain text."""

# ---------------------------------------------------------------------------
# Main triage function
# ---------------------------------------------------------------------------

def triage_ticket(ticket: dict, variant: str = "default") -> dict:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY not set. Copy .env.example to .env and add your key.")

    client = anthropic.Anthropic(api_key=api_key)

    # --- STEP 1: DUPLICATE DETECTION ---
    original_id = check_duplicate(
        ticket.get("sender_email", ""),
        ticket.get("subject", ""),
        current_ticket_id=ticket.get("id", ""),
    )
    if original_id:
        print(f"  [DUPLICATE] -> Same as {original_id} — skipping full triage")
        dup_result = {
            "ticket_id": ticket.get("id", "UNKNOWN"),
            "sender_name": ticket.get("sender_name", ""),
            "sender_email": ticket.get("sender_email", ""),
            "original_subject": ticket.get("subject", ""),
            "is_duplicate": True,
            "duplicate_of": original_id,
            "category": "other",
            "priority": "low",
            "sentiment": "neutral",
            "summary": f"Duplicate of {original_id}",
            "suggested_assignee": None,
            "estimated_resolution_time": None,
            "kb_articles": [],
            "draft_response": None,
            "dispatch": {"action": "duplicate", "status": "duplicate", "reason": f"Duplicate of {original_id}", "sent": False},
            "prompt_variant": variant,
        }
        save_result(dup_result)
        return dup_result

    # --- STEP 2: AUTO-ACKNOWLEDGE ---
    ack = send_auto_acknowledge(ticket)

    # --- STEP 3: SPAM PRE-FILTER ---
    spam_check = check_spam(ticket, client)
    if spam_check:
        spam_result = {
            "ticket_id": ticket.get("id", "UNKNOWN"),
            "sender_name": ticket.get("sender_name", ""),
            "sender_email": ticket.get("sender_email", ""),
            "original_subject": ticket.get("subject", ""),
            "is_spam": True,
            "spam_reason": spam_check["spam_reason"],
            "category": "spam",
            "priority": "low",
            "sentiment": "neutral",
            "summary": f"SPAM: {spam_check['spam_reason']}",
            "suggested_assignee": None,
            "estimated_resolution_time": None,
            "kb_articles": [],
            "draft_response": None,
            "auto_ack_sent": ack["sent"],
            "dispatch": {"action": "spam_filtered", "status": "spam_filtered", "reason": spam_check["spam_reason"], "sent": False},
            "prompt_variant": variant,
        }
        save_result(spam_result)
        return spam_result

    # --- STEP 4: CRM LOOKUP ---
    crm_client = get_client(ticket.get("sender_email", ""))
    crm_context = format_crm_context(crm_client)

    # --- STEP 5 & 6: HISTORY + RAG CONTEXT ---
    query = f"{ticket.get('subject', '')} {ticket.get('body', '')}"
    history_context = build_history_context(ticket.get("sender_email", ""))
    rag_context = build_context_from_rag(query)

    context_parts = []
    if crm_context:
        context_parts.append(crm_context)
    if history_context:
        context_parts.append(history_context)
    context_parts.append(rag_context)
    full_context = "\n\n".join(context_parts)

    system_prompt = build_system_prompt(full_context, variant=variant)

    # --- STEP 7: FULL TRIAGE ---
    ticket_message = f"""Sender: {ticket.get('sender_name', 'Unknown')} <{ticket.get('sender_email', '')}>
Channel: {ticket.get('channel', 'email')}
Received: {ticket.get('received_at', '')}
Subject: {ticket.get('subject', '')}

{ticket.get('body', '')}"""

    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=2048,
        system=system_prompt,
        tools=[TRIAGE_TOOL],
        tool_choice={"type": "tool", "name": "triage_ticket"},
        messages=[{"role": "user", "content": ticket_message}]
    )

    tool_block = next(b for b in response.content if b.type == "tool_use")
    result = tool_block.input
    result["ticket_id"] = ticket.get("id", "UNKNOWN")
    result["sender_name"] = ticket.get("sender_name", "")
    result["sender_email"] = ticket.get("sender_email", "")
    result["original_subject"] = ticket.get("subject", "")
    result["auto_ack_sent"] = ack["sent"]
    result["prompt_variant"] = variant
    result["crm"] = {
        "segment": crm_client.get("segment") if crm_client else None,
        "tier": crm_client.get("tier") if crm_client else None,
    }

    # --- STEP 8: DISPATCH DECISION (preliminary — needed for tone check) ---
    dispatch(result)

    # --- STEP 9: TONE CHECK (only for auto_send candidates) ---
    if result.get("dispatch", {}).get("action") == "auto_send":
        tone = check_tone(result.get("draft_response", ""), client)
        result["tone"] = tone
        if not tone.get("is_ok", True) or tone.get("score", 10) < 7:
            # Downgrade to human review
            result["dispatch"] = {
                "action": "human_review",
                "status": "pending_review",
                "reason": f"Tone check failed (score {tone.get('score')}/10): {'; '.join(tone.get('issues', []))}",
                "sent": False,
            }
            print(f"  [TONE CHECK] Score {tone.get('score')}/10 — downgraded to human review")
        else:
            print(f"  [TONE CHECK] Score {tone.get('score')}/10 — OK")
    else:
        result["tone"] = {}

    # --- STEP 10: SAVE ---
    save_result(result)
    return result


# ---------------------------------------------------------------------------
# CLI helpers
# ---------------------------------------------------------------------------

def load_ticket_by_id(tickets_path: str, ticket_id: str) -> dict:
    with open(tickets_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    for ticket in data["tickets"]:
        if ticket["id"] == ticket_id:
            return ticket
    raise ValueError(f"Ticket {ticket_id} not found in {tickets_path}")


def main():
    parser = argparse.ArgumentParser(description="Triage a FinServe support ticket using AI.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--ticket", help="Path to tickets JSON file")
    group.add_argument("--text", help="Raw ticket body text")

    parser.add_argument("--id", help="Ticket ID to process (used with --ticket)")
    parser.add_argument("--sender", default="Client", help="Sender name (used with --text)")
    parser.add_argument("--sender-email", default="", help="Sender email (used with --text)")
    parser.add_argument("--subject", default="Support request", help="Subject (used with --text)")
    parser.add_argument("--variant", default="default", choices=list(PROMPT_VARIANTS.keys()),
                        help="A/B prompt variant to use")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")

    args = parser.parse_args()

    if args.ticket:
        if not args.id:
            parser.error("--id is required when using --ticket")
        ticket = load_ticket_by_id(args.ticket, args.id)
    else:
        ticket = {
            "id": "TKT-MANUAL",
            "sender_name": args.sender,
            "sender_email": args.sender_email,
            "subject": args.subject,
            "body": args.text,
            "received_at": "",
            "channel": "manual"
        }

    result = triage_ticket(ticket, variant=args.variant)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_result(result)


def print_result(result: dict):
    # Skip printing for special cases — handled by caller
    if result.get("is_duplicate") or result.get("is_spam"):
        return

    priority_colors = {"high": "\033[91m", "medium": "\033[93m", "low": "\033[92m"}
    sentiment_colors = {"angry": "\033[91m", "frustrated": "\033[93m", "neutral": "\033[97m", "positive": "\033[92m"}
    reset = "\033[0m"
    bold = "\033[1m"

    p_color = priority_colors.get(result.get("priority", ""), "")
    s_color = sentiment_colors.get(result.get("sentiment", ""), "")

    crm = result.get("crm", {}) or {}
    crm_info = ""
    if crm.get("tier") == "VIP":
        crm_info = " \033[93m[VIP]\033[0m"
    elif crm.get("segment"):
        crm_info = f" [{crm['segment'].upper()}]"

    print(f"\n{'='*70}")
    print(f"{bold}TRIAGE RESULT — {result.get('ticket_id')}{reset}")
    print(f"{'='*70}")
    print(f"  Subject    : {result.get('original_subject', '')}")
    print(f"  From       : {result.get('sender_name', '')}{crm_info} <{result.get('sender_email', '')}>")
    print(f"  Variant    : {result.get('prompt_variant', 'default')}")
    print(f"  Category   : {bold}{result.get('category')}{reset}")
    print(f"  Priority   : {p_color}{bold}{result.get('priority', '').upper()}{reset}")
    print(f"  Sentiment  : {s_color}{result.get('sentiment')}{reset}")
    print(f"  Assignee   : {result.get('suggested_assignee')}")
    print(f"  Resolution : {result.get('estimated_resolution_time')}")
    print(f"\n  {bold}Summary:{reset} {result.get('summary')}")

    kb = result.get("kb_articles", [])
    if kb:
        print(f"\n  {bold}KB Articles:{reset}")
        for article in kb:
            print(f"    - {article}")

    tone = result.get("tone", {})
    if tone and tone.get("score"):
        score = tone["score"]
        t_color = "\033[92m" if score >= 7 else "\033[91m"
        print(f"\n  {bold}Tone score:{reset} {t_color}{score}/10{reset}", end="")
        if tone.get("issues"):
            print(f" — {'; '.join(tone['issues'][:2])}", end="")
        print()

    d = result.get("dispatch", {})
    action = d.get("action", "")
    if action == "auto_send":
        print(f"\n  \033[92m{bold}✓ AUTO-SEND{reset} — {d.get('reason')}")
    elif action == "spam_filtered":
        print(f"\n  \033[90m{bold}✗ SPAM FILTERED{reset} — {d.get('reason')}")
    else:
        print(f"\n  \033[93m{bold}⏳ HUMAN REVIEW{reset} — {d.get('reason')}")

    print(f"\n{'-'*70}")
    print(f"{bold}DRAFT RESPONSE:{reset}")
    print(f"{'-'*70}")
    print(result.get("draft_response", ""))
    print(f"{'='*70}\n")


if __name__ == "__main__":
    main()
