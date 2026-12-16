"""A prepared day as an iCalendar file, which any calendar app can import."""

import hashlib
from datetime import datetime, time, timedelta, timezone

from chief_of_staff.day import Commitment, busy_at_deadline


def _text(value: str) -> str:
    """Text for a calendar line. A new line in it must not start a line of its own."""
    value = value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return "\\n".join(value.splitlines())


def _fold(line: str) -> str:
    """The format allows 75 bytes a line. Longer ones continue after a space."""
    parts, part = [], ""
    for character in line:
        if len((part + character).encode()) > 74:
            parts.append(part)
            part = ""
        part += character
    return "\r\n ".join([*parts, part])


def _event(
    commitment: Commitment, day, clashing: list[str], stamp: str, during: list[str] = ()
) -> list[str]:
    def at(value: time) -> str:
        return f"{datetime.combine(day, value):%Y%m%dT%H%M%S}"

    what = commitment.what
    if commitment.start is None:
        what += " (time unknown)"
        times = [f"DTSTART;VALUE=DATE:{day:%Y%m%d}"]
        times += [f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}"]
    else:
        times = [f"DTSTART:{at(commitment.start)}"]
        times += [f"DTEND:{at(commitment.end)}"] if commitment.end else []
    notes = [f"Clashes with: {other}" for other in clashing]
    notes += [f"Due while you are at: {event}" for event in during]
    if commitment.waiting:
        notes.append(f"{commitment.waiting} is waiting")
    notes += [f'"{p.text}" ({p.title})' for p in commitment.passages]
    # From the stored words, not the model's, so importing a day again updates the same entries.
    key = [str(day), commitment.kind, str(commitment.start), commitment.passages[0].text]
    return [
        "BEGIN:VEVENT",
        f"UID:{hashlib.sha256('|'.join(key).encode()).hexdigest()[:32]}@chief-of-staff",
        f"DTSTAMP:{stamp}",
        *times,
        f"SUMMARY:{_text(('Due: ' if commitment.kind == 'task' else '') + what)}",
        f"CATEGORIES:{_text(commitment.domain)}",
        f"DESCRIPTION:{_text(chr(10).join(notes))}",
        "END:VEVENT",
    ]


def calendar(prep) -> str:
    """Every commitment of the day. Times have no time zone: they are local, like the notes."""
    stamp = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Chief of Staff//EN"]
    for commitment in prep.commitments:
        pairs = [pair for pair in prep.clashes if any(c is commitment for c in pair)]
        others = [c.what for pair in pairs for c in pair if c is not commitment]
        during = [e.what for t, e in busy_at_deadline(prep.commitments) if t is commitment]
        lines += _event(commitment, prep.day, others, stamp, during)
    return "\r\n".join(_fold(line) for line in [*lines, "END:VCALENDAR"]) + "\r\n"
