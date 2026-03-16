# Workflow: Support Ticket AI Triage

## Objective
Automatically classify, prioritize, and draft responses for incoming FinServe client support tickets, reducing average handling time and ensuring consistent, high-quality responses.

## Inputs Required
- Ticket content: `sender_name`, `sender_email`, `subject`, `body`, `received_at`, `channel`
- Knowledge base: `data/knowledge_base.json`

## Output
A structured triage result containing:
- `ticket_id` — unique identifier
- `category` — ticket type (see categories below)
- `priority` — `high` / `medium` / `low`
- `sentiment` — `positive` / `neutral` / `frustrated` / `angry`
- `summary` — one-line description of the issue
- `suggested_assignee` — which team should handle it
- `estimated_resolution_time` — e.g. `2h`, `24h`, `5 business days`
- `kb_articles` — list of relevant KB article IDs and titles
- `draft_response` — ready-to-review response in English

## Categories
| Category | Description |
|---|---|
| `loan_application_status` | Client asking about their application progress |
| `documentation_required` | Missing documents or document-related queries |
| `payment_repayment` | Repayment schedule, payment methods, date changes |
| `disbursement` | When will funds arrive |
| `fees_interest` | Questions about charges, rates, fee schedule |
| `complaint` | Formal or informal complaint about service or charges |
| `account_management` | Portal access, personal data, bank account updates |
| `early_repayment` | Overpayment, full or partial early settlement |
| `other` | Does not fit any of the above |

## Priority Rules
| Priority | Criteria |
|---|---|
| `high` | Complaint with regulatory escalation threat, portal access blocking imminent payment, disbursement overdue |
| `medium` | Application status after >5 business days, unexplained fees, missing document notification |
| `low` | General information requests, early repayment queries, non-urgent account updates |

## Assignee Routing
| Assignee | When |
|---|---|
| `credit_ops` | Application status, documentation, disbursement |
| `client_support` | Account management, portal issues, general queries |
| `finance` | Fee disputes, charge investigations |
| `compliance` | Complaints with regulatory escalation (KNF, ombudsman) |

## Tool to Execute
```bash
python tools/triage_ticket.py --ticket data/sample_tickets.json --id TKT-001
```

Or run all sample tickets at once:
```bash
python demo.py
```

## Edge Cases
- **No matching KB article**: Still produce triage output, set `kb_articles` to empty list, flag in summary that manual KB lookup needed.
- **Ambiguous category**: Choose the most urgent/impactful category. Note ambiguity in the summary.
- **Non-English email**: Draft response in English regardless of the incoming email language.
- **Regulatory threat (FCA, ombudsman, legal)**: Always set priority to `high`, assignee to `compliance`, and note in summary.
- **API failure**: Log the error, return the raw ticket with `status: triage_failed` for manual processing.

## Expected Metrics (baseline for improvement)
- Manual triage time: ~5 minutes per ticket
- Target with AI triage: <10 seconds per ticket
- Draft response acceptance rate target: >70% (agent edits rather than rewrites from scratch)
