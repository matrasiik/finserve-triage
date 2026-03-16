"""
FinServe Triage — SQLite storage layer.
Database file: .tmp/triage.db
"""

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / ".tmp" / "triage.db"


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _add_column_if_missing(conn, table: str, column: str, col_type: str):
    """Safely add a column if it doesn't exist yet (migration helper)."""
    try:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
    except sqlite3.OperationalError:
        pass  # Column already exists


def init_db():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS triage_results (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id       TEXT NOT NULL,
                sender_name     TEXT,
                sender_email    TEXT,
                subject         TEXT,
                category        TEXT,
                priority        TEXT,
                sentiment       TEXT,
                summary         TEXT,
                assignee        TEXT,
                resolution_time TEXT,
                kb_articles     TEXT,
                draft_response  TEXT,
                status          TEXT DEFAULT 'pending_review',
                dispatch_reason TEXT,
                processed_at    TEXT NOT NULL,
                -- New columns (added via migration for existing DBs)
                is_duplicate    INTEGER DEFAULT 0,
                duplicate_of    TEXT,
                auto_ack_sent   INTEGER DEFAULT 0,
                crm_segment     TEXT,
                crm_tier        TEXT,
                tone_score      INTEGER,
                tone_issues     TEXT,
                prompt_variant  TEXT DEFAULT 'default',
                feedback        TEXT,
                feedback_note   TEXT,
                feedback_at     TEXT
            )
        """)

        # Migration: add new columns to existing databases
        migrations = [
            ("is_duplicate",  "INTEGER DEFAULT 0"),
            ("duplicate_of",  "TEXT"),
            ("auto_ack_sent", "INTEGER DEFAULT 0"),
            ("crm_segment",   "TEXT"),
            ("crm_tier",      "TEXT"),
            ("tone_score",    "INTEGER"),
            ("tone_issues",   "TEXT"),
            ("prompt_variant","TEXT DEFAULT 'default'"),
            ("feedback",      "TEXT"),
            ("feedback_note", "TEXT"),
            ("feedback_at",   "TEXT"),
        ]
        for col, col_type in migrations:
            _add_column_if_missing(conn, "triage_results", col, col_type)


def save_result(result: dict):
    init_db()
    dispatch = result.get("dispatch", {})
    crm = result.get("crm", {}) or {}
    tone = result.get("tone", {}) or {}

    with get_connection() as conn:
        conn.execute("""
            INSERT INTO triage_results
                (ticket_id, sender_name, sender_email, subject, category, priority,
                 sentiment, summary, assignee, resolution_time, kb_articles,
                 draft_response, status, dispatch_reason, processed_at,
                 is_duplicate, duplicate_of, auto_ack_sent,
                 crm_segment, crm_tier, tone_score, tone_issues, prompt_variant)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            result.get("ticket_id"),
            result.get("sender_name"),
            result.get("sender_email"),
            result.get("original_subject"),
            result.get("category"),
            result.get("priority"),
            result.get("sentiment"),
            result.get("summary"),
            result.get("suggested_assignee"),
            result.get("estimated_resolution_time"),
            json.dumps(result.get("kb_articles", []), ensure_ascii=False),
            result.get("draft_response"),
            dispatch.get("status", "pending_review"),
            dispatch.get("reason", ""),
            datetime.utcnow().isoformat(),
            1 if result.get("is_duplicate") else 0,
            result.get("duplicate_of"),
            1 if result.get("auto_ack_sent") else 0,
            crm.get("segment"),
            crm.get("tier"),
            tone.get("score"),
            json.dumps(tone.get("issues", []), ensure_ascii=False) if tone.get("issues") else None,
            result.get("prompt_variant", "default"),
        ))


def get_sender_history(sender_email: str, limit: int = 3) -> list:
    """Return last N tickets from this sender (excluding spam/duplicates)."""
    init_db()
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT ticket_id, subject, category, summary, draft_response, processed_at
            FROM triage_results
            WHERE sender_email = ?
              AND category NOT IN ('spam')
              AND is_duplicate = 0
            ORDER BY processed_at DESC
            LIMIT ?
        """, (sender_email, limit)).fetchall()
    return [dict(r) for r in rows]


def check_duplicate(sender_email: str, subject: str, current_ticket_id: str = "", window_minutes: int = 30) -> str | None:
    """
    Check if same sender sent a ticket with the same subject in the last window_minutes.
    Excludes the current ticket_id so a ticket is never marked as its own duplicate.
    Returns the original ticket_id if duplicate found, else None.
    """
    if not sender_email or not subject:
        return None

    import re
    norm = re.sub(r'^(Re|Odp|FW|Fwd|PW|AW|TR):\s*', '', subject, flags=re.IGNORECASE).strip().lower()
    if not norm:
        return None

    cutoff = (datetime.utcnow() - timedelta(minutes=window_minutes)).isoformat()
    init_db()
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT ticket_id, subject FROM triage_results
            WHERE sender_email = ?
              AND processed_at >= ?
              AND is_duplicate = 0
              AND ticket_id != ?
            ORDER BY processed_at ASC
        """, (sender_email, cutoff, current_ticket_id)).fetchall()

    for row in rows:
        existing_norm = re.sub(
            r'^(Re|Odp|FW|Fwd|PW|AW|TR):\s*', '', row["subject"] or "", flags=re.IGNORECASE
        ).strip().lower()
        if existing_norm == norm:
            return row["ticket_id"]
    return None


def save_feedback(ticket_id: str, rating: str, note: str = ""):
    """Update feedback for a processed ticket. rating: 'good' | 'bad'"""
    init_db()
    with get_connection() as conn:
        conn.execute("""
            UPDATE triage_results
            SET feedback = ?, feedback_note = ?, feedback_at = ?
            WHERE ticket_id = ?
        """, (rating, note, datetime.utcnow().isoformat(), ticket_id))


def get_sla_breached(category: str = "complaint", max_business_days: int = 15) -> list:
    """Return tickets in given category that are past SLA (based on calendar days for simplicity)."""
    init_db()
    cutoff = (datetime.utcnow() - timedelta(days=max_business_days)).isoformat()
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT ticket_id, sender_name, sender_email, subject, priority, processed_at, status
            FROM triage_results
            WHERE category = ?
              AND status NOT IN ('resolved', 'spam_filtered')
              AND processed_at <= ?
            ORDER BY processed_at ASC
        """, (category, cutoff)).fetchall()
    return [dict(r) for r in rows]


def get_frustrated_repeat_clients(consecutive: int = 3) -> list:
    """
    Return senders whose last N tickets all have negative sentiment (frustrated or angry).
    These clients are at risk of escalating to KNF / ombudsman.
    """
    init_db()
    with get_connection() as conn:
        # Get all senders with at least N tickets
        senders = conn.execute("""
            SELECT sender_email, sender_name, COUNT(*) as cnt
            FROM triage_results
            WHERE sender_email IS NOT NULL AND sender_email != ''
              AND category NOT IN ('spam')
              AND is_duplicate = 0
            GROUP BY sender_email
            HAVING cnt >= ?
        """, (consecutive,)).fetchall()

    at_risk = []
    with get_connection() as conn:
        for sender in senders:
            last_n = conn.execute("""
                SELECT sentiment FROM triage_results
                WHERE sender_email = ?
                  AND category NOT IN ('spam')
                  AND is_duplicate = 0
                ORDER BY processed_at DESC
                LIMIT ?
            """, (sender["sender_email"], consecutive)).fetchall()

            sentiments = [r["sentiment"] for r in last_n]
            if all(s in ("frustrated", "angry") for s in sentiments):
                at_risk.append({
                    "sender_email": sender["sender_email"],
                    "sender_name": sender["sender_name"],
                    "consecutive_negative": len(sentiments),
                    "sentiments": sentiments,
                })
    return at_risk


def detect_systemic_issues(window_minutes: int = 60, threshold: int = 3) -> list:
    """
    Detect if multiple clients are reporting the same category in a short window.
    Returns list of {category, count, window_minutes} for categories above threshold.
    """
    init_db()
    cutoff = (datetime.utcnow() - timedelta(minutes=window_minutes)).isoformat()
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT category, COUNT(DISTINCT sender_email) as unique_senders
            FROM triage_results
            WHERE processed_at >= ?
              AND category NOT IN ('spam', 'other')
              AND is_duplicate = 0
            GROUP BY category
            HAVING unique_senders >= ?
            ORDER BY unique_senders DESC
        """, (cutoff, threshold)).fetchall()
    return [{"category": r["category"], "unique_senders": r["unique_senders"], "window_minutes": window_minutes} for r in rows]


def get_ab_stats() -> list:
    """Return average tone_score and dispatch counts grouped by prompt_variant."""
    init_db()
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT
                prompt_variant,
                COUNT(*) as total,
                ROUND(AVG(tone_score), 1) as avg_tone_score,
                SUM(CASE WHEN status = 'sent' THEN 1 ELSE 0 END) as auto_sent,
                SUM(CASE WHEN feedback = 'good' THEN 1 ELSE 0 END) as good_feedback,
                SUM(CASE WHEN feedback = 'bad' THEN 1 ELSE 0 END) as bad_feedback
            FROM triage_results
            WHERE category NOT IN ('spam')
              AND is_duplicate = 0
              AND prompt_variant IS NOT NULL
            GROUP BY prompt_variant
        """).fetchall()
    return [dict(r) for r in rows]


def query_results(priority: str = None, category: str = None, limit: int = 50) -> list:
    init_db()
    sql = "SELECT * FROM triage_results WHERE 1=1"
    params = []
    if priority:
        sql += " AND priority = ?"
        params.append(priority)
    if category:
        sql += " AND category = ?"
        params.append(category)
    sql += " ORDER BY processed_at DESC LIMIT ?"
    params.append(limit)

    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]
