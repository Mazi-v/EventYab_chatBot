"""FAQ-routing guards: audience helpers, intent-mismatch detectors, trust gates."""

import re
from typing import Optional

from config import (
    FAQ_FAQ_DIRECT_TRUST_ENABLED,
    FAQ_FAQ_DIRECT_TRUST_MIN_SCORE,
    FAQ_FAQ_DIRECT_TRUST_MIN_GAP,
    CHATBOT_SUPPORT_ONLY_GUARD_ENABLED,
)

# ── Audience helpers ───────────────────────────────────────────────────────────

def _normalize_faq_meta_tags(meta: dict) -> set:
    """Lowercase tag set from Pinecone metadata (list or single string)."""
    raw = meta.get("tags")
    if raw is None:
        return set()
    if isinstance(raw, list):
        return {str(t).strip().lower() for t in raw if str(t).strip()}
    if isinstance(raw, str) and raw.strip():
        return {raw.strip().lower()}
    return set()


def _faq_audience_from_meta(meta: dict) -> str:
    """
    Audience: buyer | organizer | both | neutral.
    Prefers metadata.audience; falls back to legacy tag inference.
    """
    raw = meta.get("audience")
    if isinstance(raw, str) and raw.strip():
        v = raw.strip().lower()
        if v in ("buyer", "organizer", "both", "neutral"):
            return v
    tags = _normalize_faq_meta_tags(meta)
    has_b = "buyer" in tags
    has_o = "organizer" in tags
    if has_b and has_o:
        return "both"
    if has_b:
        return "buyer"
    if has_o:
        return "organizer"
    return "neutral"


def _faq_audience_matches_role(audience: str, role: str) -> bool:
    """Whether a retrieved FAQ should be kept for the user's role filter."""
    if role not in ("buyer", "organizer"):
        return True
    if audience in ("neutral", "both"):
        return True
    if audience == "buyer":
        return role == "buyer"
    if audience == "organizer":
        return role == "organizer"
    return True


def _faq_audience_conflicts_user_role(user_role: Optional[str], faq: dict) -> bool:
    """True when FAQ audience strictly opposes user_role (both/neutral never conflict)."""
    if user_role not in ("buyer", "organizer"):
        return False
    aud = (faq.get("audience") or "").strip().lower()
    if aud not in ("buyer", "organizer"):
        return False
    return aud != user_role


# ── Wallet / revenue ───────────────────────────────────────────────────────────

def _query_suggests_buyer_wallet_intent(query_lower: str) -> bool:
    if re.search(r"\b(wallet|wallet balance|wallet activity|credit balance)\b", query_lower):
        return True
    if "my credit" in query_lower and "organizer" not in query_lower:
        return True
    return False


def _query_suggests_organizer_revenue_intent(query_lower: str) -> bool:
    """User likely means organizer ticket sales / revenue, not buyer wallet credit."""
    if _query_suggests_buyer_wallet_intent(query_lower):
        return False
    q = query_lower
    if re.search(r"\b(earnings|revenue|sales report|event financial|analytics hub)\b", q):
        return True
    if "my earnings" in q or "find my earnings" in q:
        return True
    if re.search(r"\bwhere\b.*\b(earnings|revenue)\b", q):
        return True
    if "my sales" in q and "wallet" not in q:
        return True
    if re.search(r"\b(how much|how many)\b.*\b(sell|sold|made|earn)\b", q):
        return True
    if "organizer" in q and ("sales" in q or "revenue" in q or "earn" in q):
        return True
    return False


def _should_skip_wallet_faq_direct(user_query: str, faqs: list) -> bool:
    """Avoid verbatim buyer-wallet FAQ when the user asked about organizer revenue."""
    if not faqs:
        return False
    q = (user_query or "").lower()
    if not _query_suggests_organizer_revenue_intent(q):
        return False
    meta = faqs[0]
    fid = meta.get("faq_id")
    if fid is not None:
        try:
            if int(fid) == 41:
                return True
        except (TypeError, ValueError):
            pass
    tags = meta.get("tags") or []
    if isinstance(tags, list) and "wallet" in tags:
        if _faq_audience_from_meta(meta if isinstance(meta, dict) else {}) == "buyer":
            return True
    return False


# ── Fees / refund intent guard ─────────────────────────────────────────────────

_FEES_PRICING_QUERY_TERMS = frozenset((
    "hidden charge", "hidden charges", "any fee", "service fee",
    "fee", "fees", "pricing", "price", "prices", "cost", "costs",
    "charge", "charges", "percent", "percentage", "how much", "take a cut",
))

_REFUND_QUERY_TERMS = frozenset((
    "refund", "money back", "money-back", "cancel my ticket", "get my money",
))


def _query_signals_fees_pricing(query: str) -> bool:
    q = " ".join((query or "").lower().split())
    if any(t in q for t in _FEES_PRICING_QUERY_TERMS):
        return True
    if "fee" in q.split() or "fees" in q.split():
        return True
    return False


def _query_signals_refund_focus(query: str) -> bool:
    q = " ".join((query or "").lower().split())
    return any(t in q for t in _REFUND_QUERY_TERMS)


def _faq_direct_intent_conflict(query: str, top_faq: dict) -> bool:
    """True when a verbatim top FAQ would likely mismatch user intent (fees vs refund)."""
    q = (query or "").strip().lower()
    if not q or not top_faq:
        return False
    combined = (
        f"{top_faq.get('question', '')} {top_faq.get('answer', '')}"
    ).lower()
    compact = combined.replace(" ", "")

    if _query_signals_fees_pricing(query) and not _query_signals_refund_focus(query):
        if "refundrequest" in compact or "refund request" in combined:
            return True

    if _query_signals_refund_focus(query):
        if "refundrequest" in compact or "refund request" in combined:
            return False
        if "eventyab.com/fees" in combined and "refund" not in combined:
            return True
    return False


# ── Account / login guard ──────────────────────────────────────────────────────

def _query_is_ticket_recovery_intent(q: str) -> bool:
    """User focused on finding/receiving tickets — not account settings."""
    if "ticket" not in q and "tickets" not in q:
        return False
    return any(
        p in q
        for p in (
            "find my ticket", "find tickets", "find ticket",
            "can't find", "cant find", "cannot find", "lost",
            "never got", "didn't get", "didnt get",
            "confirmation email", "ticket email", "download",
        )
    )


def _query_signals_account_login_intent(query: str) -> bool:
    q = (query or "").strip().lower()
    if not q:
        return False
    if _query_is_ticket_recovery_intent(q):
        return False
    phrases = (
        "log in", "login", "sign in", "sign-in", "password",
        "reset password", "change my email", "change your email",
        "login email", "account email", "update my email",
        "can't log", "cant log", "cannot log", "unable to log", "locked out",
    )
    return any(p in q for p in phrases)


def _faq_signals_lost_tickets_faq_body(combined_lower: str) -> bool:
    return (
        "can't find my tickets" in combined_lower
        or "find my tickets" in combined_lower
    )


def _faq_signals_paypal_guest_checkout_faq_body(combined_lower: str) -> bool:
    return (
        "pay without" in combined_lower
        and "paypal" in combined_lower
        and (
            "credit or visa debit" in combined_lower
            or "without creating" in combined_lower
        )
    )


def _faq_direct_account_login_mismatch(query: str, top_faq: dict) -> bool:
    """True when user asks about login/account but top hit is the wrong FAQ."""
    if not top_faq:
        return False
    q = (query or "").strip().lower()
    if not _query_signals_account_login_intent(query):
        return False

    fid = top_faq.get("faq_id")
    if fid is not None:
        try:
            fi = int(fid)
            if fi == 4 and not _query_is_ticket_recovery_intent(q):
                return True
            if fi == 3:
                pay_ctx = any(
                    x in q
                    for x in ("pay", "payment", "checkout", "card", "visa", "debit",
                               "without paypal", "no paypal")
                )
                if not pay_ctx and any(x in q for x in ("email", "login", "password", "account")):
                    return True
        except (TypeError, ValueError):
            pass

    comb = f"{top_faq.get('question', '')} {top_faq.get('answer', '')}".lower()
    if _faq_signals_lost_tickets_faq_body(comb) and not _query_is_ticket_recovery_intent(q):
        return True
    if _faq_signals_paypal_guest_checkout_faq_body(comb):
        pay_ctx = any(
            x in q
            for x in ("pay", "payment", "checkout", "card", "without paypal", "no paypal")
        )
        if not pay_ctx and any(x in q for x in ("email", "login", "password", "account")):
            return True
    return False


# ── Checkout / receipt / privacy guards ───────────────────────────────────────

def _checkout_payment_flow_informational_faq(q: str) -> bool:
    """Checkout how-to paraphrases — not stuck-payment support cases."""
    if not re.search(r"\bcheckout\b|\bcheck\s+out\b", q):
        return False
    if "otp" in q:
        return True
    if "guest" in q:
        return True
    if "credit" in q and ("apply" in q or "applying" in q):
        return True
    if ("coupon" in q or "discount" in q) and any(
        x in q for x in ("auto-apply", "auto apply", "automatically", "how", "can a ")
    ):
        return True
    return False


def _query_signals_checkout_payment_flow_problem(query: str) -> bool:
    """User stuck during purchase / payment — not ticket retrieval or account login."""
    q = (query or "").strip().lower()
    if not q or _query_is_ticket_recovery_intent(q):
        return False
    explicit = (
        "spinning", "won't load", "wont load", "payment failed",
        "complete purchase", "can't pay", "cant pay", "can't pay with",
        "cant pay with", "cannot pay with", "card declined", "transaction failed",
    )
    if any(p in q for p in explicit):
        return True
    if re.search(r"\bloading\b", q):
        return True
    if re.search(r"\bstuck\b", q):
        return True
    if not re.search(r"\bcheckout\b|\bcheck\s+out\b", q):
        return False
    if _checkout_payment_flow_informational_faq(q):
        return False
    problem_markers = (
        "spinning", "won't", "wont", "freeze", "frozen", "hang", "hung",
        "error", "failed", "declin", "declined", "issue", "problem", "broken",
        "can't", "cant", "cannot", "not working", "doesn't work", "doesnt work",
    )
    return any(m in q for m in problem_markers)


def _query_signals_receipt_or_invoice_documentation(query: str) -> bool:
    q = (query or "").strip().lower()
    if any(p in q for p in ("receipt", "invoice", "expense report", "reimbursement", "tax receipt")):
        return True
    return "company" in q and any(x in q for x in ("receipt", "invoice", "expense", "reimburse"))


def _query_signals_checkout_payment_method_intent(q: str) -> bool:
    """How to pay (card vs PayPal / guest) — not card-storage privacy."""
    if not q:
        return False
    if any(
        p in q
        for p in (
            "without paypal", "no paypal", "don't have paypal", "dont have paypal",
            "without a paypal", "without paypal account", "no paypal account",
            "dont have a paypal", "don't have a paypal",
        )
    ):
        if any(x in q for x in ("pay", "payment", "checkout", "buy", "purchase", "card", "credit", "debit", "visa")):
            return True
    if "pay with" in q:
        return True
    if "pay using" in q and any(x in q for x in ("card", "credit", "debit", "visa")):
        return True
    if re.search(r"\b(can i|how (do|can) i|how to)\s+pay\b", q):
        return True
    return False


def _query_signals_payment_card_privacy_intent(query: str) -> bool:
    """Card/storage privacy — not wallet balance or checkout / PayPal guest pay."""
    q = (query or "").strip().lower()
    q = q.replace("’", "'").replace("‘", "'")
    if not q:
        return False
    if "wallet" in q and any(x in q for x in ("balance", "where", "activity", "credit", "how much")):
        return False
    strong_privacy = (
        "card info", "card saved", "saved on", "stored on", "your servers",
        "payment details", "card details", "keep my card", "save my card",
    )
    if any(p in q for p in strong_privacy):
        return True
    if _query_signals_checkout_payment_method_intent(q):
        return False
    if "credit card" in q or "debit card" in q:
        return bool(
            re.search(
                r"\b(save|saved|saving|store|stored|storing|servers?|breach|leak|"
                r"stolen|secure|privacy|private|on file|cvv|cvc|information)\b",
                q,
            )
        )
    return False


def _query_signals_pause_or_hold_sales_not_full_cancel(query: str) -> bool:
    """Pause/hold sales without asking for full event cancellation procedure."""
    q = (query or "").strip().lower()
    if not q:
        return False
    if any(
        p in q
        for p in (
            "cancel the event", "cancel an event", "canceling an event",
            "cancelling an event", "event cancellation", "cancel my event",
        )
    ):
        return False
    return any(
        p in q
        for p in ("pause", "temporarily", "hold off", "stop sales while", "suspend sales",
                  "while i sort", "sort something out", "for now")
    ) or (
        "stop" in q
        and "sales" in q
        and any(x in q for x in ("temporarily", "while", "for now", "pause"))
    )


# ── FAQ body signal helpers ────────────────────────────────────────────────────

def _faq_signals_generic_support_issue_faq(top_faq: dict) -> bool:
    comb = f"{top_faq.get('question', '')} {top_faq.get('answer', '')}".lower()
    return "report a technical issue" in comb and "payment issue" in comb


def _faq_signals_buyer_wallet_balance_faq(top_faq: dict) -> bool:
    comb = f"{top_faq.get('question', '')} {top_faq.get('answer', '')}".lower()
    return "wallet balance" in comb and "profile" in comb and "buyer" in comb


def _faq_signals_organizer_cancel_event_faq(top_faq: dict) -> bool:
    comb = f"{top_faq.get('question', '')} {top_faq.get('answer', '')}".lower()
    return "canceling an event" in comb and "section 11" in comb


def _query_signals_order_pending_or_stuck(query: str) -> bool:
    q = (query or "").strip().lower()
    if "pending" not in q and "stuck" not in q:
        return False
    return any(
        x in q
        for x in ("order", "payment", "purchase", "checkout", "transaction", "charge", "processing")
    )


def _query_signals_venue_safety_capacity_liability(query: str) -> bool:
    q = (query or "").strip().lower()
    if not q:
        return False
    topic = any(x in q for x in ("venue", "capacity", "safety", "fire code", "covid", "security", "crowd"))
    ask = any(x in q for x in ("who", "responsible", "responsibility", "liable", "liability"))
    return topic and ask


def _faq_id_int(top_faq: Optional[dict]) -> Optional[int]:
    if not top_faq:
        return None
    raw = top_faq.get("faq_id")
    if raw is None:
        return None
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return None


def _faq_has_tag(faq: dict, tag: str) -> bool:
    return tag in (faq.get("tags") or [])


# ── OTP / add-on / TOS guards ──────────────────────────────────────────────────

def _query_signals_purchase_flow_otp_or_sms_intent(q: str) -> bool:
    """User asks about OTP/SMS during purchase — not door ticket scanning."""
    ql = " ".join((q or "").lower().split())
    if not ql:
        return False
    if any(
        p in ql
        for p in (
            "one-time password", "one time password", "otp", "sms code",
            "text code", "verification code", "activation code",
            "didn't receive the sms", "didnt receive the sms", "not getting otp",
        )
    ):
        return True
    if "sms" in ql and "otp" in ql:
        return True
    if "turn off" in ql or "disable" in ql or "switch off" in ql:
        if "phone" in ql or "sms" in ql or "otp" in ql or "verification" in ql:
            return True
    if re.search(r"\b(code|text)\b.*\b(buy|purchase|checkout|get ticket|ticket)\b", ql) or re.search(
        r"\b(buy|purchase|checkout|get ticket).*\b(code|otp|sms)\b", ql
    ):
        return True
    return False


def _query_signals_add_on_or_usage_count_limit_intent(q: str) -> bool:
    """Meal / add-on / Usage Count / Usage Limit (per organizer options)."""
    ql = " ".join((q or "").lower().split())
    if not ql:
        return False
    if "usage count" in ql or "usage limit" in ql:
        return True
    if "add-on" in ql or "add on" in ql:
        return True
    if "meal" in ql and "option" in ql:
        return True
    if "complimentary" in ql and "option" in ql:
        return True
    if re.search(r"\bper\s+(person|order|attendee|ticket)\b", ql) and "usage" in ql:
        return True
    return False


def _query_signals_ticket_tos_policy_pdf_intent(q: str) -> bool:
    """User wants the Ticket Sale / terms-of-use PDF — not generic tips."""
    ql = " ".join((q or "").lower().split())
    if not ql:
        return False
    if "section 11" in ql:
        return True
    if ("ticket sale" in ql or "ticket sales" in ql) and any(
        x in ql for x in ("pdf", "policy", "terms", "link", "read", "where", "section")
    ):
        return True
    if "terms of use" in ql and "ticket" in ql:
        return True
    if "name or link" in ql and "policy" in ql:
        return True
    if "which pdf" in ql and any(
        x in ql for x in ("refund", "cancel", "ticket", "legal", "policy", "term", "non-refundable")
    ):
        return True
    if "legal notice" in ql or "legal notices" in ql:
        return True
    return False


def _faq_body_has_ticket_sale_tos_pdf_link(top_faq: dict) -> bool:
    c = f"{top_faq.get('question', '')} {top_faq.get('answer', '')}"
    return "Eventyab-TermsOfUse-TicketSale" in c or "TermsOfUse-TicketSale" in c


# ── Top-FAQ mismatch (GPT escalation) ─────────────────────────────────────────

def _faq_direct_mismatch_gpt_escalate(query: str, top_faq: dict) -> bool:
    """True when verbatim top FAQ would mismatch a clear query family → use GPT."""
    if not top_faq:
        return False

    if _query_signals_venue_safety_capacity_liability(query):
        return True

    if _query_signals_order_pending_or_stuck(query) and _faq_signals_generic_support_issue_faq(top_faq):
        return True

    if _query_signals_checkout_payment_flow_problem(query):
        comb_lt = f"{top_faq.get('question', '')} {top_faq.get('answer', '')}".lower()
        if _faq_signals_lost_tickets_faq_body(comb_lt):
            return True
        fid_lt = top_faq.get("faq_id")
        if fid_lt is not None:
            try:
                if int(fid_lt) == 4:
                    return True
            except (TypeError, ValueError):
                pass

    if _query_signals_receipt_or_invoice_documentation(query) and _faq_signals_generic_support_issue_faq(top_faq):
        return True

    if _query_signals_payment_card_privacy_intent(query) and _faq_signals_buyer_wallet_balance_faq(top_faq):
        return True

    if _query_signals_pause_or_hold_sales_not_full_cancel(query) and _faq_signals_organizer_cancel_event_faq(top_faq):
        return True

    if _query_signals_purchase_flow_otp_or_sms_intent(query) and _faq_has_tag(top_faq, "check-in"):
        return True

    if _query_signals_add_on_or_usage_count_limit_intent(query) and _faq_has_tag(top_faq, "otp"):
        return True

    if _query_signals_ticket_tos_policy_pdf_intent(query) and not _faq_body_has_ticket_sale_tos_pdf_link(top_faq):
        return True

    return False


# ── Trust gate & support-only guard ───────────────────────────────────────────

def _faq_direct_top1_trustworthy(
    top_score: Optional[float],
    score_gap: Optional[float],
    n_faqs: int,
) -> bool:
    """True when raw FAQ #1 is allowed as verbatim faq_direct (stricter than ok_direct)."""
    if not FAQ_FAQ_DIRECT_TRUST_ENABLED:
        return True
    if top_score is None:
        return False
    if top_score < FAQ_FAQ_DIRECT_TRUST_MIN_SCORE:
        return False
    if n_faqs >= 2:
        if score_gap is None or score_gap < FAQ_FAQ_DIRECT_TRUST_MIN_GAP:
            return False
    return True


def _support_only_guard_source(query: str) -> Optional[str]:
    """Checkout / receipt / payment-privacy: no GPT or verbatim FAQ — support handoff only."""
    if not CHATBOT_SUPPORT_ONLY_GUARD_ENABLED:
        return None
    q = (query or "").strip()
    if not q:
        return None
    if _query_signals_payment_card_privacy_intent(q):
        return "payment_privacy_support"
    if _query_signals_receipt_or_invoice_documentation(q):
        return "receipt_support"
    if _query_signals_checkout_payment_flow_problem(q):
        return "checkout_support"
    return None


# ── Ambiguous change guard ─────────────────────────────────────────────────────

_AMBIGUOUS_CHANGE_BLOCKLIST = frozenset((
    "ticket", "tickets", "seat", "seating", "table", "email", "password",
    "event", "price", "prices", "refund", "payout", "payment", "venue",
    "paypal", "wallet", "coupon", "promo",
))


def _query_is_under_specified_change(query: str) -> bool:
    """Narrow: pronoun-heavy change questions with no substantive noun."""
    q = " ".join((query or "").strip().lower().split())
    if not q or len(q) > 100:
        return False
    for w in _AMBIGUOUS_CHANGE_BLOCKLIST:
        if w in q:
            return False
    patterns = (
        r"^can\s+i\s+(change|update|edit)\s+it\??$",
        r"^(change|update|edit)\s+it\??$",
        r"^is\s+it\s+possible\s+to\s+(change|edit|update)\s*\??$",
        r"^how\s+(do|can)\s+i\s+(change|update|edit)\s+it\??$",
        r"^can\s+i\s+(change|update)\s+that\??$",
    )
    return any(re.search(p, q) for p in patterns)
