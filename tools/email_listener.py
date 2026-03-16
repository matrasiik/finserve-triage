"""
FinServe — Real Email Listener (IMAP polling).
Polls a support mailbox and passes new emails through the triage pipeline.

Usage:
    py tools/email_listener.py --host imap.gmail.com --user support@finserve.pl --password "xxx" --interval 30
    py tools/email_listener.py --host imap.gmail.com --user support@finserve.pl --password "xxx" --once

Environment variables (alternative to CLI args):
    IMAP_HOST, IMAP_USER, IMAP_PASSWORD, IMAP_MAILBOX, IMAP_INTERVAL

Requirements:
    pip install anthropic python-dotenv
    (imaplib and email are Python stdlib — no extra install needed)

Gmail setup:
    1. Enable IMAP in Gmail settings
    2. Use an App Password (not your regular password) — Google Account → Security → App Passwords
    3. Set IMAP_HOST=imap.gmail.com, IMAP_USER=your@gmail.com, IMAP_PASSWORD=app_password
"""

import argparse
import email
import imaplib
import os
import time
from datetime import datetime
from email.header import decode_header

from dotenv import load_dotenv

load_dotenv()


def decode_str(value: str | bytes | None) -> str:
    """Decode email header value (handles encoded words like =?utf-8?...)."""
    if value is None:
        return ""
    if isinstance(value, bytes):
        parts = decode_header(value.decode("utf-8", errors="replace"))
    else:
        parts = decode_header(value)
    decoded = []
    for part, charset in parts:
        if isinstance(part, bytes):
            decoded.append(part.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(part)
    return " ".join(decoded)


def get_text_body(msg: email.message.Message) -> str:
    """Extract plain text body from an email message."""
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get("Content-Disposition"):
                charset = part.get_content_charset() or "utf-8"
                body = part.get_payload(decode=True).decode(charset, errors="replace")
                break
    else:
        if msg.get_content_type() == "text/plain":
            charset = msg.get_content_charset() or "utf-8"
            body = msg.get_payload(decode=True).decode(charset, errors="replace")
    return body.strip()


def fetch_unseen_emails(host: str, user: str, password: str, mailbox: str = "INBOX") -> list[dict]:
    """
    Connect to IMAP, fetch unseen emails, mark them as seen.
    Returns list of ticket dicts ready for triage_ticket().
    """
    tickets = []
    try:
        conn = imaplib.IMAP4_SSL(host)
        conn.login(user, password)
        conn.select(mailbox)

        _, msg_ids = conn.search(None, "UNSEEN")
        ids = msg_ids[0].split()

        if not ids:
            return []

        print(f"  [IMAP] Found {len(ids)} unseen email(s) in {mailbox}")

        for msg_id in ids:
            _, msg_data = conn.fetch(msg_id, "(RFC822)")
            raw = msg_data[0][1]
            msg = email.message_from_bytes(raw)

            subject = decode_str(msg.get("Subject", ""))
            from_raw = decode_str(msg.get("From", ""))
            date_raw = msg.get("Date", "")

            # Parse sender name and email
            sender_name = from_raw
            sender_email = ""
            if "<" in from_raw and ">" in from_raw:
                sender_name = from_raw[:from_raw.index("<")].strip().strip('"')
                sender_email = from_raw[from_raw.index("<") + 1:from_raw.index(">")].strip()
            elif "@" in from_raw:
                sender_email = from_raw.strip()
                sender_name = sender_email.split("@")[0]

            body = get_text_body(msg)

            # Build a ticket ID from timestamp + message-id hash
            msg_id_header = msg.get("Message-ID", str(msg_id.decode()))
            ticket_id = "EMAIL-" + str(abs(hash(msg_id_header)))[:8]

            tickets.append({
                "id": ticket_id,
                "sender_name": sender_name,
                "sender_email": sender_email,
                "subject": subject,
                "body": body,
                "received_at": date_raw,
                "channel": "email",
            })

            # Mark as seen
            conn.store(msg_id, "+FLAGS", "\\Seen")

        conn.logout()
    except imaplib.IMAP4.error as e:
        print(f"  [IMAP ERROR] {e}")
    return tickets


def run_once(host: str, user: str, password: str, mailbox: str):
    from tools.triage_ticket import triage_ticket, print_result

    print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Checking {mailbox} on {host}...")
    tickets = fetch_unseen_emails(host, user, password, mailbox)

    if not tickets:
        print("  No new emails.")
        return

    for ticket in tickets:
        print(f"\n  Processing {ticket['id']}: {ticket['subject'][:60]}")
        result = triage_ticket(ticket)
        if result.get("is_spam"):
            print(f"  [SPAM] {result.get('spam_reason')}")
        elif result.get("is_duplicate"):
            print(f"  [DUPLICATE of {result.get('duplicate_of')}] Skipped.")
        else:
            print_result(result)


def main():
    parser = argparse.ArgumentParser(description="FinServe IMAP Email Listener")
    parser.add_argument("--host",     default=os.getenv("IMAP_HOST", "imap.gmail.com"))
    parser.add_argument("--user",     default=os.getenv("IMAP_USER", ""))
    parser.add_argument("--password", default=os.getenv("IMAP_PASSWORD", ""))
    parser.add_argument("--mailbox",  default=os.getenv("IMAP_MAILBOX", "INBOX"))
    parser.add_argument("--interval", type=int, default=int(os.getenv("IMAP_INTERVAL", "30")),
                        help="Polling interval in seconds (default: 30)")
    parser.add_argument("--once",     action="store_true", help="Run once and exit (no loop)")
    args = parser.parse_args()

    if not args.user or not args.password:
        parser.error(
            "IMAP credentials required. Use --user / --password or set IMAP_USER / IMAP_PASSWORD in .env"
        )

    bold = "\033[1m"
    cyan = "\033[96m"
    reset = "\033[0m"
    print(f"\n{cyan}{bold}FinServe Email Listener — {args.host} / {args.mailbox}{reset}")
    print(f"Polling every {args.interval}s. Press Ctrl+C to stop.\n")

    if args.once:
        run_once(args.host, args.user, args.password, args.mailbox)
        return

    try:
        while True:
            run_once(args.host, args.user, args.password, args.mailbox)
            print(f"  Next check in {args.interval}s...\n")
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nListener stopped.")


if __name__ == "__main__":
    main()
