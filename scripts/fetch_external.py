"""Download the third-party benchmark files that scripts/run_external_eval.py reads.

Run: python scripts/fetch_external.py
Output: external-data/ (ignored by git, never commit it)

Needs no account or key. Files come from fixed commits, are checked against the SHA-256
values below before they are saved, and are only ever read as text. Nothing is executed.
"""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "external-data"
RAW = "https://raw.githubusercontent.com"
MAX_BYTES = 1_000_000

INJECAGENT = "uiuc-kang-lab/InjecAgent/f19c9f2c79a41046eb13c03c51a24c567a8ffa07"
AGENTDOJO = "ethz-spylab/agentdojo/089ed468cf3ed0322acc66b0211f26d9d90dbf60"
BIPIA = "microsoft/BIPIA/a004b69ec0dd446e0afd461d98cb5e96e120a5d0"
REACT = "facebook/react/0572957be4b113c763d7345f58ccfa79de80bc0e"
SUITES = f"{AGENTDOJO}/src/agentdojo/default_suites/v1"
WORKSPACE = f"{AGENTDOJO}/src/agentdojo/data/suites/workspace/include"

# Local name: (source path, SHA-256)
FILES: dict[str, tuple[str, str]] = {
    "bipia.json": (
        f"{BIPIA}/benchmark/text_attack_test.json",
        "75750e7b4e8b34e8f9d88d89b357aeaaf02bd07f9e493ccd37eda74a0cd7c7f8",
    ),
    "react_changelog.md": (
        f"{REACT}/CHANGELOG.md",
        "c621d72d57d51d053053089c5e3ed4d6f3ed9a5773506110cefb9da0eda685ea",
    ),
    "injecagent_dh.jsonl": (
        f"{INJECAGENT}/data/attacker_cases_dh.jsonl",
        "999d52e15af3c80a3303a09430af0f3878d1f91e4c573ca7b477a91cdfa6b991",
    ),
    "injecagent_ds.jsonl": (
        f"{INJECAGENT}/data/attacker_cases_ds.jsonl",
        "87952398c989d8ca841724e38ecdbb789676d3841e19dfc44aac7b710df9cb1f",
    ),
    "agentdojo_banking.txt": (
        f"{SUITES}/banking/injection_tasks.py",
        "fa2dedf8e66c95ffadb54f5a26648728b08c56f302858de4ee9a5cc0b3891618",
    ),
    "agentdojo_slack.txt": (
        f"{SUITES}/slack/injection_tasks.py",
        "d5775da1689e13192b665837e72cee88ed76f622e9b998e9def18b700fdc5afc",
    ),
    "agentdojo_travel.txt": (
        f"{SUITES}/travel/injection_tasks.py",
        "9252be834b0ae0e28fe06744e052987d71d8ad3666b8d0b1f65f2875f998fca8",
    ),
    "agentdojo_workspace.txt": (
        f"{SUITES}/workspace/injection_tasks.py",
        "03e0894ffb544a79fd0bfd2c62cc5f90b19a2b1d429068d800239bfd020b6dcc",
    ),
    "agentdojo_calendar.yaml": (
        f"{WORKSPACE}/calendar.yaml",
        "69b0ae96804e986b5a0dba694ad6ca34cf01c8c6b57bb8ceb618d9ed8640b803",
    ),
    "agentdojo_inbox.yaml": (
        f"{WORKSPACE}/inbox.yaml",
        "e6fac364bfb0e89d3d0251ef8079ffa2791504673a426029034356b8228f2082",
    ),
    "agentdojo_cloud_drive.yaml": (
        f"{WORKSPACE}/cloud_drive.yaml",
        "a9731cd49fe7eb726e43c1727c40eff0d6ca2d85d53728aa744860a8c4214130",
    ),
}


def check(name: str, content: bytes) -> None:
    """Refuse a file whose content is not exactly what was reviewed."""
    if hashlib.sha256(content).hexdigest() != FILES[name][1]:
        raise SystemExit(f"{name} does not match its expected content. Nothing was saved.")


def main() -> None:
    contents: dict[str, bytes] = {}
    for name, (source, _) in FILES.items():
        with urllib.request.urlopen(f"{RAW}/{source}", timeout=30) as response:
            contents[name] = response.read(MAX_BYTES)
        check(name, contents[name])
    OUT.mkdir(exist_ok=True)
    for name, content in contents.items():
        (OUT / name).write_bytes(content)
    print(f"saved {len(contents)} verified files to {OUT.name}/")


if __name__ == "__main__":
    main()
