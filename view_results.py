"""
FinServe Triage — przeglądarka wyników z bazy SQLite.

Usage:
    py view_results.py                        # wszystkie wyniki
    py view_results.py --priority high        # tylko HIGH
    py view_results.py --category complaint   # tylko skargi
    py view_results.py --id TKT-003           # szczegóły jednego ticketu
"""

import argparse
import json
from tools.db import query_results, get_connection, init_db

PRIORITY_COLORS = {"high": "\033[91m", "medium": "\033[93m", "low": "\033[92m"}
RESET = "\033[0m"
BOLD = "\033[1m"


def list_results(priority=None, category=None):
    results = query_results(priority=priority, category=category)
    if not results:
        print("Brak wyników w bazie.")
        return

    print(f"\n{BOLD}{'#':<4} {'TICKET':<12} {'DATA':<20} {'KATEGORIA':<28} {'PRIOR':<8} {'SENTIMENT':<12} {'ASSIGNEE'}{RESET}")
    print("-" * 105)
    for r in results:
        p_color = PRIORITY_COLORS.get(r["priority"], "")
        date = r["processed_at"][:16].replace("T", " ")
        print(
            f"{r['id']:<4} {r['ticket_id']:<12} {date:<20} {r['category']:<28} "
            f"{p_color}{r['priority'].upper():<8}{RESET} {r['sentiment']:<12} {r['assignee']}"
        )
    print(f"\n  Łącznie: {len(results)} rekord(ów)\n")


def show_detail(ticket_id: str):
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM triage_results WHERE ticket_id = ? ORDER BY processed_at DESC",
            (ticket_id,)
        ).fetchall()

    if not rows:
        print(f"Brak wyników dla {ticket_id}")
        return

    r = dict(rows[0])
    p_color = PRIORITY_COLORS.get(r["priority"], "")

    print(f"\n{'='*70}")
    print(f"{BOLD}SZCZEGÓŁY — {r['ticket_id']}{RESET}")
    print(f"{'='*70}")
    print(f"  Od         : {r['sender_name']} <{r['sender_email']}>")
    print(f"  Temat      : {r['subject']}")
    print(f"  Kategoria  : {BOLD}{r['category']}{RESET}")
    print(f"  Priorytet  : {p_color}{BOLD}{r['priority'].upper()}{RESET}")
    print(f"  Sentiment  : {r['sentiment']}")
    print(f"  Assignee   : {r['assignee']}")
    print(f"  Czas rozw. : {r['resolution_time']}")
    print(f"  Przetworz. : {r['processed_at']}")
    print(f"\n  {BOLD}Podsumowanie:{RESET} {r['summary']}")

    kb = json.loads(r["kb_articles"] or "[]")
    if kb:
        print(f"\n  {BOLD}Artykuły KB:{RESET}")
        for a in kb:
            print(f"    - {a}")

    print(f"\n{'-'*70}")
    print(f"{BOLD}DRAFT ODPOWIEDZI:{RESET}")
    print(f"{'-'*70}")
    print(r["draft_response"])
    print(f"{'='*70}\n")


def main():
    parser = argparse.ArgumentParser(description="Przeglądaj wyniki triage z bazy SQLite.")
    parser.add_argument("--priority", choices=["high", "medium", "low"], help="Filtruj po priorytecie")
    parser.add_argument("--category", help="Filtruj po kategorii")
    parser.add_argument("--id", dest="ticket_id", help="Pokaż szczegóły konkretnego ticketu")
    args = parser.parse_args()

    if args.ticket_id:
        show_detail(args.ticket_id)
    else:
        list_results(priority=args.priority, category=args.category)


if __name__ == "__main__":
    main()
