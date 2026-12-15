"""Chief of Staff for AI apps, over the Model Context Protocol (MCP).

An app such as Claude Desktop starts this program and talks to it over standard input and output,
one JSON message a line. It asks the running page for everything, because only one program can
have the memory open. It needs no key and never sends a message to anyone.
"""

import json
import sys
import urllib.error
import urllib.request
from datetime import date

from chief_of_staff.day import InputProblem, resolve_day

VERSIONS = ["2025-06-18", "2025-03-26", "2024-11-05"]
DAY = {
    "type": "object",
    "properties": {
        "day": {
            "type": "string",
            "description": "today, tomorrow, a weekday (the next one) or a date like 2026-12-31",
        }
    },
    "required": ["day"],
}
TOOLS = [
    {
        "name": "prep_day",
        "description": "What the user has agreed to do on a day, across work, family and any other "
        "part of life: where to be, what is due, who is waiting, clashes and the stored words "
        "behind each item.",
        "inputSchema": DAY,
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "add_to_memory",
        "description": "Remember a new commitment or a correction, in the user's own words with "
        'its day and time, such as "Pick up my child at 5 pm tomorrow".',
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
    },
    {
        "name": "draft_message",
        "description": "A message that would solve the first clash of a day. Call prep_day for that "
        "day first. The message is not sent: the user decides what to do with it.",
        "inputSchema": DAY,
        "annotations": {"readOnlyHint": True},
    },
]


def ask_page(port: int, path: str, body: dict) -> dict:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise InputProblem(json.load(error)["error"]) from None
    except OSError:
        raise InputProblem(
            f"Chief of Staff is not running on port {port}. Start its page first: "
            f"uv run python -m chief_of_staff web --port {port}"
        ) from None


def describe(day: date, prep: dict) -> str:
    """The page's answer as text."""
    commitments, lines = prep["commitments"], [f"{day:%A} {day}"]
    for c in commitments:
        when = c["start"] or "time unknown"
        when = f"{when} to {c['end']}" if c["end"] else when
        waiting = f", {c['waiting']} is waiting" if c["waiting"] else ""
        kind = "due " if c["kind"] == "task" else ""
        lines.append(f"- {kind}{when}: {c['what']} ({c['domain']}{waiting})")
        lines += [f'    "{p["text"]}" ({p["title"]}, {p["source"]})' for p in c["passages"]]
    for a, b in prep["clashes"]:
        lines.append(f"CLASH: {commitments[a]['what']} overlaps {commitments[b]['what']}")
    if not commitments:
        lines.append("Nothing in memory for this day.")
    elif not prep["clashes"]:
        lines.append("No clash between the known times.")
    for gap in prep["tight"]:
        first, second = (prep["commitments"][gap[key]]["what"] for key in ("first", "second"))
        lines.append(f"Only {gap['minutes']} minutes between {first} and {second}.")
    for due in prep.get("busy", []):
        task, event = (commitments[due[key]] for key in ("task", "event"))
        lines.append(f"Heads-up: {task['what']} is due at {task['start']}, during {event['what']}.")
    if prep["unsupported"]:
        lines.append(f"Left out {prep['unsupported']} item(s) that no stored words back up.")
    return "\n".join(lines)


def use_tool(name: str, given: dict, ask) -> str:
    if name == "add_to_memory":
        answer = ask("/api/corrections", {"text": given.get("text")})
        if answer.get("choices"):
            first, second = (f"{c['name']} {c['date']}" for c in answer["choices"])
            raise InputProblem(
                f"Not saved yet: this could mean {first} or {second}. "
                "Ask which one, then add it again with that date."
            )
        unclear = "" if answer["day"] else " No single day was recognized in it."
        return f"Remembered: {answer['remembered']}. Saved as {answer['domain']}.{unclear}"
    if not isinstance(given.get("day"), str):
        raise InputProblem("Say which day.")
    day = resolve_day(given["day"], date.today())
    if name == "prep_day":
        return describe(day, ask("/api/prep", {"day": str(day)}))
    draft = ask("/api/draft", {"day": str(day)})
    warning = f"\n\nCheck the time: it overlaps {', '.join(draft['overlaps'])}."
    return f"To {draft['to']} (not sent):\n{draft['message']}{warning if draft['overlaps'] else ''}"


def reply(message, ask) -> dict | None:
    """The answer to one message, or None when it needs none."""
    if not isinstance(message, dict) or "method" not in message:
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Not a request"}}
    if "id" not in message:  # a notification
        return None
    method, given = message["method"], message.get("params") or {}
    answer = {"jsonrpc": "2.0", "id": message["id"]}
    if method == "initialize":
        wanted = given.get("protocolVersion")
        return answer | {
            "result": {
                "protocolVersion": wanted if wanted in VERSIONS else VERSIONS[0],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "chief-of-staff", "version": "0.1.0"},
            }
        }
    if method == "ping":
        return answer | {"result": {}}
    if method == "tools/list":
        return answer | {"result": {"tools": TOOLS}}
    if method != "tools/call":
        return answer | {"error": {"code": -32601, "message": "Unknown method"}}
    if given.get("name") not in [tool["name"] for tool in TOOLS]:
        return answer | {"error": {"code": -32602, "message": "Unknown tool"}}
    try:
        text, failed = use_tool(given["name"], given.get("arguments") or {}, ask), False
    except InputProblem as error:
        text, failed = str(error), True
    return answer | {"result": {"content": [{"type": "text", "text": text}], "isError": failed}}


def serve(port: int) -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            error = {"code": -32700, "message": "Not valid JSON"}
            answer = {"jsonrpc": "2.0", "id": None, "error": error}
        else:
            answer = reply(message, lambda path, body: ask_page(port, path, body))
        if answer:
            print(json.dumps(answer), flush=True)
