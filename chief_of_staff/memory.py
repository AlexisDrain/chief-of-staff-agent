"""Chief of Staff's memory, kept in Cognee.

Everything the app knows is stored here and recalled when a day is prepared. Nothing in this
file knows a person, a time or a clash: it only says how to save and how to recall.
"""

import json
import os
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel

from chief_of_staff.day import (
    Commitment,
    InputProblem,
    Passage,
    check,
    clashes,
    overlaps,
    split_passages,
    tidy,
    with_date,
)
from chief_of_staff.settings import DATASET, ROOT, prepare

DATA = ROOT / "data"
# Each source and the part of life it belongs to. The page gives every domain its own color.
SOURCES = {"meeting_notes.md": "work", "family_chat.md": "family"}
MAX_CORRECTION = 300  # characters

prepare()
import cognee  # noqa: E402  (also loads .env)
from cognee import SearchType  # noqa: E402
from cognee.infrastructure.databases.exceptions import DatabaseNotCreatedError  # noqa: E402
from cognee.infrastructure.files.utils.open_data_file import open_data_file  # noqa: E402
from cognee.infrastructure.llm.config import get_llm_config  # noqa: E402
from cognee.infrastructure.llm.LLMGateway import LLMGateway  # noqa: E402
from cognee.modules.graph.methods import get_formatted_graph_data  # noqa: E402
from cognee.modules.users.methods import get_default_user  # noqa: E402
from cognee.tasks.ingestion.data_item import DataItem  # noqa: E402

PREP_PROMPT = """You read one person's memory: notes, chats and what they told you.
"I" and "Me" are that person. List every commitment they have on the day asked about, from
every part of their life. Use only the context you are given.

- Leave out things that only concern other people, and requests the person did not agree to.
- Lines from "Me to my assistant" or "Correction from me", and loose sentences outside the notes
  and chats, are what the person told you directly.
  Each is either a new commitment, which counts without any other source, or a correction.
- "Tomorrow" and weekdays count from the date at the start of the line.
- A statement about what always happens on a weekday applies to that day. Combine it with the
  commitment it is about, as one entry.
- When memories disagree, the newest correction wins.
- kind: "event" if the person has to be somewhere or on a call at a time, "task" if they owe
  someone something by a time.
- date: YYYY-MM-DD. start and end: 24-hour HH:MM, for a task start is when it is due. Leave a time
  empty when the context does not state it. Never estimate a time or a duration.
- domain: the part of life it belongs to: {domains}, or other.
- waiting: the name of whoever is waiting for this person, or empty.
- what: a few words, with the names involved.
- quotes: the exact sentences, copied word for word from the relevant passages (not from the
  entities or facts), that show the commitment, its day and its time. When a correction was used,
  quote it too."""

DOMAIN_PROMPT = """Which part of one person's life is this note about: {domains}, or other?
Answer with that one word as domain. "I" and "Me" are that person."""

DRAFT_PROMPT = """Two commitments of one person overlap. Using only the context, write one short
message that person could send to solve it. "I" and "Me" in the context are that person.

- Write to the one person whose commitment is easiest to move. Keep family promises when you can.
- Suggest another time only if the context says that person is free then and it does not overlap
  anything else on the list. Otherwise ask which other times work.
- If the context shows something this person owes the receiver that day, confirm it in one sentence.
- Give the reason only in general words, and keep private family details out of work messages.
  Don't mention notes, lists or memory.
- At most four short sentences, friendly and plain. No subject line and no placeholders.
- to: the receiver's name. new_start and new_end: the suggested time as 24-hour HH:MM, or empty."""


class MemoryProblem(Exception):
    """Something the person running the command can fix. The message says how."""


class CogneeProblem(MemoryProblem):
    """Cognee reporting on itself. Its message may hold technical details."""


class FoundCommitment(BaseModel):
    """One commitment as the model read it. day.check decides what can be trusted."""

    what: str
    kind: Literal["event", "task"]
    date: str
    start: str
    end: str
    waiting: str
    domain: str
    quotes: list[str]


class FoundDay(BaseModel):
    commitments: list[FoundCommitment]


class FoundDomain(BaseModel):
    domain: str


class FoundDraft(BaseModel):
    to: str
    message: str
    new_start: str
    new_end: str


@dataclass
class Prep:
    day: date
    commitments: list[Commitment]
    clashes: list[tuple[Commitment, Commitment]]
    unsupported: int  # listed by the model, left out because no stored words back them up


@dataclass
class Draft:
    to: str
    message: str
    overlaps: list[str]  # what the suggested time would overlap, empty when it is fine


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


async def load() -> list[str]:
    """Remember both starting sources. Running it twice does not store them twice."""
    for name, domain in SOURCES.items():
        await _remember((DATA / name).read_text(encoding="utf-8"), name, domain)
    return list(SOURCES)


async def correct(text: str) -> tuple[str, str]:
    """Remember something new, or something the user put right. Later answers use it.

    Returns the words saved and the part of life they were saved under. It is chosen once, here,
    so the same note keeps the same color on every prep.
    """
    text = with_date(tidy(text, "Your text", MAX_CORRECTION), date.today())
    domain = await _classify(text)
    # The same shape as a chat message, so it can be dated and read back.
    line = f"[{datetime.now():%A %Y-%m-%d %H:%M}] Me to my assistant: {text}"
    await _remember(line, "told directly", "correction", domain)
    return text, domain


async def _classify(text: str) -> str:
    """The part of life a note belongs to: a source's domain, or other when unsure or on failure."""
    known = list(dict.fromkeys(SOURCES.values()))
    try:
        found = await LLMGateway.acreate_structured_output(
            text, DOMAIN_PROMPT.replace("{domains}", ", ".join(known)), FoundDomain
        )
        domain = found.domain.strip().lower()
    except Exception:  # noqa: BLE001  a note is still worth saving without its domain
        return "other"
    return domain if domain in known else "other"


async def forget_corrections() -> int:
    """Remove every saved correction and keep the two sources. Returns how many there were."""
    items = [item for item in await _items() if _domain(item) == "correction"]
    for item in items:
        await cognee.forget(data_id=item.id, dataset=DATASET)
    return len(items)


async def forget_one(item_id: str) -> None:
    """Remove one thing the user told us. The sources can't be removed this way."""
    for item in await _items():
        if str(item.id) == item_id and _domain(item) == "correction":
            await cognee.forget(data_id=item.id, dataset=DATASET)
            return
    raise InputProblem("That is not in memory any more.")


async def warm_up() -> None:
    """Open the memory once without asking the model, so the first real question is faster."""
    if await _items():
        await cognee.recall(
            "What is planned?",
            query_type=SearchType.HYBRID_COMPLETION,
            datasets=[DATASET],
            only_context=True,
            session_id=f"ask-{uuid4()}",
        )


async def prep(day: date) -> Prep:
    """Recall the commitments for one day, then check them in ordinary code."""
    saved = await stored()
    known = list(dict.fromkeys(SOURCES.values()))
    found = await _recall(
        f"What have I agreed to do on {day:%A} {day}, what is due, and who is waiting for me? "
        f"Include anything that repeats every {day:%A}.",
        PREP_PROMPT.replace("{domains}", ", ".join(known)),
        FoundDay,
    )
    commitments, unsupported = check(found.commitments, day, saved, known)
    return Prep(day, commitments, clashes(commitments), unsupported)


async def draft(prep: Prep) -> Draft:
    """One message that would solve the first clash. It is only shown, never sent."""
    one, other = prep.clashes[0]
    listed = "\n".join(
        f"- {c.what}: {c.start or 'time unknown'}{f' to {c.end}' if c.end else ''} ({c.kind})"
        for c in prep.commitments
    )
    found = await _recall(
        f'On {prep.day:%A} {prep.day}, "{one.what}" overlaps "{other.what}". Who should I write '
        f"to, when else are they free, and what do I owe them?\nMy list for that day:\n{listed}",
        DRAFT_PROMPT,
        FoundDraft,
    )
    return Draft(found.to, found.message, suggested_overlaps(found, prep))


def suggested_overlaps(found: FoundDraft, prep: Prep) -> list[str]:
    """What the suggested time would run into, apart from the two that already clash."""
    try:
        start = datetime.strptime(found.new_start, "%H:%M").time()
        end = datetime.strptime(found.new_end, "%H:%M").time() if found.new_end else None
    except ValueError:  # no time suggested
        return []
    moved = Commitment("", "event", start, end, "")
    # One of the two clashing events moves away, so only the one that stays can be in the way.
    staying = [c for c in prep.clashes[0] if found.to.lower() not in c.what.lower()]
    others = [c for c in prep.commitments if c.kind == "event" and c not in prep.clashes[0]]
    return [c.what for c in staying + others if overlaps(moved, c)]


async def stored() -> list[Passage]:
    """Everything stored, as it was saved, to check the model's quotes against. No model."""
    passages = []
    for item in await _items():
        async with open_data_file(item.raw_data_location, mode="r", encoding="utf-8") as file:
            source = item.label or "another app"
            title = f"Added {item.created_at:%A %Y-%m-%d}"
            found = split_passages(source, _domain(item), file.read(), title)
            for passage in found:
                passage.about, passage.item = _about(item), str(item.id)
            passages += found
    if not passages:
        raise MemoryProblem("Memory is empty. Run the load command first.")
    return passages


async def graph() -> dict:
    """Everything Cognee linked together, as nodes and edges. No model."""
    for dataset in await _datasets():
        return await get_formatted_graph_data(dataset.id, await get_default_user())
    return {"nodes": [], "edges": []}


def _quick_answers():
    """Less thinking per answer. In our runs it found the same commitments in less time."""
    config = get_llm_config()
    if config.llm_provider != "anthropic":  # other providers may not know this setting
        return None
    return config.model_copy(
        update={"llm_args": {"reasoning_effort": "low", **(config.llm_args or {})}}
    )


async def _recall(question: str, prompt: str, shape: type[BaseModel]):
    results = await cognee.recall(
        question,
        query_type=SearchType.HYBRID_COMPLETION,
        datasets=[DATASET],
        system_prompt=prompt,
        response_model=shape,
        llm_config=_quick_answers(),
        # A session of its own, so the answer comes from stored memory, not from earlier chats.
        session_id=f"ask-{uuid4()}",
    )
    if not results:
        raise MemoryProblem("Memory returned nothing for that question.")
    first = results[0]
    if first.source == "system":  # Cognee reporting on itself, for example a failed build
        raise CogneeProblem(first.text)
    return shape.model_validate(first.structured)


async def _remember(text: str, label: str, *node_set: str) -> None:
    await cognee.remember(
        DataItem(data=text, label=label, literal_text=True),
        dataset_name=DATASET,
        node_set=list(node_set),
        self_improvement=False,
    )


async def _items() -> list:
    """The items Cognee has stored for us, newest first."""
    for dataset in await _datasets():
        return list(await cognee.datasets.list_data(dataset.id))
    return []


async def _datasets() -> list:
    """Our dataset, or nothing before the first load."""
    try:
        return [d for d in await cognee.datasets.list_datasets() if d.name == DATASET]
    except DatabaseNotCreatedError:  # nothing has ever been remembered here
        return []


def _domain(item) -> str:
    """Anything saved without a domain, for example through Cognee's MCP server, was told directly."""
    names = json.loads(item.node_set or "[]")
    return "correction" if "correction" in names else next(iter(names), "correction")


def _about(item) -> str:
    """For something told directly, the part of life chosen when it was added. Empty if none was."""
    names = json.loads(item.node_set or "[]")
    if "correction" not in names:
        return ""
    return next((name for name in names if name != "correction"), "")
