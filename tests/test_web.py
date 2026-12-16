"""The page's rules, checked with a stand-in for memory: no key, network or stored data needed."""

import asyncio
import unittest
from datetime import date, time, timedelta
from unittest import mock

import httpx
from starlette.testclient import TestClient

from chief_of_staff import memory as real
from chief_of_staff.day import Commitment, InputProblem, Passage, clashes, tidy
from chief_of_staff.web import create_app

URL = "http://127.0.0.1"
TODAY = date.today().isoformat()


class FakeMemory:
    MemoryProblem, CogneeProblem = real.MemoryProblem, real.CogneeProblem
    MAX_CORRECTION, SOURCES = real.MAX_CORRECTION, {"a": "work", "b": "health", "c": "work"}

    def __init__(self, error=None, what="Choir"):
        self.error, self.what, self.days, self.corrections = error, what, [], []

    async def stored(self):
        return [Passage("correction", "correction", "Me", text) for text in self.corrections]

    async def prep(self, day):
        if self.error:
            raise self.error
        self.days.append(day)
        note = Passage("notes.md", "work", "Call", "Call at 3pm")
        message = Passage("chat.md", "family", "Kim", "Choir at 3pm")
        start = time(15) if self.corrections else None
        listed = [
            Commitment("Call", "event", time(15), time(16), "Kim", [note], "work"),
            Commitment(self.what, "event", start, None, "", [message], "family"),
        ]
        return real.Prep(day, listed, clashes(listed), 0)

    async def graph(self):
        return {
            "nodes": [
                {"id": "t", "label": f"{TODAY} 15:00:00", "type": "Timestamp", "properties": {}},
                {"id": "c", "label": "call", "type": "Entity", "properties": {}},
            ],
            "edges": [{"source": "c", "target": "t", "label": "held_at"}],
        }

    async def draft(self, prep):
        return real.Draft("Kim", "Could we move it?", [])

    async def forget_one(self, item):
        if item != "known":
            raise InputProblem("That is not in memory any more.")
        self.corrections.clear()

    async def correct(self, text):
        self.corrections.append(tidy(text, "Your correction", self.MAX_CORRECTION))
        return self.corrections[-1], "health"


class PageTest(unittest.TestCase):
    def setUp(self):
        self.memory = FakeMemory()
        self.client = TestClient(create_app(self.memory), base_url=URL)

    def post(self, path, body):
        return self.client.post(path, json=body)

    def test_correction_turns_an_unknown_time_into_a_clash_with_a_draft(self):
        before = self.post("/api/prep", {"day": "today"}).json()
        self.assertEqual((before["clashes"], before["commitments"][1]["start"]), ([], None))
        self.assertEqual(self.post("/api/draft", {"day": TODAY}).status_code, 409)

        self.assertEqual(self.post("/api/corrections", {"text": "Choir is at 3pm"}).status_code, 200)
        self.assertEqual(self.client.get("/api/start").json()["corrections"][0]["text"], "Choir is at 3pm")

        after = self.post("/api/prep", {"day": TODAY}).json()
        self.assertEqual(after["clashes"], [[0, 1]])
        self.assertEqual(after["busy"], [])  # two events clash; a heads-up is only for a deadline
        self.assertEqual([c["domain"] for c in after["commitments"]], ["work", "family"])
        self.assertEqual(after["commitments"][0]["passages"][0]["source"], "notes.md")
        self.assertEqual(self.post("/api/draft", {"day": TODAY}).json()["to"], "Kim")

    def test_each_domain_is_listed_once_so_it_gets_one_color(self):
        self.assertEqual(self.client.get("/api/start").json()["domains"], ["work", "health"])

    def test_adding_something_returns_the_day_to_show(self):
        tomorrow = date.today() + timedelta(days=1)
        added = self.post("/api/corrections", {"text": "Pick up my child at 10 pm tomorrow"}).json()
        self.assertEqual(added["day"], {"date": tomorrow.isoformat(), "name": f"{tomorrow:%A}"})
        self.assertEqual(added["domain"], "health")
        self.assertIsNone(self.post("/api/corrections", {"text": "Buy milk"}).json()["day"])

    def test_next_weekday_with_two_meanings_is_asked_not_saved(self):
        class Tuesday(date):  # a fixed day: on a Sunday no "next" weekday has two meanings
            @classmethod
            def today(cls):
                return date(2026, 12, 15)

        with mock.patch("chief_of_staff.web.date", Tuesday):
            text = "Dentist next Friday at 3pm"
            answer = self.post("/api/corrections", {"text": text}).json()
            days = [choice["date"] for choice in answer["choices"]]
            self.assertEqual(days, ["2026-12-18", "2026-12-25"])
            self.assertIsNone(answer["remembered"])
            self.assertEqual(self.memory.corrections, [])
            chosen = f"{text} (Friday 2026-12-25)"
            answer = self.post("/api/corrections", {"text": chosen}).json()
            self.assertEqual((answer["day"]["date"], answer["choices"]), ("2026-12-25", []))
            self.assertEqual(self.memory.corrections, [chosen])

    def test_forgetting_one_thing_needs_a_known_item_and_a_new_prep(self):
        self.post("/api/corrections", {"text": "Choir is at 3pm"})
        self.post("/api/prep", {"day": TODAY})
        for item in (None, "", "other", "x" * 61):
            self.assertEqual(self.post("/api/forget", {"item": item}).status_code, 400)
        self.assertEqual(len(self.memory.corrections), 1)
        self.assertEqual(self.post("/api/forget", {"item": "known"}).status_code, 200)
        self.assertEqual(self.memory.corrections, [])
        self.assertEqual(self.post("/api/draft", {"day": TODAY}).status_code, 409)

    def test_graph_is_given_for_one_day_and_a_bad_day_is_refused(self):
        found = self.client.get("/api/graph?day=today").json()
        self.assertEqual([n["label"] for n in found["nodes"]], [f"{TODAY} 15:00:00", "call"])
        self.assertEqual(self.client.get("/api/graph").status_code, 400)
        self.assertEqual(self.client.get("/api/graph?day=someday").status_code, 400)

    def test_person_is_found_and_an_unknown_or_long_name_is_refused(self):
        found = self.client.get("/api/person?name=Call").json()
        self.assertEqual((found["summary"]["name"], found["summary"]["plans"]), ("call", 0))
        self.assertEqual(self.client.get("/api/person?name=Nobody").status_code, 404)
        self.assertEqual(self.client.get("/api/person").status_code, 400)
        self.assertEqual(self.client.get(f"/api/person?name={'x' * 101}").status_code, 400)

    def test_logos_and_favicon_are_served(self):
        for path in ["/favicon.png", "/kip-logo-dark.png", "/kip-logo-light.png"]:
            response = self.client.get(path)
            self.assertEqual((response.status_code, response.headers["content-type"]), (200, "image/png"))
        self.assertIn("img-src 'self'", self.client.get("/").headers["content-security-policy"])

    def test_calendar_file_is_the_day_on_the_page(self):
        self.assertEqual(self.client.get(f"/calendar.ics?day={TODAY}").status_code, 409)
        self.post("/api/prep", {"day": TODAY})
        response = self.client.get(f"/calendar.ics?day={TODAY}")
        self.assertIn("text/calendar", response.headers["content-type"])
        self.assertIn("SUMMARY:Call", response.text)

    def test_draft_is_only_for_the_day_that_was_prepared(self):
        self.memory.corrections.append("x")
        self.post("/api/prep", {"day": TODAY})
        other = (date.today() + timedelta(days=1)).isoformat()
        self.assertEqual(self.post("/api/draft", {"day": other}).status_code, 409)
        self.post("/api/corrections", {"text": "Something changed"})
        self.assertEqual(self.post("/api/draft", {"day": TODAY}).status_code, 409)

    def test_bad_input_is_refused_and_never_reaches_memory(self):
        for path, body in [
            ("/api/prep", {}),
            ("/api/prep", {"day": "someday"}),
            ("/api/prep", {"day": 5}),
            ("/api/prep", {"day": "x" * 1000}),
            ("/api/prep", ["not an object"]),
            ("/api/corrections", {}),
            ("/api/corrections", {"text": " \n "}),
            ("/api/corrections", {"text": ["x"]}),
            ("/api/corrections", {"text": "x" * (real.MAX_CORRECTION + 1)}),
        ]:
            with self.subTest(path=path, body=str(body)[:60]):
                response = self.post(path, body)
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.json()["error"])
        self.assertEqual((self.memory.days, self.memory.corrections), ([], []))
        self.assertEqual(self.post("/api/corrections", {"text": "x" * 9000}).status_code, 413)

    def test_other_websites_cannot_use_the_page(self):
        response = self.client.post(
            "/api/prep", content='{"day":"today"}', headers={"Content-Type": "text/plain"}
        )
        self.assertEqual(response.status_code, 415)
        self.assertEqual(self.client.get("/", headers={"Host": "evil.example"}).status_code, 400)
        self.assertEqual(self.memory.days, [])

    def test_html_stays_text_and_only_our_script_may_run(self):
        self.memory.what = bad = "<img src=x onerror=alert(1)>"
        response = self.post("/api/prep", {"day": "today"})
        self.assertEqual(response.headers["content-type"], "application/json")
        self.assertEqual(response.json()["commitments"][1]["what"], bad)
        policy = self.client.get("/").headers["content-security-policy"]
        self.assertIn("script-src 'self';", policy)
        script = self.client.get("/app.js").text
        for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
            self.assertNotIn(unsafe, script)

    def test_errors_hide_details(self):
        for error, status in [
            (RuntimeError("key sk-secret"), 500),
            (real.CogneeProblem("path sk-secret"), 500),
            (real.MemoryProblem("Memory is empty."), 503),
        ]:
            self.memory.error = error
            response = self.post("/api/prep", {"day": "today"})
            self.assertEqual(response.status_code, status)
            self.assertNotIn("sk-secret", response.text)
        self.assertEqual(response.json(), {"error": "Memory is empty."})

    def test_second_request_is_refused_while_one_is_running(self):
        async def check():
            started, finish = asyncio.Event(), asyncio.Event()

            async def slow(day):
                started.set()
                await finish.wait()
                return real.Prep(day, [], [], 0)

            self.memory.prep = slow
            transport = httpx.ASGITransport(app=create_app(self.memory))
            async with httpx.AsyncClient(transport=transport, base_url=URL) as client:
                first = asyncio.create_task(client.post("/api/prep", json={"day": "today"}))
                await started.wait()
                second = await client.post("/api/prep", json={"day": "today"})
                finish.set()
                return (await first).status_code, second.status_code

        self.assertEqual(asyncio.run(check()), (200, 409))


class DraftTest(unittest.TestCase):
    def overlaps(self, start, end, to="Kim"):
        call = Commitment("Call with Kim", "event", time(15), time(16), "")
        choir = Commitment("Choir", "event", time(15), None, "")
        dinner = Commitment("Dinner", "event", time(18), time(19), "")
        listed = [call, choir, dinner]
        prep = real.Prep(date.today(), listed, clashes(listed), 0)
        draft = real.FoundDraft(to=to, message="", new_start=start, new_end=end)
        return real.suggested_overlaps(draft, prep)

    def test_suggested_time_is_checked_against_the_rest_of_the_day(self):
        self.assertEqual(self.overlaps("16:30", "17:30"), [])
        self.assertEqual(self.overlaps("18:30", "19:30"), ["Dinner"])
        self.assertEqual(self.overlaps("14:30", "15:30"), ["Choir"])
        self.assertEqual(self.overlaps("", ""), [])
        self.assertEqual(self.overlaps("later", ""), [])


if __name__ == "__main__":
    unittest.main()
