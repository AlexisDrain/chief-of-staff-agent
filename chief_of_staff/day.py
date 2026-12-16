"""What a day looks like, worked out in ordinary code.

The model reads the recalled memory and lists commitments. Everything that has to be right is
checked here: that each one is backed by words that are really stored, that its time appears in
those words, and whether two of them overlap. No model and no Cognee are needed.
"""

import re
from dataclasses import dataclass, field, replace
from datetime import date, time, timedelta
from itertools import combinations, pairwise

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
SHORT_GAP = 30  # minutes; less than this between two events is worth a warning


class InputProblem(Exception):
    """Something typed by the user can't be used. The message says what."""


@dataclass
class Passage:
    """One meeting note, message or correction, as it was saved."""

    source: str
    domain: str  # the part of life it belongs to, such as work, or "correction"
    title: str
    text: str
    about: str = ""  # for something told directly, the part of life chosen when it was added
    item: str = ""  # which stored item it is in, so that the user can have it forgotten


@dataclass
class Commitment:
    what: str
    kind: str  # event (be there at a time) or task (have it done by a time)
    start: time | None  # None when no time is stored; for a task, when it is due
    end: time | None
    waiting: str  # who is waiting for the user, empty when nobody is
    passages: list[Passage] = field(default_factory=list)
    domain: str = "other"  # the part of life it belongs to
    unconfirmed: str = ""  # a time the model gave that its quotes do not contain


def tidy(value, name: str, limit: int) -> str:
    """One line of printable text within its limit."""
    if not isinstance(value, str):
        raise InputProblem(f"{name} must be text.")
    value = "".join(c for c in " ".join(value.split()) if c.isprintable())
    if not value:
        raise InputProblem(f"{name} is empty.")
    if len(value) > limit:
        raise InputProblem(f"{name} is too long. The limit is {limit} characters.")
    return value


def resolve_day(text: str, today: date) -> date:
    """The date meant by "today", "tomorrow", a weekday (the next one) or 2026-12-31."""
    word = text.strip().lower()
    if word in ("today", "tomorrow"):
        return today + timedelta(days=word == "tomorrow")
    if word in WEEKDAYS:
        return today + timedelta(days=(WEEKDAYS.index(word) - today.weekday()) % 7)
    try:
        return date.fromisoformat(word)
    except ValueError:
        raise InputProblem(
            "Choose a day: today, tomorrow, a weekday, or a date like 2026-12-31."
        ) from None


STAMP = re.compile(r"\[[^\]]*\]")
NEXT = re.compile(rf"\bnext\s+({'|'.join(WEEKDAYS)})\b")


def next_weekday(weekday: str, today: date) -> list[date]:
    """The days "next <weekday>" can mean: one when everyone agrees, two when people differ.

    One reading is the first such day after today. The other is that day in next week, and a week
    starts on Monday, as in Python's weekday(). On Tuesday 2026-12-15 both give Monday 2026-12-21,
    but "next Friday" is 2026-12-18 to some people and 2026-12-25 to others.
    """
    wanted = WEEKDAYS.index(weekday)
    coming = today + timedelta(days=(wanted - today.weekday() - 1) % 7 + 1)
    next_week = today + timedelta(days=7 - today.weekday() + wanted)
    return sorted({coming, next_week})


def day_choices(text: str, today: date) -> list[date]:
    """The two days a sentence could mean by "next <weekday>", or none when it is clear."""
    words = text.lower()
    if re.search(r"\b\d{4}-\d\d-\d\d\b|\b(today|tonight|tomorrow)\b", words):
        return []  # find_day takes these first
    found = NEXT.search(words)
    days = next_weekday(found[1], today) if found else []
    return days if len(days) == 2 else []


def find_day(text: str, today: date) -> tuple[date | None, bool]:
    """The day a sentence is about, and whether it repeats every week.

    Only words with one clear meaning count. "Next Friday" counts only when both readings give the
    same day (day_choices lists the two otherwise), and "last Friday" never does.
    """
    words = text.lower()
    if found := re.search(r"\b\d{4}-\d\d-\d\d\b", words):
        try:
            return date.fromisoformat(found[0]), False
        except ValueError:
            return None, False
    if found := re.search(r"\b(today|tonight|tomorrow)\b", words):
        return today + timedelta(days=found[0] == "tomorrow"), False
    found = re.search(rf"(\w+\s+)?\b({'|'.join(WEEKDAYS)})(s?)\b", words)
    if not found or (found[1] or "").strip() == "last":
        return None, False
    if (found[1] or "").strip() == "next":
        days = next_weekday(found[2], today)
        return (days[0], False) if len(days) == 1 else (None, False)
    repeats = bool(found[3] or re.search(r"\b(every|each|always|weekly)\b", words))
    return resolve_day(found[2], today), repeats


def with_date(text: str, today: date) -> str:
    """The same words with their date, because "tomorrow" means nothing when read next week."""
    day, repeats = find_day(text, today)
    return text if day is None or repeats or str(day) in text else f"{text} ({day:%A} {day})"


MESSAGE = re.compile(r"\[(?P<when>[^\]]+)\] (?P<who>[^:]+): (?P<text>.*)")


def split_passages(source: str, domain: str, text: str, title: str = "") -> list[Passage]:
    """A stored item as separate meetings or messages, so each can be shown on its own.

    Text in neither layout, such as a sentence saved by another app, stays whole under the title.
    """
    if "\n## " in text:  # notes, with one heading per meeting
        sections = [section.partition("\n") for section in text.split("\n## ")[1:]]
        return [Passage(source, domain, title.strip(), body.strip()) for title, _, body in sections]
    found = [MESSAGE.fullmatch(line.strip()) for line in text.splitlines()]
    lines = [Passage(source, domain, f"{m['who']}, {m['when']}", m["text"]) for m in found if m]
    return lines or ([Passage(source, domain, title, text.strip())] if text.strip() else [])


def mentions(passages: list[Passage]) -> tuple[dict[str, list[Passage]], dict[int, list[Passage]]]:
    """What is stored about each date, and about every Monday (0) to Sunday (6).

    A chat message is kept whole. Notes give only the line that names the day. This is a quick look
    without a model, so it can't tell a promise from a remark.
    """
    dated, weekly = {}, {}
    for passage in passages:
        for line in filter(None, map(str.strip, passage.text.splitlines())):
            dates = set(re.findall(r"\b\d{4}-\d\d-\d\d\b", line))
            about = replace(passage, text=line)
            for found in dates:
                dated.setdefault(found, []).append(about)
            day, repeats = find_day(line, date.today())
            if repeats and not dates:
                weekly.setdefault(day.weekday(), []).append(about)
    return dated, weekly


CLOCK = re.compile(
    r"(?<![\d:-])(?P<hour>\d{1,2})(?!\d)(?::(?P<minute>\d\d))?\s*(?P<half>[ap]\.?m\b)?", re.IGNORECASE
)


def times_in(text: str) -> set[time]:
    """Every clock time written in a text. "3:00" without am or pm could be either one."""
    found = {time(12)} if re.search(r"\bnoon\b", text, re.IGNORECASE) else set()
    for match in CLOCK.finditer(text):
        hour, minute, half = int(match["hour"]), int(match["minute"] or 0), match["half"]
        spoken = re.search(r"\b(at|from|to|until|till|by|around)\s+$", text[: match.start()], re.I)
        if minute > 59 or hour > 23 or not (match["minute"] or half or spoken):
            continue  # a date or a count, not a time
        if not half:
            found.add(time(hour, minute))
            if 1 <= hour < 12:
                found.add(time(hour + 12, minute))
        elif 1 <= hour <= 12:
            found.add(time(hour % 12 + (12 if half[0] in "pP" else 0), minute))
    return found


def _plain(text: str) -> str:
    text = text.translate(str.maketrans("‘’“”", "''\"\""))
    return " ".join(text.split()).casefold().strip(" .!?\"'")


def _clock(text: str, allowed: set[time]) -> time | None:
    """The time the model gave, but only if it is written in the words it quoted."""
    try:
        value = time.fromisoformat(text)
    except ValueError:
        return None
    return value if value in allowed else None


def check(
    found: list, day: date, stored: list[Passage], known: list[str]
) -> tuple[list[Commitment], int]:
    """The commitments for this day that stored words back up, and how many had none.

    found holds what the model listed: what, kind, date, start, end, waiting, domain and quotes.
    known holds the domains of the sources. The model only chooses one when no source does.
    """
    kept, unsupported = [], 0
    for item in found:
        if item.date != day.isoformat():
            continue
        passages, quoted = [], []
        for quote in item.quotes:
            # When a message was sent says nothing about when the commitment is.
            words = STAMP.sub("", quote)
            for passage in stored:
                # With the speaker, because a quote may or may not include who said it.
                said = f"{passage.title.split(',')[0]}: {passage.text}"
                if _plain(words) and _plain(words) in _plain(said):
                    quoted.append(words)
                    if passage not in passages:
                        passages.append(passage)
        if not passages:
            unsupported += 1
            continue
        allowed = times_in("\n".join(quoted))
        start, end = _clock(item.start, allowed), _clock(item.end, allowed)
        if start is None or (end and end <= start):
            end = None
        unconfirmed = item.start if start is None else ""
        # A source's domain wins, then the one stored with a note when it was added. The model's
        # choice is used only for notes saved without one, for example by another app.
        chosen = item.domain if item.domain in known else "other"
        told = next((p.about for p in passages if p.about), chosen)
        domain = next((p.domain for p in passages if p.domain != "correction"), told)
        kept.append(
            Commitment(
                item.what,
                item.kind,
                start,
                end,
                item.waiting.strip(),
                passages,
                domain,
                unconfirmed,
            )
        )
    kept.sort(key=lambda c: (c.start is None, c.start or time(0)))
    return kept, unsupported


def overlaps(a: Commitment, b: Commitment) -> bool:
    """Whether two events need the user at the same moment.

    An event without a known end counts only as its starting moment. We don't guess how long
    it takes.
    """
    if a.start is None or b.start is None:
        return False
    if a.start == b.start:
        return True
    first, second = sorted((a, b), key=lambda c: c.start)
    return first.end is not None and second.start < first.end


def clashes(commitments: list[Commitment]) -> list[tuple[Commitment, Commitment]]:
    events = [c for c in commitments if c.kind == "event"]
    return [pair for pair in combinations(events, 2) if overlaps(*pair)]


def busy_at_deadline(commitments: list[Commitment]) -> list[tuple[Commitment, Commitment]]:
    """Each task due while the user is at an event, with that event. A heads-up, not a clash.

    A deadline "by 5pm" needs the user before 5pm, so it never clashes. But at 5pm they can't send
    it from inside a meeting. As in overlaps, an event without a known end counts only as its
    starting moment: we don't guess how long it takes.
    """
    tasks = [c for c in commitments if c.kind == "task" and c.start]
    events = [c for c in commitments if c.kind == "event" and c.start]
    return [
        (task, event)
        for task in tasks
        for event in events
        if event.start == task.start or (event.end and event.start < task.start < event.end)
    ]


def tight(commitments: list[Commitment]) -> list[tuple[Commitment, Commitment, int]]:
    """Events that follow each other closely, with the minutes between them.

    Without a known end, the minutes count from the start, so the real gap is even smaller.
    """
    events = sorted(
        (c for c in commitments if c.kind == "event" and c.start), key=lambda c: c.start
    )
    close = []
    for first, second in pairwise(events):
        left = first.end or first.start
        minutes = (second.start.hour - left.hour) * 60 + second.start.minute - left.minute
        if not overlaps(first, second) and minutes < SHORT_GAP:
            close.append((first, second, minutes))
    return close
