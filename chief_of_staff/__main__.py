"""Command line for Chief of Staff: python -m chief_of_staff --help lists the commands."""

import argparse
import asyncio
import sys
import time
from datetime import date

from chief_of_staff.day import Commitment, InputProblem, resolve_day, tight


def parse() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="chief_of_staff")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("load", help="remember the meeting notes and the family chat")
    prep = commands.add_parser("prep", help="prepare a day from memory")
    prep.add_argument("day", help="today, tomorrow, a weekday or a date like 2026-12-31")
    correct = commands.add_parser(
        "add", aliases=["correct"], help="tell it something new, or put something right"
    )
    correct.add_argument("text")
    commands.add_parser("forget", help="remove everything you told it, for example to rehearse")
    web = commands.add_parser("web", help="open the page in a browser on this computer")
    web.add_argument("--port", type=int, default=8000)
    mcp = commands.add_parser("mcp", help="let an AI app use the running page (MCP)")
    mcp.add_argument("--port", type=int, default=8000, help="the port of the running page")
    commands.add_parser("cognee-mcp", help="run Cognee's own MCP server on this memory")
    return parser.parse_args()


def clock(commitment: Commitment) -> str:
    if commitment.start is None:
        return "time unknown"
    times = [t.strftime("%H:%M") for t in (commitment.start, commitment.end) if t]
    return ("by " if commitment.kind == "task" else "") + "-".join(times)


def show(commitment: Commitment) -> None:
    waiting = f"  [{commitment.waiting} is waiting]" if commitment.waiting else ""
    print(f"  {clock(commitment):<13} {commitment.what}{waiting}")
    for passage in commitment.passages:
        print(f"                  from {passage.source}: {passage.title}")


async def show_prep(memory, day: date) -> None:
    prep = await memory.prep(day)
    print(f"{day:%A} {day}\n")
    for heading, kind in (("Where you need to be", "event"), ("What is due", "task")):
        print(heading)
        chosen = [c for c in prep.commitments if c.kind == kind]
        for commitment in chosen:
            show(commitment)
        if not chosen:
            print("  nothing in memory")
        print()
    unknown = [c.what for c in prep.commitments if c.kind == "event" and c.start is None]
    if unknown:
        print(f"No time in memory for: {'; '.join(unknown)}. I can't check it for clashes.\n")
    for commitment in prep.commitments:
        if commitment.unconfirmed:
            print(f"Not confirmed by stored words: {commitment.unconfirmed} for {commitment.what}.\n")
    if prep.unsupported:
        print(f"Left out {prep.unsupported} item(s) that no stored words back up.\n")
    for first, second, minutes in tight(prep.commitments):
        print(f"Only {minutes} minutes between {first.what} and {second.what}.\n")
    if not prep.clashes:
        print("No clash found between the times I know.")
        return
    for one, other in prep.clashes:
        print(f"CLASH: {one.what} ({clock(one)}) overlaps {other.what} ({clock(other)})")
        for commitment in (one, other):
            for passage in commitment.passages:
                print(f'  "{passage.text}"\n      {passage.source}: {passage.title}')
    print("\nWriting a draft...", flush=True)
    draft = await memory.draft(prep)
    print(f"Draft to {draft.to} (not sent, copy it if you like it):\n\n{draft.message}")
    if draft.overlaps:
        print(f"\nCheck the suggested time: it overlaps {'; '.join(draft.overlaps)}.")


async def run(args: argparse.Namespace) -> None:
    day = resolve_day(args.day, date.today()) if args.command == "prep" else None
    from chief_of_staff import memory  # slow import, so --help stays quick

    memory.check_settings()
    start = time.monotonic()
    if args.command == "load":
        print("Remembered:", ", ".join(await memory.load()))
    elif args.command == "prep":
        await show_prep(memory, day)
    elif args.command in ("add", "correct"):
        text, domain = await memory.correct(args.text)
        print(f"Remembered: {text} (saved as {domain})")
    elif args.command == "forget":
        print("Removed:", await memory.forget_corrections())
    else:
        from chief_of_staff import web

        return await web.serve(memory, args.port)
    print(f"\n({time.monotonic() - start:.0f} s)")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    args = parse()
    if args.command == "mcp":  # talks to the page, so it opens no memory of its own
        from chief_of_staff.mcp import serve

        serve(args.port)
        return 0
    if args.command == "cognee-mcp":
        from chief_of_staff.settings import cognee_mcp

        return cognee_mcp()
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:  # Ctrl+C is how the page is stopped
        return 0
    except InputProblem as error:
        print(error, file=sys.stderr)
        return 1
    except Exception as error:
        from chief_of_staff.memory import MemoryProblem

        if isinstance(error, MemoryProblem):
            message = str(error)
        elif "Could not set lock" in str(error):
            message = "Memory is open in another window. Stop the page or command there first."
        else:  # only the type, because the message of a model error can hold settings
            message = f"Something went wrong while using memory ({type(error).__name__}). Try again."
        print(message, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
