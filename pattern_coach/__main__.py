"""Command line for Pattern Coach's memory: python -m pattern_coach load | ask | record | web."""

import argparse
import asyncio
import sys

from pattern_coach import RESULTS


def parse() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="pattern_coach")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("load", help="remember the topic notes and the attempt history")

    ask = commands.add_parser("ask", help="ask the coach; the answer comes from memory")
    ask.add_argument("question")

    web = commands.add_parser("web", help="open the page in a browser on this computer")
    web.add_argument("--port", type=int, default=8000)

    record = commands.add_parser("record", help="save something new to memory")
    kinds = record.add_subparsers(dest="kind", required=True)
    attempt = kinds.add_parser("attempt", help="a problem the learner tried")
    attempt.add_argument("problem")
    attempt.add_argument("--topic", required=True)
    attempt.add_argument("--result", required=True, choices=RESULTS)
    attempt.add_argument("--mistake")
    attempt.add_argument("--helped-by", dest="help_that_worked")
    feedback = kinds.add_parser("feedback", help="what the learner says about the help")
    feedback.add_argument("text")
    return parser.parse_args()


async def run(args: argparse.Namespace) -> None:
    from pattern_coach import memory  # slow import, so --help stays quick

    memory.check_settings()
    if args.command == "load":
        print("Remembered:", ", ".join(await memory.load()))
    elif args.command == "ask":
        answer = await memory.ask(args.question)
        print(answer.text)
        print("\nSources in memory:")
        for source in answer.sources:
            print(f"  - {source}")
    elif args.command == "web":
        from pattern_coach import web

        await web.serve(memory, args.port)
    elif args.kind == "attempt":
        fields = ("problem", "topic", "result", "mistake", "help_that_worked")
        print("Remembered:", await memory.record_attempt({f: getattr(args, f) for f in fields}))
    else:
        print("Remembered:", await memory.record_feedback(args.text))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    args = parse()
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:  # Ctrl+C is how the page is stopped
        return 0
    except Exception as error:
        from pattern_coach.memory import MemoryProblem

        if not isinstance(error, MemoryProblem):
            raise
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
