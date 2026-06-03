from config import CHATBOT_SEARCH_ENABLED
from text_utils import normalize_user_text
from guards import _faq_audience_from_meta
from faq_search import search_faqs
import asyncio
import functools
import logging
from datetime import timedelta

from quart import Blueprint, jsonify, request
from quart_rate_limiter import rate_limit

logger = logging.getLogger(__name__)

search_bp = Blueprint("search", __name__)


@search_bp.route('/api/v1/search', methods=['POST'])
@rate_limit(5, timedelta(minutes=1))
@rate_limit(50, timedelta(hours=1))
async def search():
    """Simple search endpoint (returns FAQs only).

    Disabled by default in production (CHATBOT_SEARCH_ENABLED=false) because it
    exposes the full FAQ knowledge base without additional auth.
    """
    if not CHATBOT_SEARCH_ENABLED:
        return jsonify({"error": "Not found"}), 404
    try:
        data = await request.get_json() or {}
        raw_q = (data.get("query") or "").strip()
        try:
            top_k = max(1, min(int(data.get("top_k") or 5), 10))
        except (TypeError, ValueError):
            top_k = 5

        if not raw_q:
            return jsonify({"error": "Query is required"}), 400

        query = normalize_user_text(raw_q)
        if not query:
            return jsonify({"error": "Query is required"}), 400

        role_raw = (data.get("role") or "").strip().lower()
        role_f = role_raw if role_raw in ("buyer", "organizer") else None
        search_results = await asyncio.to_thread(
            functools.partial(search_faqs, query,
                              top_k=top_k, role_filter=role_f)
        )

        results = []
        for match in search_results.matches:
            meta = match.metadata or {}
            results.append({
                "id": match.id,
                "question": meta.get("question", ""),
                "answer": meta.get("answer", ""),
                "score": float(match.score),
                "tags": meta.get("tags", []),
                "audience": _faq_audience_from_meta(meta),
                "language": meta.get("language", "en"),
            })

        return jsonify({"query": query, "results": results, "count": len(results)})

    except Exception as e:
        logger.error("search endpoint error: %s", e, exc_info=True)
        return jsonify({"error": "An unexpected error occurred. Please try again."}), 500
