"""Pure routing function: no Flask, no database, no HTTP.

route_chat(query, role) → dict  is the single entry point.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

from config import (
    SUPPORT_FALLBACK_ANSWER,
    ROLE_MISMATCH_CLARIFY_ANSWER,
    CHATBOT_AMBIGUOUS_CHANGE_CLARIFY_ANSWER,
    EVENT_CATALOG_HANDOFF_ANSWER,
    INSTRUCTION_OVERRIDE_ANSWER,
    GREETING_ANSWER,
    SOCIAL_ACK_ANSWER,
    CHIT_CHAT_ANSWER,
    SHORT_QUERY_CLARIFY_ANSWER,
    FAQ_FIXED_SUPPORT_BELOW,
    FAQ_GPT_MIN_SCORE,
    FAQ_GPT_MIN_GAP,
    FAQ_GPT_TIGHT_GAP_ENABLED,
    FAQ_FAQ_DIRECT_MIN_SCORE,
    FAQ_FAQ_DIRECT_MIN_GAP,
    FAQ_SEARCH_TOP_K,
    FAQ_FAQ_DIRECT_RELAX_MIN_SCORE,
    FAQ_FAQ_DIRECT_RELAX_GAP,
    FAQ_FAQ_DIRECT_AFTER_SELECT_FAIL_MIN_SCORE,
    CHATBOT_ROLE_FILTER_ENABLED,
    CHATBOT_ROLE_MISMATCH_ACTION,
    CHATBOT_INTENT_GUARD_ENABLED,
    CHATBOT_ACCOUNT_INTENT_GUARD_ENABLED,
    CHATBOT_TOP_FAQ_MISMATCH_GUARD_ENABLED,
    CHATBOT_AMBIGUOUS_CHANGE_ENABLED,
    CHATBOT_FORMAT_FAQ_DIRECT,
    CHATBOT_FORMAT_FAQ_DIRECT_MIN_CHARS,
    CHATBOT_DEBUG_RESPONSE,
    CHATBOT_SHORT_QUERY_MIN_SCORE,
)
from intent import (
    query_hits_policy_block,
    query_hits_event_listing_intent,
    query_hits_instruction_override,
    query_hits_greeting,
    query_hits_social_ack,
    query_hits_chit_chat,
    query_hits_short_low_confidence,
    query_hits_priority_topic_intent,
    query_hits_weather_ood,
    is_multi_question,
)
from guards import (
    _faq_audience_from_meta,
    _faq_audience_conflicts_user_role,
    _should_skip_wallet_faq_direct,
    _faq_direct_intent_conflict,
    _faq_direct_account_login_mismatch,
    _faq_direct_mismatch_gpt_escalate,
    _faq_direct_top1_trustworthy,
    _support_only_guard_source,
    _query_is_under_specified_change,
)
from faq_search import (
    search_faqs,
    decompose_query,
    merge_search_results,
    rewrite_query_for_search,
    should_use_query_rewrite,
)
from gpt import (
    generate_gpt_response,
    generate_gpt_select_verbatim_faq_answer,
    format_faq_direct_answer_gpt,
)
from text_utils import enrich_answer_markdown
from services import openai_client


def route_chat(query: str, role: Optional[str]) -> dict:
    """
    Core routing logic. Pure function: no Flask context, no DB, no HTTP.

    Parameters
    ----------
    query : str
        Already-normalized user message.
    role : Optional[str]
        Validated role string: 'buyer', 'organizer', or None.

    Returns
    -------
    dict
        Keys: answer, source, faqs, role, query.
        Debug keys added when CHATBOT_DEBUG_RESPONSE is True.
    """
    response_data: dict = {
        "query": query,
        "faqs": [],
        "answer": None,
        "source": "pinecone",
        "role": role,
    }

    # ── Pre-retrieval short-circuits ──────────────────────────────────────────
    if query_hits_policy_block(query):
        response_data["answer"] = SUPPORT_FALLBACK_ANSWER
        response_data["source"] = "policy_block"
        logger.debug("Policy block matched; skipping Pinecone and GPT.")

    elif query_hits_instruction_override(query):
        response_data["answer"] = INSTRUCTION_OVERRIDE_ANSWER
        response_data["source"] = "instruction_override"
        logger.debug("Instruction-override pattern; skipping Pinecone and GPT.")

    elif query_hits_greeting(query):
        response_data["answer"] = GREETING_ANSWER
        response_data["source"] = "greeting"
        logger.debug("Greeting detected; skipping Pinecone and GPT.")

    elif query_hits_social_ack(query):
        response_data["answer"] = SOCIAL_ACK_ANSWER
        response_data["source"] = "social_ack"
        logger.debug("Social acknowledgment; skipping Pinecone and GPT.")

    elif query_hits_chit_chat(query):
        response_data["answer"] = CHIT_CHAT_ANSWER
        response_data["source"] = "chit_chat"
        logger.debug("Chit-chat / creative prompt; skipping Pinecone and GPT.")

    elif query_hits_weather_ood(query):
        response_data["answer"] = SUPPORT_FALLBACK_ANSWER
        response_data["source"] = "ood_general"
        logger.debug("Weather/forecast-style query; support handoff (no FAQ search).")

    elif (
        query_hits_event_listing_intent(query)
        and not query_hits_priority_topic_intent(query)
    ):
        response_data["answer"] = EVENT_CATALOG_HANDOFF_ANSWER
        response_data["source"] = "event_catalog_handoff"
        logger.debug("Event listing intent; catalog handoff (skipping Pinecone).")

    else:
        # ── Retrieval + routing ───────────────────────────────────────────────
        if (
            query_hits_event_listing_intent(query)
            and query_hits_priority_topic_intent(query)
        ):
            logger.debug("Event listing + priority topic; FAQ search (skipping catalog-only handoff).")

        faq_select_failed = False
        multi = is_multi_question(query)
        role_filter = role if CHATBOT_ROLE_FILTER_ENABLED else None

        if multi:
            logger.debug("Multi-question detected; decomposing query...")
            sub_queries = decompose_query(query)
            logger.debug("Sub-queries: %s", sub_queries)
            response_data["faqs"] = merge_search_results(
                sub_queries,
                top_k=FAQ_SEARCH_TOP_K,
                role_filter=role_filter,
            )
        else:
            if should_use_query_rewrite(query):
                search_query = rewrite_query_for_search(query)
                if search_query != query:
                    logger.debug("Query rewritten for search: %r", search_query)
            else:
                search_query = query
                logger.debug("Using raw query for search (rewrite skipped; short/clear message).")

            search_results = search_faqs(
                search_query,
                top_k=FAQ_SEARCH_TOP_K,
                role_filter=role_filter,
            )
            for match in search_results.matches:
                meta = match.metadata or {}
                response_data["faqs"].append({
                    "question": meta.get("question", ""),
                    "answer": meta.get("answer", ""),
                    "score": float(match.score),
                    "tags": meta.get("tags", []),
                    "audience": _faq_audience_from_meta(meta),
                    "faq_id": meta.get("faq_id"),
                })

        faqs = response_data["faqs"]
        has_faqs = bool(faqs)
        top_score = float(faqs[0]["score"]) if has_faqs else None
        if has_faqs and len(faqs) >= 2:
            score_gap = top_score - float(faqs[1]["score"])
        elif has_faqs:
            score_gap = 1.0
        else:
            score_gap = None

        # ── Role mismatch ──────────────────────────────────────────────────────
        role_mismatch_handled = False
        if (
            CHATBOT_ROLE_MISMATCH_ACTION in ("clarify", "fallback")
            and role
            and has_faqs
            and _faq_audience_conflicts_user_role(role, faqs[0])
        ):
            role_mismatch_handled = True
            if CHATBOT_ROLE_MISMATCH_ACTION == "clarify":
                response_data["answer"] = ROLE_MISMATCH_CLARIFY_ANSWER
                response_data["source"] = "role_mismatch_clarify"
                logger.debug("Top FAQ audience conflicts with user role; clarify.")
            else:
                response_data["answer"] = SUPPORT_FALLBACK_ANSWER
                response_data["source"] = "role_mismatch_fallback"
                logger.debug("Top FAQ audience conflicts with user role; support fallback.")

        # ── Ambiguous change guard ─────────────────────────────────────────────
        if (
            CHATBOT_AMBIGUOUS_CHANGE_ENABLED
            and not role_mismatch_handled
            and not response_data.get("answer")
            and _query_is_under_specified_change(query)
        ):
            response_data["answer"] = CHATBOT_AMBIGUOUS_CHANGE_CLARIFY_ANSWER
            response_data["source"] = "ambiguous_clarify"
            logger.debug("Under-specified change question -> ambiguous_clarify.")

        # ── Short + low-confidence → clarify ──────────────────────────────────
        if (
            not role_mismatch_handled
            and not response_data.get("answer")
            and has_faqs
            and top_score is not None
            and query_hits_short_low_confidence(query, top_score)
        ):
            response_data["answer"] = SHORT_QUERY_CLARIFY_ANSWER
            response_data["source"] = "short_query_clarify"
            logger.debug("Short query + low score (%.3f < %.3f); asking for clarification.",
                         top_score, CHATBOT_SHORT_QUERY_MIN_SCORE)

        # ── Support-only guard (checkout / receipt / payment-privacy) ──────────
        elif (
            not role_mismatch_handled
            and not response_data.get("answer")
            and has_faqs
            and (_sos := _support_only_guard_source(query))
        ):
            response_data["answer"] = SUPPORT_FALLBACK_ANSWER
            response_data["source"] = _sos
            logger.debug("Support-only guard (%s); no GPT or FAQ body.", _sos)

        # ── Below fixed threshold → support fallback ──────────────────────────
        elif (
            not role_mismatch_handled
            and not response_data.get("answer")
            and has_faqs
            and top_score < FAQ_FIXED_SUPPORT_BELOW
        ):
            response_data["answer"] = SUPPORT_FALLBACK_ANSWER
            response_data["source"] = "low_confidence_fallback"
            logger.debug("top_score %.3f < %.3f; fixed support (no raw FAQ body).", top_score, FAQ_FIXED_SUPPORT_BELOW)

        # ── Strong match → GPT with context ───────────────────────────────────
        elif (
            not role_mismatch_handled
            and not response_data.get("answer")
            and openai_client
            and has_faqs
            and top_score >= FAQ_GPT_MIN_SCORE
            and score_gap is not None
            and score_gap >= FAQ_GPT_MIN_GAP
        ):
            logger.debug("Strong match (score=%.3f, gap=%.3f); attempting GPT generation...", top_score, score_gap)
            gpt_answer = generate_gpt_response(query, faqs, is_multi=multi, user_role=role)
            if gpt_answer:
                response_data["answer"] = gpt_answer
                response_data["source"] = "gpt_with_context"
                logger.debug("Using GPT response")
            else:
                logger.debug("GPT returned None, will fall back to FAQ answer")

        # ── Tight gap → FAQ index selection (verbatim body) ───────────────────
        elif (
            not role_mismatch_handled
            and not response_data.get("answer")
            and FAQ_GPT_TIGHT_GAP_ENABLED
            and openai_client
            and has_faqs
            and top_score is not None
            and top_score >= FAQ_GPT_MIN_SCORE
            and score_gap is not None
            and len(faqs) >= 2
            and score_gap < FAQ_GPT_MIN_GAP
        ):
            logger.debug("Tight gap (score=%.3f, gap=%.3f < %.3f); FAQ index selection + verbatim body...",
                         top_score, score_gap, FAQ_GPT_MIN_GAP)
            picked = generate_gpt_select_verbatim_faq_answer(
                query, faqs, is_multi=multi, user_role=role
            )
            if picked:
                response_data["answer"] = picked
                response_data["source"] = "gpt_faq_select"
                logger.debug("Using verbatim FAQ(s) chosen by GPT")
            else:
                faq_select_failed = True
                logger.debug("FAQ selection returned nothing; will fall back to direct FAQ / support")

        else:
            if role_mismatch_handled:
                pass
            elif response_data.get("answer"):
                pass
            elif not openai_client:
                logger.debug("openai_client not initialized, skipping GPT")
            elif not has_faqs:
                logger.debug("No FAQ matches found, skipping GPT")
            else:
                logger.debug("Below GPT tier (score=%s, gap=%s); skipping GPT", top_score, score_gap)

        # ── faq_direct fallback ────────────────────────────────────────────────
        if (
            not role_mismatch_handled
            and not response_data.get("answer")
            and response_data["faqs"]
        ):
            faqs = response_data["faqs"]
            gap_ok = score_gap is not None and score_gap >= FAQ_FAQ_DIRECT_MIN_GAP
            relax_ok = (
                score_gap is not None
                and top_score >= FAQ_FAQ_DIRECT_RELAX_MIN_SCORE
                and score_gap >= FAQ_FAQ_DIRECT_RELAX_GAP
            )
            ok_direct = (
                top_score >= FAQ_FAQ_DIRECT_MIN_SCORE
                and score_gap is not None
                and (len(faqs) < 2 or gap_ok or relax_ok)
            )
            if (
                faq_select_failed
                and FAQ_FAQ_DIRECT_AFTER_SELECT_FAIL_MIN_SCORE > 0
                and top_score is not None
                and top_score < FAQ_FAQ_DIRECT_AFTER_SELECT_FAIL_MIN_SCORE
            ):
                ok_direct = False
                logger.debug("FAQ select failed + low top_score; skipping raw FAQ #1 (<%.3f)",
                             FAQ_FAQ_DIRECT_AFTER_SELECT_FAIL_MIN_SCORE)

            if ok_direct:
                if _should_skip_wallet_faq_direct(query, faqs):
                    if openai_client:
                        gpt_answer = generate_gpt_response(query, faqs, is_multi=multi, user_role=role)
                        if gpt_answer:
                            response_data["answer"] = gpt_answer
                            response_data["source"] = "gpt_with_context"
                            logger.debug("Wallet FAQ #1 skipped (organizer revenue intent); using GPT with retrieved context")
                    if not response_data.get("answer"):
                        response_data["answer"] = SUPPORT_FALLBACK_ANSWER
                        response_data["source"] = "medium_confidence_fallback"
                        logger.debug("Wallet FAQ skipped; GPT unavailable or failed -> support fallback")

                elif (
                    (CHATBOT_INTENT_GUARD_ENABLED and _faq_direct_intent_conflict(query, faqs[0]))
                    or (CHATBOT_TOP_FAQ_MISMATCH_GUARD_ENABLED and _faq_direct_mismatch_gpt_escalate(query, faqs[0]))
                ):
                    _fees_refund_mismatch = (
                        CHATBOT_INTENT_GUARD_ENABLED and _faq_direct_intent_conflict(query, faqs[0])
                    )
                    _top_faq_mismatch_only = (
                        CHATBOT_TOP_FAQ_MISMATCH_GUARD_ENABLED
                        and _faq_direct_mismatch_gpt_escalate(query, faqs[0])
                        and not _fees_refund_mismatch
                    )
                    if _fees_refund_mismatch:
                        logger.debug("Intent guard (fees/refund vs top FAQ); GPT with context (below normal GPT score tier allowed).")
                    if _top_faq_mismatch_only:
                        logger.debug("Top-FAQ mismatch guard; GPT with context (below normal GPT score tier allowed).")
                    if openai_client:
                        gpt_ig = generate_gpt_response(query, faqs, is_multi=multi, user_role=role)
                        if gpt_ig:
                            response_data["answer"] = gpt_ig
                            response_data["source"] = (
                                "gpt_with_context_intent_guard"
                                if _fees_refund_mismatch
                                else "gpt_with_context_top_faq_mismatch"
                            )
                    if not response_data.get("answer"):
                        response_data["answer"] = SUPPORT_FALLBACK_ANSWER
                        response_data["source"] = "medium_confidence_fallback"
                        logger.debug("Intent / top-FAQ guard: GPT unavailable or failed -> medium_confidence_fallback")

                elif (
                    CHATBOT_ACCOUNT_INTENT_GUARD_ENABLED
                    and _faq_direct_account_login_mismatch(query, faqs[0])
                ):
                    response_data["answer"] = SUPPORT_FALLBACK_ANSWER
                    response_data["source"] = "account_intent_fallback"
                    logger.debug("Account intent guard: login/account vs wrong top FAQ; support handoff.")

                elif not _faq_direct_top1_trustworthy(top_score, score_gap, len(faqs)):
                    logger.debug("FAQ-direct trust gate: top-1 not trustworthy (score=%.3f, gap=%s, n=%d); GPT with context",
                                 top_score, score_gap, len(faqs))
                    if openai_client:
                        gpt_trust = generate_gpt_response(query, faqs, is_multi=multi, user_role=role)
                        if gpt_trust:
                            response_data["answer"] = gpt_trust
                            response_data["source"] = "gpt_with_context_faq_direct_trust"
                    if not response_data.get("answer"):
                        response_data["answer"] = SUPPORT_FALLBACK_ANSWER
                        response_data["source"] = "medium_confidence_fallback"
                        logger.debug("FAQ-direct trust: GPT unavailable or failed -> medium_confidence_fallback")

                else:
                    response_data["answer"] = response_data["faqs"][0]["answer"]
                    response_data["source"] = "faq_direct"
                    src_note = (
                        " (gap relax)" if not gap_ok and relax_ok and len(faqs) >= 2 else ""
                    )
                    logger.debug("Direct FAQ (score=%.3f, gap=%s)%s; source=%s",
                                top_score, score_gap, src_note, response_data['source'])

            else:
                response_data["answer"] = SUPPORT_FALLBACK_ANSWER
                response_data["source"] = "medium_confidence_fallback"
                logger.debug(
                    "faq_direct skipped (need score>=%.3f, gap>=%.3f or relax score>=%.3f gap>=%.3f); "
                    "got score=%s, gap=%s",
                    FAQ_FAQ_DIRECT_MIN_SCORE, FAQ_FAQ_DIRECT_MIN_GAP,
                    FAQ_FAQ_DIRECT_RELAX_MIN_SCORE, FAQ_FAQ_DIRECT_RELAX_GAP,
                    top_score, score_gap,
                )

    # ── Final fallback ────────────────────────────────────────────────────────
    if not response_data["answer"]:
        response_data["answer"] = SUPPORT_FALLBACK_ANSWER
        response_data["source"] = "no_match"

    # ── Optional GPT formatting of raw faq_direct body ───────────────────────
    if (
        response_data.get("answer")
        and response_data.get("source") == "faq_direct"
        and CHATBOT_FORMAT_FAQ_DIRECT
        and openai_client
        and len(response_data["answer"].strip()) >= CHATBOT_FORMAT_FAQ_DIRECT_MIN_CHARS
    ):
        formatted = format_faq_direct_answer_gpt(response_data["answer"])
        if formatted:
            response_data["answer"] = formatted
            response_data["source"] = "faq_direct_formatted"
            logger.debug("FAQ direct answer reformatted with GPT (CHATBOT_FORMAT_FAQ_DIRECT)")

    # ── Markdown enrichment ───────────────────────────────────────────────────
    if response_data.get("answer"):
        response_data["answer"] = enrich_answer_markdown(
            response_data["answer"],
            response_data["source"],
        )

    # ── Debug fields (only when CHATBOT_DEBUG_RESPONSE=true) ─────────────────
    if CHATBOT_DEBUG_RESPONSE:
        response_data["debug_path"] = response_data.get("source")
        _faqs_dbg = response_data.get("faqs") or []
        if _faqs_dbg:
            try:
                response_data["debug_top_score"] = float(_faqs_dbg[0]["score"])
            except (TypeError, ValueError, IndexError, KeyError):
                response_data["debug_top_score"] = None
            tid = _faqs_dbg[0].get("faq_id")
            if tid is not None:
                response_data["debug_top_faq_id"] = tid
            try:
                if len(_faqs_dbg) >= 2:
                    _s0 = float(_faqs_dbg[0]["score"])
                    _s1 = float(_faqs_dbg[1]["score"])
                    response_data["debug_score_gap"] = _s0 - _s1
                    response_data["debug_top2_score"] = _s1
                if len(_faqs_dbg) >= 3:
                    response_data["debug_top3_score"] = float(_faqs_dbg[2]["score"])
            except (TypeError, ValueError, KeyError, IndexError):
                pass
        top3 = [
            {"faq_id": f.get("faq_id"), "score": f.get("score")}
            for f in _faqs_dbg[:3]
        ]
        _gap = response_data.get("debug_score_gap")
        _gap_s = f"{_gap:.4f}" if _gap is not None else "n/a"
        logger.debug(
            "DEBUG chat query=%r path=%s gap=%s top3=%s",
            query, response_data.get('source'), _gap_s, top3,
        )

    return response_data
