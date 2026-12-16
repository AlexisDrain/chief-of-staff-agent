"""The checks that must not depend on a model: no key, network or stored data needed."""

import unittest
from datetime import date, time
from pathlib import Path
from types import SimpleNamespace

from chief_of_staff.day import (
    Commitment,
    InputProblem,
    Passage,
    busy_at_deadline,
    check,
    clashes,
    day_choices,
    find_day,
    mentions,
    resolve_day,
    split_passages,
    tidy,
    tight,
    times_in,
    with_date,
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
        "domain": "work",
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
        [commitment], unsupported = check([found()], THURSDAY, STORED, ["family"])
        self.assertEqual((commitment.start, commitment.end), (time(14), time(14, 30)))
        self.assertEqual(commitment.passages, [STORED[1]])
        self.assertEqual(unsupported, 0)

    def test_time_that_is_not_in_the_quotes_is_unknown(self):
        quotes = ["[Sunday 2026-12-13 18:52] Me: Yes, I've got choir practice on Thursday."]
        for guess in ("15:00", "18:52"):  # a plain guess, and when the message was sent
            [commitment], _ = check([found(start=guess, quotes=quotes)], THURSDAY, STORED, ["family"])
            self.assertEqual((commitment.start, commitment.end), (None, None))
            self.assertEqual(commitment.unconfirmed, guess)
        [commitment], _ = check([found(start="", end="", quotes=quotes)], THURSDAY, STORED, ["family"])
        self.assertEqual((commitment.start, commitment.unconfirmed), (None, ""))

    def test_quote_may_include_who_said_it(self):
        for quote in ("Kim: the dentist is on Thursday from 2:00pm to 2:30pm", CHAT.split("\n")[1]):
            [commitment], _ = check([found(quotes=[quote])], THURSDAY, STORED, ["family"])
            self.assertEqual(commitment.start, time(14))

    def test_invented_quotes_and_other_days_are_left_out(self):
        listed = [found(quotes=["Lunch at 2:00pm"]), found(quotes=[""]), found(date="2026-12-18")]
        self.assertEqual(check(listed, THURSDAY, STORED, ["family"]), ([], 2))

    def test_correction_adds_the_missing_time(self):
        saved = STORED + split_passages(
            "correction", "correction", "[Tuesday 2026-12-15 13:00] Correction from me: Choir is at 4pm"
        )
        quotes = ["Yes, I've got choir practice on Thursday.", "Choir is at 4pm"]
        [commitment], _ = check([found(start="16:00", end="", quotes=quotes)], THURSDAY, saved, ["family"])
        self.assertEqual(commitment.start, time(16))
        self.assertEqual([p.domain for p in commitment.passages], ["family", "correction"])


    def test_source_decides_the_domain_and_the_model_only_fills_a_gap(self):
        [commitment], _ = check([found()], THURSDAY, STORED, ["work", "family"])
        self.assertEqual(commitment.domain, "family")
        told = split_passages("told", "correction", "[Tuesday 2026-12-15 13:00] Me: Gym at 2:00pm")
        for choice, expected in [("work", "work"), ("<b>", "other"), ("", "other")]:
            listed = [found(domain=choice, quotes=["Gym at 2:00pm"])]
            [commitment], _ = check(listed, THURSDAY, told, ["work", "family"])
            self.assertEqual(commitment.domain, expected)

    def test_domain_stored_with_a_note_beats_the_models_guess_but_not_a_source(self):
        told = split_passages("told", "correction", "[Tuesday 2026-12-15 13:00] Me: Gym at 2:00pm")
        told[0].about = "family"
        listed = [found(domain="work", quotes=["Gym at 2:00pm"])]
        [commitment], _ = check(listed, THURSDAY, told, ["work", "family"])
        self.assertEqual(commitment.domain, "family")
        both = [found(domain="work", quotes=["Gym at 2:00pm", found().quotes[0]])]
        stored = told + [p for p in STORED if p.domain != "family"] + [
            Passage("notes.md", "work", "Dentist", found().quotes[0])
        ]
        [commitment], _ = check(both, THURSDAY, stored, ["work", "family"])
        self.assertEqual(commitment.domain, "work")  # the source passage wins


class ReadingTest(unittest.TestCase):
    def test_sentences_are_listed_under_the_days_they_name(self):
        text = "Call on 2026-12-17 at 3pm. Bring notes.\nDeck by 2026-12-16 or 2026-12-17.\nGym every Monday."
        dated, weekly = mentions(split_passages("n", "work", text, "Added"))
        self.assertEqual([len(dated["2026-12-17"]), len(dated["2026-12-16"])], [2, 1])
        self.assertEqual(dated["2026-12-17"][0].text, "Call on 2026-12-17 at 3pm. Bring notes.")
        self.assertEqual((len(dated), [p.text for p in weekly[0]]), (2, ["Gym every Monday."]))

    def test_sentence_from_another_app_is_kept_whole(self):
        text = "Dentist on Friday 2026-12-18 at 4:30pm.\nBring the form."
        [passage] = split_passages("another app", "correction", text, "Added Tuesday")
        self.assertEqual((passage.title, passage.text), ("Added Tuesday", text))
        self.assertEqual(split_passages("another app", "correction", " \n", "Added Tuesday"), [])

    def test_day_in_a_sentence_is_kept_as_a_date(self):
        for text, day, dated in [
            ("Pick up my child at 10 pm tomorrow", date(2026, 12, 16), True),
            ("Dinner tonight at 8pm", TUESDAY, True),
            ("Dentist on Friday at 4pm", date(2026, 12, 18), True),
            ("Dentist on 2026-12-31 at 4pm", date(2026, 12, 31), False),
            ("School pickup is always 3pm on Thursdays", THURSDAY, False),
            ("Gym every Thursday", THURSDAY, False),
            ("Dentist next Friday", None, False),
            ("Dentist next Monday at 3pm", date(2026, 12, 21), True),
            ("Dentist last Monday", None, False),
            ("Dentist Monday", date(2026, 12, 21), True),
            ("Dentist next Friday (Friday 2026-12-25)", date(2026, 12, 25), False),
            ("Buy milk", None, False),
            ("Dentist on 2026-02-31", None, False),
        ]:
            with self.subTest(text=text):
                self.assertEqual(find_day(text, TUESDAY)[0], day)
                expected = f"{text} ({day:%A} {day})" if dated else text
                self.assertEqual(with_date(text, TUESDAY), expected)

    def test_next_weekday_asks_only_when_people_mean_different_days(self):
        friday = [date(2026, 12, 18), date(2026, 12, 25)]
        for text, today, choices in [
            ("Dentist next Friday", TUESDAY, friday),
            ("Dentist next Sunday", TUESDAY, [date(2026, 12, 20), date(2026, 12, 27)]),
            ("Dentist next Monday", TUESDAY, []),  # both readings give 2026-12-21
            ("Dentist next Tuesday", TUESDAY, []),  # a week from today either way
            ("Dentist next Friday (Friday 2026-12-25)", TUESDAY, []),
            ("Dentist next Friday tomorrow", TUESDAY, []),
            ("Dentist last Friday", TUESDAY, []),
            ("Dentist Friday", TUESDAY, []),
            ("Dentist next Friday", date(2026, 12, 19), []),  # Saturday: Friday 2026-12-25
        ]:
            with self.subTest(text=text, today=today):
                self.assertEqual(day_choices(text, today), choices)
                if not choices and "next" in text and "(" not in text and "last" not in text:
                    self.assertIsNotNone(find_day(text, today)[0])

    def test_times_in_text(self):
        for text, expected in [
            ("always 3pm on Thursdays", {time(15)}),
            ("from 10:00am to 11:30 a.m.", {time(10), time(11, 30)}),
            ("12am, 12pm or noon", {time(0), time(12)}),
            ("pick up at 3", {time(3), time(15)}),
            ("by 2026-12-17 at 10 pm", {time(22)}),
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


class DeadlineTest(unittest.TestCase):
    def at(self, what, start, end=None, kind="event"):
        return Commitment(what, kind, start, end, "")

    def test_deadline_during_an_event_is_a_heads_up_not_a_clash(self):
        reply = self.at("Reply to Priya", time(17), kind="task")
        for event, expected in [
            (self.at("Interview", time(17)), True),  # at its start, end unknown
            (self.at("Interview", time(16, 30), time(17, 30)), True),  # inside
            (self.at("Interview", time(16), time(17)), False),  # it ends as the reply is due
            (self.at("Interview", time(16)), False),  # no end known: we don't guess one
            (self.at("Interview", time(17, 30)), False),  # after
        ]:
            with self.subTest(event=(event.start, event.end)):
                found = busy_at_deadline([reply, event])
                self.assertEqual(found, [(reply, event)] if expected else [])
                self.assertEqual(clashes([reply, event]), [])

    def test_deadline_without_a_time_and_two_events_are_unchanged(self):
        call, pickup = self.at("Call", time(15), time(16)), self.at("Pickup", time(15))
        self.assertEqual(busy_at_deadline([self.at("Deck", None, kind="task"), call]), [])
        self.assertEqual(busy_at_deadline([call, pickup]), [])
        self.assertEqual(clashes([call, pickup]), [(call, pickup)])


class ShortGapTest(unittest.TestCase):
    def at(self, what, start, end=None, kind="event"):
        return Commitment(what, kind, start, end, "")

    def test_close_events_are_named_with_the_minutes_between_them(self):
        call = self.at("Call", time(14), time(14, 50))
        pickup = self.at("Pickup", time(15))
        found = [(a.what, b.what, m) for a, b, m in tight([pickup, call])]
        self.assertEqual(found, [("Call", "Pickup", 10)])
        # Without a known end, the start counts: the gap can only be smaller.
        self.assertEqual(len(tight([self.at("Pickup", time(14, 50)), self.at("Call", time(15))])), 1)

    def test_clashes_tasks_and_unknown_times_are_not_short_gaps(self):
        call = self.at("Call", time(15), time(15, 45))
        self.assertEqual(tight([call, self.at("Pickup", time(15))]), [])
        self.assertEqual(tight([call, self.at("Send deck", time(15, 50), kind="task")]), [])
        self.assertEqual(tight([call, self.at("Choir", None), self.at("Train", time(16, 15))]), [])


if __name__ == "__main__":
    unittest.main()
