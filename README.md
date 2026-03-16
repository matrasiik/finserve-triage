# FinServe — AI Support Ticket Triage

**Recruitment POC for 10Clouds Financial Institutions**

An AI-powered system that automatically classifies, prioritizes, and drafts responses for incoming support emails at FinServe — a mid-size financial services company.

## What it does

Each incoming ticket goes through a 10-step pipeline:

| Step | Feature | Notes |
|------|---------|-------|
| 1 | **Duplicate detection** | DB query — same sender + subject in 30 min → suppress |
| 2 | **Auto-acknowledge** | Immediate receipt confirmation to client |
| 3 | **Spam pre-filter** | Claude Haiku — fast call, cheap |
| 4 | **CRM lookup** | Client segment, tier, account manager |
| 5 | **Sender history** | Last 3 tickets for cross-email context |
| 6 | **RAG context** | ChromaDB semantic search over KB articles |
| 7 | **Full triage** | Category, priority, sentiment, KB refs, draft response |
| 8 | **Tone check** | Only for auto-send candidates — score < 7 → human review |
| 9 | **Dispatch** | Auto-send (LOW/positive) or human review routing |
| 10 | **Save to DB** | SQLite with all metadata |

## Tech stack

- **Claude claude-haiku-4-5-20251001** (Anthropic SDK) — triage, spam filter, tone check
- **ChromaDB + sentence-transformers** — RAG knowledge base
- **SQLite** — persistent storage
- **Python 3.11+** — no frameworks needed

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env          # add your ANTHROPIC_API_KEY

# Build the vector knowledge base (first time only)
py tools/build_kb.py

# Run demo (7 sample tickets)
py demo.py --fresh

# Run 50 test tickets
py demo.py --fresh --tickets data/test_tickets.json

# Single ticket via CLI
py tools/triage_ticket.py --ticket data/sample_tickets.json --id TKT-003

# A/B prompt variant
py demo.py --variant empathetic
```

## Other commands

```bash
# Analytics dashboard (SLA, sentiment trends, systemic issues)
py tools/analytics.py

# Agent feedback loop
py tools/feedback.py --ticket TKT-001 --rating good
py tools/feedback.py --list

# Real IMAP email listener
py tools/email_listener.py --host imap.gmail.com --user support@finserve.pl --password "xxx"
```

## Project structure

```
demo.py                        # Demo runner
tools/
  triage_ticket.py             # Main pipeline (10 steps)
  db.py                        # SQLite storage + analytics queries
  crm.py                       # Mock CRM client lookup
  dispatch.py                  # Auto-send vs human review routing
  search_kb.py                 # ChromaDB RAG search
  build_kb.py                  # Builds vector KB from JSON
  analytics.py                 # SLA tracker, sentiment trends, systemic issues
  feedback.py                  # Agent feedback loop CLI
  email_listener.py            # IMAP polling listener
data/
  knowledge_base.json          # 10 KB articles
  response_templates.json      # Response templates
  sample_tickets.json          # 7 sample tickets (demo)
  test_tickets.json            # 50 test tickets
workflows/
  support_ticket_triage.md     # SOP (WAT framework)
.tmp/triage.db                 # SQLite DB (auto-created, gitignored)
```

## Triage output (structured JSON)

```json
{
  "ticket_id": "TKT-003",
  "category": "complaint",
  "priority": "high",
  "sentiment": "angry",
  "summary": "VIP client disputing 225 PLN fees, threatens KNF escalation",
  "suggested_assignee": "compliance",
  "estimated_resolution_time": "24h",
  "kb_articles": ["KB-006: Fees and Charges"],
  "draft_response": "Szanowny Panie Piotrze, ...",
  "crm": {"segment": "SME", "tier": "VIP"},
  "tone": {"score": 9, "is_ok": true, "issues": []},
  "dispatch": {"action": "human_review", "reason": "Priorytet HIGH"}
}
```

## Test results (50 tickets)

- ✅ 43 tickets classified and drafted
- ✗ 5 spam correctly filtered (newsletters, marketing, phishing)
- ⊘ 2 duplicates detected and suppressed
- ⚡ 6.7s avg per ticket vs ~5 min manual → **97% time saving**
