from config import MAX_CHAT_MESSAGE_LENGTH, _SESSION_ID_RE
from chat_db import insert_chat_turn
from text_utils import normalize_user_text
from router import route_chat
import asyncio
import functools
import logging
from datetime import timedelta

from quart import Blueprint, jsonify, request
from quart_rate_limiter import rate_limit

logger = logging.getLogger(__name__)

chat_bp = Blueprint("chat", __name__)


@chat_bp.route('/api/v1/chat', methods=['POST'])
@rate_limit(5, timedelta(minutes=1))
@rate_limit(50, timedelta(hours=1))
async def chat():
    """Main chat endpoint."""
    try:
        data = await request.get_json() or {}
        raw_message = (data.get("message") or "").strip()
        _raw_sid = (data.get("session_id") or "").strip()[:128]
        session_id = _raw_sid if _SESSION_ID_RE.match(_raw_sid) else None
        raw_role = (data.get("role") or "").strip().lower()
        if raw_role not in ("buyer", "organizer"):
            raw_role = None

        if not raw_message:
            return jsonify({"error": "Message is required"}), 400

        if len(raw_message) > MAX_CHAT_MESSAGE_LENGTH:
            return jsonify({
                "error": "Your message is too long. Please keep it under 300 characters and try again."
            }), 400

        query = normalize_user_text(raw_message)
        if not query:
            return jsonify({"error": "Message is required"}), 400

        if len(query) > MAX_CHAT_MESSAGE_LENGTH:
            return jsonify({
                "error": "Your message is too long. Please keep it under 300 characters and try again."
            }), 400

        response_data = await asyncio.to_thread(route_chat, query, raw_role)

        # Persist the turn and attach the token to the response
        top_faq_score = None
        if response_data.get("faqs"):
            top_faq_score = float(response_data["faqs"][0]["score"])
        faq_count = len(response_data.get("faqs") or [])

        turn_token = await asyncio.to_thread(
            functools.partial(
                insert_chat_turn,
                session_id=session_id,
                user_message=query,
                assistant_message=response_data["answer"],
                source=response_data["source"],
                top_faq_score=top_faq_score,
                faq_count=faq_count,
            )
        )
        if turn_token is not None:
            response_data["turn_token"] = turn_token

        response_data.pop("faqs", None)
        return jsonify(response_data)

    except Exception as e:
        logger.error("chat endpoint error: %s", e, exc_info=True)
        return jsonify({"error": "An unexpected error occurred. Please try again."}), 500
