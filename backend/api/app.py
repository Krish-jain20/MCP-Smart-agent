"""Run with `uv run python -m backend.api`. The React app talks to this."""

import asyncio
import logging
from collections.abc import AsyncIterable, AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastmcp import Client
from fastmcp.exceptions import ToolError
from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from pydantic import BaseModel, Field
from sqlalchemy.exc import OperationalError

from backend.agent.changes import Proposal
from backend.agent.graph import MAX_REQUEST, Chef, Outcome
from backend.agent.model import ModelSetupError, get_backup_model, get_model
from backend.db.checkpoints import open_checkpointer
from backend.db.session import get_engine
from backend.db.undo import UndoError, undo
from backend.mcp_servers import pantry, profiles, recipes
from backend.mcp_servers.common import Kitchen, find_family
from backend.mcp_servers.recipes import Bowl, CheckedRecipe, FullRecipe, bowls_for

log = logging.getLogger("souschef.api")

ChatName = Annotated[str, Field(pattern=r"^[A-Za-z0-9-]{8,64}$")]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logging.getLogger("langchain_google_genai").setLevel(logging.ERROR)
    engine = get_engine()
    try:
        app.state.kitchen = Kitchen.of(engine, find_family(engine))
    except OperationalError:
        raise RuntimeError("The database is not running. See Set up in README.md.") from None
    async with open_checkpointer(engine) as checkpointer:
        app.state.checkpointer = checkpointer
        yield
    engine.dispose()


app = FastAPI(title="SousChef MCP", lifespan=lifespan)
# With no sign-in, another website must not be able to reach this through the visitor's browser.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.exception_handler(OperationalError)
async def database_down(request: Request, problem: OperationalError) -> JSONResponse:
    log.error("database: %s", problem.orig)
    return JSONResponse({"detail": "The kitchen's data cannot be reached right now."}, 503)


# Login comes in Phase 10. These three are the only places that will need to change.
def the_kitchen(request: Request) -> Kitchen:
    return request.app.state.kitchen


def the_checkpointer(request: Request) -> BaseCheckpointSaver:
    return request.app.state.checkpointer


def the_models() -> tuple[BaseChatModel, BaseChatModel | None]:
    try:
        return get_model(), get_backup_model()
    except ModelSetupError as problem:
        raise HTTPException(503, str(problem)) from None


TheKitchen = Annotated[Kitchen, Depends(the_kitchen)]
TheCheckpointer = Annotated[BaseCheckpointSaver, Depends(the_checkpointer)]
TheModels = Annotated[tuple[BaseChatModel, BaseChatModel | None], Depends(the_models)]


async def _tool(server: Any, tool: str, **arguments: Any) -> dict[str, Any]:
    async with Client(server) as client:
        return (await client.call_tool(tool, arguments)).structured_content


# --- What the Cook screen shows before anyone asks ---


class KitchenNow(BaseModel):
    family: str
    people: list[profiles.PersonInfo]
    use_soon: list[pantry.Item]
    past_their_date: list[pantry.Item]


@app.get("/api/kitchen")
async def kitchen_now(kitchen: TheKitchen) -> KitchenNow:
    family = await _tool(profiles.build(kitchen), "get_family")
    soon = await _tool(pantry.build(kitchen), "expiring_soon", days=7)
    return KitchenNow(
        family=family["name"],
        people=family["people"],
        use_soon=soon["use_soon"],
        past_their_date=soon["past_their_date"],
    )


@app.get("/api/recipes/{recipe_id}")
async def recipe(recipe_id: int, kitchen: TheKitchen) -> FullRecipe:
    """One recipe, with amounts for everyone eating today."""
    family = await _tool(profiles.build(kitchen), "get_family")
    eating = sum(p["eating_today"] for p in family["people"]) or len(family["people"])
    try:
        found = await _tool(
            recipes.build(kitchen), "get_recipe", recipe_id=recipe_id, servings=eating or None
        )
    except ToolError as problem:
        raise HTTPException(404, str(problem)) from None
    return FullRecipe(**found)


# --- Asking, approving and undoing ---


class Ask(BaseModel):
    chat: ChatName
    request: Annotated[str, Field(min_length=1, max_length=MAX_REQUEST)]


class ShownDish(BaseModel):
    facts: CheckedRecipe
    why: str
    bowls: list[Bowl]


class Reply(BaseModel):
    reply: str
    dishes: list[ShownDish]
    warnings: list[str]
    proposals: list[Proposal]
    batch: str | None
    limits: list[str]
    tries: int
    seconds: float
    tokens: int


def _reply(outcome: Outcome, kitchen: Kitchen) -> Reply:
    return Reply(
        reply=outcome.reply,
        dishes=[
            ShownDish(facts=d.facts, why=d.why, bowls=bowls_for(kitchen, d.facts.id))
            for d in outcome.dishes
        ],
        warnings=outcome.warnings,
        proposals=outcome.proposals,
        batch=outcome.batch,
        limits=outcome.limits,
        tries=outcome.tries,
        seconds=round(outcome.seconds, 1),
        tokens=outcome.input_tokens + outcome.output_tokens,
    )


def _explain(problem: BaseException | None) -> str:
    """What the person can do about it, without any detail from the provider."""
    while problem:
        # Every provider's error carries the HTTP status under one of these names.
        status = getattr(problem, "status_code", None) or getattr(problem, "code", None)
        if status == 429:
            return (
                "The model's usage limit has been reached. "
                "Wait for it to reset, or set another MODEL in .env."
            )
        if status in {401, 403}:
            return "The model refused the key. Check the key for MODEL in .env."
        problem = problem.__cause__
    return "The model did not answer. Please try again in a minute."


@app.post("/api/ask", response_class=EventSourceResponse)
async def ask(
    body: Ask, kitchen: TheKitchen, checkpointer: TheCheckpointer, models: TheModels
) -> AsyncIterable[ServerSentEvent]:
    """Streams `step`, `found`, `checks` and `retry` live, then one `answer` or `problem`."""
    loop = asyncio.get_running_loop()
    events: asyncio.Queue[ServerSentEvent] = asyncio.Queue()

    def send(event: str, data: Any) -> None:
        # The checks run in another thread.
        loop.call_soon_threadsafe(events.put_nowait, ServerSentEvent(event=event, data=data))

    def on_step(step: str) -> None:
        send("retry", {}) if step == "retry" else send("step", {"tool": step})

    chef = Chef(
        kitchen,
        models[0],
        checkpointer,
        backup=models[1],
        on_step=on_step,
        on_checks=lambda checks: send("checks", checks),
        on_found=lambda found: send("found", found),
    )

    async def work() -> None:
        try:
            outcome = await chef.ask(body.request, body.chat)
            send("answer", await asyncio.to_thread(_reply, outcome, kitchen))
        except Exception as problem:
            # The details can hold keys or private data, so they stay in the log.
            log.exception("request failed")
            send("problem", {"message": _explain(problem)})

    task = asyncio.create_task(work())
    try:
        while True:
            event = await events.get()
            yield event
            if event.event in {"answer", "problem"}:
                return
    finally:
        # Also runs when the person closes the page, so that the model stops costing money.
        task.cancel()


class Approve(BaseModel):
    chat: ChatName
    batch: UUID
    numbers: Annotated[list[int], Field(max_length=100)]


class Done(BaseModel):
    message: str
    saved: bool


@app.post("/api/approve")
async def approve(body: Approve, kitchen: TheKitchen, checkpointer: TheCheckpointer) -> Done:
    """Save only the numbered changes. No model is involved."""
    outcome = await Chef(kitchen, None, checkpointer).approve(
        body.chat, str(body.batch), body.numbers
    )
    return Done(message=outcome.reply, saved=outcome.batch is not None)


class Undo(BaseModel):
    batch: UUID


class Undone(BaseModel):
    lines: list[str]


@app.post("/api/undo")
def undo_batch(body: Undo, kitchen: TheKitchen) -> Undone:
    try:
        with kitchen.begin() as connection:
            return Undone(lines=undo(connection, kitchen.family_id, body.batch).lines)
    except UndoError as problem:
        raise HTTPException(409, str(problem)) from None
