"""The language model behind the agents. Any object with a `complete` method will do."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol, cast
from urllib.parse import urlsplit

from memory_citadel.errors import CitadelError

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_MAX_REPLY_BYTES = 1_000_000


class ModelError(CitadelError):
    """The model could not be reached or gave an unusable reply."""


@dataclass(frozen=True, slots=True)
class Message:
    role: str
    content: str


class Model(Protocol):
    def complete(self, messages: Sequence[Message]) -> str:
        """Return the reply to a conversation, as JSON text."""
        ...


class OllamaModel:
    """A model served by Ollama on this computer. Needs no key, and no text leaves the machine."""

    def __init__(
        self, name: str, url: str = "http://localhost:11434", timeout: float = 120.0
    ) -> None:
        parts = urlsplit(url)
        if parts.scheme != "http" or parts.hostname not in _LOCAL_HOSTS:
            raise ValueError("OllamaModel only talks to this computer")
        self.name = name
        self._url = f"{url.rstrip('/')}/api/chat"
        self._timeout = timeout
        # No proxy and no redirect, so that memories cannot be sent anywhere else.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())

    def complete(self, messages: Sequence[Message]) -> str:
        body = {
            "model": self.name,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "format": "json",
            "think": False,
            "options": {"temperature": 0},
        }
        request = urllib.request.Request(
            self._url,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                reply: Any = json.loads(response.read(_MAX_REPLY_BYTES))
            return str(reply["message"]["content"])
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
            raise ModelError(f"no usable reply from Ollama ({type(exc).__name__})") from exc


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def parse_object(reply: str) -> dict[str, Any]:
    """Read a reply that must be one JSON object. Anything else becomes an empty one."""
    try:
        value: Any = json.loads(reply)
    except (ValueError, RecursionError):
        return {}
    return cast("dict[str, Any]", value) if isinstance(value, dict) else {}
