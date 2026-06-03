"""
90-day chat history retention job.

Deletes chat_turns (and their feedback rows via CASCADE) that are older than
RETENTION_DAYS. Run this daily via cron or systemd timer.

Usage:
    python3 scripts/db_cleanup.py               # dry-run: prints count only
    python3 scripts/db_cleanup.py --delete      # actually deletes rows
    python3 scripts/db_cleanup.py --days 30     # override retention window

Cron example (run at 3 AM daily):
    0 3 * * * /opt/chatbot/.venv/bin/python3 /opt/chatbot/scripts/db_cleanup.py --delete >> /var/log/chatbot-cleanup.log 2>&1

Environment:
    CHATBOT_DB_PATH   Override default DB location (same var as app.py)
    RETENTION_DAYS    Override default 90-day window (env var, int)
"""

import argparse
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone


def _db_path():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    raw = (os.environ.get("CHATBOT_DB_PATH") or "").strip()
    if not raw:
        return os.path.join(base_dir, "backend", "chatbot.db")
    if os.path.isabs(raw):
        return raw
    return os.path.join(base_dir, "backend", raw)


def _retention_days_default():
    raw = os.environ.get("RETENTION_DAYS", "").strip()
    try:
        return max(1, int(raw))
    except (ValueError, TypeError):
        return 90


def run(*, delete: bool, days: int) -> None:
    db = _db_path()
    if not os.path.isfile(db):
        print(f"ERROR: database not found at {db}", file=sys.stderr)
        sys.exit(1)

    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    print(f"DB path      : {db}")
    print(f"Retention    : {days} days")
    print(f"Cutoff (UTC) : {cutoff}")
    print(f"Mode         : {'DELETE' if delete else 'DRY-RUN'}")
    print()

    conn = sqlite3.connect(db)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    try:
        cur = conn.execute(
            "SELECT COUNT(*) FROM chat_turns WHERE created_at < ?", (cutoff,)
        )
        count = cur.fetchone()[0]
        print(f"Turns older than {days} days : {count}")

        if count == 0:
            print("Nothing to delete.")
            return

        cur = conn.execute(
            "SELECT COUNT(*) FROM feedback f "
            "JOIN chat_turns t ON t.id = f.turn_id "
            "WHERE t.created_at < ?",
            (cutoff,),
        )
        feedback_count = cur.fetchone()[0]
        print(f"Feedback rows that cascade : {feedback_count}")

        if not delete:
            print()
            print("Dry-run complete. Pass --delete to actually remove rows.")
            return

        # Delete feedback rows explicitly first, then turns.
        # ON DELETE CASCADE handles this automatically when foreign_keys=ON,
        # but we also do it explicitly as a safety net for older DBs that
        # were created before the CASCADE migration ran.
        conn.execute(
            "DELETE FROM feedback WHERE turn_id IN "
            "(SELECT id FROM chat_turns WHERE created_at < ?)",
            (cutoff,),
        )
        conn.execute("DELETE FROM chat_turns WHERE created_at < ?", (cutoff,))
        conn.commit()

        # Reclaim disk space (runs outside a transaction).
        conn.execute("VACUUM")
        print(f"\nDeleted {count} turn(s) and {feedback_count} feedback row(s).")
        print("VACUUM complete.")
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Clean up old chat history from chatbot.db")
    parser.add_argument(
        "--delete",
        action="store_true",
        help="Actually delete rows (default is dry-run)",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=_retention_days_default(),
        help="Delete turns older than this many days (default: 90, or RETENTION_DAYS env var)",
    )
    args = parser.parse_args()

    if args.days < 1:
        print("ERROR: --days must be at least 1", file=sys.stderr)
        sys.exit(1)

    run(delete=args.delete, days=args.days)


if __name__ == "__main__":
    main()
