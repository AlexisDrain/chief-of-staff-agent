"""Pattern Coach's memory, kept in Cognee.

Everything the coach knows is stored here and read back when a question is asked.
Nothing in this file knows an answer: it only says how to save and how to recall.
"""

import json
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
STORE = ROOT / ".memory"  # ignored by git; delete it to start with an empty memory
DATASET = "pattern_coach"

# Cognee reads these when it is imported, so they are set first. A fixed folder is what
# lets a new process find what an earlier one learned.
os.environ.setdefault("SYSTEM_ROOT_DIRECTORY", str(STORE / "system"))
os.environ.setdefault("DATA_ROOT_DIRECTORY", str(STORE / "data"))
os.environ.setdefault("CACHE_ROOT_DIRECTORY", str(STORE / "cache"))
os.environ.setdefault("COGNEE_LOGS_DIR", str(STORE / "logs"))
os.environ.setdefault("TELEMETRY_DISABLED", "1")
os.environ.setdefault("LOG_LEVEL", "ERROR")
# Feedback is recorded on purpose with the record command. Cognee's automatic detection adds a
# model call per question, in a format that some providers reject.
os.environ.setdefault("AUTO_FEEDBACK", "false")

import cognee  # noqa: E402  (also loads .env)
from cognee import SearchType  # noqa: E402
from cognee.infrastructure.databases.exceptions import DatabaseNotCreatedError  # noqa: E402
from cognee.tasks.ingestion.data_item import DataItem  # noqa: E402

COACH_PROMPT = """You are a coding-practice coach who remembers this learner.
Answer only from the context you are given; if it does not cover the question, say so.
Back up advice with the learner's own attempts, by problem title, and with how topics
build on each other. Name the attempts instead of counting them. Speak to the learner as "you". Use at most six short sentences."""


class MemoryProblem(Exception):
    """Something the person running the command can fix. The message says how."""


@dataclass
class Answer:
    text: str
    sources: list[str]


def check_settings() -> None:
    """Stop early, with a clear message, when the model settings are missing."""
    provider = os.environ.get("LLM_PROVIDER", "openai").lower()
    if not os.environ.get("LLM_API_KEY"):
        raise MemoryProblem(
            "No model key found. Create a file named .env in the project folder with "
            "LLM_PROVIDER and LLM_API_KEY, then run this again."
        )
    if provider != "openai" and not os.environ.get("EMBEDDING_PROVIDER"):
        raise MemoryProblem(
            f"LLM_PROVIDER is {provider}, so Cognee also needs to know how to make embeddings. "
            "Add EMBEDDING_PROVIDER to .env (fastembed runs on this computer and needs no key)."
        )


def attempt_sentence(learner: str, attempt: dict) -> str:
    """One attempt as plain text, so Cognee can pull out the links between its parts."""
    text = (
        f"On {attempt['date']}, {learner} tried the problem \"{attempt['problem']}\" "
        f"(topic: {attempt['topic']}). Result: {attempt['result']}."
    )
    if attempt.get("mistake"):
        text += f" Mistake: {attempt['mistake']}."
    if attempt.get("help_that_worked"):
        text += f" Help that worked: {attempt['help_that_worked']}."
    return text


def learner_name() -> str:
    return json.loads((DATA / "attempts.json").read_text(encoding="utf-8"))["learner"]


async def load() -> list[str]:
    """Remember both starting sources. Running it twice does not store them twice."""
    history = json.loads((DATA / "attempts.json").read_text(encoding="utf-8"))
    attempts = [attempt_sentence(history["learner"], a) for a in history["attempts"]]
    sources = {
        "topic_notes.md": ("topic_notes", (DATA / "topic_notes.md").read_text(encoding="utf-8")),
        "attempts.json": (
            "attempt_history",
            f"Attempt history of the learner {history['learner']}\n\n" + "\n".join(attempts),
        ),
    }
    for label, (node_set, text) in sources.items():
        await _remember(text, label, node_set)
    return list(sources)


async def record_attempt(attempt: dict) -> str:
    """Remember one new attempt."""
    attempt = {"date": date.today().isoformat(), **attempt}
    text = attempt_sentence(learner_name(), attempt)
    await _remember(text, f"recorded attempt: {attempt['problem']}", "attempt_history")
    return text


async def record_feedback(feedback: str) -> str:
    """Remember what the learner says about the help they got."""
    text = f"On {date.today().isoformat()}, {learner_name()} gave this feedback: {feedback}"
    await _remember(text, "learner feedback", "feedback")
    return text


async def ask(question: str) -> Answer:
    """Recall from Cognee, with the sources that went into the answer."""
    labels = await _labels()
    if not labels:
        raise MemoryProblem("Memory is empty. Run the load command first.")
    results = await cognee.recall(
        question,
        query_type=SearchType.HYBRID_COMPLETION,
        datasets=[DATASET],
        system_prompt=COACH_PROMPT,
        include_references=True,
        # A session of its own, so the answer comes from stored memory, not from earlier chats.
        session_id=f"ask-{uuid4()}",
    )
    if not results:
        raise MemoryProblem("Memory returned nothing for that question.")
    first = results[0]
    if first.source == "system":  # Cognee reporting on itself, for example a failed build
        raise MemoryProblem(first.text)

    evidence = first.metadata.get("evidence", [])
    sources = [labels.get(e.get("data_id"), e.get("document_name")) for e in evidence]
    return Answer(
        text=first.text.split("\nEvidence:")[0].strip(),
        sources=sorted({s for s in sources if s}),
    )


async def _remember(text: str, label: str, node_set: str) -> None:
    await cognee.remember(
        DataItem(data=text, label=label, literal_text=True),
        dataset_name=DATASET,
        node_set=[node_set],
        self_improvement=False,
    )


async def _labels() -> dict[str, str]:
    """Which stored item is which source: Cognee's item id to our label."""
    try:
        datasets = await cognee.datasets.list_datasets()
    except DatabaseNotCreatedError:  # nothing has ever been remembered here
        return {}
    for dataset in datasets:
        if dataset.name == DATASET:
            items = await cognee.datasets.list_data(dataset.id)
            return {str(item.id): item.label or item.name for item in items}
    return {}
