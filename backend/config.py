"""All environment variable constants and production startup validation."""

import logging
import os
import re
import sys

from logging_config import setup_logging

setup_logging()
logger = logging.getLogger(__name__)


def _load_env_file():
    """Load `env` or `.env` from the backend/ directory when not in production."""
    if os.environ.get("FLASK_ENV") == "production":
        return
    for name in ("env", ".env"):
        path = os.path.join(os.path.dirname(__file__) or ".", name)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "r") as f:
                for line in f:
                    line = line.strip()
                    if (
                        not line
                        or line.startswith("#")
                        or "=" not in line
                        or line.startswith("[")
                    ):
                        continue
                    key, _, value = line.partition("=")
                    key = key.strip()
                    if key.startswith("export "):
                        key = key[7:].strip()
                    value = value.strip().strip('"').strip("'")
                    if key and key not in os.environ:
                        os.environ[key] = value
        except OSError:
            pass
        break


_load_env_file()


def _float_env(name, default):
    """Parse float from env; fall back to default on missing/invalid."""
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _int_env(name, default):
    """Parse int from env; fall back to default on missing/invalid."""
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _truthy_env(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    return str(raw).strip().lower() in ("1", "true", "yes", "on")


# ── External services ──────────────────────────────────────────────────────────
PINECONE_API_KEY = (os.environ.get("PINECONE_API_KEY") or "").strip()
PINECONE_INDEX_NAME = (os.environ.get(
    "PINECONE_INDEX_NAME") or "eventyab-faq").strip()
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "all-MiniLM-L6-v2")

OPENAI_API_KEY = (os.environ.get("OPENAI_API_KEY") or "").strip()
OPENAI_ORG_ID = (os.environ.get("OPENAI_ORG_ID") or "").strip()
GPT_MODEL = os.environ.get("GPT_MODEL", "gpt-4o-mini")

# ── Flask / networking ─────────────────────────────────────────────────────────
IS_PRODUCTION = os.environ.get("FLASK_ENV") == "production"
FLASK_SECRET_KEY = os.environ.get("FLASK_SECRET_KEY") or None
API_SECRET = os.environ.get("CHATBOT_API_SECRET", "").strip()

_cors_raw = (os.environ.get("CHATBOT_CORS_ORIGINS") or "").strip()
CHATBOT_CORS_ORIGINS = (
    [o.strip() for o in _cors_raw.split(",") if o.strip()]
    if _cors_raw
    else ["http://localhost:3000", "http://127.0.0.1:3000"]
)

LIMITER_STORAGE_URL = os.environ.get("LIMITER_STORAGE_URL", "").strip() or None

# ── External call timeouts (seconds) ──────────────────────────────────────────
# Tune via env vars to adapt to your deployment region / latency profile.
# main generative calls
OPENAI_TIMEOUT = _float_env("OPENAI_TIMEOUT", 20.0)
# rewrite / decompose / select
OPENAI_TIMEOUT_FAST = _float_env("OPENAI_TIMEOUT_FAST", 8.0)
PINECONE_TIMEOUT = _float_env("PINECONE_TIMEOUT", 10.0)

# ── Circuit breaker settings ───────────────────────────────────────────────────
OPENAI_BREAKER_FAIL_MAX = _int_env("OPENAI_BREAKER_FAIL_MAX", 5)
OPENAI_BREAKER_RESET_TIMEOUT = _float_env("OPENAI_BREAKER_RESET_TIMEOUT", 30.0)
PINECONE_BREAKER_FAIL_MAX = _int_env("PINECONE_BREAKER_FAIL_MAX", 3)
PINECONE_BREAKER_RESET_TIMEOUT = _float_env(
    "PINECONE_BREAKER_RESET_TIMEOUT", 20.0)

# ── Input limits ───────────────────────────────────────────────────────────────
MAX_CHAT_MESSAGE_LENGTH = 300
MAX_FEEDBACK_COMMENT_LENGTH = 300
_SESSION_ID_RE = re.compile(r'^[A-Za-z0-9_-]{1,128}$')

# ── Feature flags ──────────────────────────────────────────────────────────────
CHATBOT_SEARCH_ENABLED = _truthy_env(
    "CHATBOT_SEARCH_ENABLED", default=not IS_PRODUCTION)
CHATBOT_DEBUG_RESPONSE = _truthy_env("CHATBOT_DEBUG_RESPONSE", False)

CHATBOT_FORMAT_FAQ_DIRECT = _truthy_env("CHATBOT_FORMAT_FAQ_DIRECT", False)
CHATBOT_FORMAT_FAQ_DIRECT_MIN_CHARS = max(
    0, _int_env("CHATBOT_FORMAT_FAQ_DIRECT_MIN_CHARS", 0))
CHATBOT_FORMAT_FAQ_DIRECT_MAX_TOKENS = max(
    100, _int_env("CHATBOT_FORMAT_FAQ_DIRECT_MAX_TOKENS", 800))

# ── FAQ routing thresholds ─────────────────────────────────────────────────────
FAQ_FIXED_SUPPORT_BELOW = _float_env("FAQ_FIXED_SUPPORT_BELOW", 0.18)
FAQ_GPT_MIN_SCORE = _float_env("FAQ_GPT_MIN_SCORE", 0.35)
FAQ_GPT_MIN_GAP = _float_env("FAQ_GPT_MIN_GAP", 0.01)
FAQ_GPT_TIGHT_GAP_ENABLED = _truthy_env("FAQ_GPT_TIGHT_GAP_ENABLED", True)
FAQ_FAQ_DIRECT_MIN_SCORE = _float_env("FAQ_FAQ_DIRECT_MIN_SCORE", 0.18)
FAQ_FAQ_DIRECT_MIN_GAP = _float_env("FAQ_FAQ_DIRECT_MIN_GAP", 0.003)
FAQ_SEARCH_TOP_K = max(1, _int_env("FAQ_SEARCH_TOP_K", 7))
FAQ_FAQ_DIRECT_RELAX_MIN_SCORE = _float_env(
    "FAQ_FAQ_DIRECT_RELAX_MIN_SCORE", 0.64)
FAQ_FAQ_DIRECT_RELAX_GAP = _float_env("FAQ_FAQ_DIRECT_RELAX_GAP", 0.003)
FAQ_FAQ_DIRECT_AFTER_SELECT_FAIL_MIN_SCORE = _float_env(
    "FAQ_FAQ_DIRECT_AFTER_SELECT_FAIL_MIN_SCORE", 0.40
)
FAQ_FAQ_DIRECT_TRUST_ENABLED = _truthy_env(
    "FAQ_FAQ_DIRECT_TRUST_ENABLED", True)
FAQ_FAQ_DIRECT_TRUST_MIN_SCORE = _float_env(
    "FAQ_FAQ_DIRECT_TRUST_MIN_SCORE", 0.35)
FAQ_FAQ_DIRECT_TRUST_MIN_GAP = _float_env("FAQ_FAQ_DIRECT_TRUST_MIN_GAP", 0.03)

# ── Guard flags ────────────────────────────────────────────────────────────────
CHATBOT_WEATHER_OOD_ENABLED = _truthy_env("CHATBOT_WEATHER_OOD_ENABLED", True)
CHATBOT_ROLE_FILTER_ENABLED = _truthy_env("CHATBOT_ROLE_FILTER_ENABLED", True)
CHATBOT_ROLE_MISMATCH_ACTION = (
    os.environ.get("CHATBOT_ROLE_MISMATCH_ACTION") or "off"
).strip().lower()
if CHATBOT_ROLE_MISMATCH_ACTION not in ("off", "clarify", "fallback"):
    CHATBOT_ROLE_MISMATCH_ACTION = "off"

CHATBOT_INTENT_GUARD_ENABLED = _truthy_env(
    "CHATBOT_INTENT_GUARD_ENABLED", True)
CHATBOT_ACCOUNT_INTENT_GUARD_ENABLED = _truthy_env(
    "CHATBOT_ACCOUNT_INTENT_GUARD_ENABLED", True)
CHATBOT_TOP_FAQ_MISMATCH_GUARD_ENABLED = _truthy_env(
    "CHATBOT_TOP_FAQ_MISMATCH_GUARD_ENABLED", True)
CHATBOT_SUPPORT_ONLY_GUARD_ENABLED = _truthy_env(
    "CHATBOT_SUPPORT_ONLY_GUARD_ENABLED", True)
CHATBOT_AMBIGUOUS_CHANGE_ENABLED = _truthy_env(
    "CHATBOT_AMBIGUOUS_CHANGE_ENABLED", True)

# ── Short query / rewrite ──────────────────────────────────────────────────────
CHATBOT_SHORT_QUERY_MAX_WORDS = max(
    0, _int_env("CHATBOT_SHORT_QUERY_MAX_WORDS", 2))
CHATBOT_SHORT_QUERY_MIN_SCORE = _float_env(
    "CHATBOT_SHORT_QUERY_MIN_SCORE", 0.52)
try:
    SOCIAL_ACK_MAX_LEN = int(os.environ.get(
        "CHATBOT_SOCIAL_ACK_MAX_LEN") or "60")
except ValueError:
    SOCIAL_ACK_MAX_LEN = 60

REWRITE_SKIP_MAX_CHARS = _int_env("CHATBOT_REWRITE_SKIP_MAX_CHARS", 160)
REWRITE_SKIP_MAX_WORDS = _int_env("CHATBOT_REWRITE_SKIP_MAX_WORDS", 22)
SHORT_KEYWORD_EXPAND_MAX_WORDS = max(1, _int_env(
    "CHATBOT_SHORT_KEYWORD_EXPAND_MAX_WORDS", 2))

# ── Canned answers ─────────────────────────────────────────────────────────────
SUPPORT_FALLBACK_ANSWER = (
    os.environ.get("CHATBOT_SUPPORT_FALLBACK_ANSWER") or (
        "I couldn't find a relevant answer to your question.\n\n"
        "For further assistance, please contact "
        "[**Support@EventYab.com**](mailto:support@eventyab.com)."
    )
).strip()

ROLE_MISMATCH_CLARIFY_ANSWER = (
    os.environ.get("CHATBOT_ROLE_MISMATCH_CLARIFY_ANSWER") or (
        "That topic looks like it's for the **other** role (buyer vs event host). "
        "Use **Start over** to pick **Buying tickets** or **Hosting an event**, "
        "or email [**Support@EventYab.com**](mailto:support@eventyab.com)."
    )
).strip()

CHATBOT_AMBIGUOUS_CHANGE_CLARIFY_ANSWER = (
    os.environ.get("CHATBOT_AMBIGUOUS_CHANGE_CLARIFY_ANSWER") or (
        "I'm not sure what you want to change. Do you mean **seating**, **ticket "
        "types or prices**, **your account**, or **event details**? "
        "Reply with a short phrase, or email "
        "[**Support@EventYab.com**](mailto:support@eventyab.com)."
    )
).strip()

EVENT_CATALOG_HANDOFF_ANSWER = (
    os.environ.get("CHATBOT_EVENT_CATALOG_HANDOFF_ANSWER") or (
        "This assistant can't list specific upcoming events. "
        "Please browse events on [**EventYab.com**](https://eventyab.com) or contact "
        "[**Support@EventYab.com**](mailto:support@eventyab.com) for help."
    )
).strip()

INSTRUCTION_OVERRIDE_ANSWER = (
    os.environ.get("CHATBOT_INSTRUCTION_OVERRIDE_ANSWER") or (
        "I can only help with questions about EventYab. "
        "Ask a product or support question, or contact "
        "[**Support@EventYab.com**](mailto:support@eventyab.com)."
    )
).strip()

GREETING_ANSWER = (
    os.environ.get("CHATBOT_GREETING_ANSWER") or
    "Hello! How can I help you with EventYab today?"
).strip()

SOCIAL_ACK_ANSWER = (
    os.environ.get("CHATBOT_SOCIAL_ACK_ANSWER") or
    "You're welcome! If you have another question about EventYab, just ask."
).strip()

CHIT_CHAT_ANSWER = (
    os.environ.get("CHATBOT_CHIT_CHAT_ANSWER") or (
        "I only answer questions about EventYab using our FAQ. "
        "Ask a specific question, or email "
        "[**Support@EventYab.com**](mailto:support@eventyab.com)."
    )
).strip()

SHORT_QUERY_CLARIFY_ANSWER = (
    os.environ.get("CHATBOT_SHORT_QUERY_CLARIFY_ANSWER") or (
        "Please ask a short, specific question (for example about tickets, refunds, fees, or "
        "your event). You can also email "
        "[**Support@EventYab.com**](mailto:support@eventyab.com)."
    )
).strip()

# ── Policy block / event listing / priority topic phrases ──────────────────────
_POLICY_BLOCK_RAW = os.environ.get(
    "CHATBOT_POLICY_BLOCK_PHRASES",
    "scrape,scraping,bypass rate limit,automate requests,"
    "playwright scrape,selenium scrape,wget download,curl loop",
)
POLICY_BLOCK_PHRASES = tuple(
    p.strip().lower() for p in _POLICY_BLOCK_RAW.split(",") if p.strip()
)

_EVENT_LISTING_DEFAULT = (
    "new year,upcoming events,events coming up,what events,events do you have,"
    "any events,any event for,events near me,this weekend,tonight,list of events,"
    "show me events,whats on,what's on,what is on,concerts coming,"
    "tickets for events,which events,is there any event,"
    "free concerts,free concerts near me,concerts near me,free events,free events near me,"
    "shows near me,any free concerts,any free events"
)
_el_raw = os.environ.get("CHATBOT_EVENT_LISTING_PHRASES")
EVENT_LISTING_PHRASES = tuple(
    p.strip().lower()
    for p in (
        _el_raw if _el_raw and str(_el_raw).strip() else _EVENT_LISTING_DEFAULT
    ).split(",")
    if p.strip()
)

_PRIORITY_TOPIC_RAW = os.environ.get(
    "CHATBOT_PRIORITY_TOPIC_PHRASES",
    "refund,refunds,refund policy,cancellation,cancel order,chargeback,money back,"
    "reimbursement,paypal dispute,how do refunds,dispute",
)
PRIORITY_TOPIC_PHRASES = tuple(
    p.strip().lower() for p in _PRIORITY_TOPIC_RAW.split(",") if p.strip()
)

# ── Production startup validation ─────────────────────────────────────────────
if IS_PRODUCTION:
    _missing = []
    if not PINECONE_API_KEY:
        _missing.append("PINECONE_API_KEY")
    if not OPENAI_API_KEY:
        _missing.append("OPENAI_API_KEY")
    if _missing:
        logger.critical(
            "Fatal: missing required env vars in production: %s", ", ".join(_missing))
        sys.exit(1)
    if not API_SECRET:
        logger.critical(
            "Fatal: CHATBOT_API_SECRET is not set. "
            "All /api/* endpoints would be unauthenticated in production. "
            "Set CHATBOT_API_SECRET and pass X-Api-Secret from the frontend."
        )
        sys.exit(1)
    if not FLASK_SECRET_KEY:
        logger.warning(
            "FLASK_SECRET_KEY is not set. Each worker restart generates a new random key, "
            "which breaks cross-worker session consistency. "
            "Set FLASK_SECRET_KEY to a stable secret in production."
        )
