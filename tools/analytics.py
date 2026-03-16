"""
FinServe — Analytics & Monitoring Dashboard.

Usage:
    py tools/analytics.py              # Full dashboard
    py tools/analytics.py --sla       # SLA breaches only
    py tools/analytics.py --sentiment  # Frustrated repeat clients
    py tools/analytics.py --systemic   # Systemic issue spikes
    py tools/analytics.py --ab         # A/B prompt variant stats
"""

import argparse
from tools.db import (
    get_sla_breached,
    get_frustrated_repeat_clients,
    detect_systemic_issues,
    get_ab_stats,
    query_results,
)


def print_header(title: str):
    bold = "\033[1m"
    cyan = "\033[96m"
    reset = "\033[0m"
    print(f"\n{cyan}{bold}{'='*65}")
    print(f"  {title}")
    print(f"{'='*65}{reset}")


def show_sla(max_days: int = 15):
    print_header(f"SLA TRACKER — Complaints older than {max_days} business days")
    breaches = get_sla_breached(category="complaint", max_business_days=max_days)

    if not breaches:
        print("  \033[92m✓ No SLA breaches detected.\033[0m")
        return

    red = "\033[91m"
    bold = "\033[1m"
    reset = "\033[0m"
    print(f"  {red}{bold}⚠  {len(breaches)} SLA breach(es) detected!{reset}\n")
    print(f"  {'TICKET':<12} {'CLIENT':<25} {'SUBJECT':<35} {'DATE'}")
    print(f"  {'-'*90}")
    for b in breaches:
        date = b["processed_at"][:10]
        subject = (b["subject"] or "")[:33]
        name = (b["sender_name"] or "")[:23]
        print(f"  {red}{b['ticket_id']:<12} {name:<25} {subject:<35} {date}{reset}")

    print(f"\n  Action: Escalate to compliance team immediately.")


def show_sentiment_trend(consecutive: int = 3):
    print_header(f"SENTIMENT TREND — Clients with {consecutive}+ consecutive negative contacts")
    at_risk = get_frustrated_repeat_clients(consecutive=consecutive)

    if not at_risk:
        print("  \033[92m✓ No repeat-frustrated clients detected.\033[0m")
        return

    yellow = "\033[93m"
    bold = "\033[1m"
    reset = "\033[0m"
    print(f"  {yellow}{bold}⚠  {len(at_risk)} client(s) at escalation risk:{reset}\n")
    for c in at_risk:
        sentiments = " → ".join(c["sentiments"])
        print(f"  {yellow}• {c['sender_name']} <{c['sender_email']}>{reset}")
        print(f"    Last {c['consecutive_negative']} tickets: {sentiments}")
        print(f"    Recommendation: Proactive outreach from account manager before regulatory complaint.\n")


def show_systemic_issues(window: int = 60, threshold: int = 3):
    print_header(f"SYSTEMIC ISSUE DETECTION — Category spikes in last {window} min")
    issues = detect_systemic_issues(window_minutes=window, threshold=threshold)

    if not issues:
        print(f"  \033[92m✓ No category spikes detected (threshold: {threshold}+ unique clients).\033[0m")
        return

    red = "\033[91m"
    bold = "\033[1m"
    reset = "\033[0m"
    print(f"  {red}{bold}⚠  Possible systemic issue(s) detected:{reset}\n")

    alert_map = {
        "account_management": "Portal/login outage? Notify IT immediately.",
        "payment_repayment":  "Payment processing issue? Check payment gateway.",
        "disbursement":       "Disbursement delay? Check core banking system.",
        "fees_interest":      "Billing error? Audit recent fee changes.",
        "loan_application_status": "Processing bottleneck? Check credit ops capacity.",
    }
    for issue in issues:
        cat = issue["category"]
        alert = alert_map.get(cat, "Investigate root cause.")
        print(f"  {red}• Category '{cat}': {issue['unique_senders']} unique clients in {window} min{reset}")
        print(f"    → {alert}\n")


def show_ab_stats():
    print_header("A/B TEST — Prompt variant performance")
    stats = get_ab_stats()

    if not stats:
        print("  No A/B data yet.")
        return

    bold = "\033[1m"
    reset = "\033[0m"
    print(f"  {'VARIANT':<20} {'TOTAL':<8} {'AVG TONE':<12} {'AUTO-SENT':<12} {'GOOD FB':<10} {'BAD FB'}")
    print(f"  {'-'*75}")
    for s in stats:
        tone = f"{s['avg_tone_score']}/10" if s['avg_tone_score'] else "N/A"
        print(
            f"  {bold}{s['prompt_variant']:<20}{reset}"
            f"{s['total']:<8}{tone:<12}{s['auto_sent']:<12}"
            f"{s['good_feedback']:<10}{s['bad_feedback']}"
        )


def show_overview():
    results = query_results(limit=100)
    real = [r for r in results if r.get("category") != "spam"]
    spam = [r for r in results if r.get("category") == "spam"]
    dupes = [r for r in results if r.get("is_duplicate")]

    print_header("OVERVIEW — Last 100 tickets")
    bold = "\033[1m"
    reset = "\033[0m"
    green = "\033[92m"
    red = "\033[91m"

    total = len(results)
    high = sum(1 for r in real if r.get("priority") == "high")
    auto_sent = sum(1 for r in real if r.get("status") == "sent")

    print(f"  {bold}Total processed :{reset} {total}")
    print(f"  {bold}Legitimate      :{reset} {len(real) - len(dupes)}")
    print(f"  {bold}Spam filtered   :{reset} {red}{len(spam)}{reset}")
    print(f"  {bold}Duplicates      :{reset} {len(dupes)}")
    print(f"  {bold}HIGH priority   :{reset} {red}{high}{reset}")
    print(f"  {bold}Auto-sent       :{reset} {green}{auto_sent}{reset}")
    print(f"  {bold}Pending review  :{reset} {sum(1 for r in real if r.get('status') == 'pending_review')}")


def main():
    parser = argparse.ArgumentParser(description="FinServe Analytics Dashboard")
    parser.add_argument("--sla", action="store_true", help="Show SLA breaches")
    parser.add_argument("--sentiment", action="store_true", help="Show frustrated repeat clients")
    parser.add_argument("--systemic", action="store_true", help="Show systemic issue spikes")
    parser.add_argument("--ab", action="store_true", help="Show A/B prompt stats")
    parser.add_argument("--window", type=int, default=60, help="Time window in minutes for systemic detection")
    parser.add_argument("--threshold", type=int, default=3, help="Min unique clients to trigger systemic alert")
    args = parser.parse_args()

    any_flag = args.sla or args.sentiment or args.systemic or args.ab
    if not any_flag:
        # Full dashboard
        show_overview()
        show_sla()
        show_sentiment_trend()
        show_systemic_issues(window=args.window, threshold=args.threshold)
        show_ab_stats()
    else:
        if args.sla:
            show_sla()
        if args.sentiment:
            show_sentiment_trend()
        if args.systemic:
            show_systemic_issues(window=args.window, threshold=args.threshold)
        if args.ab:
            show_ab_stats()

    print()


if __name__ == "__main__":
    main()
