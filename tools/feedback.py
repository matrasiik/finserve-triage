"""
FinServe — Agent Feedback Loop CLI.
Lets support agents mark draft responses as good or bad.
This data feeds A/B testing and prompt improvement.

Usage:
    py tools/feedback.py --ticket TKT-001 --rating good
    py tools/feedback.py --ticket TKT-003 --rating bad --note "Too formal for angry client, missed fee refund offer"
    py tools/feedback.py --list                         # Show all feedback collected so far
"""

import argparse
from tools.db import save_feedback, query_results, init_db


def list_feedback():
    results = query_results(limit=100)
    rated = [r for r in results if r.get("feedback")]
    unrated = [r for r in results if not r.get("feedback") and r.get("category") not in ("spam",) and not r.get("is_duplicate")]

    bold = "\033[1m"
    green = "\033[92m"
    red = "\033[91m"
    gray = "\033[90m"
    reset = "\033[0m"

    print(f"\n{bold}{'='*70}")
    print("FEEDBACK SUMMARY")
    print(f"{'='*70}{reset}")

    if rated:
        print(f"\n{bold}Rated drafts:{reset}")
        print(f"  {'TICKET':<12} {'RATING':<8} {'NOTE'}")
        print(f"  {'-'*60}")
        for r in rated:
            color = green if r["feedback"] == "good" else red
            symbol = "✓" if r["feedback"] == "good" else "✗"
            note = (r.get("feedback_note") or "")[:45]
            print(f"  {color}{symbol} {r['ticket_id']:<11} {r['feedback']:<8}{reset} {gray}{note}{reset}")

    if unrated:
        print(f"\n{bold}Awaiting feedback ({len(unrated)} tickets):{reset}")
        for r in unrated:
            subject = (r.get("subject") or "")[:50]
            print(f"  {gray}• {r['ticket_id']:<12} {subject}{reset}")

    good = sum(1 for r in rated if r["feedback"] == "good")
    bad = sum(1 for r in rated if r["feedback"] == "bad")
    if rated:
        pct = round(good / len(rated) * 100)
        print(f"\n  {bold}Score: {green}{good} good{reset} / {red}{bad} bad{reset} — {pct}% approval rate")

    print()


def main():
    parser = argparse.ArgumentParser(description="Record agent feedback on triage drafts.")
    parser.add_argument("--ticket", help="Ticket ID to rate (e.g. TKT-001)")
    parser.add_argument("--rating", choices=["good", "bad"], help="Rate the draft")
    parser.add_argument("--note", default="", help="Optional note explaining the rating")
    parser.add_argument("--list", action="store_true", help="List all feedback collected")
    args = parser.parse_args()

    if args.list:
        list_feedback()
        return

    if not args.ticket or not args.rating:
        parser.error("--ticket and --rating are required (unless using --list)")

    save_feedback(args.ticket, args.rating, args.note)

    symbol = "✓" if args.rating == "good" else "✗"
    color = "\033[92m" if args.rating == "good" else "\033[91m"
    reset = "\033[0m"
    print(f"\n  {color}{symbol} Feedback saved: {args.ticket} → {args.rating.upper()}{reset}")
    if args.note:
        print(f"    Note: {args.note}")
    print()


if __name__ == "__main__":
    main()
