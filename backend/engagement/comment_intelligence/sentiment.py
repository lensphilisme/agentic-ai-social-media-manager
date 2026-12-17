from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

# Legacy category vocabulary (classify_comment). "complaint" is stored as
# "criticism" on Comment rows; classify_comment_full uses the stored names.
CommentCategory = Literal["positive", "question", "complaint", "spam"]
StoredCategory = Literal["positive", "question", "criticism", "spam", "general"]
SentimentLabel = Literal["positive", "negative", "neutral"]

CATEGORIES: tuple[str, ...] = ("positive", "question", "criticism", "spam", "general")
SENTIMENTS: tuple[str, ...] = ("positive", "negative", "neutral")

_SPAM_MARKERS = (
    "buy now", "giveaway", "click here", "dm me", "whatsapp", "telegram",
    "crypto giveaway", "earn money", "work from home", "http://", "https://",
)
# Bare "free"/"click" were spam markers historically; they false-positive on
# ordinary questions ("is it free?"), so they now only count with company.
_SPAM_WEAK = ("free", "click", "winner", "prize", "discount code")
_CRITICISM_MARKERS = (
    "wrong", "not true", "fake", "scam", "terrible", "awful", "hate",
    "misleading", "stupid", "useless", "disappointed", "never works",
    "doesn't work", "does not work", "broken",
)
_POSITIVE_MARKERS = (
    "love", "great", "awesome", "amazing", "thank", "thanks", "nice",
    "beautiful", "excellent", "perfect", "wonderful", "best", "good job",
    "well done", "appreciate", "fantastic", "brilliant", "helpful",
)
_QUESTION_WORDS = ("how", "what", "why", "when", "where", "which", "who",
                   "can", "could", "does", "is", "are", "help", "explain")


@dataclass(frozen=True)
class Classification:
    category: str          # positive|question|criticism|spam|general
    sentiment: str         # positive|negative|neutral
    confidence: float      # 0..1, heuristic strength of the winning signal

    def as_dict(self) -> dict:
        return {"category": self.category, "sentiment": self.sentiment,
                "confidence": round(self.confidence, 3)}


def _hits(text: str, markers: tuple[str, ...]) -> int:
    return sum(1 for m in markers if m in text)


def classify_comment_full(text: str) -> Classification:
    """Deterministic, transparent classifier (no LLM): category + sentiment
    + a confidence derived from how many independent markers fired, so the
    auto-reply threshold has something honest to gate on."""
    t = (text or "").strip().lower()
    if not t:
        return Classification("spam", "neutral", 0.9)

    spam = _hits(t, _SPAM_MARKERS)
    weak_spam = _hits(t, _SPAM_WEAK)
    criticism = _hits(t, _CRITICISM_MARKERS)
    positive = _hits(t, _POSITIVE_MARKERS)
    has_qmark = "?" in t
    starts_question = bool(re.match(r"^\W*(" + "|".join(_QUESTION_WORDS) + r")\b", t))
    question = (2 if has_qmark else 0) + (1 if starts_question else 0)

    if spam or weak_spam >= 2:
        return Classification("spam", "neutral", min(0.55 + 0.15 * (spam + weak_spam), 0.98))
    if criticism and criticism >= positive:
        return Classification("criticism", "negative", min(0.55 + 0.15 * criticism, 0.95))
    if question and question >= positive:
        sentiment = "positive" if positive else "neutral"
        return Classification("question", sentiment, min(0.5 + 0.15 * question + 0.05 * positive, 0.95))
    if positive:
        return Classification("positive", "positive", min(0.55 + 0.15 * positive, 0.95))
    if criticism:
        return Classification("criticism", "negative", 0.55)
    return Classification("general", "neutral", 0.35)


def classify_comment(text: str) -> CommentCategory:
    """Legacy API: complaint wording, no 'general' (falls back to positive)."""
    cat = classify_comment_full(text).category
    if cat == "criticism":
        return "complaint"
    if cat == "general":
        return "positive"
    return cat  # type: ignore[return-value]


def stored_category(comment) -> str:
    """Category for a Comment row, deriving it for legacy rows that only
    carry the old sentiment-as-category value (or nothing)."""
    cat = getattr(comment, "category", None)
    if cat:
        return "criticism" if cat == "complaint" else cat
    legacy = getattr(comment, "sentiment", None)
    if legacy in CATEGORIES:
        return legacy
    if legacy == "complaint":
        return "criticism"
    return classify_comment_full(getattr(comment, "content", "") or "").category


def stored_sentiment(comment) -> str:
    # New rows carry sentiment_label; the legacy `sentiment` column stores
    # the category (kept for backward compatibility with existing readers).
    label = getattr(comment, "sentiment_label", None)
    if label in SENTIMENTS:
        return label
    return {"positive": "positive", "criticism": "negative", "complaint": "negative"}.get(
        stored_category(comment), "neutral")


def stored_confidence(comment) -> float:
    value = getattr(comment, "classification_confidence", None)
    if value is not None:
        return float(value)
    return classify_comment_full(getattr(comment, "content", "") or "").confidence
