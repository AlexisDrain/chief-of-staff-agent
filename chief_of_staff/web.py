"""Chief of Staff's page: prep a day, see the clash and the memory behind it, put things right.

The page holds no people, times or advice. Everything it shows comes from memory.py.
It listens on this computer only, because there is no sign-in and each question costs money.
"""

import asyncio
import json
import logging
from dataclasses import asdict
from datetime import date
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from chief_of_staff.calendar_file import calendar
from chief_of_staff.day import (
    Commitment,
    InputProblem,
    day_choices,
    find_day,
    mentions,
    resolve_day,
    busy_at_deadline,
    tidy,
    tight,
)
from chief_of_staff.graph import day_graph, person_graph

HOST = "127.0.0.1"
PAGE = Path(__file__).resolve().parent / "page"
MAX_BODY = 8_000  # bytes
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
    "connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
log = logging.getLogger("chief_of_staff.web")


class BadRequest(InputProblem):
    """Something in the request is wrong. The message is shown on the page."""

    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status


async def read_json(request: Request) -> dict:
    # Another website can't send this content type here without the browser asking us first,
    # so it can't spend the user's model credit or write to their memory.
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise BadRequest("Send the request as JSON.", 415)
    body = b""
    async for part in request.stream():
        body += part
        if len(body) > MAX_BODY:
            raise BadRequest("That is too long.", 413)
    try:
        data = json.loads(body)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise BadRequest("The request could not be read.", 400)
    return data


def describe(commitment: Commitment) -> dict:
    """One commitment as JSON, with its times as text."""
    return {
        **asdict(commitment),
        "start": commitment.start and commitment.start.strftime("%H:%M"),
        "end": commitment.end and commitment.end.strftime("%H:%M"),
    }


def create_app(memory) -> Starlette:
    """memory is the memory module, or a stand-in with the same functions in the tests."""
    busy = asyncio.Lock()
    latest = None  # the prep a draft is written for, so the page can show the clash first

    async def respond(request: Request, work) -> JSONResponse:
        """The result of work, or a plain message when it fails."""
        try:
            return JSONResponse(await work, headers=HEADERS)
        except InputProblem as error:
            message, status = str(error), getattr(error, "status", 400)
        except Exception as error:
            # Only the type is logged: the message of a model error can hold settings.
            log.error("%s failed: %s", request.url.path, type(error).__name__)
            message, status = "Something went wrong while using memory. Try again.", 500
            if isinstance(error, memory.MemoryProblem) and not isinstance(
                error, memory.CogneeProblem
            ):
                message, status = str(error), 503
        return JSONResponse({"error": message}, status, headers=HEADERS)

    async def one_at_a_time(request: Request, work) -> dict:
        data = await read_json(request)
        if busy.locked():
            raise BadRequest("Still working on the last request. Try again in a moment.", 409)
        async with busy:
            return await work(data)

    async def prep_day(data: dict) -> dict:
        nonlocal latest
        latest = None
        latest = await memory.prep(resolve_day(tidy(data.get("day"), "The day", 20), date.today()))
        numbered = {id(c): number for number, c in enumerate(latest.commitments)}
        return {
            "commitments": [describe(c) for c in latest.commitments],
            "clashes": [[numbered[id(a)], numbered[id(b)]] for a, b in latest.clashes],
            "tight": [
                {"first": numbered[id(a)], "second": numbered[id(b)], "minutes": minutes}
                for a, b, minutes in tight(latest.commitments)
            ],
            "busy": [
                {"task": numbered[id(task)], "event": numbered[id(event)]}
                for task, event in busy_at_deadline(latest.commitments)
            ],
            "unsupported": latest.unsupported,
        }

    async def write_draft(data: dict) -> dict:
        if latest is None or not latest.clashes or data.get("day") != latest.day.isoformat():
            raise BadRequest("Prepare the day first. A draft needs a clash.", 409)
        return asdict(await memory.draft(latest))

    def named(day: date) -> dict:
        return {"date": day.isoformat(), "name": f"{day:%A}"}

    async def save_correction(data: dict) -> dict:
        nonlocal latest
        text = tidy(data.get("text"), "Your text", memory.MAX_CORRECTION)
        if choices := day_choices(text, date.today()):
            # "Next Friday" can mean two days. Nothing is saved until the user picks one.
            return {"remembered": None, "day": None, "choices": [named(d) for d in choices]}
        latest = None  # it may no longer be true
        text, domain = await memory.correct(text)
        day, _ = find_day(text, date.today())
        return {"remembered": text, "domain": domain, "day": day and named(day), "choices": []}

    async def forget(data: dict) -> dict:
        nonlocal latest
        latest = None
        await memory.forget_one(tidy(data.get("item"), "The item", 60))
        return {}

    async def read_start() -> dict:
        saved = await memory.stored()
        dated, weekly = mentions(saved)
        return {
            "today": date.today().isoformat(),
            "dated": {day: [asdict(p) for p in found] for day, found in dated.items()},
            "weekly": {day: [asdict(p) for p in found] for day, found in weekly.items()},
            "corrections": [asdict(p) for p in saved if p.domain == "correction"],
            "limit": memory.MAX_CORRECTION,
            "domains": list(dict.fromkeys(memory.SOURCES.values())),
        }

    def post(path: str, work) -> Route:
        async def handle(request: Request) -> JSONResponse:
            return await respond(request, one_at_a_time(request, work))

        return Route(path, handle, methods=["POST"])

    async def start(request: Request) -> JSONResponse:
        return await respond(request, read_start())

    async def graph(request: Request) -> JSONResponse:
        async def read_graph() -> dict:
            day = resolve_day(tidy(request.query_params.get("day"), "The day", 20), date.today())
            return day_graph(await memory.graph(), day)

        return await respond(request, read_graph())

    async def person(request: Request) -> JSONResponse:
        async def read_person() -> dict:
            name = tidy(request.query_params.get("name"), "The name", 100)
            found = person_graph(await memory.graph(), name)
            if found is None:
                raise BadRequest(f"Nothing in memory is linked to {name}.", 404)
            return found

        return await respond(request, read_person())

    async def calendar_file(request: Request) -> Response:
        # Made from the day on the page, so it costs no model call.
        if latest is None or request.query_params.get("day") != latest.day.isoformat():
            return JSONResponse({"error": "Prepare the day first."}, 409, headers=HEADERS)
        name = f'attachment; filename="chief-of-staff-{latest.day}.ics"'
        headers = {**HEADERS, "Content-Disposition": name}
        return Response(calendar(latest), headers=headers, media_type="text/calendar")

    def page_file(path: str, name: str) -> Route:
        async def send(request: Request) -> FileResponse:
            return FileResponse(PAGE / name, headers=HEADERS)

        return Route(path, send)

    return Starlette(
        routes=[
            page_file("/", "index.html"),
            page_file("/style.css", "style.css"),
            page_file("/app.js", "app.js"),
            page_file("/favicon.png", "favicon.png"),
            page_file("/kip-logo-dark.png", "kip-logo-dark.png"),
            page_file("/kip-logo-light.png", "kip-logo-light.png"),
            Route("/api/start", start),
            Route("/api/graph", graph),
            Route("/api/person", person),
            Route("/calendar.ics", calendar_file),
            post("/api/prep", prep_day),
            post("/api/draft", write_draft),
            post("/api/corrections", save_correction),
            post("/api/forget", forget),
        ],
        # Refuses other host names, so a website can't point its own name at this page.
        middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"])],
    )


async def serve(memory, port: int) -> None:
    print("Opening memory...", flush=True)
    await memory.warm_up()
    print(f"Chief of Staff is at http://{HOST}:{port} (Ctrl+C stops it)", flush=True)
    config = uvicorn.Config(
        create_app(memory), host=HOST, port=port, log_level="warning", server_header=False
    )
    await uvicorn.Server(config).serve()
