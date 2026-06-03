from config import MAX_FEEDBACK_COMMENT_LENGTH, _SESSION_ID_RE
from chat_db import upsert_feedback
from text_utils import normalize_user_text
import asyncio
import functools
import logging
from datetime import timedelta

from quart import Blueprint, jsonify, request
from quart_rate_limiter import rate_limit

logger = logging.getLogger(__name__)

feedback_bp = Blueprint("feedback", __name__)


@feedback_bp.route('/api/v1/feedback', methods=['POST'])
@rate_limit(5, timedelta(minutes=1))
@rate_limit(50, timedelta(hours=1))
async def feedback():
    """Store thumbs up/down and optional comment for a chat turn."""
    try:
        data = await request.get_json() or {}
        turn_token_raw = (data.get("turn_token") or "").strip()
        vote = (data.get("vote") or "").strip().lower()
        raw_comment = (data.get("comment") or "").strip()
        _raw_sid = (data.get("session_id") or "").strip()[:128]
        session_id = _raw_sid if _SESSION_ID_RE.match(_raw_sid) else None

        if not turn_token_raw or vote not in ("up", "down"):
            return jsonify({"error": "turn_token and vote (up or down) are required"}), 400

        if len(raw_comment) > MAX_FEEDBACK_COMMENT_LENGTH:
            return jsonify({
                "error": (
                    f"Comment is too long. Please keep it under "
                    f"{MAX_FEEDBACK_COMMENT_LENGTH} characters."
                )
            }), 400

        comment = normalize_user_text(raw_comment)
        if len(comment) > MAX_FEEDBACK_COMMENT_LENGTH:
            return jsonify({
                "error": (
                    f"Comment is too long. Please keep it under "
                    f"{MAX_FEEDBACK_COMMENT_LENGTH} characters."
                )
            }), 400

        try:
            await asyncio.to_thread(
                functools.partial(
                    upsert_feedback,
                    turn_token=turn_token_raw,
                    vote=vote,
                    comment=(comment or None),
                    session_id=session_id,
                )
            )
        except ValueError:
            return jsonify({"error": "Invalid turn_token"}), 400
        except Exception as e:
            logger.error("feedback upsert error: %s", e, exc_info=True)
            return jsonify({"error": "Could not save feedback"}), 500

        return jsonify({"ok": True})
    except Exception as e:
        logger.error("feedback endpoint error: %s", e, exc_info=True)
        return jsonify({"error": "An unexpected error occurred. Please try again."}), 500
