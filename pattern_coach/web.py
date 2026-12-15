"""Pattern Coach's page: ask, see the memory behind the answer, record an attempt.

The page holds no advice and no history. Everything it shows comes from memory.py.
It listens on this computer only, because there is no sign-in and each question costs money.
"""

import asyncio
import json
import logging
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from pattern_coach import RESULTS

HOST = "127.0.0.1"
PAGE = Path(__file__).resolve().parent / "page"
MAX_BODY = 8_000  # bytes
LIMITS = {"question": 500, "problem": 120, "topic": 60, "mistake": 300, "help_that_worked": 300}
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
    "connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
log = logging.getLogger("pattern_coach.web")


class BadInput(Exception):
    """Something in the request is wrong. The message is shown on the page."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


async def read_json(request: Request) -> dict:
    # Another website can't send this content type here without the browser asking us first,
    # so it can't spend the learner's model credit or write to their memory.
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise BadInput("Send the request as JSON.", 415)
    body = b""
    async for part in request.stream():
        body += part
        if len(body) > MAX_BODY:
            raise BadInput("That is too long.", 413)
    try:
        data = json.loads(body)
    except ValueError:
        raise BadInput("The request could not be read.") from None
    if not isinstance(data, dict):
        raise BadInput("The request could not be read.")
    return data


def clean(data: dict, field: str, name: str, required: bool = True) -> str | None:
    """One text field on a single line, within its limit."""
    value = data.get(field)
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise BadInput(f"{name} must be text.")
    value = "".join(c for c in " ".join(value.split()) if c.isprintable())
    if required and not value:
        raise BadInput(f"{name} is empty.")
    if len(value) > LIMITS[field]:
        raise BadInput(f"{name} is too long. The limit is {LIMITS[field]} characters.")
    return value or None


def clean_attempt(data: dict) -> dict:
    if data.get("result") not in RESULTS:
        raise BadInput("Choose how it went.")
    attempt = {
        "problem": clean(data, "problem", "Problem"),
        "topic": clean(data, "topic", "Topic").lower(),
        "result": data["result"],
        "mistake": clean(data, "mistake", "What went wrong", required=False),
        "help_that_worked": clean(data, "help_that_worked", "What helped", required=False),
    }
    for field in ("mistake", "help_that_worked"):  # memory.py ends the sentence itself
        attempt[field] = (attempt[field] or "").rstrip(" .") or None
    return attempt


def show(passage, answer: str) -> dict:
    """A stored passage for the page. named: the answer mentions its problem or topic."""
    title = passage.title
    # Problem titles must match exactly: "Binary Search" is a problem, "binary search" a topic.
    if passage.kind == "topic_notes":
        named = title.lower() in answer.lower()
    else:
        named = title in answer
    return {
        "source": passage.source,
        "kind": passage.kind,
        "title": title,
        "text": passage.text,
        "named": bool(title) and named,
    }


def create_app(memory) -> Starlette:
    """memory is the memory module, or a stand-in with the same functions in the tests."""
    busy = asyncio.Lock()

    async def respond(request: Request, work) -> JSONResponse:
        """The result of work, or a plain message when it fails."""
        try:
            return JSONResponse(await work, headers=HEADERS)
        except BadInput as error:
            message, status = str(error), error.status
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
            raise BadInput("Still working on the last request. Try again in a moment.", 409)
        async with busy:
            return await work(data)

    async def answer_question(data: dict) -> dict:
        answer = await memory.ask(clean(data, "question", "Your question"))
        return {
            "answer": answer.text,
            "passages": [show(passage, answer.text) for passage in answer.passages],
        }

    async def save_attempt(data: dict) -> dict:
        return {"remembered": await memory.record_attempt(clean_attempt(data))}

    async def read_memory() -> dict:
        passages = await memory.stored()
        attempts = [memory.read_attempt(p.text) for p in passages if p.kind == "attempt_history"]
        return {
            "learner": memory.learner_name(),
            "attempts": sorted(attempts, key=lambda a: a["date"], reverse=True),
            "topics": [p.title for p in passages if p.kind == "topic_notes"],
            "results": RESULTS,
            "limits": LIMITS,
        }

    async def ask(request: Request) -> JSONResponse:
        return await respond(request, one_at_a_time(request, answer_question))

    async def record(request: Request) -> JSONResponse:
        return await respond(request, one_at_a_time(request, save_attempt))

    async def overview(request: Request) -> JSONResponse:
        return await respond(request, read_memory())

    def page_file(name: str):
        async def send(request: Request) -> FileResponse:
            return FileResponse(PAGE / name, headers=HEADERS)

        return send

    return Starlette(
        routes=[
            Route("/", page_file("index.html")),
            Route("/style.css", page_file("style.css")),
            Route("/app.js", page_file("app.js")),
            Route("/api/memory", overview),
            Route("/api/ask", ask, methods=["POST"]),
            Route("/api/attempts", record, methods=["POST"]),
        ],
        # Refuses other host names, so a website can't point its own name at this page.
        middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"])],
    )


async def serve(memory, port: int) -> None:
    print(f"Pattern Coach is at http://{HOST}:{port} (Ctrl+C stops it)", flush=True)
    config = uvicorn.Config(
        create_app(memory), host=HOST, port=port, log_level="warning", server_header=False
    )
    await uvicorn.Server(config).serve()
