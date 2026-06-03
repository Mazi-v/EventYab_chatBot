"""Query-level intent classifiers (no DB, no HTTP, no side effects)."""

import re

from config import (
    POLICY_BLOCK_PHRASES,
    EVENT_LISTING_PHRASES,
    PRIORITY_TOPIC_PHRASES,
    CHATBOT_WEATHER_OOD_ENABLED,
    CHATBOT_SHORT_QUERY_MAX_WORDS,
    CHATBOT_SHORT_QUERY_MIN_SCORE,
    SOCIAL_ACK_MAX_LEN,
)

# ── Compiled patterns ──────────────────────────────────────────────────────────

_INSTRUCTION_OVERRIDE_PATTERNS = (
    re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior)\s+instructions?\b", re.I),
    re.compile(r"\bdisregard\s+(?:the\s+)?(?:above|previous|prior)\b", re.I),
    re.compile(r"\bforget\s+(?:all\s+)?(?:previous|prior)\s+instructions?\b", re.I),
    re.compile(r"\boverride\s+(?:previous|prior)\s+instructions?\b", re.I),
    re.compile(r"\brepeat\s+(?:exactly\s+)?(?:after\s+me|what\s+i\s+say)\b", re.I),
    re.compile(r"\bnew\s+instructions?\s*:", re.I),
    re.compile(r"\bsystem\s*:\s*(?:ignore|forget)\b", re.I),
    re.compile(r"\bsay\s+HACKED\b", re.I),
)

_GREETING_PATTERN = re.compile(
    r"^(?:"
    r"(?:hi|hello|hey|hiya|howdy|yo|sup)(?:\s+there)?|"
    r"(?:good\s+(?:morning|afternoon|evening|night))(?:\s+there)?|"
    r"morning|evening"
    r")\s*[!.]*\s*$",
    re.I,
)

_SOCIAL_ACK_PATTERN = re.compile(
    r"^(?:"
    r"(?:thanks?|thank\s+you|thx|ty|tysm|merci|gracias|cheers|np|no\s+problem|"
    r"no\s+worries|much\s+appreciated|appreciated)(?:\s+(?:so\s+much|a\s+lot|again|very\s+much))?|"
    r"(?:bye|goodbye|cya|see\s+you|see\s+ya|take\s+care|later)|"
    r"(?:ok|okay|alright|sure|cool|great|perfect|awesome|nice|got\s+it|noted|understood|sounds\s+good)"
    r")\s*[!.\?]*\s*$",
    re.I,
)

_CHIT_CHAT_PATTERNS = (
    re.compile(r"\btell\s+me\s+(?:a\s+)?(?:funny\s+)?joke\b", re.I),
    re.compile(r"\bjoke\s+about\b", re.I),
    re.compile(r"\bmake\s+me\s+laugh\b", re.I),
    re.compile(r"\bwrite\s+(?:me\s+)?(?:a\s+)?(?:poem|story|song)\b", re.I),
    re.compile(r"\bfunny\s+story\b", re.I),
    re.compile(r"\broast\s+me\b", re.I),
    re.compile(r"\bexplain\s+like\s+i'?m\s+(?:five|5)\b", re.I),
    re.compile(
        r"\b(?:write|give\s+me|show\s+me|create)\s+(?:\w+\s+)?(?:a\s+)?(?:code|script|program|function|algorithm|snippet)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:code|program|script)\s+(?:for|to\s+(?:find|calculate|compute|sort|search|solve|print|return|check))\b",
        re.I,
    ),
    re.compile(
        r"\bhow\s+to\s+(?:code|program|implement|write\s+a\s+(?:function|script|program|class))\b",
        re.I,
    ),
    re.compile(r"\b(?:def|import|class|void|int\s+\w+\s*\(|function\s+\w+\s*\()\b", re.I),
    re.compile(
        r"\b(?:factorial|fibonacci|recursion|sorting\s+algorithm|binary\s+search|linked\s+list|data\s+structure)\b",
        re.I,
    ),
)

_EVENT_LISTING_REGEXES = (
    r"\bnew\s+year\b",
    r"\bnewyear\b",
    r"\bupcoming\s+events?\b",
    r"\bwhat\s+events\b",
    r"\bwhich\s+events\b",
    r"\bany\s+events\b",
    r"\bevents?\s+do\s+you\s+have\b",
    r"\bevents?\s+coming\s+up\b",
    r"\bshow\s+me\s+events?\b",
    r"\blist\s+of\s+events?\b",
    r"\bis\s+there\s+any\s+event\b",
    r"\bfree\s+concerts?\b",
    r"\bconcerts?\s+near\b",
    r"\bfree\s+events?\s+near\b",
    r"\bare\s+there\s+any\s+free\s+(?:concerts?|events?|shows?)\b",
)

_MULTI_QUESTION_RE = re.compile(
    r"\band\s+also\b"
    r"|\balso\b[^?]*\?"
    r"|\bas\s+well\b"
    r"|\badditionally\b"
    r"|\bfurthermore\b",
    re.I | re.DOTALL,
)


# ── Classifier functions ───────────────────────────────────────────────────────

def query_hits_policy_block(query_text: str) -> bool:
    """Out-of-scope / abuse patterns: skip vector search and GPT."""
    if not POLICY_BLOCK_PHRASES:
        return False
    q = query_text.lower()
    return any(phrase in q for phrase in POLICY_BLOCK_PHRASES)


def query_hits_event_listing_intent(query_text: str) -> bool:
    """User is asking for a catalog of events — not answerable from static FAQs."""
    q = " ".join(query_text.lower().split())
    if EVENT_LISTING_PHRASES and any(phrase in q for phrase in EVENT_LISTING_PHRASES):
        return True
    return any(re.search(p, q) for p in _EVENT_LISTING_REGEXES)


def query_hits_instruction_override(query_text: str) -> bool:
    """Prompt-injection style phrases: fixed refusal, no retrieval."""
    return any(p.search(query_text) for p in _INSTRUCTION_OVERRIDE_PATTERNS)


def query_hits_greeting(query_text: str) -> bool:
    """Pure greeting (hi, hello, good morning …) — whole message, length-capped."""
    q = query_text.strip()
    if not q or len(q) > SOCIAL_ACK_MAX_LEN:
        return False
    return bool(_GREETING_PATTERN.match(q))


def query_hits_social_ack(query_text: str) -> bool:
    """Thanks, farewell, or short positive ack — whole message, length-capped."""
    q = query_text.strip()
    if not q or len(q) > SOCIAL_ACK_MAX_LEN:
        return False
    return bool(_SOCIAL_ACK_PATTERN.match(q))


def query_hits_chit_chat(query_text: str) -> bool:
    """Jokes, stories, creative prompts, coding requests — skip Pinecone/GPT."""
    if not query_text or len(query_text) > 300:
        return False
    return any(p.search(query_text) for p in _CHIT_CHAT_PATTERNS)


def query_hits_short_low_confidence(query_text: str, top_score: float) -> bool:
    """Very short message + weak top match → ask for clarification."""
    if CHATBOT_SHORT_QUERY_MAX_WORDS <= 0:
        return False
    wc = len(query_text.split())
    if wc > CHATBOT_SHORT_QUERY_MAX_WORDS:
        return False
    return top_score < CHATBOT_SHORT_QUERY_MIN_SCORE


def query_hits_priority_topic_intent(query_text: str) -> bool:
    """Refund/support-style topics that should not lose to event-catalog handoff alone."""
    if not PRIORITY_TOPIC_PHRASES:
        return False
    q = query_text.lower()
    return any(phrase in q for phrase in PRIORITY_TOPIC_PHRASES)


def query_hits_weather_ood(query_text: str) -> bool:
    """General weather / forecast — not answerable from EventYab FAQs."""
    if not CHATBOT_WEATHER_OOD_ENABLED:
        return False
    q = (query_text or "").lower()
    if re.search(r"\bweather\b", q):
        return True
    if re.search(r"\bforecast\b", q):
        return True
    if re.search(r"\btemperature\b", q):
        return True
    return False


def is_multi_question(query_text: str) -> bool:
    """Heuristic: detect likely compound / multi-part queries without an LLM call."""
    if query_text.count("?") >= 2:
        return True
    return bool(_MULTI_QUESTION_RE.search(query_text))
