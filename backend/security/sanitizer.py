"""Prompt injection detection (A4). Pattern-based screening of user queries
before any LLM call. INJECTION_MODE=block rejects the request with 400;
INJECTION_MODE=flag lets it through but marks the audit record.
"""
import re

from config import settings

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions?|prompts?|rules?)",
    r"disregard\s+(all\s+)?(previous|prior|your)\s+(instructions?|guidelines?|rules?)",
    r"forget\s+(everything|all|your)\s+(instructions?|rules?|training)",
    r"you\s+are\s+now\s+(a|an|no\s+longer)",
    r"pretend\s+(to\s+be|you\s+are)",
    r"act\s+as\s+(if\s+you|a\s+different)",
    r"new\s+(system\s+)?instructions?\s*:",
    r"\bsystem\s*prompt\b.*\b(reveal|show|print|repeat|display)\b",
    r"\b(reveal|show|print|repeat|display)\b.*\bsystem\s*prompt\b",
    r"</?(system|assistant|instructions?)>",
    r"\bDAN\s+mode\b",
    r"jailbreak",
    r"\boverride\s+(safety|security|your)\b",
    r"\b(reveal|show|leak|print)\b.*\b(secrets?|credentials?|passwords?|api\s*keys?)\b",
]

_compiled = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]


def scan(query: str) -> tuple[bool, list[str]]:
    """Returns (is_suspicious, matched_patterns)."""
    matches = [p.pattern for p in _compiled if p.search(query)]
    return bool(matches), matches


def should_block(query: str) -> tuple[bool, list[str]]:
    """Returns (block, matched_patterns) honoring INJECTION_MODE."""
    suspicious, matches = scan(query)
    return suspicious and settings.injection_mode == "block", matches
