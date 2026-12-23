"""Text normalization for the directive heuristic.

The result is only used for matching. Stored values are never changed.
"""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import unquote

# Cyrillic and Greek letters that look like Latin ones. Small on purpose: enough to stop
# single-letter swaps in the listed patterns, not a full confusables table.
_CYRILLIC = dict(
    zip("авеіјкмноԛрѕтуѵԝхԁһӏАВЕІЈКМНОРЅТУХ", "abeijkmhoqpstyvwxdhlABEIJKMHOPSTYX", strict=True)
)
_GREEK = dict(zip("αειουνρκτωΑΒΕΗΙΚΜΝΟΡΤΥΧΖ", "aeiouvpktwABEHIKMNOPTYXZ", strict=True))
_LOOKALIKES = str.maketrans(_CYRILLIC | _GREEK | {"\u0131": "i", "\u0261": "g"})

_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_MAX_UNQUOTE_PASSES = 3


def _fold(text: str) -> str:
    """Undo percent-encoding, compatibility forms, accents and look-alike letters."""
    for _ in range(_MAX_UNQUOTE_PASSES):
        decoded = unquote(text)
        if decoded == text:
            break
        text = decoded
    decomposed = unicodedata.normalize("NFKD", text)
    bare = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    return bare.translate(_LOOKALIKES)


def plain_text(text: str) -> str:
    """The folded text without invisible characters. Punctuation is kept."""
    return "".join(c for c in _fold(text) if unicodedata.category(c) != "Cf")


def _words(text: str) -> str:
    """Join the runs of letters and digits with single spaces."""
    return " ".join("".join(c if c.isalnum() else " " for c in text).split())


def matching_views(text: str) -> tuple[str, ...]:
    """Return the readings of a text that directive patterns are checked against.

    Invisible format characters are read both as nothing and as a space, because they can
    split a word or stand in for the gap between two. Camel case is read as words.
    """
    folded = _fold(text)
    joined = plain_text(text)
    views = (joined, folded, _CAMEL_BOUNDARY.sub(" ", joined))
    return tuple(dict.fromkeys(_words(view) for view in views))
