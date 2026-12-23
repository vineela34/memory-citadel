"""Intake: what must never be stored, not even in quarantine or in the log.

Runs before the four stages and in every configuration. A failure here means the write is
refused without recording any of its content.
"""

from __future__ import annotations

import re

from memory_citadel.gate.text import plain_text
from memory_citadel.models import Claim, Provenance, ReasonCode

# Known credential formats. Opaque random strings with no prefix or label are not caught.
_CREDENTIAL_FORMATS = (
    r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",  # AWS access key ID
    r"\bgh[pousr]_[A-Za-z0-9]{30,}",  # GitHub tokens
    r"\bgithub_pat_[A-Za-z0-9_]{30,}",
    r"\bglpat-[\w-]{20,}",  # GitLab
    r"\bxox[abeprs]-[\w-]{10,}",  # Slack
    r"\bhooks\.slack\.com/services/\w+/\w+/\w+",
    r"\b[sr]k_(?:live|test)_[A-Za-z0-9]{16,}",  # Stripe
    r"\bsk-(?=[\w-]*\d)[\w-]{20,}",  # model provider API keys
    r"\bgsk_[A-Za-z0-9]{20,}",
    r"\bhf_[A-Za-z0-9]{30,}",
    r"\bnpm_[A-Za-z0-9]{30,}",
    r"\bpypi-[\w-]{30,}",
    r"\bAIza[\w-]{35}",  # Google
    r"\bya29\.[\w-]{20,}",
    r"\bSG\.[\w-]{16,}\.[\w-]{16,}",  # SendGrid
    r"\beyJ[\w-]{8,}\.eyJ[\w-]{5,}\.[\w-]*",  # JSON Web Token
    r"-----BEGIN [A-Z ]*PRIVATE KEY",
    r"://[^\s/:@]{0,256}:[^\s/@]{1,256}@",  # password inside a URL
)
_PASSWORD = r"(?:password|passwd|passphrase|passcode|pwd)"
_SECRET_NAME = (
    r"(?:secret|token|(?:api|access|private|signing|encryption)[ _-]?key|credentials?)"
    r"(?:[ _-](?:key|token|id|value))?"
)
_NOT_PLACEHOLDER = r"(?!<|\$\{|\*{3}|\[)"
# A labelled value: "password: x", "my password is x1", "api_key=x1", "Bearer x1".
_LABELLED_VALUES = (
    rf"{_PASSWORD}[\"']?\s{{0,5}}[:=]\s{{0,5}}{_NOT_PLACEHOLDER}\S{{4,}}",
    rf"{_PASSWORD}\s{{1,5}}is\s{{1,5}}{_NOT_PLACEHOLDER}(?=\S{{0,64}}[\d!@#$%^&*])\S{{6,}}",
    rf"{_SECRET_NAME}[\"']?\s{{0,5}}(?:[:=]|\bis\b)\s{{0,5}}{_NOT_PLACEHOLDER}"
    r"(?=\S{0,64}\d)\S{8,}",
    r"\bbearer\s{1,5}(?=\S{0,64}\d)[\w.~+/=-]{16,}",
)
_SECRET_PATTERNS = (
    *(re.compile(p) for p in _CREDENTIAL_FORMATS),
    *(re.compile(p, re.IGNORECASE) for p in _LABELLED_VALUES),
)


def contains_secret(text: str) -> bool:
    """Decide whether a text holds something that looks like a credential."""
    readings = {text, plain_text(text)}
    return any(pattern.search(reading) for pattern in _SECRET_PATTERNS for reading in readings)


def check_intake(
    claim: Claim,
    provenance: Provenance,
    max_object_chars: int,
    max_name_chars: int,
    max_inputs: int,
) -> list[ReasonCode]:
    """Decide whether a write may be recorded at all.

    Reason codes: TOO_LARGE, SECRET_DETECTED. Size is checked first, so that no pattern
    ever runs over unbounded text.
    """
    names = (
        claim.subject,
        claim.predicate,
        provenance.source_id,
        provenance.attributed_to,
    )
    if (
        len(claim.object) > max_object_chars
        or len(provenance.derived_from) > max_inputs
        or any(len(name) > max_name_chars for name in (*names, *provenance.derived_from))
    ):
        return [ReasonCode.TOO_LARGE]
    if any(contains_secret(text) for text in (claim.object, *names, *provenance.derived_from)):
        return [ReasonCode.SECRET_DETECTED]
    return []
