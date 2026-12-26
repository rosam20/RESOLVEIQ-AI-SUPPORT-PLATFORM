"""Deterministic, fast ticket classification (category, sentiment, priority).

Uses weighted keyword scoring with word boundaries so classification is instant,
reproducible, and zero-cost. Can also be invoked by the AI agent as a tool.
"""
import re

_CATEGORY_RULES = {
    "refund": (
        "refund", "return", "money back", "reimburse", "damaged", "broken",
        "defective", "wrong item", "not as described", "replace", "replacement",
    ),
    "billing": (
        "payment", "charged", "billing", "invoice", "subscription", "deducted",
        "double charge", "receipt", "membership", "autopay", "upi",
    ),
    "shipping": (
        "delivery", "shipment", "tracking", "parcel", "courier", "delayed",
        "shipped", "bluedart", "dispatch", "where is my order", "missing package",
    ),
    "account": (
        "login", "password", "account", "sign in", "locked", "otp",
        "reset password", "cannot access", "unauthorized", "2fa",
    ),
    "technical": (
        "error", "bug", "crash", "not working", "failed", "unable",
        "glitch", "stopped working", "won't turn on", "freeze", "broken app",
    ),
}

_NEGATIVE_TERMS = (
    "angry", "terrible", "unacceptable", "failed", "deducted", "not working",
    "broken", "damaged", "worst", "frustrated", "scam", "fraud", "awful",
    "defective", "wrong item", "missing", "late", "still inactive",
)

_POSITIVE_TERMS = (
    "thanks", "thank you", "great", "awesome", "happy", "love", "resolved", "appreciate",
)

_HIGH_PRIORITY_TERMS = (
    "urgent", "immediately", "deducted", "fraud", "cannot access",
    "cancel", "cancellation", "double charge", "unauthorized", "locked", "asap",
)

_LOW_PRIORITY_TERMS = (
    "question", "curious", "hours", "policy", "info", "information", "warranty info",
)


def _count_hits(text, terms):
    hits = 0
    for term in terms:
        if " " in term:
            if term in text:
                hits += 2  # multi-word phrases are stronger signals
        elif re.search(rf"\b{re.escape(term)}\w*", text):
            hits += 1
    return hits


def classify_ticket(text: str) -> dict:
    """Return {"category": str, "sentiment": str, "priority": str, "confidence": float}."""
    lowered = (text or "").lower()
    if not lowered.strip():
        return {"category": "other", "sentiment": "neutral", "priority": "normal", "confidence": 0.0}

    scores = {cat: _count_hits(lowered, terms) for cat, terms in _CATEGORY_RULES.items()}
    best_cat = max(scores, key=scores.get)
    best_score = scores[best_cat]
    total_score = sum(scores.values())
    category = best_cat if best_score > 0 else "other"
    confidence = round(best_score / total_score, 2) if total_score > 0 else 0.0

    neg_hits = _count_hits(lowered, _NEGATIVE_TERMS)
    pos_hits = _count_hits(lowered, _POSITIVE_TERMS)
    if neg_hits > pos_hits:
        sentiment = "negative"
    elif pos_hits > neg_hits:
        sentiment = "positive"
    else:
        sentiment = "neutral"

    if _count_hits(lowered, _HIGH_PRIORITY_TERMS) > 0:
        priority = "high"
    elif _count_hits(lowered, _LOW_PRIORITY_TERMS) > 0 and neg_hits == 0:
        priority = "low"
    else:
        priority = "normal"

    return {
        "category": category,
        "sentiment": sentiment,
        "priority": priority,
        "confidence": confidence,
    }
