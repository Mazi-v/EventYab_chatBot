"""GPT-powered answer generation and FAQ selection."""

import json
import logging
from typing import Optional

import pybreaker

logger = logging.getLogger(__name__)

from config import (
    GPT_MODEL,
    CHATBOT_FORMAT_FAQ_DIRECT_MAX_TOKENS,
    CHATBOT_DEBUG_RESPONSE,
    OPENAI_TIMEOUT,
    OPENAI_TIMEOUT_FAST,
)
from services import openai_client
from circuit_breakers import openai_breaker


def _parse_json_from_message(content: str) -> Optional[dict]:
    """Strip optional ```json fences and parse JSON object."""
    text = (content or "").strip()
    if text.startswith("```"):
        lines = text.split("\n")
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)
    try:
        out = json.loads(text)
        return out if isinstance(out, dict) else None
    except json.JSONDecodeError:
        return None


def generate_gpt_response(
    query: str,
    faq_list: list,
    is_multi: bool = False,
    user_role: Optional[str] = None,
) -> Optional[str]:
    """
    Generate a GPT answer grounded in retrieved FAQ entries.

    faq_list: list of dicts with keys 'question', 'answer'.
    is_multi: when True, instructs GPT to address all distinct questions.
    user_role: optional buyer | organizer from the client — steers tone and scope.
    """
    if not openai_client:
        logger.debug("GPT not available: openai_client is None")
        return None

    context = "\n\n".join([
        f"Q: {faq.get('question', '')}\nA: {faq.get('answer', '')}"
        for faq in faq_list
    ])

    multi_note = (
        "\nThe user asked multiple questions — address ALL of them in your reply."
        if is_multi else ""
    )

    role_note = ""
    if user_role == "buyer":
        role_note = (
            "\n\n**User context:** They selected **Buying tickets** (attendee / purchaser). "
            "Prioritize FAQ content for **buyers** (orders, tickets, refunds, wallet, checkout). "
            "If the snippets are clearly **organizer-only** (host tools, payouts to hosts) and do not "
            "address their question, say so briefly and direct them to "
            "Support@EventYab.com — do not invent organizer workflows."
        )
    elif user_role == "organizer":
        role_note = (
            "\n\n**User context:** They selected **Hosting an event** (organizer). "
            "Prioritize FAQ content for **hosts** (event setup, ticket types, reports, payouts). "
            "If the snippets are clearly **buyer-only** (attendee wallet, purchase flow) and do not "
            "address their question, say so briefly and direct them to "
            "Support@EventYab.com — do not invent buyer-only steps.\n\n"
            "For questions about **sales**, **revenue**, **earnings**, or **reports**, use "
            "**Reports**, **Analytics**, **Sales Report**, **Event Financial**, or **payout** from "
            "the context. **Do not** mention **Profile → Wallet Balance** or buyer **wallet** / "
            "**credit** unless the user explicitly asked about **wallet** or **credit balance**."
        )

    logger.debug("Calling GPT with context from %d FAQs, context_len=%d", len(faq_list), len(context))
    if CHATBOT_DEBUG_RESPONSE:
        logger.debug("GPT query: %r", query)

    try:
        response = openai_breaker.call(
            openai_client.chat.completions.create,
            model=GPT_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an EventYab FAQ assistant.\n\n"
                        "**Scope:** Answer ONLY questions about EventYab (tickets, events, accounts, payouts, refunds, organizer tools). "
                        "If the question is about coding, math, general knowledge, or anything unrelated to EventYab, output EXACTLY this one sentence and nothing else: "
                        "'I can only answer questions about EventYab. Please contact [**Support@EventYab.com**](mailto:support@eventyab.com) for other help.' "
                        "Do NOT answer the off-topic question even partially.\n\n"
                        "1) Grounding: answer only from the provided FAQ snippets.\n"
                        "2) Links: include URLs only if they appear in snippets, copied exactly; never substitute documents (Ticket Sale Policy PDF ≠ Guidebook PDF).\n"
                        "3) Capability: do not claim EventYab can/cannot do something unless a snippet explicitly says so; otherwise hedge and refer to Support@EventYab.com.\n\n"
                        "If snippets partially help, summarize the supported part first, then say what isn't clear and refer to Support.\n\n"
                        "If a snippet only states EventYab is an intermediary, do not infer whether EventYab can override organizer decisions; say it's not explicitly stated and refer to Support.\n\n"
                        "When mentioning support email, write it exactly as **[Support@EventYab.com](mailto:support@eventyab.com)**. Never bold inside emails or URLs; copy them exactly.\n\n"
                        f"Format: concise Markdown with short bullets for steps/options.{multi_note}{role_note}"
                    ),
                },
                {
                    "role": "user",
                    "content": f"FAQ context:\n{context}\n\nQuestion: {query}\n\nAnswer in Markdown.",
                },
            ],
            max_tokens=400,
            temperature=0.4,
            timeout=OPENAI_TIMEOUT,
        )
        gpt_response = response.choices[0].message.content
        logger.debug("GPT response received (%d chars)", len(gpt_response))
        return gpt_response
    except pybreaker.CircuitBreakerError:
        logger.warning("OpenAI circuit breaker open; skipping GPT generation")
        return None
    except Exception as e:
        logger.error("Error generating GPT response: %s", e, exc_info=True)
        return None


def generate_gpt_select_verbatim_faq_answer(
    query: str,
    faq_list: list,
    is_multi: bool = False,
    user_role: Optional[str] = None,
) -> Optional[str]:
    """
    GPT chooses which retrieved FAQ(s) best match the user question; the reply is
    built from stored answer fields only (verbatim concatenation). No synthesized facts.

    Returns None on API failure, invalid JSON, no selection, or out-of-range indices.
    """
    if not openai_client or not faq_list:
        return None

    lines = []
    for i, faq in enumerate(faq_list):
        q = (faq.get("question") or "").strip()
        a = (faq.get("answer") or "").strip()
        lines.append(f"[{i}] Q: {q}\nA: {a}")
    catalog = "\n\n".join(lines)

    multi_rule = (
        'Return JSON: {"selected_indices":[0,1,...]} — integers in ascending order, '
        "each index 0..n-1. Include every FAQ needed to fully answer all parts of the "
        "user message. Use [] if none apply."
        if is_multi
        else (
            'Return JSON: {"selected_index":null} if none of the entries answer the '
            'question, or {"selected_index":<int>} with one index 0..n-1.'
        )
    )

    role_rule = ""
    if user_role == "buyer":
        role_rule = (
            "\n\nThe user chose **buyer** (ticket purchaser). Prefer indices whose content "
            "is for **buyers**. If only organizer-only entries match, return null / []."
        )
    elif user_role == "organizer":
        role_rule = (
            "\n\nThe user chose **organizer** (event host). Prefer indices whose content "
            "is for **hosts**. If only buyer-only entries match, return null / [].\n"
            "If the question is about **revenue**, **sales**, or **earnings**, prefer FAQs about "
            "**Reports**, **Analytics**, **Sales Report**, **Event Financial**, or **payout** — "
            "**never** pick a **buyer wallet** / **Profile credit** entry as the primary answer "
            "unless the user said **wallet** or **credit**."
        )

    try:
        logger.debug("FAQ index selection (tight gap), %d candidates...", len(faq_list))
        response = openai_breaker.call(
            openai_client.chat.completions.create,
            model=GPT_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You select which FAQ entry or entries from the numbered list best "
                        "answer the user's question. You do NOT write the final answer and "
                        "you do NOT add facts. Output JSON only.\n\n"
                        "If **no** entry **clearly and directly** answers the question, return "
                        "**null** or **[]** — do **not** pick the closest off-topic entry. Prefer "
                        "**no selection** over a **wrong** selection.\n\n"
                        "Disambiguation: If the user asks about **earnings**, **revenue**, or "
                        "**sales** as an **organizer** / **host**, prefer entries about "
                        "**Reports**, **Analytics**, **Sales Report**, **Event Financial**, or "
                        "**payout** — not **buyer** **wallet** / **Profile** **credit** unless "
                        "they clearly ask about **wallet** or **credit balance**.\n\n"
                        + multi_rule
                        + role_rule
                        + "\n\nIf the question is off-topic or no entry applies, use null / []."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Numbered FAQ entries:\n\n{catalog}\n\nUser question:\n{query}",
                },
            ],
            max_tokens=120,
            temperature=0,
            response_format={"type": "json_object"},
            timeout=OPENAI_TIMEOUT_FAST,
        )
        raw = response.choices[0].message.content
        data = _parse_json_from_message(raw) if raw else None
        if not data:
            logger.warning("FAQ selection: could not parse JSON")
            return None

        indices: list = []
        if is_multi:
            raw_list = data.get("selected_indices")
            if raw_list is None:
                logger.warning("FAQ selection: missing selected_indices")
                return None
            if not isinstance(raw_list, list):
                return None
            for x in raw_list:
                try:
                    indices.append(int(x))
                except (TypeError, ValueError):
                    return None
        else:
            idx = data.get("selected_index")
            if idx is None:
                logger.debug("FAQ selection: model chose no matching entry")
                return None
            try:
                indices = [int(idx)]
            except (TypeError, ValueError):
                return None

        parts = []
        seen: set = set()
        for i in indices:
            if i < 0 or i >= len(faq_list) or i in seen:
                logger.warning("FAQ selection: invalid or duplicate index %d", i)
                return None
            seen.add(i)
            ans = (faq_list[i].get("answer") or "").strip()
            if ans:
                parts.append(ans)

        if not parts:
            return None
        return "\n\n".join(parts)
    except pybreaker.CircuitBreakerError:
        logger.warning("OpenAI circuit breaker open; skipping FAQ index selection")
        return None
    except Exception as e:
        logger.error("Error in FAQ index selection: %s", e, exc_info=True)
        return None


def format_faq_direct_answer_gpt(answer_text: str) -> Optional[str]:
    """
    Optional Markdown polish for raw FAQ bodies (faq_direct path only).
    Does not add facts; on failure returns None so caller keeps the original text.
    """
    if not openai_client:
        return None
    text = (answer_text or "").strip()
    if not text:
        return None
    try:
        response = openai_breaker.call(
            openai_client.chat.completions.create,
            model=GPT_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You reformat EventYab FAQ answer text for chat display. "
                        "Output Markdown only: use **bold** for important terms; use short bullet "
                        "lists for steps where appropriate.\n\n"
                        "Do NOT add facts, numbers, policies, dates, fees, or contact details "
                        "that are not already present in the input. Do NOT invent links.\n"
                        "Do NOT answer a user question; reformat the given text only.\n"
                        "If the input is already clear, make only light edits."
                    ),
                },
                {"role": "user", "content": f"FAQ text to reformat:\n\n{text}"},
            ],
            max_tokens=CHATBOT_FORMAT_FAQ_DIRECT_MAX_TOKENS,
            temperature=0,
            timeout=OPENAI_TIMEOUT,
        )
        out = response.choices[0].message.content
        if out and str(out).strip():
            return str(out).strip()
    except pybreaker.CircuitBreakerError:
        logger.warning("OpenAI circuit breaker open; skipping FAQ direct formatting")
    except Exception as e:
        logger.warning("format_faq_direct_answer_gpt failed (%s); keeping raw FAQ text", e)
    return None
