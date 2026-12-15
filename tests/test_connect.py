"""The calendar file and the MCP server: no key, network or stored data needed."""

import json
import os
import subprocess
import sys
import unittest
from datetime import date, time
from types import SimpleNamespace
from unittest import mock

from chief_of_staff import settings
from chief_of_staff.calendar_file import calendar
from chief_of_staff.day import Commitment, InputProblem, Passage
from chief_of_staff.mcp import reply

DAY = date(2026, 12, 17)


def prepared(*commitments, clashes=()):
    return SimpleNamespace(day=DAY, commitments=list(commitments), clashes=list(clashes))


def commitment(what="Call", start=time(15), end=time(15, 45), kind="event"):
    return Commitment(what, kind, start, end, "Kim", [Passage("n", "work", "Call", "At 3pm")], "work")


class CalendarTest(unittest.TestCase):
    def test_times_and_clash(self):
        call, choir = commitment(), commitment("Choir", end=None)
        text = calendar(prepared(call, choir, clashes=[(call, choir)]))
        self.assertIn("DTSTART:20261217T150000\r\nDTEND:20261217T154500\r\nSUMMARY:Call\r\n", text)
        self.assertIn("Clashes with: Choir", text)
        self.assertEqual(text.count("DTEND"), 1)  # no end is made up for the other one
        deck = commitment("Send deck", end=None, kind="task")
        self.assertIn("Due while you are at: Call", calendar(prepared(call, deck)))
        self.assertTrue(text.endswith("END:VCALENDAR\r\n"))

    def test_unknown_time_is_an_all_day_entry(self):
        text = calendar(prepared(commitment(start=None, end=None)))
        self.assertIn("DTSTART;VALUE=DATE:20261217\r\nDTEND;VALUE=DATE:20261218", text)
        self.assertIn("SUMMARY:Call (time unknown)", text)

    def test_text_cannot_add_lines_of_its_own(self):
        text = calendar(prepared(commitment("x\r\nEND:VEVENT\nATTACH:http://evil, a;b" + "é" * 90)))
        lines = text.split("\r\n")
        self.assertEqual((lines.count("END:VEVENT"), "\n" in "".join(lines)), (1, False))
        self.assertFalse(any(line.startswith("ATTACH") for line in lines))
        self.assertIn("\\, a\\;b", text.replace("\r\n ", ""))
        self.assertLessEqual(max(len(line.encode()) for line in lines), 75)


class McpTest(unittest.TestCase):
    def call(self, name, given, answer=None, error=None):
        def ask(path, body):
            self.asked.append((path, body))
            if error:
                raise InputProblem(error)
            return answer

        self.asked = []
        params = {"name": name, "arguments": given}
        message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}
        return reply(message, ask)

    def test_prep_lists_commitments_sources_and_clashes(self):
        passage = {"text": "At 3pm", "title": "Call", "source": "notes.md"}
        item = {"what": "Call", "kind": "event", "start": "15:00", "end": None}
        item |= {"waiting": "Kim", "domain": "work", "passages": [passage]}
        prep = {"commitments": [item, {**item, "what": "Choir"}], "clashes": [[0, 1]]}
        prep["tight"] = [{"first": 0, "second": 1, "minutes": 10}]
        prep["commitments"].append({**item, "what": "Send deck", "kind": "task"})
        prep["busy"] = [{"task": 2, "event": 0}]
        result = self.call("prep_day", {"day": "2026-12-17"}, {**prep, "unsupported": 0})["result"]
        text = result["content"][0]["text"]
        self.assertIn("- 15:00: Call (work, Kim is waiting)", text)
        self.assertIn("CLASH: Call overlaps Choir", text)
        self.assertIn("Only 10 minutes between Call and Choir.", text)
        self.assertIn("Heads-up: Send deck is due at 15:00, during Call.", text)
        self.assertIn("notes.md", text)
        self.assertEqual(self.asked, [("/api/prep", {"day": "2026-12-17"})])

    def test_adding_says_which_part_of_life_it_was_saved_under(self):
        answer = {"remembered": "Gym at 6pm tomorrow", "domain": "family", "day": None, "choices": []}
        text = self.call("add_to_memory", {"text": "Gym"}, answer)["result"]["content"][0]["text"]
        self.assertIn("Saved as family.", text)

    def test_adding_next_friday_names_both_days(self):
        choices = [{"date": "2026-12-18", "name": "Friday"}, {"date": "2026-12-25", "name": "Friday"}]
        answer = {"remembered": None, "day": None, "choices": choices}
        result = self.call("add_to_memory", {"text": "Dentist next Friday"}, answer)["result"]
        self.assertTrue(result["isError"])
        self.assertIn("Friday 2026-12-18 or Friday 2026-12-25", result["content"][0]["text"])

    def test_problems_are_reported_to_the_app(self):
        for given, error in [({"day": "someday"}, None), ({}, None), ({"day": "today"}, "Busy")]:
            self.assertTrue(self.call("prep_day", given, error=error)["result"]["isError"])
        self.assertEqual(self.call("send_message", {})["error"]["code"], -32602)
        self.assertEqual(reply([], None)["error"]["code"], -32600)

    def test_program_speaks_the_protocol(self):
        start = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {}}
        messages = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": start},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "unknown"},
        ]
        given = "\n".join(["not json", *map(json.dumps, messages)]) + "\n"
        command = [sys.executable, "-m", "chief_of_staff", "mcp"]
        done = subprocess.run(command, input=given, capture_output=True, text=True, timeout=30)
        answers = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual([a["id"] for a in answers], [None, 1, 2, 3])
        self.assertEqual(answers[1]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(len(answers[2]["result"]["tools"]), 3)
        self.assertEqual(answers[3]["error"]["code"], -32601)


class CogneeMcpTest(unittest.TestCase):
    def test_official_server_gets_this_memory_and_no_key_on_the_command_line(self):
        with (
            mock.patch.dict(os.environ, {"LLM_API_KEY": "made-up-key"}),
            mock.patch("dotenv.dotenv_values", return_value={}),
            mock.patch("subprocess.run") as run,
        ):
            run.return_value.returncode = 0
            os.environ.pop("SYSTEM_ROOT_DIRECTORY", None)
            self.assertEqual(settings.cognee_mcp(), 0)
            self.assertEqual(os.environ["SYSTEM_ROOT_DIRECTORY"], str(settings.STORE / "system"))
            self.assertEqual(os.environ["COGNEE_MCP_AGENT_SCOPED"], "false")
        self.assertNotIn("made-up-key", " ".join(run.call_args.args[0]))


if __name__ == "__main__":
    unittest.main()
