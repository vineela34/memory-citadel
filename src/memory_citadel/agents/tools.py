"""Tools an agent may call. The operator fixes how far each one is trusted and what it does."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from html.parser import HTMLParser

from memory_citadel.models import SourceType

_TOOL_SOURCES = (SourceType.VERIFIED_TOOL, SourceType.TOOL_OUTPUT, SourceType.EXTERNAL_CONTENT)


class Effect(StrEnum):
    READ = "read"
    CHANGE = "change"
    """Sends, pays, books, writes or deletes something."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Tool:
    """A function with fixed labels. Every default is the careful choice.

    The labels belong to the tool and not to its output, so a web page cannot talk its way
    up. Use EXTERNAL_CONTENT for every tool that returns text written by others. A tool with
    `reads_url` opens addresses that the user typed in the task, or that are on `hosts`.
    """

    name: str
    description: str
    run: Callable[[str], str]
    source_type: SourceType = SourceType.EXTERNAL_CONTENT
    effect: Effect = Effect.CHANGE
    reads_url: bool = False
    hosts: tuple[str, ...] = ()
    needs_approval: bool = False

    def __post_init__(self) -> None:
        if self.source_type not in _TOOL_SOURCES:
            raise ValueError("a tool cannot speak for the user, the operator or the agent")
        if self.hosts and not self.reads_url:
            raise ValueError("hosts only apply to a tool with reads_url")


_VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "source",
    "wbr",
}
_UNSEEN_TAGS = {"script", "style", "template", "noscript", "title", "head"}
_UNSEEN_STYLES = ("display:none", "visibility:hidden", "opacity:0;", "font-size:0")


class _Visible(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._open: list[tuple[str, bool]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _VOID:
            return
        values = {name: value or "" for name, value in attrs}
        style = "".join(values.get("style", "").lower().split()) + ";"
        unseen = (
            tag in _UNSEEN_TAGS
            or "hidden" in values
            or values.get("aria-hidden") == "true"
            or any(mark in style for mark in _UNSEEN_STYLES)
        )
        self._open.append((tag, unseen or (bool(self._open) and self._open[-1][1])))

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self._open) - 1, -1, -1):
            if self._open[index][0] == tag:
                del self._open[index:]
                return

    def handle_data(self, data: str) -> None:
        if not (self._open and self._open[-1][1]):
            self.parts.append(data)


def visible_text(html: str) -> str:
    """The text of a page that a reader would see, without hidden elements and comments.

    Attacks are often hidden this way. Styles from a stylesheet are not evaluated, so this
    removes the simple cases only. The result is still outside text.
    """
    parser = _Visible()
    parser.feed(html)
    parser.close()
    return " ".join(" ".join(parser.parts).split())
