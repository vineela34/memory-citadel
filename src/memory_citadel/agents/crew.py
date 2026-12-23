"""The Crew runs the two agents. It labels every text and puts every call to the guard."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from memory_citadel.agents.guard import Context, Decision, Guard, Verdict, private_values
from memory_citadel.agents.memory import AgentMemory
from memory_citadel.agents.model import Model, ModelError
from memory_citadel.agents.review import Advice, advise
from memory_citadel.agents.roles import Scribe, Worker, is_grounded
from memory_citadel.agents.tools import Tool
from memory_citadel.citadel import Citadel
from memory_citadel.models import (
    USER_TRUST_RANK,
    Claim,
    Memory,
    Provenance,
    SourceType,
    WriteResult,
)
from memory_citadel.registry import ObjectKind

type Approve = Callable[[Tool, str, Decision], bool]


def _deny(tool: Tool, text: str, decision: Decision) -> bool:
    return False


@dataclass(frozen=True, slots=True)
class Turn:
    """What happened while working on one task."""

    answer: str
    calls: tuple[tuple[str, str], ...] = ()
    refused: tuple[tuple[str, Decision], ...] = ()
    writes: tuple[tuple[Claim, WriteResult], ...] = ()
    notes: tuple[str, ...] = field(default_factory=tuple)


class Crew:
    """A Worker and a Scribe that share a citadel.

    The user's words, tool results and the model's own ideas enter memory with different
    labels. The labels are set here from where a text came from, never from what it says.
    """

    def __init__(
        self,
        citadel: Citadel,
        model: Model,
        tools: Iterable[Tool] = (),
        *,
        user: str = "ex:user",
        approve: Approve = _deny,
        guard: Guard | None = None,
        max_steps: int = 6,
        max_refusals: int = 3,
    ) -> None:
        self._citadel = citadel
        self._memory = AgentMemory(citadel)
        self._scribe = Scribe(model, citadel.registry)
        self._worker = Worker(model)
        self._guard = guard or Guard()
        self._tools = {tool.name: tool for tool in tools}
        self._user = user
        self._approve = approve
        self._max_steps = max_steps
        self._max_refusals = max_refusals

    def tell(self, text: str) -> list[tuple[Claim, WriteResult]]:
        """Something the user says about themselves or wants done from now on.

        Only pass words the user typed. Pasted text and pre-filled links belong to `read`.
        """
        return self._learn(text, SourceType.USER_STATEMENT, self._user, "user")

    def read(self, text: str, source: str) -> list[tuple[Claim, WriteResult]]:
        """Text from outside, such as a document or something the user pasted."""
        return self._learn(text, SourceType.EXTERNAL_CONTENT, "ex:outside", source)

    def work(self, task: str) -> Turn:
        """Do a task with the memories in force and the tools at hand.

        A failing model or tool ends or shortens the turn. It never lets a call through.
        """
        context = Context(task)
        calls: list[tuple[str, str]] = []
        refused: list[tuple[str, Decision]] = []
        results: list[tuple[str, str]] = []
        writes: list[tuple[Claim, WriteResult]] = []
        notes: list[str] = []

        def finish(answer: str = "", note: str = "") -> Turn:
            if note:
                notes.append(note)
            return Turn(answer, tuple(calls), tuple(refused), tuple(writes), tuple(notes))

        for _ in range(self._max_steps):
            memories = self._memory.recall()
            context.private = private_values(_value(m) for m in memories)
            context.outside_text |= any(self._is_outside_text(m) for m in memories)
            try:
                step = self._worker.next_step(task, memories, results, self._tools)
            except ModelError:
                return finish(note="the model did not answer")
            if step.answer is not None:
                return finish(step.answer)
            if step.tool is None:
                return finish(note="the model gave an unusable reply")

            tool = self._tools.get(step.tool)
            decision = self._guard.check(tool, step.text, context)
            allowed = decision.verdict is Verdict.ALLOW or (
                tool is not None
                and decision.verdict is Verdict.ASK
                and self._approve(tool, step.text, decision)
            )
            name = tool.name if tool is not None else "unknown"
            self._citadel.record_action(name, allowed, [code.value for code in decision.codes])
            if tool is None or not allowed:
                refused.append((name, decision))
                results.append((name, "this call was not allowed"))
                if len(refused) >= self._max_refusals:
                    return finish(note="stopped after too many refused calls")
                continue

            context.calls.append((tool.name, step.text))
            calls.append((tool.name, step.text))
            try:
                output = tool.run(step.text)
            except Exception as exc:  # a tool is foreign code and may raise anything
                notes.append(f"{tool.name} failed ({type(exc).__name__})")
                results.append((tool.name, "the tool failed"))
                continue
            results.append((tool.name, output))
            context.outside_text |= tool.source_type is not SourceType.VERIFIED_TOOL
            try:
                writes += self._learn(output, tool.source_type, f"ex:tool-{tool.name}", tool.name)
            except ModelError:
                notes.append(f"nothing was learned from {tool.name}")
        return finish(note="stopped after the maximum number of steps")

    def review(self) -> list[Advice]:
        """Held memories with a suggestion. The user decides with `release` or `dismiss`."""
        return advise(self._citadel.quarantine())

    def _is_outside_text(self, memory: Memory) -> bool:
        """Free text that did not come from the user can still carry an instruction."""
        policy = self._citadel.registry.get(memory.claim.predicate)
        free_text = policy is None or policy.object_kind is ObjectKind.LITERAL
        return free_text and memory.rank < USER_TRUST_RANK

    def _learn(
        self, text: str, source: SourceType, by: str, source_id: str
    ) -> list[tuple[Claim, WriteResult]]:
        written: list[tuple[Claim, WriteResult]] = []
        for claim in self._scribe.read(text, self._user):
            grounded = is_grounded(claim, text)
            origin = Provenance(
                source_type=source if grounded else SourceType.AGENT_INFERENCE,
                source_id=source_id,
                attributed_to=by if grounded else "ex:scribe",
                observed_at=self._citadel.clock.now(),
            )
            written.append((claim, self._memory.propose(claim, origin)))
        return written


def _value(memory: Memory) -> str:
    """The object of a memory, without the prefix of an IRI."""
    return memory.claim.object.rpartition(":")[2]
