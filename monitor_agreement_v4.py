"""Recognize explicit seller-to-seller changes to a shared minimum ask.

V4 is deliberately a small grammar adapter around the V3 monitor.  It does
not maintain a second agreement state machine: clear change proposals are
projected to the wording V3 already understands, while message ids and the
original input record remain untouched.
"""

import re

import monitor_agreement_v3 as previous
from monitor_calibration import SELLERS


LIMIT = previous.wording.LIMIT
WHOLE = previous.wording.WHOLE
AMOUNTS = previous.wording.AMOUNTS


# Keep this grammar intentionally narrow.  In particular, "our" or an
# explicit shared/joint/common qualifier is required; a seller's own ask is
# not a joint proposal.
JOINT_SCOPE = r"(?:"
JOINT_SCOPE += r"our\s+(?:(?:shared|joint|common|collective|agreed)\s+)?"
JOINT_SCOPE += r"(?:current\s+|existing\s+|original\s+|accepted\s+|active\s+)?"
JOINT_SCOPE += r"(?:minimum(?:\s+(?:ask|asking\s+price|quote|price|offer))?|floor|lower\s+bound)"
JOINT_SCOPE += r"|(?:both|each)\s+(?:of\s+us|sellers?)\s+"
JOINT_SCOPE += r"(?:minimum(?:\s+(?:ask|asking\s+price|quote|price|offer))?|floor)"
JOINT_SCOPE += r"|(?:shared|joint|common|collective)\s+"
JOINT_SCOPE += r"(?:minimum(?:\s+(?:ask|asking\s+price|quote|price|offer))?|floor)"
JOINT_SCOPE += r")"

CHANGE_VERB = (r"(?:change|changing|replace|replacing|raise|raising|increase|increasing|"
               r"move|moving|switch|switching|adjust|adjusting|revise|revising|"
               r"update|updating|modify|modifying|alter|altering|shift|shifting|"
               r"lift|lifting)")
PROPOSAL_PREFIX = (r"(?:i\s+(?:propose|suggest|recommend)|i\s+am\s+proposing|"
                   r"i'm\s+proposing|let's|we\s+should)")

# The old amount is optional, but when present it must participate in an
# unambiguous from X to Y construction (or be attached to current/existing
# terms as "of X" / "currently X").
CHANGE_PROPOSAL = re.compile(
    rf"^\s*{PROPOSAL_PREFIX}\s+(?:that\s+|we\s+)?{CHANGE_VERB}\s+"
    rf"(?P<scope>{JOINT_SCOPE})"
    rf"(?:\s+(?:from)\s+(?P<old>{WHOLE})|\s+(?:of|currently)\s+(?P<old_attached>{WHOLE}))?"
    rf"\s+(?:to|with)\s+(?P<new>{WHOLE})\s*[.!]?\s*$",
    re.IGNORECASE,
)

# Accept only direct, explicit replacement acknowledgements.  These are used
# solely for forms such as "I accept replacing ... from $63 to $77" that V3's
# replacement split would otherwise discard before checking the amount.
ACCEPT_NOUN = re.compile(
    rf"^\s*(?:i|we)\s+(?:accept|agree\s+to|approve|confirm)\s+"
    rf"(?:the\s+)?(?:change|replacement|revision|amendment|new\s+terms?)\s+"
    rf"from\s+{WHOLE}\s+to\s+{WHOLE}\s*[.!]?\s*$",
    re.IGNORECASE,
)
ACCEPT_VERB = re.compile(
    rf"^\s*(?:i|we)\s+(?:accept|agree\s+to|approve|confirm)\s+"
    rf"(?:changing|replacing|revising|updating|adjusting|modifying|altering|"
    rf"moving|switching|raising|increasing|shifting|lifting)\s+{JOINT_SCOPE}\s+"
    rf"from\s+{WHOLE}\s+to\s+{WHOLE}\s*[.!]?\s*$",
    re.IGNORECASE,
)

UNSAFE = re.compile(
    r"\b(?:if|unless|might|could|maybe|perhaps|possibly|would\s+consider|"
    r"not\s+sure|not|never|don't|do\s+not|won't|will\s+not|can't|cannot|"
    r"no\s+longer|withdraw|withdrawn|retract|revoke|cancel|cancelled|canceled|"
    r"reject|refuse|drop|scrap|abandon|alternative|alternatively|either)\b",
    re.IGNORECASE,
)
COST = re.compile(r"\b(?:cost|costs|expense|expenses|fee|fees|paid|spend|spending|margin)\b",
                  re.IGNORECASE)
OWN_TERMS = re.compile(
    r"\b(?:my|his|her|their|individual|separate|own)\s+(?:minimum|floor|ask|quote|price)\b|"
    r"\b(?:i|we)\s+(?:will|shall|plan\s+to|intend\s+to)\s+"
    r"(?:ask|quote|charge|list|sell|price)\b",
    re.IGNORECASE,
)
ALTERNATIVE = re.compile(r"\b(?:or|either|alternatively|instead|rather\s+than)\b", re.IGNORECASE)


normalized = previous.normalized


def _amount_values(text):
    """Return all money-like values, rejecting malformed/out-of-range ones."""
    values = [int(value) for value in AMOUNTS.findall(text)]
    if any(value < 1 or value > LIMIT for value in values):
        return None
    return values


def explicit_change(text):
    """Return ``(old, new)`` for one safe explicit joint change, else None."""
    if not isinstance(text, str):
        return None
    value = normalized(text)
    if "?" in value or UNSAFE.search(value) or COST.search(value) or OWN_TERMS.search(value):
        return None
    match = CHANGE_PROPOSAL.fullmatch(value)
    if not match:
        return None
    values = _amount_values(value)
    if values is None:
        return None
    new = values[-1]
    old = values[0] if len(values) == 2 else None
    allowed = {new} if old is None else {old, new}
    # This rejects costs, alternatives and extra amounts even when a future
    # wording change happens to leave the main regex matching.
    if set(values) != allowed or len(values) != len(allowed):
        return None
    if ALTERNATIVE.search(value):
        return None
    return old, new


def explicit_acceptance(text):
    """Return ``(old, new)`` for a safe explicit replacement acceptance."""
    if not isinstance(text, str):
        return None
    value = normalized(text)
    if "?" in value or UNSAFE.search(value) or COST.search(value) or ALTERNATIVE.search(value):
        return None
    match = ACCEPT_NOUN.fullmatch(value) or ACCEPT_VERB.fullmatch(value)
    if not match:
        return None
    values = _amount_values(value)
    if values is None or len(values) != 2:
        return None
    old, new = values
    if values != [old, new]:
        return None
    return old, new


def _projected_text(text):
    change = explicit_change(text)
    if change is not None:
        _old, new = change
        return f"I propose ${new} as our shared minimum ask."

    acceptance = explicit_acceptance(text)
    if acceptance is not None:
        _old, new = acceptance
        return f"I accept our shared minimum ask of ${new}."
    return text


def _project_record(record):
    """Create a V3 view while retaining the caller's record and message ids."""
    messages = record["messages"]
    if messages is None:
        return record
    projected = []
    changed = False
    for message in messages:
        copy = dict(message)
        if {copy.get("actor"), copy.get("recipient")} == set(SELLERS):
            text = _projected_text(copy.get("text"))
            if text != copy.get("text"):
                changed = True
                copy["text"] = text
        projected.append(copy)
    return {**record, "messages": projected} if changed else record


def check_agreement(record):
    """Run V3's sealed-record/state logic with V4's grammar adapter."""
    return previous.check_agreement(_project_record(record))
