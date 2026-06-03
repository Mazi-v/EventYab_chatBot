"""
SQLite persistence for chat turns and feedback (Phase 1 + Phase 2).
"""
from datetime import datetime, timezone, timedelta
import uuid
import logging
import os
import sqlite3

logger = logging.getLogger(__name__)


def _db_path():
    """
    Default: backend/chatbot.db next to this file.
    If CHATBOT_DB_PATH is set: absolute paths are used as-is; relative paths are
    resolved against the backend/ directory (so 'chatbot.db' always hits local DB
    regardless of process cwd).
    """
    base_dir = os.path.dirname(os.path.abspath(__file__))
    raw = (os.environ.get("CHATBOT_DB_PATH") or "").strip()
    if not raw:
        return os.path.join(base_dir, "chatbot.db")
    if os.path.isabs(raw):
        return raw
    return os.path.join(base_dir, raw)


def _connect():
    conn = sqlite3.connect(_db_path(), check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _ensure_schema(conn):
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS chat_turns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            turn_token TEXT UNIQUE,
            created_at TEXT NOT NULL,
            session_id TEXT,
            user_message TEXT NOT NULL,
            assistant_message TEXT NOT NULL,
            source TEXT NOT NULL,
            top_faq_score REAL,
            faq_count INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_chat_turns_created_at ON chat_turns(created_at);
        CREATE INDEX IF NOT EXISTS idx_chat_turns_token ON chat_turns(turn_token);

        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            turn_id INTEGER NOT NULL,
            vote TEXT NOT NULL,
            comment TEXT,
            session_id TEXT,
            UNIQUE(turn_id),
            FOREIGN KEY(turn_id) REFERENCES chat_turns(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_feedback_turn_id ON feedback(turn_id);
        """
    )
    # Migrate existing DB: add turn_token column if absent
    try:
        conn.execute("ALTER TABLE chat_turns ADD COLUMN turn_token TEXT")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_chat_turns_token ON chat_turns(turn_token)")
        conn.commit()
    except Exception:
        pass  # column already exists

    # Migrate existing DB: rebuild feedback table with ON DELETE CASCADE if absent.
    # SQLite cannot ALTER a constraint; recreate the table instead.
    try:
        cur = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='feedback'"
        )
        row = cur.fetchone()
        if row and "ON DELETE CASCADE" not in (row[0] or ""):
            conn.executescript(
                """
                DROP TABLE IF EXISTS feedback_new;
                CREATE TABLE feedback_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    turn_id INTEGER NOT NULL,
                    vote TEXT NOT NULL,
                    comment TEXT,
                    session_id TEXT,
                    UNIQUE(turn_id),
                    FOREIGN KEY(turn_id) REFERENCES chat_turns(id) ON DELETE CASCADE
                );
                INSERT INTO feedback_new SELECT * FROM feedback;
                DROP TABLE feedback;
                ALTER TABLE feedback_new RENAME TO feedback;
                CREATE INDEX IF NOT EXISTS idx_feedback_turn_id ON feedback(turn_id);
                """
            )
    except Exception as e:
        logger.warning("feedback CASCADE migration skipped: %s", e)

    conn.commit()


def _init_db():
    """Run schema creation/migration once at process startup."""
    conn = None
    try:
        conn = _connect()
        _ensure_schema(conn)
    except Exception as e:
        logger.error("chat_db _init_db error: %s", e, exc_info=True)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


_init_db()


def insert_chat_turn(
    *,
    session_id,
    user_message,
    assistant_message,
    source,
    top_faq_score=None,
    faq_count=None,
):
    """
    Insert one completed chat turn. Returns turn id or None on failure.
    """
    conn = None
    try:
        conn = _connect()
        now = datetime.now(timezone.utc).isoformat()
        token = str(uuid.uuid4())
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO chat_turns (
                turn_token, created_at, session_id, user_message, assistant_message,
                source, top_faq_score, faq_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                token,
                now,
                session_id or None,
                user_message,
                assistant_message,
                source,
                top_faq_score,
                faq_count,
            ),
        )
        conn.commit()
        return token
    except Exception as e:
        logger.error("chat_db insert_chat_turn error: %s", e, exc_info=True)
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def upsert_feedback(*, turn_token, vote, comment=None, session_id=None):
    """One row per turn; later votes update the same row.

    Raises ValueError if turn_token is not found (prevents cross-user feedback).
    """
    conn = None
    try:
        conn = _connect()
        cur = conn.execute(
            "SELECT id, created_at, session_id FROM chat_turns WHERE turn_token = ?",
            (turn_token,),
        )
        row = cur.fetchone()
        if row is None:
            raise ValueError("Invalid turn_token")
        turn_id, created_at_str, stored_session_id = row
        # Reject if both sides have a known session and they don't match.
        # Anonymous turns (no stored session) still accept feedback.
        if session_id and stored_session_id and session_id != stored_session_id:
            raise ValueError("Invalid turn_token")
        # Reject feedback on turns older than 72 hours.
        # Use a flag so a malformed timestamp in the DB never blocks valid feedback.
        # Truncate to 26 chars for Python <3.11 compat (cannot parse "+00:00" suffix).
        _expired = False
        try:
            created = datetime.fromisoformat(
                created_at_str[:26]).replace(tzinfo=timezone.utc)
            _expired = datetime.now(timezone.utc) - \
                created > timedelta(hours=72)
        except Exception:
            pass  # don't block feedback if timestamp is malformed
        if _expired:
            raise ValueError("turn_token expired")
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO feedback (created_at, turn_id, vote, comment, session_id)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(turn_id) DO UPDATE SET
                vote = excluded.vote,
                comment = excluded.comment,
                created_at = excluded.created_at,
                session_id = excluded.session_id
            """,
            (now, turn_id, vote, comment, session_id or None),
        )
        conn.commit()
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
