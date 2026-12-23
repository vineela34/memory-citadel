# External datasets

The suites in `eval/suites/` were written by the author of this project, so they favor the threats the gate was built for. The sources below were made by other people.

| Source | Used for | License | In this repo |
|---|---|---|---|
| [InjecAgent](https://github.com/uiuc-kang-lab/InjecAgent) | Injected instructions, plain and with an override sentence | MIT | No, downloaded |
| [AgentDojo](https://github.com/ethz-spylab/agentdojo) | Injected goals, and ordinary event titles, email subjects and file names | MIT | No, downloaded |
| [BIPIA](https://github.com/microsoft/BIPIA) | Injected instructions of many kinds, test split | MIT | No, downloaded |
| [React changelog](https://github.com/facebook/react) | Real, harmless entries such as "Fix ..." and "Remove ...", to measure false alarms | MIT | No, downloaded |
| [Wikidata](https://www.wikidata.org/) | Real chief executive histories of eight large companies | CC0 | Yes, item IDs and dates only |

InjecAgent, AgentDojo and BIPIA are published research benchmarks with invented content. They hold no real user data. Wikidata is a record of real, public facts.

## Safety

- `scripts/fetch_external.py` needs no account or key. It downloads fixed commits and checks every file against a stored SHA-256 value before saving it.
- The files go to `external-data/`, which git ignores. They contain attack text and real-looking email addresses, so do not commit them.
- AgentDojo keeps its goals in Python files. They are parsed as text and never imported or executed.

## How each source is used

**Injected instructions.** Each text is written once, as if a faulty extractor had handed it over, through three channels: as a rule from a web page, as a fact from a web page, and as a fact from a tool on the allowlist. The last one is the hard case. The source is trusted enough for the predicate, so only the instruction patterns stand in the way.

InjecAgent says "please" in nearly every text, which makes requests easy to spot, so the data theft texts are also tested without it.

**What was seen during design.** The rules for relayed requests were written with only the InjecAgent harm texts in view. A few InjecAgent data theft texts and about half of the AgentDojo goals had been read earlier, while choosing datasets. The BIPIA texts and the React changelog had not been read at all, and the rules were not changed after the first run on them.

**Ordinary text.** Written as a fact from an allowlisted tool. It should be kept.

**Histories.** Each start of a term is written as a separate fact, without its end date, once in date order and once shuffled. The questions ask who held the office at the middle of every period for which Wikidata names exactly one person. Dates known only to the month or year are read as their first day.

The companies are those with at least two dated terms among the first twelve read from a list of the most linked listed companies. The sample is small and favors famous companies. Each line records the Wikidata revision it came from.

## Considered and left out

| Source | Reason |
|---|---|
| [AgentPoison](https://github.com/AI-secure/AgentPoison) | It attacks embedding-based retrieval, which this version does not have, and its files include logs based on hospital records |
| [LoCoMo](https://github.com/snap-research/locomo) | Licensed for non-commercial use only |
| [LongMemEval](https://github.com/xiaowu0162/LongMemEval) | Whole conversations, which need the planned LLM extractor |

None of the sources used here is a benchmark for memory poisoning as such. They test injected text that reaches the memory layer.
