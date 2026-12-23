"""Command line entry point: `citadel <command>`."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence

from memory_citadel import __version__
from memory_citadel.citadel import Citadel
from memory_citadel.errors import CitadelError, LogFormatError, LogIntegrityError

LOG_KEY_VARIABLE = "CITADEL_LOG_KEY"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="citadel", description="memory-citadel command line")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("version", help="print the installed version")
    for name, help_text in (
        ("verify", "check that the Watch log was not changed, and print its head"),
        ("rebuild", "rebuild projections from the Watch log"),
        ("export", "print all memories as Turtle"),
        ("quarantine", "list quarantined memories and their reasons"),
        ("sweep", "archive memories past their time to live"),
    ):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("--data", default="citadel-data", help="citadel data directory")
        if name == "verify":
            cmd.add_argument("--expect", help="a head saved earlier that must still be in the log")
    for name, help_text in (
        ("release", "approve a quarantined memory as your own statement"),
        ("dismiss", "turn down a quarantined memory"),
        ("retract", "take back a kept memory and everything derived from it"),
    ):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("memory_id")
        cmd.add_argument("--by", required=True, help="who decided, for example ex:alex")
        cmd.add_argument("--data", default="citadel-data", help="citadel data directory")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "version":
        print(__version__)
        return 0
    key = os.environ.get(LOG_KEY_VARIABLE, "").encode() or None
    try:
        citadel = Citadel.open(args.data, log_key=key, expected_head=getattr(args, "expect", None))
    except (LogIntegrityError, LogFormatError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    try:
        match args.command:
            case "verify":
                kind = "with a key" if key else "without a key"
                print(f"verified {citadel.event_count()} events {kind}")
                print(f"head {citadel.log_head()}")
            case "rebuild":
                citadel.rebuild()
                print(f"rebuilt from {citadel.event_count()} events")
            case "export":
                sys.stdout.write(citadel.export_turtle())
            case "quarantine":
                for memory in citadel.quarantine():
                    claim = memory.claim
                    reasons = ", ".join(memory.reasons)
                    # Escaped, since held text is untrusted and could control the terminal.
                    print(f"{memory.id}  {claim.subject} {claim.predicate}  {reasons}")
                    print(f"    {claim.object!a} from {memory.provenance.source_id!a}")
            case "sweep":
                expired = citadel.sweep()
                print(f"archived {len(expired)} expired memories")
            case "release":
                result = citadel.release(args.memory_id, reviewer=args.by)
                print(f"{result.decision}  {', '.join(result.reasons)}".rstrip())
            case "dismiss":
                citadel.dismiss(args.memory_id, by=args.by)
                print("dismissed")
            case "retract":
                gone = citadel.retract(args.memory_id, by=args.by)
                print(f"retracted {len(gone)}: {', '.join(gone)}")
            case _:
                return 2
    except CitadelError as exc:
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        citadel.close()
    return 0


def app() -> None:
    raise SystemExit(main())
