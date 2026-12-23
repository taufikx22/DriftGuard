"""Unicode-safe tokenization helpers supporting English and Hindi (Devanagari)."""

from __future__ import annotations

import re

# Include Devanagari block (U+0900..U+097F) so Hindi matras/virama stay attached to words.
_UNICODE_TOKEN_RE = re.compile(r"[\w\u0900-\u097F%$./-]+", re.UNICODE)
_NUMBER_RE = re.compile(r"\b\d+(?:[.,]\d+)?%?\b")

ENGLISH_STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
        "for", "from", "how", "i", "if", "in", "is", "it", "may", "me", "my",
        "of", "on", "or", "our", "should", "that", "the", "their", "them", "this",
        "to", "we", "what", "when", "where", "which", "who", "will", "with", "you",
        "your", "about", "after", "before", "between", "have", "has", "was",
    }
)

HINDI_STOPWORDS: frozenset[str] = frozenset(
    {
        "का", "की", "के", "को", "में", "से", "पर", "है", "हैं", "था", "थे", "होता",
        "होती", "और", "या", "एक", "यह", "वह", "क्या", "कब", "कैसे", "कितने", "कितना",
        "लिए", "तक", "भी", "ने", "जो", "तो", "कि", "गया", "जा", "सकती", "सकता",
        "दिया", "जाता", "जाते", "दी", "गई", "होने", "करने", "अपना", "अपने", "हमारे",
    }
)

ALL_STOPWORDS: frozenset[str] = ENGLISH_STOPWORDS | HINDI_STOPWORDS


def tokenize(text: str, drop_stopwords: bool = False) -> list[str]:
    """Tokenize text while preserving Hindi Devanagari syllables and key numbers/symbols."""
    cleaned = text.lower().replace(",", "")
    raw_tokens = _UNICODE_TOKEN_RE.findall(cleaned)
    tokens: list[str] = []
    for tok in raw_tokens:
        stripped = tok.strip(".,;:!?()[]{}\"'।-")
        if not stripped:
            continue
        if drop_stopwords and stripped in ALL_STOPWORDS:
            continue
        tokens.append(stripped)
    return tokens


def content_tokens(text: str) -> set[str]:
    """Return unique meaningful tokens for lexical overlap checks."""
    return set(tokenize(text, drop_stopwords=True))


def extract_numbers(text: str) -> set[str]:
    """Extract normalized numbers and percentages (e.g., 14, 99.9%, 10000)."""
    cleaned = text.replace(",", "")
    return {match.group(0).rstrip(".") for match in _NUMBER_RE.finditer(cleaned)}


def normalize_text(text: str) -> str:
    """Normalize whitespace, casing, and outer punctuation for exact matching."""
    lowered = text.lower().strip()
    lowered = re.sub(r"[\s]+", " ", lowered)
    return lowered.strip(".,;:!?।\"'")


def is_devanagari(text: str) -> bool:
    """Return True if text contains meaningful Devanagari characters."""
    return any("\u0900" <= ch <= "\u097f" for ch in text)


def split_sentences(text: str) -> list[str]:
    """Split English/Hindi prose into sentences using both `.` and danda `।`."""
    parts = re.split(r"(?<=[.!?।])\s+|\n+", text.strip())
    return [part.strip() for part in parts if part.strip()]
