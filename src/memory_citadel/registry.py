"""Predicate registry: the policy each predicate carries."""

from __future__ import annotations

import re
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from importlib import resources
from pathlib import Path
from typing import Any

from memory_citadel.errors import RegistryError


class ObjectKind(StrEnum):
    IRI = "iri"
    LITERAL = "literal"


class Datatype(StrEnum):
    STRING = "string"
    INTEGER = "integer"
    DATE = "date"


@dataclass(frozen=True, slots=True, kw_only=True)
class PredicatePolicy:
    name: str
    label: str
    single_valued: bool
    min_trust_rank: int
    object_kind: ObjectKind
    datatype: Datatype | None = None
    time_to_live: timedelta | None = None
    directive_only: bool = False

    def __post_init__(self) -> None:
        """Refuse wrong types, so that a typo in the policy file cannot weaken a rule."""
        if type(self.single_valued) is not bool or type(self.directive_only) is not bool:
            raise ValueError("single_valued and directive_only must be true or false")
        rank: object = self.min_trust_rank
        if type(rank) is not int or not 0 <= rank <= 4:
            raise ValueError("min_trust_rank must be a whole number from 0 to 4")
        if type(self.label) is not str:
            raise ValueError("label must be text")


_DURATION = re.compile(r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?)?$")


def parse_duration(text: str) -> timedelta:
    """Parse the ISO 8601 subset used in the registry: days and hours."""
    if not isinstance(text, str):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise RegistryError("a duration must be text")
    match = _DURATION.fullmatch(text)
    if match is None or text in ("P", "PT"):
        raise RegistryError(f"unsupported duration: {text!r}")
    days = int(match.group("days") or 0)
    hours = int(match.group("hours") or 0)
    return timedelta(days=days, hours=hours)


class Registry:
    def __init__(self, policies: dict[str, PredicatePolicy]) -> None:
        self._policies = policies

    def get(self, predicate: str) -> PredicatePolicy | None:
        return self._policies.get(predicate)

    def __iter__(self) -> Iterator[PredicatePolicy]:
        return iter(self._policies.values())

    @classmethod
    def from_toml(cls, text: str) -> Registry:
        try:
            raw: dict[str, Any] = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            raise RegistryError(str(exc)) from exc
        entries: dict[str, dict[str, Any]] = raw.get("predicates", {})
        policies: dict[str, PredicatePolicy] = {}
        for name, entry in entries.items():
            ttl = entry.get("time_to_live")
            try:
                policies[name] = PredicatePolicy(
                    name=name,
                    label=entry.get("label", name),
                    single_valued=entry["single_valued"],
                    min_trust_rank=entry["min_trust_rank"],
                    object_kind=ObjectKind(entry["object_kind"]),
                    datatype=Datatype(entry["datatype"]) if "datatype" in entry else None,
                    time_to_live=parse_duration(ttl) if ttl is not None else None,
                    directive_only=entry.get("directive_only", False),
                )
            except (KeyError, ValueError) as exc:
                raise RegistryError(f"invalid policy for {name}: {exc}") from exc
        return cls(policies)

    @classmethod
    def from_path(cls, path: Path) -> Registry:
        return cls.from_toml(path.read_text(encoding="utf-8"))

    @classmethod
    def default(cls) -> Registry:
        text = resources.files("memory_citadel").joinpath("predicates.toml").read_text("utf-8")
        return cls.from_toml(text)
