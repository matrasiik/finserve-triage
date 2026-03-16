# FinServe — AI & Automation Assessment
## Pawel | 10Clouds Financial Institutions

---

## PART 1 — Three Business Problems

---

### Problem 1: Support Ticket Chaos (IMPLEMENTED)

**The problem**
10 support agents handle all incoming emails individually. No shared knowledge base. No standard responses. No routing logic. Each agent answers from scratch — slow, inconsistent, and unscalable.

**By the numbers**
- ~5 min per ticket manually
- No priority detection (angry client threatening KNF treated same as "what's your phone number")
- No escalation awareness — complaint going to the wrong person = regulatory risk

**The solution: AI Ticket Triage**
Incoming email → 10-step AI pipeline → structured result in ~7 seconds:

```
Category → Priority → Sentiment → Assignee → Draft response
```

Every ticket gets: automatic acknowledgement, spam/duplicate filtering, CRM context enrichment, semantically retrieved KB articles, and a ready-to-send draft. High-priority or angry clients flag for human review. Simple queries auto-send.

**Impact**: 97% time reduction on initial triage. Consistent quality. Regulatory exposure automatically flagged.

---

### Problem 2: Manual Credit Memo Preparation

**The problem**
Credit & Operations pulls data from CRM, core banking, and risk systems into Word templates manually. For every credit memo, an analyst spends 2-4 hours copy-pasting, formatting, and checking data from 3-4 different systems. Error-prone. Can't scale.

**The solution: Automated Credit Memo Generator**
- Python script with `python-docx` pulls structured data from CRM + core banking via API
- Claude fills in qualitative sections (risk narrative, recommendation summary) based on structured inputs
- Output: complete, formatted PDF memo ready for committee review in < 2 minutes
- Human reviews and approves — AI does the assembly

**Impact**: 4h → 10 min per memo. Consistent structure. Analyst time freed for actual analysis.

---

### Problem 3: Re-keying Application Data

**The problem**
Loan applications arrive by email and portal. Staff manually re-key data (company name, NIP, financials, requested amount, contact details) into the core banking system. Same data entered 2-3 times across CRM, banking system, and credit committee documents.

**The solution: AI Document Extractor + Auto-Fill**
- Claude extracts structured JSON from PDFs, email attachments, and portal forms
- Validated output pushed directly to core banking API + CRM via Python
- Exception handling for ambiguous/missing fields — flags for human review
- Works with Polish financial documents (KRS extracts, PIT, F-01 balance sheets)

**Impact**: 30-45 min re-keying per application → zero. Near-elimination of data entry errors.

---

## PART 2 — Why I Built the Triage System

**Why this one?**

Three reasons:

1. **Immediate, visible ROI.** Every company understands "we answer emails faster and better." No complex integrations, no core banking API access needed for a POC. A working demo proves the value.

2. **Regulatory risk is real.** In financial services, an unrouted complaint with a KNF threat sitting in a general inbox is a material risk. The triage system automatically detects regulatory language and escalates — this is risk reduction, not just efficiency.

3. **Foundation for everything else.** A KB + structured ticket data pipeline is infrastructure. Once you have it, you can add: proactive client outreach, churn detection, compliance audit trails, and agent performance analytics — all from the same system.

---

## PART 3 — Implementation Walkthrough

### Architecture

```
Email / Portal
     ↓
[1] Duplicate check (DB, free)
[2] Auto-acknowledge (mock SMTP)
[3] Spam filter (Claude Haiku — fast)
[4] CRM lookup (client segment, tier, account manager)
[5] Sender history (SQLite — last 3 tickets, cross-email context)
[6] RAG (ChromaDB + multilingual embeddings → top KB articles)
[7] Full triage (Claude Haiku — tool use → structured JSON)
[8] Tone check (Claude — only for auto-send candidates)
[9] Dispatch (rule-based: auto-send vs human review)
[10] SQLite persistence
```

### Demo results (50 test tickets)

| Metric | Value |
|--------|-------|
| Tickets processed | 50 |
| Spam filtered | 5 (newsletters, phishing, marketing) |
| Duplicates suppressed | 2 |
| Avg triage time | 6.7s |
| Manual equivalent | ~5 min/ticket |
| **Time saved** | **97%** |
| HIGH priority detected | 15 |
| Auto-sent (tone ≥ 7 + LOW + positive) | ~8 |

### Key design decisions

**Why Claude Haiku?** Fast (avg 7s), cheap (~$0.001/ticket), and accurate enough for this classification task. Full pipeline costs ~$0.003/ticket (3 calls: spam + triage + optional tone check).

**Why tool use / structured output?** Forces Claude to always return valid JSON. No regex parsing of free text. Predictable, testable, auditable.

**Why SQLite?** Zero infrastructure for a POC. Swappable with Postgres in production with one line change. Already has all the queries needed for analytics.

**A/B prompt variants** The system supports `--variant default|empathetic|formal`. Each variant tracked separately in DB → data for prompt improvement decisions.

---

## PART 4 — How to Extend (Optional)

### Production path (3-4 weeks)

1. **Real email integration** — IMAP listener already built (`tools/email_listener.py`). Swap mock SMTP for SendGrid/SMTP for actual sends.

2. **CRM integration** — Replace mock `tools/crm.py` with Salesforce/HubSpot API calls. Client data already injected into Claude's prompt.

3. **Agent dashboard** — Simple Flask/FastAPI UI showing pending tickets, feedback controls, and analytics. Backend queries already written in `tools/analytics.py`.

4. **Feedback loop → prompt improvement** — `tools/feedback.py` already collects good/bad ratings per ticket + variant. After 200+ ratings, fine-tune prompts or run structured A/B tests.

5. **SLA compliance** — `analytics.py` already detects complaints past 15 business days. Wire to Slack webhook for real-time alerts.

6. **Systemic issue detection** — Already implemented: if 3+ clients report same category within 60 minutes → alert IT/ops. This is an early warning system for portal outages or billing errors.

### Longer term

- **Multilingual support** — ChromaDB embeddings already use `paraphrase-multilingual-MiniLM` — works out of the box for English tickets
- **Voice calls** — Transcribe call recordings → same triage pipeline
- **Predictive churn** — Sentiment trend + ticket frequency → propensity score
- **Regulatory reporting** — Structured ticket data → automated complaint register for KNF audit

---

*Built with Python + Anthropic Claude API (claude-haiku-4-5-20251001) + ChromaDB + SQLite*
*Source code: [GitHub repository]*
