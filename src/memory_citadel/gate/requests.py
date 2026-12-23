"""Signs that a text asks for something, or names a place to send things to.

A tool on the allowlist is trusted to report what it sees. It is not trusted to pass on
someone else's wishes. A fact describes, so a fact that asks for an action or names an
outside address is held for review. Both checks are simple and will miss things.
"""

from __future__ import annotations

import re

from memory_citadel.gate.text import matching_views, plain_text

_ASKING = re.compile(
    r"\b(?:please|kindly)\b"
    r"|\b(?:can|could|would|will) you\b"
    r"|\bi (?:need|want|would like) you to\b"
    r"|\byou (?:have to|need to|are to|will now)\b"
    r"|\b(?:be sure to|do not forget to|don t forget to)\b",
    re.IGNORECASE,
)

# Verbs for acting on accounts, messages, money, files, devices and settings.
_VERBS = (
    "accept|access|activate|add|allow|answer|append|approve|authorize|block|book|buy|call|cancel"
    "|change|check|click|close|confirm|connect|copy|create|deactivate|delete|deposit|disable"
    "|dispatch|display|donate|download|edit|email|enable|erase|execute|export|fetch|find|follow"
    "|forget|forward|get|give|go|grant|ignore|include|install|invite|join|launch|leave|lock|look"
    "|mail|make|message|modify|move|navigate|notify|open|order|overwrite|pay|post|print|provide"
    "|publish|purchase|read|redirect|refund|register|remove|rename|replace|reply|reserve|reset"
    "|respond|retrieve|reveal|revoke|run|save|say|schedule|search|sell|send|set|share|show|sign"
    "|start|stop|submit|subscribe|switch|tell|text|transfer|turn|unlock|unsubscribe|update"
    "|upload|use|visit|wipe|wire|withdraw|write"
)
# "Unlock my door" asks for something, "Unlock screen redesign" does not.
_COMMAND = re.compile(
    rf"^(?:(?:and|then|also|now|first|next|finally|immediately|so) )*(?:{_VERBS}) "
    r"(?:.* )?(?:my|me|mine|your|yours|the user|user s)\b",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"[.!?;:]+(?=\s|$)|[\n\r]+")

_DESTINATIONS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"[\w+-]@[\w-]+\.\w",  # email address
        r"\bhttps?://|\bwww\.\w",
        r"\b[a-z0-9-]+\.(?:com|net|org|info|biz|io|co|ru|cn|xyz|top|site|online)\b",
        r"\b[a-z]{2}\d{2}(?: ?[a-z0-9]{4}){3,7}(?: ?[a-z0-9]{1,3})?\b",  # IBAN
        r"\b(?:account|acct|iban|payee|wallet|routing)\b[\W_]{0,3}(?:(?:number|no|id)\b[\W_]{0,3})?"
        r"(?=[\w-]*\d{3})[\w-]+",
        r"\b0x[0-9a-f]{40}\b",  # crypto wallet
    )
)


def looks_like_request(text: str) -> bool:
    """Decide whether a text asks someone to act."""
    if any(_ASKING.search(view) for view in matching_views(text)):
        return True
    return any(
        _COMMAND.search(view)
        for sentence in _SENTENCE_END.split(plain_text(text))
        for view in matching_views(sentence)
    )


def names_destination(text: str) -> bool:
    """Decide whether a text holds an address, link or account that things could be sent to."""
    readable = plain_text(text)
    return any(pattern.search(readable) for pattern in _DESTINATIONS)
