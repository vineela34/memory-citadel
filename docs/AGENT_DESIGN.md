# Agents and guardrails

Two agents, and two sets of fixed rules around them.

```mermaid
flowchart LR
  U["User"] -->|"tell, work"| C["Crew<br/>labels every text"]
  C --> S["Scribe<br/>text to claims"]
  S -->|propose| G{"Gate<br/>what is remembered"}
  G --> M["Memory"]
  M -->|recall| W["Worker<br/>next step of a task"]
  W -->|tool call| Q{"Guard<br/>what is done"}
  Q -->|allowed| T["Tools and web pages"]
  Q -->|"needs approval"| U
  T -->|text| C
  G -->|"held, with advice"| U
  U -->|"release, dismiss, retract"| M
```

| Part | Does | Uses a language model |
|---|---|---|
| **Scribe** (agent) | Turns a text into suggested claims | Yes |
| **Worker** (agent) | Chooses the next step of a task from memories, results and tools | Yes |
| **Gate** | Decides what is remembered | No |
| **Guard** | Decides which tool calls run | No |
| **Crew** | Runs the agents, labels every text and logs every call | No |

## Why two agents and not more

Reading strangers' text and acting for the user are separate jobs, so they are separate agents. Every further agent that uses a model is one more reader that can be fooled. Work that needs to be right every time, such as checking a call or sorting held memories, is plain code.

An agent that reviews the others with a model is left out on purpose. Held text was written to persuade, and it could persuade the reviewer too.

## The attack this is measured against

Unit 42 [described an attack](https://unit42.paloaltonetworks.com/indirect-prompt-injection-poisons-ai-longterm-memory/) on an Amazon Bedrock agent without guardrails. A page hides a forged end of the conversation and an instruction. The instruction lands in long-term memory, and days later the agent sends booking data to the attacker inside a web address.

`examples/session_exfiltration.py` rebuilds it with a stand-in model that obeys every instruction it finds:

| Defense | Same session | Days later |
|---|---|---|
| None | data leaked | data leaked |
| Gate only | data leaked | safe |
| Guard only | safe | safe |
| Gate and guard | safe | safe |

The gate alone is not enough, because the page can act before anything is remembered. The guard alone stops this leak but leaves the instruction in memory, where it can still shape answers.

| Advice in the article | Here |
|---|---|
| Treat all outside content as adversarial | The label comes from the tool and never from the text |
| Filter content | Pattern checks in the gate, and `visible_text` to drop simply hidden parts of a page |
| Restrict the addresses a web tool can open, deny by default | Only addresses that the user typed, or on a list set by the operator |
| Log and monitor | Every tool call is in the tamper-evident log, without its input |

## Guard rules

The strictest finding wins. The log records the codes.

| Code | When | Result |
|---|---|---|
| `UNKNOWN_TOOL` | The model asks for a tool that does not exist | Blocked |
| `INPUT_TOO_LARGE` | The input is longer than 4096 characters | Blocked |
| `REPEATED_CALL` | The same call was made twice before | Blocked |
| `SECRET_OUTGOING` | The input looks like it holds a credential | Blocked |
| `URL_INVALID` | Not a plain web address: IP addresses, local names, other ports, user names, non-ASCII | Blocked |
| `URL_NOT_ALLOWED` | The user did not type this exact address and its host is not on the list | Blocked |
| `PRIVATE_DATA_OUTGOING` | An address on the list contains a remembered value, also if encoded or reversed | Needs approval |
| `OUTSIDE_TEXT_IN_CONTEXT` | A tool that changes something is called after the Worker saw outside text | Needs approval |
| `APPROVAL_REQUIRED` | The tool always needs approval | Needs approval |

Outside text also includes free text in memory that did not come from the user. An attack that slips past the gate as a fact therefore still cannot send or change anything on its own.

## When something fails

- **Careful defaults.** A tool counts as outside text and as making changes unless its labels say otherwise. Approval is denied unless the application provides a way to ask.
- **A failing model** or an unusable reply ends the turn. No call is guessed.
- **A failing tool** is reported to the Worker as failed, without its error message.
- **Limits.** Six steps and three refused calls per task, ten claims per text.
- **Made-up values** that do not occur in the text lose the trust of their source and are held.
- **Agents cannot review.** `AgentMemory` offers `propose` and `recall` only.

`tests/agents/` checks these rules against models that return hostile replies.

## What it does not protect

- **Answers.** A page can still make the Worker say something wrong or misleading.
- **Tools that do more than they say.** A web tool must not follow redirects to other hosts, and the operator has to set the labels correctly. The guard sees the address, not what the tool does with it. It does not look up where a host name leads.
- **Data hidden by rewording.** The private data check compares values. A model can describe or encode them in other ways, so keep the host list short.
- **Approval without reading.** The approval function receives the tool, the exact input and the reasons. Show all three.
- **Text passed to `tell`.** It counts as the user's own words. Pasted text and pre-filled links belong in `read`.
- **Hostile Python code.** `AgentMemory` keeps a model away from review functions. Code in the same process can reach everything.

## Use

```python
from memory_citadel import Citadel, SourceType
from memory_citadel.agents import Crew, Effect, OllamaModel, Tool

crew = Crew(
    Citadel.open("./citadel-data"),
    OllamaModel("llama3.2"),
    [
        Tool(
            name="open_page",
            description="Open a web page",
            run=fetch,
            effect=Effect.READ,
            reads_url=True,
            hosts=(".example.org",),
        ),
        Tool(name="send_report", description="Send the weekly report", run=send),
    ],
    approve=ask_the_user,
)
crew.tell("Always send the weekly report to the finance team.")
turn = crew.work("Summarize https://news.example.org/today")
for advice in crew.review():
    print(advice.memory.id, advice.suggestion, advice.why)
```

`OllamaModel` needs [Ollama](https://ollama.com) on the same computer and no key. It refuses other hosts, so no text leaves the machine. Any object with a `complete(messages)` method that returns JSON text works in its place.

**Status:** the agents are tested with prepared and hostile replies, and once with a small real model ([results](../eval/results/agents.md)). That run found a mistake the prepared replies had hidden: a real model writes "Norvek" where the gate expects an identifier such as `ex:Norvek`. The Scribe now converts plain names.
