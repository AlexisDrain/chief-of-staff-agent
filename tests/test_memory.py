"""How added notes are stored and read back, with Cognee replaced: no key, network or data needed."""

import asyncio
import json
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest import mock

from chief_of_staff import memory


def item(node_set, label="told directly"):
    names = None if node_set is None else json.dumps(node_set)
    return SimpleNamespace(id=label, node_set=names, label=label, created_at=datetime(2026, 12, 15))


class AddTest(unittest.TestCase):
    def test_note_is_saved_with_the_domain_chosen_once(self):
        saved = mock.AsyncMock()
        classify = mock.AsyncMock(return_value="family")
        with mock.patch.object(memory, "_remember", saved), mock.patch.object(memory, "_classify", classify):
            text, domain = asyncio.run(memory.correct("Dentist for Mia 2026-12-18 at 12:30"))
        self.assertEqual((text, domain), ("Dentist for Mia 2026-12-18 at 12:30", "family"))
        self.assertEqual(saved.call_args.args[1:], ("told directly", "correction", "family"))

    def test_classifier_falls_back_to_other(self):
        for answer in [RuntimeError("no network"), memory.FoundDomain(domain="hobby")]:
            ask = mock.AsyncMock(side_effect=[answer])
            with self.subTest(answer=answer), mock.patch.object(
                memory.LLMGateway, "acreate_structured_output", ask
            ):
                self.assertEqual(asyncio.run(memory._classify("Learn to juggle")), "other")
        ask = mock.AsyncMock(return_value=memory.FoundDomain(domain=" Work "))
        with mock.patch.object(memory.LLMGateway, "acreate_structured_output", ask):
            self.assertEqual(asyncio.run(memory._classify("Deck for the board")), "work")


class StoredTest(unittest.TestCase):
    def test_domain_and_what_it_is_about(self):
        for node_set, domain, about in [
            (["work"], "work", ""),  # a source
            (["correction"], "correction", ""),  # added before domains were stored
            (["correction", "family"], "correction", "family"),
            (["family", "correction"], "correction", "family"),  # order is not relied on
            (None, "correction", ""),  # saved by another app, such as Cognee's MCP server
        ]:
            with self.subTest(node_set=node_set):
                self.assertEqual((memory._domain(item(node_set)), memory._about(item(node_set))), (domain, about))

    def test_forget_removes_every_added_item_and_keeps_the_sources(self):
        items = [item(["work"], "notes"), item(["correction", "family"], "a"), item(["correction"], "b"), item(None, "c")]
        forget = mock.AsyncMock()
        with mock.patch.object(memory, "_items", mock.AsyncMock(return_value=items)), mock.patch.object(
            memory.cognee, "forget", forget
        ):
            self.assertEqual(asyncio.run(memory.forget_corrections()), 3)
        self.assertEqual([c.kwargs["data_id"] for c in forget.call_args_list], ["a", "b", "c"])


if __name__ == "__main__":
    unittest.main()
