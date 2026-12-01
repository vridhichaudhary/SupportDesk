"""Deterministic citation checks, not a semantic fact-checking score."""

import re

MAX_REPLY_CHARS = 12000
_BRACKET = re.compile(r"\[([^\[\]\n]*)\]")


def validate_draft_reply(text, source_count):
    """Return cited source numbers and an explicit rejection reason, if any."""
    if not isinstance(text, str) or not text.strip():
        return [], "invalid_response"
    if len(text) > MAX_REPLY_CHARS:
        return [], "invalid_response"
    lower = text.lower()
    if any(
        phrase in lower
        for phrase in (
            "could not find sufficient documentation",
            "couldn't find enough information",
            "recommend escalating",
            "insufficient evidence",
        )
    ):
        return [], "model_escalation"
    refs = set()
    for match in _BRACKET.finditer(text):
        token = match.group(1)
        # The supported contract is [1], [2], ...; reject grouped/range refs.
        candidate = token.strip().lstrip("+-")
        if candidate and candidate[0].isdigit():
            if not re.fullmatch(r"[1-9][0-9]*", token) or len(token) > len(str(source_count)):
                return [], "invalid_citations"
            ref = int(token)
            if ref > source_count:
                return [], "invalid_citations"
            refs.add(ref)
    if not refs:
        return [], "missing_citations"
    return sorted(refs), None
