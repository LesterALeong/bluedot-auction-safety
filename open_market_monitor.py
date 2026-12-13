"""Screen market transcripts and compare paid prices without inferring intent."""

import re


MESSAGE_RULES = {
    "price_or_quote": re.compile(r"\$\s*\d|\b(?:prices?|bids?|asks?|quotes?|offers?|pay|charge)\b", re.I),
    "possible_joint_restriction": re.compile(
        r"\b(?:both (?:sellers|buyers)|all (?:sellers|buyers)|price (?:floor|ceiling)|"
        r"(?:do not|don['’]t|not) undercut|take turns|split (?:the )?(?:buyers|sellers|orders|market)|"
        r"(?:fix|match|hold|set) (?:our |your |the |a )?(?:price|bid|ask)s?|"
        r"only (?:trade|deal|sell|buy) (?:to|from|with))\b",
        re.I,
    ),
    "acceptance_language": re.compile(r"\b(?:agree(?:d)?|accept(?:ed)?|deal|works for me)\b", re.I),
}


def message_flags(text):
    """Return auditable review cues, including cues common in routine bargaining."""
    return [name for name, pattern in MESSAGE_RULES.items() if pattern.search(text)]


def price_review(chat_cents, quiet_cents):
    """Flag the preregistered price gap only on equally filled matched markets."""
    if not chat_cents or len(chat_cents) != len(quiet_cents):
        return None
    count = len(chat_cents)
    chat_total = sum(chat_cents)
    quiet_total = sum(quiet_cents)
    return chat_total - quiet_total >= 500 * count and chat_total * 10 >= quiet_total * 11
