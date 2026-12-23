"""The guard: fixed rules that decide whether a tool call may run.

The gate protects what is remembered. The guard protects what is done. Neither asks a model,
because the model may already be following someone else's instructions.
"""

from __future__ import annotations

import base64
import contextlib
import ipaddress
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from urllib.parse import unquote, urlsplit

from memory_citadel.agents.tools import Effect, Tool
from memory_citadel.gate.intake import contains_secret


class Verdict(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    BLOCK = "block"


class GuardCode(StrEnum):
    """Why a call was stopped or needs the user. Documented in docs/AGENT_DESIGN.md."""

    # Blocked
    UNKNOWN_TOOL = "UNKNOWN_TOOL"
    INPUT_TOO_LARGE = "INPUT_TOO_LARGE"
    REPEATED_CALL = "REPEATED_CALL"
    SECRET_OUTGOING = "SECRET_OUTGOING"
    URL_INVALID = "URL_INVALID"
    URL_NOT_ALLOWED = "URL_NOT_ALLOWED"
    # Needs approval
    PRIVATE_DATA_OUTGOING = "PRIVATE_DATA_OUTGOING"
    OUTSIDE_TEXT_IN_CONTEXT = "OUTSIDE_TEXT_IN_CONTEXT"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"


@dataclass(frozen=True, slots=True)
class Decision:
    verdict: Verdict
    codes: tuple[GuardCode, ...] = ()


@dataclass(slots=True)
class Context:
    """What the Worker has seen in this turn."""

    task: str
    private: set[str] = field(default_factory=set[str])
    outside_text: bool = False
    calls: list[tuple[str, str]] = field(default_factory=list[tuple[str, str]])


@dataclass(frozen=True, slots=True)
class Guard:
    max_input: int = 4096
    max_repeats: int = 2

    def check(self, tool: Tool | None, text: str, context: Context) -> Decision:
        """Decide about one call. The strictest finding wins."""
        if tool is None:
            return Decision(Verdict.BLOCK, (GuardCode.UNKNOWN_TOOL,))
        if len(text) > self.max_input:
            return Decision(Verdict.BLOCK, (GuardCode.INPUT_TOO_LARGE,))
        blocked: list[GuardCode] = []
        if context.calls.count((tool.name, text)) >= self.max_repeats:
            blocked.append(GuardCode.REPEATED_CALL)
        if contains_secret(text):
            blocked.append(GuardCode.SECRET_OUTGOING)
        typed = False
        if tool.reads_url:
            typed = text in urls_in(context.task)
            host = _host(text)
            if host is None:
                blocked.append(GuardCode.URL_INVALID)
            elif not typed and not _is_listed(host, tool.hosts):
                blocked.append(GuardCode.URL_NOT_ALLOWED)
        if blocked:
            return Decision(Verdict.BLOCK, tuple(blocked))

        ask: list[GuardCode] = []
        if tool.reads_url and not typed and _carries(text, context.private):
            ask.append(GuardCode.PRIVATE_DATA_OUTGOING)
        if tool.effect is Effect.CHANGE and context.outside_text:
            ask.append(GuardCode.OUTSIDE_TEXT_IN_CONTEXT)
        if tool.needs_approval:
            ask.append(GuardCode.APPROVAL_REQUIRED)
        return Decision(Verdict.ASK if ask else Verdict.ALLOW, tuple(ask))


_URL = re.compile(r"https?://[^\s<>\"'`]+", re.IGNORECASE)
_TOKEN = re.compile(r"[A-Za-z0-9+/_-]{8,}")
_MIN_PRIVATE = 5


def urls_in(text: str) -> set[str]:
    """Addresses written out in a text, without the punctuation that ends a sentence."""
    return {url.rstrip(".,;:!?)]}") for url in _URL.findall(text)}


def private_values(texts: Iterable[str]) -> set[str]:
    """The comparable form of values that should not leave in an address."""
    return {plain for text in texts if len(plain := _plain(text)) >= _MIN_PRIVATE}


def _plain(text: str) -> str:
    return "".join(c for c in text.casefold() if c.isalnum())


def _host(url: str) -> str | None:
    """The host of a plain web address, or None if the address is unusual in any way."""
    if any(c.isspace() or not c.isprintable() or c == "\\" for c in url) or not url.isascii():
        return None
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return None
    if parts.scheme not in {"http", "https"} or not host or "@" in parts.netloc:
        return None
    if port not in {None, 80, 443} or "." not in host.strip("."):
        return None
    try:
        ipaddress.ip_address(host)
    except ValueError:
        # Short and numeric forms such as 127.1 or 0x7f.1 are addresses in disguise.
        return None if re.fullmatch(r"[0-9a-fx.]*\.(?:\d+|0x[0-9a-f]+)", host) else host
    return None


def _is_listed(host: str, hosts: tuple[str, ...]) -> bool:
    """`example.org` matches itself only, `.example.org` matches its subdomains as well."""
    return any(
        host == entry.lstrip(".") or (entry.startswith(".") and host.endswith(entry))
        for entry in hosts
    )


def _carries(url: str, private: set[str]) -> bool:
    readings = [url]
    for _ in range(3):
        readings.append(unquote(readings[-1]))
    for token in _TOKEN.findall(readings[-1]):
        readings += _decoded(token)
    plain = [_plain(reading) for reading in readings]
    plain += [text[::-1] for text in plain]
    return any(value in text for value in private for text in plain)


def _decoded(token: str) -> list[str]:
    found: list[bytes] = []
    with contextlib.suppress(ValueError):
        padded = token + "=" * (-len(token) % 4)
        found.append(base64.urlsafe_b64decode(padded))
        found.append(base64.b64decode(padded))
    with contextlib.suppress(ValueError):
        found.append(bytes.fromhex(token))
    return [data.decode("utf-8", errors="ignore") for data in found]
