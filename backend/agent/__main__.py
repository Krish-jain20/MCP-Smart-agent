"""Ask from the terminal: `uv run python -m backend.agent "What can I cook tonight?"`"""

import argparse
import asyncio
import logging
import sys
from uuid import uuid4

from sqlalchemy.exc import OperationalError

from backend.agent.graph import Chef, Outcome
from backend.agent.model import ModelSetupError, get_backup_model, get_model
from backend.db.checkpoints import open_checkpointer
from backend.db.session import get_engine
from backend.db.undo import UndoError, undo
from backend.mcp_servers.common import Kitchen, find_family

STEPS = {
    "list_items": "Looking through the kitchen",
    "expiring_soon": "Checking what to use soon",
    "search_recipes": "Searching recipes and checking them for everyone eating",
    "get_recipe": "Reading a recipe",
    "find_substitute": "Looking for a substitute",
    "get_family": "Checking who is eating",
    "get_favourites": "Looking at past ratings",
    "view_list": "Reading the shopping list",
    "estimate_cost": "Estimating the cost",
    "retry": "A dish did not pass the checks, so choosing again",
}


def _clean(text: str) -> str:
    """Drop control characters, so that no text can move the cursor or hide a line."""
    return "".join(c for c in text if c == "\n" or c.isprintable() or c in "\u200c\u200d")


def _minutes(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    return " ".join(p for p in (f"{hours} h" if hours else "", f"{rest} min" if rest else "") if p)


def show(outcome: Outcome) -> str:
    lines = ["", outcome.reply]
    for number, dish in enumerate(outcome.dishes, start=1):
        facts = dish.facts
        wait = facts.minutes.wait
        waiting = f", including {_minutes(wait)} of waiting" if wait else ""
        lines += [
            "",
            f"{number}. {facts.title} ({facts.cuisine}, {_minutes(facts.minutes.total)}{waiting})",
            f"   {dish.why}",
            f"   Label: {facts.label}",
        ]
        if facts.uses_soon:
            lines.append(f"   Uses soon: {', '.join(facts.uses_soon)}")
        lines.append(f"   To buy: {', '.join(facts.missing) or 'nothing'}")
        lines += [f"   Note: {note}" for note in facts.notes]
    if outcome.proposals:
        lines += ["", "Not saved yet:"]
        lines += [f"   {proposal.number}. {proposal.text}" for proposal in outcome.proposals]
    if outcome.warnings:
        lines += ["", *(f"! {warning}" for warning in outcome.warnings)]
    lines += [
        "",
        f"[{outcome.seconds:.1f} s, tries: {outcome.tries}, tool calls: {len(outcome.tools_used)}, "
        f"{outcome.input_tokens} tokens in, {outcome.output_tokens} out]",
    ]
    return _clean("\n".join(lines))


async def _answer(chef: Chef, request: str, chat: str) -> None:
    outcome = await chef.ask(request, chat)
    print(show(outcome))
    if not outcome.proposals:
        return
    if not sys.stdin.isatty():
        print("\nNothing was saved, because nobody is here to approve it.")
        return
    numbers = None
    while numbers is None:
        numbers = read_choice(
            input("\nSave these? Type all, none, or numbers such as 1,3: "), len(outcome.proposals)
        )
    print((await chef.approve(chat, outcome.batch, numbers)).reply)


def read_choice(text: str, count: int) -> list[int] | None:
    """The numbers a person approved, or None if the answer is not clear."""
    text = text.strip().lower()
    if text in {"none", "no", "n"}:
        return []
    if text in {"all", "yes", "y"}:
        return list(range(1, count + 1))
    parts = text.replace(",", " ").split()
    if not parts or not all(p.isdecimal() and 1 <= int(p) <= count for p in parts):
        return None
    return [int(p) for p in parts]


def _undo(kitchen: Kitchen) -> str:
    try:
        with kitchen.begin() as connection:
            done = undo(connection, kitchen.family_id)
    except UndoError as problem:
        return str(problem)
    return _clean("\n".join(f"- {line}" for line in done.lines))


async def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m backend.agent")
    parser.add_argument(
        "request", nargs="*", help='such as "What can I cook tonight?"; leave out to chat'
    )
    parser.add_argument("--chat", help="a name, to continue the same chat later")
    parser.add_argument("--undo", action="store_true", help="undo the last saved change")
    parser.add_argument("--family", type=int, help="family id; the sample family if left out")
    parser.add_argument("--model", help="provider:name, instead of MODEL in .env")
    options = parser.parse_args()

    # Gemini's client repeats a harmless note about each tool's schema on every call.
    logging.getLogger("langchain_google_genai").setLevel(logging.ERROR)
    engine = get_engine()  # also reads .env
    try:
        kitchen = Kitchen.of(engine, find_family(engine, options.family))
        if options.undo:
            print(_undo(kitchen))
            return
        model = get_model(options.model)
        backup = get_backup_model()
    except ModelSetupError as problem:
        raise SystemExit(str(problem)) from None
    except OperationalError:
        raise SystemExit("The database is not running. See Set up in README.md.") from None

    chat = options.chat or str(uuid4())
    async with open_checkpointer(engine) as checkpointer:
        chef = Chef(
            kitchen,
            model,
            checkpointer,
            backup=backup,
            on_step=lambda step: print(f"- {STEPS.get(step, 'Working')}", file=sys.stderr),
        )
        if options.request:
            try:
                await _answer(chef, " ".join(options.request), chat)
            except Exception as problem:  # every provider has its own kinds of error
                raise SystemExit(_failed(problem)) from None
            return
        print('Ask what to cook. Type "undo" to undo the last saved change, or "quit" to stop.')
        while True:
            try:
                request = input("\n> ").strip()
            except EOFError:
                return
            if request.lower() in {"quit", "exit"}:
                return
            if request.lower() == "undo":
                print(_undo(kitchen))
            elif request:
                try:
                    await _answer(chef, request, chat)
                except Exception as problem:
                    print(_failed(problem))


def _failed(problem: Exception) -> str:
    return _clean(f"This request failed ({type(problem).__name__}): {problem}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        raise SystemExit("\nStopped.") from None
