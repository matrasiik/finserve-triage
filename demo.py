"""
FinServe Support Ticket AI Triage — Demo

Usage:
    py demo.py                              # Process sample_tickets.json
    py demo.py --tickets data/test_tickets.json
    py demo.py --fresh                      # Clear DB first (clean run)
    py demo.py --fresh --tickets data/test_tickets.json
    py demo.py --variant empathetic         # Use A/B prompt variant
"""

import argparse
import json
import sqlite3
import time
from pathlib import Path
from tools.triage_ticket import triage_ticket, print_result
from tools.db import DB_PATH


def clear_db():
    if DB_PATH.exists():
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("DELETE FROM triage_results")
        print("  [DB] Cleared triage_results for fresh run.\n")


def main():
    parser = argparse.ArgumentParser(description="FinServe Triage Demo")
    parser.add_argument("--tickets", default="data/sample_tickets.json", help="Tickets JSON file")
    parser.add_argument("--fresh", action="store_true", help="Clear DB before running")
    parser.add_argument("--variant", default="default", help="A/B prompt variant")
    args = parser.parse_args()

    if args.fresh:
        clear_db()

    bold = "\033[1m"
    cyan = "\033[96m"
    reset = "\033[0m"

    print(f"\n{cyan}{bold}")
    print("╔══════════════════════════════════════════════════════════════════════╗")
    print("║         FinServe — AI Support Ticket Triage Demo                    ║")
    print("║         Proof of Concept — Python + Claude API (Haiku)              ║")
    print("╚══════════════════════════════════════════════════════════════════════╝")
    print(reset)

    tickets_path = Path(args.tickets)
    with open(tickets_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    tickets = data["tickets"]
    results = []

    print(f"Processing {len(tickets)} incoming support tickets...\n")

    for i, ticket in enumerate(tickets, 1):
        print(f"[{i}/{len(tickets)}] Triaging {ticket['id']}: {ticket['subject'][:60]}...")
        start = time.time()
        result = triage_ticket(ticket, variant=args.variant)
        elapsed = time.time() - start
        result["_processing_time_s"] = round(elapsed, 2)
        results.append(result)
        if result.get("is_duplicate"):
            print(f"  \033[90m[DUPLICATE of {result.get('duplicate_of')}] Skipped — already processed.\033[0m")
        elif result.get("is_spam"):
            print(f"  \033[90m[SPAM FILTERED] {result.get('spam_reason')}\033[0m")
        else:
            print_result(result)

    print_summary(results)


def print_summary(results: list):
    bold = "\033[1m"
    cyan = "\033[96m"
    reset = "\033[0m"

    print(f"\n{cyan}{bold}{'='*70}")
    print("TRIAGE SUMMARY")
    print(f"{'='*70}{reset}")
    print(f"\n{'ID':<12} {'CATEGORY':<28} {'PRIORITY':<10} {'SENTIMENT':<12} {'ASSIGNEE':<16} {'TIME':>6}")
    print(f"{'-'*90}")

    for r in results:
        gray = "\033[90m"
        reset_c = "\033[0m"
        if r.get("is_spam"):
            print(
                f"{gray}{r.get('ticket_id', ''):<12} "
                f"{'[SPAM FILTERED]':<28} "
                f"{'—':<10} {'—':<12} {'—':<16} "
                f"{r.get('_processing_time_s', 0):>5.1f}s{reset_c}"
            )
            continue
        if r.get("is_duplicate"):
            dup_label = f"[DUPLICATE of {r.get('duplicate_of', '?')}]"
            print(
                f"{gray}{r.get('ticket_id', ''):<12} "
                f"{dup_label:<28} "
                f"{'---':<10} {'---':<12} {'---':<16} "
                f"{r.get('_processing_time_s', 0):>5.1f}s{reset_c}"
            )
            continue

        priority_colors = {"high": "\033[91m", "medium": "\033[93m", "low": "\033[92m"}
        p_color = priority_colors.get(r.get("priority", ""), "")
        p_reset = "\033[0m"

        print(
            f"{r.get('ticket_id', ''):<12} "
            f"{r.get('category', ''):<28} "
            f"{p_color}{r.get('priority', '').upper():<10}{p_reset} "
            f"{r.get('sentiment', ''):<12} "
            f"{r.get('suggested_assignee', ''):<16} "
            f"{r.get('_processing_time_s', 0):>5.1f}s"
        )

    total_time = sum(r.get("_processing_time_s", 0) for r in results)
    avg_time = total_time / len(results) if results else 0
    manual_time_per_ticket = 5 * 60  # 5 minutes in seconds
    time_saved = (manual_time_per_ticket * len(results)) - total_time

    print(f"\n{bold}Performance:{reset}")
    print(f"  Tickets processed : {len(results)}")
    print(f"  Total AI time     : {total_time:.1f}s")
    print(f"  Avg per ticket    : {avg_time:.1f}s")
    print(f"  Manual equivalent : ~{manual_time_per_ticket // 60} min/ticket × {len(results)} = ~{(manual_time_per_ticket * len(results)) // 60} min")
    print(f"  Time saved        : ~{time_saved / 60:.0f} minutes on {len(results)} tickets")

    spam_count = sum(1 for r in results if r.get("is_spam"))
    dup_count = sum(1 for r in results if r.get("is_duplicate"))
    if spam_count > 0:
        print(f"\n  \033[90m{bold}✗  {spam_count} ticket(s) filtered as SPAM — no agent time wasted{reset}")
    if dup_count > 0:
        print(f"\n  \033[90m{bold}⊘  {dup_count} duplicate(s) detected and suppressed{reset}")

    real_results = [r for r in results if not r.get("is_spam") and not r.get("is_duplicate")]
    high_count = sum(1 for r in real_results if r.get("priority") == "high")
    if high_count > 0:
        print(f"\n  \033[91m{bold}⚠  {high_count} HIGH priority ticket(s) require immediate attention{reset}")

    print()


if __name__ == "__main__":
    main()
