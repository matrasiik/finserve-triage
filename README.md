# FinServe — AI Support Ticket Triage

An AI-powered triage system for financial services support teams. Incoming emails are automatically classified, prioritized, enriched with client context, and answered with a ready-to-send draft — in under 10 seconds.

Built with **Python + Claude claude-haiku-4-5-20251001 (Anthropic) + ChromaDB + SQLite**.

---

## What it does

Each ticket goes through a 10-step pipeline:

```
Incoming email
    │
    ├─[1] Duplicate check      → suppresses repeat sends (no API cost)
    ├─[2] Auto-acknowledge      → immediate receipt confirmation to client
    ├─[3] Spam filter           → Claude Haiku, fast & cheap
    ├─[4] CRM lookup            → client segment, tier, account manager
    ├─[5] Sender history        → last 3 tickets for cross-email context
    ├─[6] RAG search            → top KB articles via ChromaDB embeddings
    ├─[7] Full triage           → category, priority, sentiment, draft (Claude)
    ├─[8] Tone check            → auto-send only if score ≥ 7/10
    ├─[9] Dispatch              → auto-send (LOW/positive) or human review
    └─[10] SQLite storage       → full audit trail with all metadata
```

**Output per ticket:**
```json
{
  "ticket_id": "TKT-003",
  "category": "complaint",
  "priority": "high",
  "sentiment": "angry",
  "summary": "VIP client disputing 225 PLN in fees, threatening KNF escalation",
  "suggested_assignee": "compliance",
  "estimated_resolution_time": "24h",
  "kb_articles": ["KB-006: Fees and Charges"],
  "draft_response": "Szanowny Panie Piotrze, ...",
  "crm": { "segment": "SME", "tier": "VIP" },
  "tone": { "score": 9, "is_ok": true, "issues": [] },
  "dispatch": { "action": "human_review", "reason": "Priorytet HIGH" }
}
```

---

## Prerequisites

- **Python 3.11+** — check with `python --version`
- **Anthropic API key** — get one at [console.anthropic.com](https://console.anthropic.com) (free trial available)
- ~500 MB disk for the multilingual sentence-transformer model (downloaded automatically on first run)

---

## Setup (5 minutes)

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/finserve-triage.git
cd finserve-triage
```

### 2. Create a virtual environment (recommended)

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# macOS / Linux
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

> **Note:** `sentence-transformers` downloads a ~90 MB multilingual model on first use. This happens automatically — no action needed.

### 4. Add your API key

```bash
cp .env.example .env
```

Open `.env` and replace the placeholder:

```
ANTHROPIC_API_KEY=sk-ant-api03-...
```

Get your key at [console.anthropic.com/keys](https://console.anthropic.com/keys).

### 5. Build the knowledge base

This creates the ChromaDB vector index from `data/knowledge_base.json`. Run once:

```bash
python tools/build_kb.py
```

Expected output:
```
Building FinServe knowledge base...
  Indexed 10 KB articles
  Indexed 8 response templates
Done. Vector DB saved to data/chroma_db/
```

---

## Running the demo

```bash
python demo.py --fresh
```

The `--fresh` flag clears previous results for a clean run. You'll see 7 sample tickets processed with full output.

Expected output (excerpt):
```
[1/7] Triaging TKT-001: Brak decyzji kredytowej po 2 tygodniach...
  [AUTO-ACK] -> m.kowalski@techsolutions.pl | Ticket #TKT-001 — potwierdzenie wysłane

TRIAGE RESULT — TKT-001
  Category   : loan_application_status
  Priority   : HIGH
  Sentiment  : frustrated
  Assignee   : credit_ops

  ⏳ HUMAN REVIEW — Priorytet HIGH — wymaga weryfikacji agenta
...
TRIAGE SUMMARY
  ✗  1 ticket(s) filtered as SPAM
  ⊘  1 duplicate(s) detected and suppressed
  ⚠  3 HIGH priority ticket(s) require immediate attention
```

**Cost:** ~7 sample tickets × $0.003/ticket = ~$0.02 total.

---

## All commands

### Demo & testing

```bash
# Run 7 sample tickets (fresh DB)
python demo.py --fresh

# Run all 50 test tickets
python demo.py --fresh --tickets data/test_tickets.json

# Try a different prompt variant (A/B testing)
python demo.py --fresh --variant empathetic
python demo.py --fresh --variant formal
```

### Single ticket via CLI

```bash
# From the sample file
python tools/triage_ticket.py --ticket data/sample_tickets.json --id TKT-003

# Raw text input
python tools/triage_ticket.py --text "Nie mogę zalogować się do portalu" --sender "Jan Kowalski" --sender-email "jan@firma.pl"

# Raw JSON output
python tools/triage_ticket.py --ticket data/sample_tickets.json --id TKT-001 --json
```

### Agent feedback loop

```bash
# Rate a draft
python tools/feedback.py --ticket TKT-001 --rating good
python tools/feedback.py --ticket TKT-003 --rating bad --note "Too formal for angry client, missed refund offer"

# List all feedback
python tools/feedback.py --list
```

### Analytics dashboard

```bash
# Full dashboard (SLA + sentiment trends + systemic issues + A/B stats)
python tools/analytics.py

# Individual sections
python tools/analytics.py --sla
python tools/analytics.py --sentiment
python tools/analytics.py --systemic --window 60 --threshold 3
python tools/analytics.py --ab
```

### Live email listener (IMAP)

```bash
python tools/email_listener.py \
  --host imap.gmail.com \
  --user support@yourcompany.com \
  --password "your-app-password" \
  --interval 30

# Run once and exit (for cron jobs)
python tools/email_listener.py --host imap.gmail.com --user ... --password ... --once
```

> **Gmail setup:** Enable IMAP → Google Account → Security → App Passwords → generate a 16-char app password. Use that as `--password`, not your regular password.

You can also set these in `.env` instead of passing as CLI arguments:

```
IMAP_HOST=imap.gmail.com
IMAP_USER=support@yourcompany.com
IMAP_PASSWORD=xxxx-xxxx-xxxx-xxxx
IMAP_MAILBOX=INBOX
IMAP_INTERVAL=30
```

---

## Processing your own tickets

### Option A: JSON file

Create a JSON file following this structure:

```json
{
  "tickets": [
    {
      "id": "MY-001",
      "sender_name": "Jan Kowalski",
      "sender_email": "jan.kowalski@firma.pl",
      "subject": "Pytanie o kredyt",
      "body": "Dzień dobry, chciałem zapytać...",
      "received_at": "2026-03-16T10:00:00Z",
      "channel": "email"
    }
  ]
}
```

Then run:

```bash
python demo.py --tickets my_tickets.json --fresh
```

### Option B: Live mailbox

Point the IMAP listener at your support inbox (see above). It will pick up unread emails, run them through the pipeline, and mark them as read.

### Option C: Single ticket (CLI)

```bash
python tools/triage_ticket.py --text "Your ticket text here" --sender "Client Name"
```

---

## Customizing the knowledge base

Edit `data/knowledge_base.json` to match your product categories and policies. Each article has:

```json
{
  "id": "KB-001",
  "title": "Loan Application Timeline",
  "category": "loan_application_status",
  "content": "Standard processing time is 5-10 business days..."
}
```

After editing, rebuild the vector index:

```bash
python tools/build_kb.py
```

Response templates follow the same pattern in `data/response_templates.json`.

---

## Adding real clients to CRM

Open `tools/crm.py` and add entries to `_CRM_DATABASE`:

```python
"client@example.com": {
    "client_id": "C-99999",
    "name": "Your Client",
    "company": "Client Company Sp. z o.o.",
    "segment": "SME",          # "SME" or "retail"
    "tier": "standard",        # "standard" or "VIP"
    "active_contracts": ["SME-2026-0001"],
    "total_loan_value_pln": 200000,
    "account_manager": "Your Name",
    "client_since": "2025-01-01",
},
```

VIP clients automatically get elevated priority and account manager CC in the draft.

In production, replace the in-memory dict with an API call to your CRM (Salesforce, HubSpot, etc.).

---

## A/B prompt testing

The system supports 3 built-in prompt variants:

| Variant | Style |
|---------|-------|
| `default` | Warm, professional, solution-focused |
| `empathetic` | Leads with strong empathy before solutions |
| `formal` | Formal Polish business language, numbered structure |

```bash
python demo.py --variant empathetic
```

After running both variants, compare results:

```bash
python tools/analytics.py --ab
```

The DB stores which variant was used per ticket, plus tone scores and agent feedback — so you can make data-driven prompt decisions.

---

## Viewing results

All processed tickets are stored in `.tmp/triage.db` (SQLite). View with:

- **DB Browser for SQLite** (free GUI) — [sqlitebrowser.org](https://sqlitebrowser.org)
- **CLI** — `sqlite3 .tmp/triage.db "SELECT ticket_id, category, priority, sentiment FROM triage_results ORDER BY processed_at DESC LIMIT 20;"`
- **Python script** — `python view_results.py`

---

## Project structure

```
finserve-triage/
├── demo.py                        # Demo runner (--fresh, --tickets, --variant)
├── requirements.txt
├── .env.example                   # Copy to .env and add API key
│
├── tools/
│   ├── triage_ticket.py           # Main 10-step pipeline
│   ├── db.py                      # SQLite storage + analytics queries
│   ├── crm.py                     # Mock CRM client lookup
│   ├── dispatch.py                # Auto-send vs human review routing
│   ├── search_kb.py               # ChromaDB RAG search
│   ├── build_kb.py                # Builds vector KB from JSON
│   ├── analytics.py               # SLA, sentiment trends, systemic issues
│   ├── feedback.py                # Agent feedback loop CLI
│   └── email_listener.py          # IMAP polling for live mailbox
│
├── data/
│   ├── knowledge_base.json        # 10 KB articles (edit to match your product)
│   ├── response_templates.json    # Response templates
│   ├── sample_tickets.json        # 7 demo tickets
│   └── test_tickets.json          # 50 test tickets (diverse scenarios)
│
└── workflows/
    └── support_ticket_triage.md   # SOP (WAT framework)
```

---

## Supported ticket categories

| Category | Examples |
|----------|---------|
| `loan_application_status` | "Where is my application?", "No response after 2 weeks" |
| `payment_repayment` | "Change repayment date", "Credit holidays", "Restructuring" |
| `documentation_required` | "What documents do I need?" |
| `disbursement` | "When will the money arrive?" |
| `fees_interest` | "Unexplained charge on statement", "WIBOR calculation" |
| `complaint` | KNF threats, service complaints, disputes |
| `account_management` | Portal access, address update, contract copy |
| `early_repayment` | Prepayment, overpayment, loan closure |
| `other` | Compliments, general inquiries |

---

## Cost estimate

Using **Claude claude-haiku-4-5-20251001** (cheapest Anthropic model):

| Call | Tokens (approx) | Cost |
|------|----------------|------|
| Spam check | ~300 input + 50 output | ~$0.00005 |
| Full triage | ~1500 input + 500 output | ~$0.0004 |
| Tone check (auto-send only) | ~800 input + 100 output | ~$0.0001 |
| **Total per ticket** | | **~$0.001–0.003** |

For 1,000 tickets/month: **< $3**. For 10,000 tickets/month: **< $30**.

---

## Troubleshooting

**`python: command not found` on Windows**
Use `py` instead of `python`:
```bash
py demo.py --fresh
py tools/build_kb.py
```

**Unicode/encoding errors on Windows terminal**
```powershell
$env:PYTHONIOENCODING="utf-8"; py demo.py --fresh
```

**`ANTHROPIC_API_KEY not set` error**
Make sure you created `.env` (not just `.env.example`) and it contains your actual key, not the placeholder.

**Slow first run**
Normal — the sentence-transformer model (~90 MB) is being downloaded. Subsequent runs are instant.

**`ModuleNotFoundError: No module named 'tools'`**
Run from the project root directory, not from inside `tools/`:
```bash
cd finserve-triage
python demo.py --fresh   # correct
```

**ChromaDB errors after `git pull`**
Rebuild the knowledge base:
```bash
python tools/build_kb.py
```

---

## License

MIT — free to use, modify, and deploy.
