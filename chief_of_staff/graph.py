"""The part of Cognee's graph that is about one day. Ordinary code, no model and no Cognee import."""

from datetime import date

MAX_NODES = 40  # more can't be read on one page
# Names Cognee gives the user: "me" from the sources, often "user" from notes added on the page.
YOU = {"me", "i", "myself", "user", "the user"}


def day_graph(graph: dict, day: date) -> dict:
    """The times on one day, what Cognee linked to them, and what those things are linked to.

    graph is what Cognee stores: {"nodes": [{id, label, type, properties}], "edges": [{source,
    target, label}]}. Each node returned gets a column: time, plan (linked to a time) or detail.
    """
    nodes = {n["id"]: n for n in graph["nodes"] if n["type"] in ("Entity", "Timestamp")}
    edges = [e for e in graph["edges"] if e["source"] in nodes and e["target"] in nodes]
    nodes, edges = _one_you(nodes, edges)
    times = {i for i, n in nodes.items() if n["type"] == "Timestamp" and _is_on(n["label"], day)}

    def beside(some: set[str]) -> set[str]:
        """The entities one link away."""
        found = {e["target"] for e in edges if e["source"] in some}
        found |= {e["source"] for e in edges if e["target"] in some}
        return {i for i in found - some if nodes[i]["type"] == "Entity"}

    plans = beside(times)
    details = beside(plans) - plans
    columns = [("time", times), ("plan", plans), ("detail", details)]
    order = sorted(
        ((name, i) for name, ids in columns for i in ids),
        key=lambda pair: ("time plan detail".index(pair[0]), nodes[pair[1]]["label"]),
    )[:MAX_NODES]
    kept = {i for _, i in order}
    return {
        "nodes": [
            {
                "id": i,
                "label": nodes[i]["label"],
                "column": name,
                "domains": _domains(nodes[i]),
            }
            for name, i in order
        ],
        # A link between two details says nothing about this day.
        "edges": [
            {"source": e["source"], "target": e["target"], "label": e["label"].replace("_", " ")}
            for e in edges
            if {e["source"], e["target"]} <= kept and {e["source"], e["target"]} & (times | plans)
        ],
    }


def _one_you(nodes: dict, edges: list) -> tuple[dict, list]:
    """The user as one node named You, however Cognee named them. Only exact names count."""
    you = sorted(
        i for i, n in nodes.items() if n["type"] == "Entity" and n["label"].strip().lower() in YOU
    )
    if not you:
        return nodes, edges
    sets = list(dict.fromkeys(name for i in you for name in _domains(nodes[i])))
    keep = you[0]
    nodes = {i: n for i, n in nodes.items() if i not in you[1:]}
    nodes[keep] = {**nodes[keep], "label": "You", "properties": {"belongs_to_set": sets}}
    moved, seen = [], set()
    for e in edges:
        source, target = (keep if i in you else i for i in (e["source"], e["target"]))
        if source != target and (source, target, e["label"]) not in seen:
            seen.add((source, target, e["label"]))
            moved.append({**e, "source": source, "target": target})
    return nodes, moved


def _is_on(label: str, day: date) -> bool:
    """Cognee names a time "2026-12-17 15:00:00", or "start/end" when it has an end."""
    return label.startswith(day.isoformat())


def _domains(node: dict) -> list[str]:
    """The parts of life the sources of this node belong to."""
    sets = node["properties"].get("belongs_to_set") or []
    return [str(name) for name in sets] if isinstance(sets, list) else []
