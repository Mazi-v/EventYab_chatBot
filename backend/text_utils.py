"""Text normalization and Markdown enrichment helpers"""

import re
import unicodedata


def normalize_user_text(text: str) -> str:
    """
    Normalize user-supplied text for search, LLM, and storage.

    - NFKC unicode (compatibility characters, lookalike letters)
    - Strip C0 control characters (null bytes, etc.)
    - Collapse whitespace to single spaces

    Hygiene only — not a security boundary: still use parameterized SQL, never eval(),
    and safe rendering in the client. Does not stop prompt injection.
    """
    if not text:
        return ""
    s = unicodedata.normalize("NFKC", text)
    out = []
    for ch in s:
        o = ord(ch)
        if ch in "\t\n\r\v\f":
            out.append(" ")
        elif o < 32 or o == 127:
            continue
        else:
            out.append(ch)
    s = "".join(out)
    s = " ".join(s.split())
    return s.strip()


_NUM_OR_BULLET_START = re.compile(r"^\s*(?:\d+[-.\)]\s|[-*•]\s)")


def normalize_faq_prose(text: str) -> str:
    """
    Turn PDF-style hard line breaks into flowing paragraphs.

    - Blank lines start a new paragraph.
    - Lines starting with "1- ", "2. ", "- ", "* " start a new block.
    - Other consecutive lines are joined with spaces.
    """
    if not text:
        return text
    chunks = []
    buf = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            if buf:
                chunks.append(" ".join(buf))
                buf = []
            continue
        if _NUM_OR_BULLET_START.match(s):
            if buf:
                chunks.append(" ".join(buf))
            buf = [s]
        else:
            buf.append(s)
    if buf:
        chunks.append(" ".join(buf))
    return "\n\n".join(chunks)


_LINKIFY_URL_RE = re.compile(r"(?<![<\(\[])(https?://[^\s<>]+)")


def _linkify_bare_urls(text: str) -> str:
    """Wrap bare http(s) URLs in angle brackets so Markdown renders them as links."""

    def repl(m) -> str:
        raw = m.group(1)
        url = raw
        trailing = ""
        while url and url[-1] in ".,;:!?)":
            if url[-1] == ")" and url.count("(") > url.count(")"):
                break
            trailing = url[-1] + trailing
            url = url[:-1]
        if not url.startswith(("http://", "https://")):
            return raw
        return f"<{url}>{trailing}"

    return _LINKIFY_URL_RE.sub(repl, text)


def _bold_key_terms_plain_faq(text: str) -> str:
    """Light emphasis for common product terms in raw FAQ strings (no existing Markdown)."""
    if not text or "**" in text:
        return text
    for term in ("EventYab", "PayPal"):
        text = re.sub(
            rf"(?<!\*)\b{re.escape(term)}\b(?!\*)",
            f"**{term}**",
            text,
        )
    return text


def enrich_answer_markdown(answer: str, source: str) -> str:
    """Normalize PDF line breaks, linkify bare URLs, and bold key product terms."""
    if not answer:
        return answer
    out = answer
    if source == "faq_direct":
        out = normalize_faq_prose(out)
    out = _linkify_bare_urls(out)
    if source in (
        "faq_direct",
        "faq_direct_formatted",
        "gpt_with_context",
        "gpt_with_context_faq_direct_trust",
        "gpt_with_context_intent_guard",
        "gpt_with_context_top_faq_mismatch",
        "gpt_faq_select",
        "ambiguous_clarify",
        "low_confidence_fallback",
        "medium_confidence_fallback",
        "account_intent_fallback",
        "checkout_support",
        "receipt_support",
        "payment_privacy_support",
        "no_match",
        "ood_general",
        "role_mismatch_clarify",
        "role_mismatch_fallback",
    ):
        out = _bold_key_terms_plain_faq(out)
    return out
