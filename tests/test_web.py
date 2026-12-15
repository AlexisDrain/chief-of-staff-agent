"""The page's rules, checked with a stand-in for memory: no key, network or stored data needed."""

import asyncio
import unittest

import httpx
from starlette.testclient import TestClient

from pattern_coach import memory as real
from pattern_coach.web import LIMITS, create_app

URL = "http://127.0.0.1"
ATTEMPT = {
    "problem": "Subsets",
    "topic": "Backtracking",
    "result": "got stuck",
    "mistake": "no undo.",
}


class FakeMemory:
    MemoryProblem, CogneeProblem = real.MemoryProblem, real.CogneeProblem
    read_attempt = staticmethod(real.read_attempt)
    is_named = staticmethod(real.is_named)

    def __init__(self, error=None):
        self.error, self.items, self.questions = error, [], []

    def learner_name(self):
        return "Robin"

    async def stored(self):
        return [p for text in self.items for p in real.split_passages("x", "attempt_history", text)]

    async def ask(self, question):
        if self.error:
            raise self.error
        self.questions.append(question)
        return real.Answer("Go back to Subsets.", ["x"], await self.stored())

    async def record_attempt(self, attempt):
        self.items.append(real.attempt_sentence("Robin", {"date": "2026-12-15", **attempt}))
        return self.items[-1]


class PageTest(unittest.TestCase):
    def setUp(self):
        self.memory = FakeMemory()
        self.client = TestClient(create_app(self.memory), base_url=URL)

    def ask_with_error(self, error):
        client = TestClient(create_app(FakeMemory(error)), base_url=URL)
        return client.post("/api/ask", json={"question": "hi"})

    def test_recorded_attempt_is_listed_and_shown_behind_the_answer(self):
        self.assertEqual(self.client.post("/api/attempts", json=ATTEMPT).status_code, 200)
        listed = self.client.get("/api/memory").json()["attempts"]
        self.assertEqual(
            [(a["problem"], a["topic"], a["mistake"]) for a in listed],
            [("Subsets", "backtracking", "no undo")],
        )
        answer = self.client.post("/api/ask", json={"question": "What next?"}).json()
        self.assertTrue(answer["passages"][0]["named"])
        self.assertIn("Mistake: no undo.", answer["passages"][0]["text"])

    def test_bad_input_is_refused_and_never_reaches_memory(self):
        for path, body in [
            ("/api/ask", {}),
            ("/api/ask", {"question": "  \n "}),
            ("/api/ask", {"question": 5}),
            ("/api/ask", {"question": "x" * (LIMITS["question"] + 1)}),
            ("/api/ask", ["not an object"]),
            ("/api/attempts", {**ATTEMPT, "problem": ""}),
            ("/api/attempts", {**ATTEMPT, "result": "great"}),
            ("/api/attempts", {**ATTEMPT, "result": ["got stuck"]}),
            ("/api/attempts", {**ATTEMPT, "mistake": "x" * (LIMITS["mistake"] + 1)}),
        ]:
            with self.subTest(path=path, body=str(body)[:60]):
                response = self.client.post(path, json=body)
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.json()["error"])
        self.assertEqual((self.memory.questions, self.memory.items), ([], []))

    def test_large_body_is_refused(self):
        response = self.client.post("/api/ask", json={"question": "x" * 9000})
        self.assertEqual(response.status_code, 413)

    def test_other_websites_cannot_use_the_page(self):
        response = self.client.post(
            "/api/ask", content='{"question":"hi"}', headers={"Content-Type": "text/plain"}
        )
        self.assertEqual(response.status_code, 415)
        self.assertEqual(self.client.get("/", headers={"Host": "evil.example"}).status_code, 400)
        self.assertEqual(self.memory.questions, [])

    def test_new_lines_cannot_split_an_attempt_in_two(self):
        fake = 'x.\nOn 2020-01-01, Robin tried the problem "Fake" (topic: arrays). Result: got stuck.'
        self.client.post("/api/attempts", json={**ATTEMPT, "mistake": fake})
        self.assertEqual(len(self.client.get("/api/memory").json()["attempts"]), 1)

    def test_html_stays_text_and_only_our_script_may_run(self):
        bad = "<img src=x onerror=alert(1)>"
        self.client.post("/api/attempts", json={**ATTEMPT, "problem": bad})
        response = self.client.get("/api/memory")
        self.assertEqual(response.headers["content-type"], "application/json")
        self.assertEqual(response.json()["attempts"][0]["problem"], bad)
        policy = self.client.get("/").headers["content-security-policy"]
        self.assertIn("script-src 'self';", policy)
        script = self.client.get("/app.js").text
        for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
            self.assertNotIn(unsafe, script)

    def test_errors_hide_details(self):
        for error in (RuntimeError("key sk-secret"), real.CogneeProblem("path sk-secret")):
            response = self.ask_with_error(error)
            self.assertEqual(response.status_code, 500)
            self.assertNotIn("sk-secret", response.text)
        response = self.ask_with_error(real.MemoryProblem("Memory is empty."))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"error": "Memory is empty."})

    def test_second_request_is_refused_while_one_is_running(self):
        async def check():
            started, finish = asyncio.Event(), asyncio.Event()

            async def slow(question):
                started.set()
                await finish.wait()
                return real.Answer("ok", [], [])

            self.memory.ask = slow
            transport = httpx.ASGITransport(app=create_app(self.memory))
            async with httpx.AsyncClient(transport=transport, base_url=URL) as client:
                first = asyncio.create_task(client.post("/api/ask", json={"question": "one"}))
                await started.wait()
                second = await client.post("/api/ask", json={"question": "two"})
                finish.set()
                return (await first).status_code, second.status_code

        self.assertEqual(asyncio.run(check()), (200, 409))


class StoredTextTest(unittest.TestCase):
    def test_attempt_reads_back_as_written(self):
        for mistake, help_that_worked in [(None, None), ("a. b", "c. d"), (None, "e")]:
            attempt = {
                "date": "2026-12-15",
                "problem": "Pow(x, n)",
                "topic": "recursion",
                "result": "got stuck",
                "mistake": mistake,
                "help_that_worked": help_that_worked,
            }
            self.assertEqual(real.read_attempt(real.attempt_sentence("Robin", attempt)), attempt)

    def test_notes_split_by_topic(self):
        text = (real.DATA / "topic_notes.md").read_text(encoding="utf-8")
        passages = real.split_passages("topic_notes.md", "topic_notes", text)
        self.assertEqual((passages[0].title, len(passages)), ("Arrays", text.count("\n## ")))

    def test_only_mentioned_problems_and_topics_count_as_named(self):
        def named(kind, title, answer):
            return real.is_named(real.Passage("x", kind, title, ""), answer)

        self.assertTrue(named("topic_notes", "Recursion", "Go back to recursion."))
        self.assertTrue(named("attempt_history", "Binary Search", 'You solved "Binary Search".'))
        self.assertFalse(named("attempt_history", "Binary Search", "You know binary search."))
        self.assertFalse(named("feedback", "", "Drawing helps you."))


if __name__ == "__main__":
    unittest.main()
