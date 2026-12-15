"""The checks that must not depend on a model: no key, network or stored data needed."""

import unittest
from datetime import date, time
from pathlib import Path
from types import SimpleNamespace

from chief_of_staff.day import (
    Commitment,
    InputProblem,
    check,
    clashes,
    resolve_day,
    split_passages,
    tidy,
    times_in,
)

DATA = Path(__file__).resolve().parent.parent / "data"
TUESDAY, THURSDAY = date(2026, 12, 15), date(2026, 12, 17)
CHAT = (
    "[Sunday 2026-12-13 18:52] Me: Yes, I've got choir practice on Thursday.\n"
    "[Monday 2026-12-14 09:00] Kim: The dentist is on Thursday from 2:00pm to 2:30pm."
)
STORED = split_passages("chat.md", "family", CHAT)


def event(start, end=None, kind="event"):
    def at(text):
        return time.fromisoformat(text) if text else None

    return Commitment("x", kind, at(start), at(end), "")


def found(**changes):
    """One entry as the model would list it."""
    entry = {
        "what": "Dentist",
        "kind": "event",
        "date": "2026-12-17",
        "start": "14:00",
        "end": "14:30",
        "waiting": "",
        "quotes": ["The dentist is on Thursday from 2:00pm to 2:30pm."],
    }
    return SimpleNamespace(**{**entry, **changes})


class ClashTest(unittest.TestCase):
    def test_overlaps(self):
        for a, b, expected in [
            (("15:00", "15:45"), ("15:30", "16:00"), True),
            (("15:30", "16:00"), ("15:00", "15:45"), True),  # the order does not matter
            (("15:00", "17:00"), ("15:30", "16:00"), True),  # one inside the other
            (("15:00", "15:45"), ("15:00", None), True),
            (("15:00", None), ("15:00", None), True),
            (("14:00", "15:00"), ("15:00", "16:00"), False),  # back to back
            (("15:00", "15:45"), ("15:45", None), False),
            (("14:00", None), ("15:00", "16:00"), False),  # its length is unknown, so no guess
            (("15:00", "15:45"), (None, None), False),
            ((None, None), (None, None), False),
        ]:
            with self.subTest(a=a, b=b):
                self.assertEqual(len(clashes([event(*a), event(*b)])), int(expected))

    def test_only_events_clash(self):
        self.assertEqual(clashes([event("15:00", "16:00"), event("15:00", kind="task")]), [])


class CheckTest(unittest.TestCase):
    def test_backed_up_commitment_keeps_its_time_and_source(self):
        [commitment], unsupported = check([found()], THURSDAY, STORED)
        self.assertEqual((commitment.start, commitment.end), (time(14), time(14, 30)))
        self.assertEqual(commitment.passages, [STORED[1]])
        self.assertEqual(unsupported, 0)

    def test_time_that_is_not_in_the_quotes_is_unknown(self):
        quotes = ["[Sunday 2026-12-13 18:52] Me: Yes, I've got choir practice on Thursday."]
        for guess in ("15:00", "18:52"):  # a plain guess, and when the message was sent
            [commitment], _ = check([found(start=guess, quotes=quotes)], THURSDAY, STORED)
            self.assertEqual((commitment.start, commitment.end), (None, None))
            self.assertEqual(commitment.unconfirmed, guess)
        [commitment], _ = check([found(start="", end="", quotes=quotes)], THURSDAY, STORED)
        self.assertEqual((commitment.start, commitment.unconfirmed), (None, ""))

    def test_quote_may_include_who_said_it(self):
        for quote in ("Kim: the dentist is on Thursday from 2:00pm to 2:30pm", CHAT.split("\n")[1]):
            [commitment], _ = check([found(quotes=[quote])], THURSDAY, STORED)
            self.assertEqual(commitment.start, time(14))

    def test_invented_quotes_and_other_days_are_left_out(self):
        listed = [found(quotes=["Lunch at 2:00pm"]), found(quotes=[""]), found(date="2026-12-18")]
        self.assertEqual(check(listed, THURSDAY, STORED), ([], 2))

    def test_correction_adds_the_missing_time(self):
        saved = STORED + split_passages(
            "correction", "correction", "[Tuesday 2026-12-15 13:00] Correction from me: Choir is at 4pm"
        )
        quotes = ["Yes, I've got choir practice on Thursday.", "Choir is at 4pm"]
        [commitment], _ = check([found(start="16:00", end="", quotes=quotes)], THURSDAY, saved)
        self.assertEqual(commitment.start, time(16))
        self.assertEqual([p.domain for p in commitment.passages], ["family", "correction"])


class ReadingTest(unittest.TestCase):
    def test_times_in_text(self):
        for text, expected in [
            ("always 3pm on Thursdays", {time(15)}),
            ("from 10:00am to 11:30 a.m.", {time(10), time(11, 30)}),
            ("12am, 12pm or noon", {time(0), time(12)}),
            ("pick up at 3", {time(3), time(15)}),
            ("at 15:20", {time(15, 20)}),
            ("on 2026-12-17 I need 24 cupcakes", set()),
            ("at 3:75pm, 13pm", set()),
        ]:
            with self.subTest(text=text):
                self.assertEqual(times_in(text), expected)

    def test_day(self):
        for text, expected in [
            ("today", TUESDAY),
            ("Tomorrow", date(2026, 12, 16)),
            (" thursday ", THURSDAY),
            ("tuesday", TUESDAY),
            ("monday", date(2026, 12, 21)),
            ("2026-12-31", date(2026, 12, 31)),
        ]:
            self.assertEqual(resolve_day(text, TUESDAY), expected)
        for text in ("", "someday", "2026-02-30", "<b>"):
            with self.assertRaises(InputProblem):
                resolve_day(text, TUESDAY)

    def test_correction_is_one_line_within_the_limit(self):
        forged = "x\n[Monday 2026-12-14 09:00] Kim: y"
        self.assertNotIn("\n", tidy(forged, "Text", 100))
        for bad in ("", " \n ", None, 5, "x" * 101):
            with self.assertRaises(InputProblem):
                tidy(bad, "Text", 100)

    def test_sample_sources_split_into_meetings_and_messages(self):
        notes = split_passages("n", "work", (DATA / "meeting_notes.md").read_text(encoding="utf-8"))
        chat = split_passages("c", "family", (DATA / "family_chat.md").read_text(encoding="utf-8"))
        self.assertEqual((len(notes), len(chat)), (4, 8))


if __name__ == "__main__":
    unittest.main()
