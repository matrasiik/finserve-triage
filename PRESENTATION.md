# FinServe AI Assessment — Presentation Document

**Candidate submission for 10Clouds Financial Institutions**
**GitHub:** https://github.com/matrasiik/finserve-triage

---

## Step 1 — Three Business Problems & Proposed Solutions

### Problem 1: Support tickets answered manually, without shared knowledge or standards

**The problem.** FinServe's 10-person support team handles enquiries, complaints, and after-sales issues individually — each agent writes responses from scratch, without a shared knowledge base or standard templates. There is no automatic prioritisation, no SLA tracking, and no visibility into repeat or at-risk clients. High-priority complaints (e.g. regulatory threats) sit in the same queue as routine status enquiries.

**Proposed solution — AI Support Ticket Triage** *(implemented below)*
Incoming tickets are automatically classified by category, priority, and client sentiment. The system retrieves relevant knowledge-base articles, generates a draft response in the correct tone, flags high-risk cases for human review, and auto-sends low-risk replies. Analytics dashboards track SLA breaches, frustrated repeat clients, and systemic issue spikes in real time.

---

### Problem 2: Credit memos prepared manually from multiple systems

**The problem.** Credit & Operations analysts pull data from the CRM, core banking system, and risk tools into Word templates by hand. This takes 2–4 hours per memo, introduces transcription errors, and creates a bottleneck before every credit committee.

**Proposed solution — Automated Credit Memo Generator**
A Python tool queries the CRM and core banking APIs, feeds structured data into a prompt, and generates a fully populated credit memo draft (via `python-docx` or a PDF template). An analyst reviews and signs off — the research and formatting steps are eliminated. Estimated time saving: 70–80% per memo.

---

### Problem 3: Loan application data re-keyed into core banking manually

**The problem.** Applications arrive by email and portal. Staff copy fields — applicant name, company number, requested amount, loan purpose, attached documents — into the core banking system by hand. This is slow, error-prone, and unscalable during volume peaks.

**Proposed solution — AI Document Extraction Pipeline**
A structured extraction pipeline (Claude API with tool-use / JSON mode) parses incoming emails and PDF attachments, produces a validated JSON record matching the core banking schema, and flags missing or inconsistent fields. Human review is required only for exceptions. Estimated error reduction: 90%+.

---

## Step 2 — Why I Chose to Implement Support Ticket Triage

Support triage was the most self-contained and demonstrable of the three problems. It requires no access to live core banking APIs and no proprietary document formats — making it feasible to build and test end-to-end as a proof-of-concept with realistic sample data.

It also has the broadest impact across the business. Every department raises support tickets. Faster, more consistent responses reduce regulatory risk (SLA compliance), improve client retention (sentiment monitoring), and free agents for complex cases that genuinely require human judgement.

Finally, the problem maps cleanly onto Claude's strengths: classification, tone-aware text generation, and structured JSON output via tool use.

---

## Step 3 — Implementation Walkthrough

### Architecture

The system follows the **WAT framework** (Workflows → Agent → Tools): a Markdown SOP defines the process, a Python orchestrator drives the pipeline, and deterministic scripts handle storage, dispatch, and analytics.

```
workflows/support_ticket_triage.md   # Process SOP
tools/triage_ticket.py               # 10-step pipeline (main orchestrator)
tools/db.py                          # SQLite persistence
tools/crm.py                         # Mock CRM lookup
tools/dispatch.py                    # Auto-send / human-review routing
tools/analytics.py                   # CLI dashboard
tools/feedback.py                    # Agent feedback loop
tools/email_listener.py              # IMAP polling (live email ingestion)
data/knowledge_base.json             # KB articles (ChromaDB vector index)
data/response_templates.json         # Response templates
demo.py                              # Demo runner
```

### The 10-Step Pipeline

Each incoming ticket passes through these steps in sequence:

| Step | Action | Tech |
|------|---------|------|
| 1 | **Duplicate detection** — same sender + subject within 30 min | SQLite |
| 2 | **Auto-acknowledge** — instant receipt confirmation | Mock SMTP |
| 3 | **Spam pre-filter** — conservative LLM classifier | Claude Haiku |
| 4 | **CRM lookup** — client tier, account manager, contract IDs | Mock CRM dict |
| 5 | **Sender history** — last 5 tickets + sentiment trend | SQLite |
| 6 | **RAG retrieval** — top-3 KB articles + matching template | ChromaDB |
| 7 | **Full triage** — category, priority, sentiment, draft response | Claude Haiku + tool use |
| 8 | **Tone check** — score 1–10; < 7 → downgrade to human review | Claude Haiku |
| 9 | **Dispatch** — LOW + positive/neutral → auto-send; HIGH / angry / complaint → human review | Rules |
| 10 | **Persist** — full result saved to SQLite with all metadata | SQLite |

### Structured Output (tool use)

Claude returns a validated JSON object on every ticket:

```json
{
  "category": "complaint",
  "priority": "high",
  "sentiment": "angry",
  "summary": "Client disputes two undisclosed charges totalling £225; threatens FCA complaint",
  "suggested_assignee": "compliance",
  "estimated_resolution_time": "15 business days",
  "kb_articles": ["KB-006: Fee schedule", "KB-009: Complaint handling"],
  "draft_response": "Dear Mr Wisniewski, Thank you for bringing this to our attention..."
}
```

### Test Results (50 tickets)

| Metric | Result |
|--------|--------|
| Tickets processed | 50 |
| Spam correctly filtered | 5 / 5 |
| Duplicates detected | 2 / 2 |
| HIGH priority flagged | 15 |
| Auto-sent (LOW, safe) | 18 |
| Routed to human review | 27 |
| False positives (spam) | 0 |
| Avg processing time | ~6.7 s / ticket |
| Estimated API cost | ~$0.05 for all 50 |

### Analytics Dashboard

```bash
py tools/analytics.py            # Full dashboard
py tools/analytics.py --sla      # SLA breaches (complaints > 15 days)
py tools/analytics.py --sentiment # Frustrated repeat clients
py tools/analytics.py --systemic  # Category spikes (3+ clients / 60 min)
py tools/analytics.py --ab        # A/B prompt variant performance
```

---

## Step 4 — How I Would Extend This (Optional)

**Production integrations**
- Connect to a real email server (IMAP/SMTP) or support platform (Zendesk, Freshdesk) via webhook
- Replace the mock CRM with live API calls to the actual CRM system
- Add PDF/attachment parsing for complaint evidence and document requests

**Accuracy improvements**
- Fine-tune category classification on historical labelled tickets
- Expand the KB from 10 mock articles to the full internal knowledge base
- Use the feedback loop (👍 / 👎 per ticket) to identify and retrain on systematic errors

**Compliance & audit**
- Immutable audit log of every decision and draft (already in SQLite — add export to S3/Azure Blob)
- Human-in-the-loop review UI (simple Flask app or Retool dashboard) replacing the CLI
- Automated escalation emails to compliance when SLA breach is detected

**Scale**
- Replace SQLite with PostgreSQL for multi-agent concurrent access
- Async processing queue (Celery + Redis) to handle volume spikes
- Cost: at ~$0.001–0.003 per ticket (Claude Haiku), processing 10,000 tickets/month costs under $30 in API calls
