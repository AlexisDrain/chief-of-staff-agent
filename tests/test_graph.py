"""Picking one day out of Cognee's graph: no key, network or stored data needed."""

import unittest
from datetime import date

from chief_of_staff.graph import MAX_NODES, day_graph

THURSDAY = date(2026, 12, 17)


def node(name, kind="Entity", sets=("work",)):
    return {"id": name, "label": name, "type": kind, "properties": {"belongs_to_set": list(sets)}}


def edge(source, label, target):
    return {"source": source, "label": label, "target": target}


class DayGraphTest(unittest.TestCase):
    def setUp(self):
        self.call, self.other = "2026-12-17 15:00:00/2026-12-17 15:45:00", "2026-12-18 12:30:00"
        self.graph = {
            "nodes": [
                node(self.call, "Timestamp"),
                node(self.other, "Timestamp"),
                node("video call"),
                node("kim", sets=("work", "family")),
                node("lunch"),
                node("bakery"),
                node("a whole note", "DocumentChunk"),
            ],
            "edges": [
                edge("video call", "scheduled_during", self.call),
                edge("video call", "attended_by", "kim"),
                edge("kim", "works_at", "bakery"),
                edge("lunch", "scheduled_at", self.other),
                edge("a whole note", "contains", "video call"),
            ],
        }

    def test_only_what_is_linked_to_the_day_is_kept(self):
        found = day_graph(self.graph, THURSDAY)
        columns = [(n["label"], n["column"]) for n in found["nodes"]]
        self.assertEqual(columns, [(self.call, "time"), ("video call", "plan"), ("kim", "detail")])
        self.assertEqual([e["label"] for e in found["edges"]], ["scheduled during", "attended by"])
        self.assertEqual(found["nodes"][2]["domains"], ["work", "family"])

    def test_a_day_without_times_is_empty_and_a_full_one_is_cut(self):
        self.assertEqual(day_graph(self.graph, date(2026, 12, 20)), {"nodes": [], "edges": []})
        for i in range(60):
            self.graph["nodes"].append(node(f"plan {i}"))
            self.graph["edges"].append(edge(f"plan {i}", "scheduled_during", self.call))
        found = day_graph(self.graph, THURSDAY)
        kept = {n["id"] for n in found["nodes"]}
        self.assertEqual(len(kept), MAX_NODES)
        self.assertTrue(all({e["source"], e["target"]} <= kept for e in found["edges"]))


if __name__ == "__main__":
    unittest.main()
