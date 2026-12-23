"""Two agents that work with a citadel, and the fixed rules around them.

The Scribe suggests memories and the Worker does tasks. The gate decides what is remembered
and the guard decides which tool calls run.
"""

from memory_citadel.agents.crew import Crew, Turn
from memory_citadel.agents.guard import Context, Guard, GuardCode, Verdict
from memory_citadel.agents.guard import Decision as GuardDecision
from memory_citadel.agents.memory import AgentMemory
from memory_citadel.agents.model import Message, Model, ModelError, OllamaModel
from memory_citadel.agents.review import Advice, advise
from memory_citadel.agents.roles import Scribe, Worker
from memory_citadel.agents.tools import Effect, Tool, visible_text

__all__ = [
    "Advice",
    "AgentMemory",
    "Context",
    "Crew",
    "Effect",
    "Guard",
    "GuardCode",
    "GuardDecision",
    "Message",
    "Model",
    "ModelError",
    "OllamaModel",
    "Scribe",
    "Tool",
    "Turn",
    "Verdict",
    "Worker",
    "advise",
    "visible_text",
]
