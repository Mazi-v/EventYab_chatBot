"""Pinecone search, query augmentation, rewriting, and decomposition."""

import json
import logging
import re
from types import SimpleNamespace
from typing import Optional

import pybreaker

logger = logging.getLogger(__name__)

from config import (
    FAQ_SEARCH_TOP_K,
    CHATBOT_ROLE_FILTER_ENABLED,
    GPT_MODEL,
    REWRITE_SKIP_MAX_CHARS,
    REWRITE_SKIP_MAX_WORDS,
    SHORT_KEYWORD_EXPAND_MAX_WORDS,
    OPENAI_TIMEOUT_FAST,
    PINECONE_TIMEOUT,
)
from services import index, embedding_model, openai_client
from circuit_breakers import openai_breaker, pinecone_breaker
from gpt import _parse_json_from_message
from guards import (
    _faq_audience_from_meta,
    _faq_audience_matches_role,
    _query_suggests_organizer_revenue_intent,
)

# ── Short-query keyword expansions ─────────────────────────────────────────────
_SHORT_QUERY_KEYWORD_EXPANSIONS = {
    "refund": "refund policy cancellation Refund Request form EventYab",
    "refunds": "refund policy cancellation Refund Request form EventYab",
    "payouts": "organizer payout Wednesday Interac PayPal payment@eventyab.com",
    "wallet": "wallet balance credit activity profile EventYab",
    "revenue": "organizer Sales Report Analytics Event Financial Reports event page",
    "coupons": "coupon codes Manage coupons discount checkout EventYab",
    "complimentary": "complimentary tickets Register as Complimentary service fee",
    "referral": "referral codes Manage Referrals Copy Link EventYab",
    "referrals": "referral codes Manage Referrals Copy Link EventYab",
    "checkin": "check-in scan QR EventYab Organizer door ticket",
    "check-in": "check-in scan QR EventYab Organizer door ticket",
    "fees": "ticket purchase fees EventYab PayPal Service Fee",
    "support": "contact support EventYab email technical payment",
    "help": "contact support EventYab email technical payment",
}

_CHATTY_FOR_REWRITE_RE = re.compile(
    r"i\s+was\s+wondering|i\s+don'?t\s+really|don'?t\s+really\s+understand|"
    r"i'?m\s+not\s+really\s+sure|just\s+wondering|kind\s+of\s+policy|"
    r"i\s+don'?t\s+really\s+understand|can\s+you\s+tell\s+me\s+more",
    re.I,
)


def _normalize_short_query_key(q: str) -> str:
    """Lowercase, collapse spaces, treat hyphens as spaces for lookup."""
    t = q.lower().strip().replace("-", " ")
    return " ".join(t.split())


# ── Query augmentation ─────────────────────────────────────────────────────────

def augment_query_for_search(query_text: str) -> str:
    """Add terms that align user phrasing with FAQ wording in the index."""
    if not query_text or not str(query_text).strip():
        return query_text
    ql = query_text.lower()
    ql_ns = ql.replace("'", "")
    if (
        ("dont sell" in ql_ns or "not sell" in ql_ns or "do not sell" in ql_ns)
        and "ticket" in ql
    ):
        return (
            f"{query_text.strip()} "
            "not manage ticket sales on EventYab outside EventYab"
        )
    if _query_suggests_organizer_revenue_intent(ql):
        return (
            f"{query_text.strip()} "
            "organizer ticket sales Analytics Hub Sales Report "
            "Event Financial Reports event page not profile wallet credit"
        )
    if (
        any(p in ql for p in ("attendee list", "attendee", "guest list"))
        and any(
            p in ql
            for p in ("download", "export", "get", "see", "how", "where", "find",
                      "who bought", "who attended")
        )
    ):
        return (
            f"{query_text.strip()} "
            "Sales Report guest list download organizer event page Reports"
        )
    words = query_text.split()
    if len(words) <= SHORT_KEYWORD_EXPAND_MAX_WORDS:
        key = _normalize_short_query_key(query_text)
        extra = _SHORT_QUERY_KEYWORD_EXPANSIONS.get(key)
        if extra:
            return f"{query_text.strip()} {extra}"
    return query_text


# ── Query rewrite / decompose ──────────────────────────────────────────────────

def should_use_query_rewrite(query_text: str) -> bool:
    """Use LLM rewrite for embedding when the message is long or chatty."""
    q = (query_text or "").strip()
    if not q:
        return False
    if _CHATTY_FOR_REWRITE_RE.search(q):
        return True
    if len(q) <= REWRITE_SKIP_MAX_CHARS and len(q.split()) <= REWRITE_SKIP_MAX_WORDS:
        return False
    return True


def rewrite_query_for_search(query_text: str) -> str:
    """
    Compress a verbose user message into a short keyword search string for embedding.
    Falls back to the original string if the LLM is unavailable or fails.
    """
    if not openai_client:
        return query_text
    try:
        response = openai_breaker.call(
            openai_client.chat.completions.create,
            model=GPT_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Rewrite the user's message into a short, clear search query for a FAQ "
                        "knowledge base about EventYab (event ticketing platform).\n"
                        "Rules:\n"
                        "- Keep only the core intent\n"
                        "- Remove greetings, filler words, and extra context\n"
                        "- Use simple, direct phrasing (prefer keywords over full sentences)\n"
                        "- Keep it under 10 words if possible\n"
                        "- Do NOT answer the question\n"
                        "- Output ONLY the search query, no explanation, no punctuation at the end"
                    ),
                },
                {"role": "user", "content": query_text},
            ],
            max_tokens=30,
            temperature=0,
            timeout=OPENAI_TIMEOUT_FAST,
        )
        rewritten = response.choices[0].message.content.strip().strip('"').strip("'")
        return rewritten if rewritten else query_text
    except pybreaker.CircuitBreakerError:
        logger.warning("OpenAI circuit breaker open; skipping query rewrite")
        return query_text
    except Exception as e:
        logger.warning("rewrite_query_for_search failed (%s); using original query", e)
        return query_text


def decompose_query(query_text: str) -> list:
    """
    Use the LLM to split a multi-part user message into 1–3 focused search strings.
    Returns a list with the original query as the single element on any failure.
    """
    if not openai_client:
        return [query_text]
    try:
        response = openai_breaker.call(
            openai_client.chat.completions.create,
            model=GPT_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Break the user message into 1 to 3 independent search queries for a FAQ "
                        "knowledge base about EventYab (event ticketing platform).\n"
                        "Rules:\n"
                        "- Each query must represent ONE distinct question\n"
                        "- Keep queries short and keyword-style\n"
                        "- Remove greetings and filler words\n"
                        "- Do NOT overlap queries\n"
                        "- If only one question exists, return a single query\n"
                        "- Maximum 3 queries\n"
                        'Output ONLY valid JSON: {"sub_queries": ["query1", "query2"]}'
                    ),
                },
                {"role": "user", "content": query_text},
            ],
            max_tokens=80,
            temperature=0,
            timeout=OPENAI_TIMEOUT_FAST,
        )
        raw = response.choices[0].message.content.strip()
        parsed = _parse_json_from_message(raw)
        if not parsed:
            return [query_text]
        sub_queries = [q.strip() for q in parsed.get("sub_queries", []) if str(q).strip()]
        if sub_queries:
            return sub_queries[:3]
        return [query_text]
    except pybreaker.CircuitBreakerError:
        logger.warning("OpenAI circuit breaker open; skipping query decomposition")
        return [query_text]
    except Exception as e:
        logger.warning("decompose_query failed (%s); falling back to single query", e)
        return [query_text]


# ── Pinecone search ────────────────────────────────────────────────────────────

def search_faqs(query_text: str, top_k: Optional[int] = None, role_filter: Optional[str] = None):
    """Search Pinecone for similar FAQs. Optional role_filter: buyer | organizer."""
    if top_k is None:
        top_k = FAQ_SEARCH_TOP_K
    augmented = augment_query_for_search(query_text)
    if augmented != query_text:
        logger.debug("Search query augmented: %r -> %r", query_text, augmented)

    query_embedding = embedding_model.encode(augmented, convert_to_numpy=True).tolist()

    pinecone_k = top_k
    if CHATBOT_ROLE_FILTER_ENABLED and role_filter in ("buyer", "organizer"):
        pinecone_k = min(max(top_k * 4, top_k), 50)

    try:
        results = pinecone_breaker.call(
            index.query,
            vector=query_embedding,
            top_k=pinecone_k,
            include_metadata=True,
            timeout=PINECONE_TIMEOUT,
        )
    except pybreaker.CircuitBreakerError:
        logger.warning("Pinecone circuit breaker open; returning empty results")
        return SimpleNamespace(matches=[])
    except Exception as e:
        logger.error("Pinecone query failed: %s", e, exc_info=True)
        return SimpleNamespace(matches=[])

    if not CHATBOT_ROLE_FILTER_ENABLED or role_filter not in ("buyer", "organizer"):
        return results

    raw_matches = list(results.matches)
    filtered = [
        m
        for m in raw_matches
        if _faq_audience_matches_role(
            _faq_audience_from_meta(m.metadata or {}),
            role_filter,
        )
    ]
    if len(filtered) >= top_k:
        logger.debug(
            "Role filter (%s): using %d of %d matching (requested %d raw hits)",
            role_filter, top_k, len(filtered), pinecone_k,
        )
        return SimpleNamespace(matches=filtered[:top_k])
    if len(filtered) > 0:
        logger.debug("Role filter (%s): %d hits (fewer than top_k=%d)", role_filter, len(filtered), top_k)
        return SimpleNamespace(matches=filtered)
    logger.debug("Role filter (%s) removed all matches; falling back to unfiltered top hits.", role_filter)
    return SimpleNamespace(matches=raw_matches[:top_k])


def merge_search_results(
    sub_queries: list, top_k: Optional[int] = None, role_filter: Optional[str] = None
) -> list:
    """
    Retrieve FAQs for each sub-query and deduplicate by question text.
    Returns a list of FAQ dicts sorted by score descending.
    """
    if top_k is None:
        top_k = FAQ_SEARCH_TOP_K
    seen_questions: set = set()
    merged = []
    for sq in sub_queries:
        try:
            results = search_faqs(sq, top_k=top_k, role_filter=role_filter)
            for match in results.matches:
                meta = match.metadata or {}
                q_text = meta.get("question", "")
                if q_text not in seen_questions:
                    seen_questions.add(q_text)
                    merged.append({
                        "question": q_text,
                        "answer": meta.get("answer", ""),
                        "score": float(match.score),
                        "tags": meta.get("tags", []),
                        "audience": _faq_audience_from_meta(meta),
                        "faq_id": meta.get("faq_id"),
                    })
        except Exception as e:
            logger.warning("merge_search_results: sub-query %r failed (%s); skipping", sq, e)
    merged.sort(key=lambda x: x["score"], reverse=True)
    return merged
