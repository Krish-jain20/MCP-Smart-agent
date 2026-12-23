"""Ask from the terminal: `uv run python -m backend.agent "What can I cook tonight?"`"""

import argparse
import asyncio
import logging
import sys

from sqlalchemy.exc import OperationalError

from backend.agent.agent import Outcome, ask
from backend.agent.model import ModelSetupError, get_backup_model, get_model
from backend.db.session import get_engine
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
    if outcome.warnings:
        lines += ["", *(f"! {warning}" for warning in outcome.warnings)]
    lines += [
        "",
        f"[{outcome.seconds:.1f} s, {len(outcome.tools_used)} tool calls, "
        f"{outcome.input_tokens} tokens in, {outcome.output_tokens} out]",
    ]
    return _clean("\n".join(lines))


async def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m backend.agent")
    parser.add_argument("request", nargs="+", help='such as "What can I cook tonight?"')
    parser.add_argument("--family", type=int, help="family id; the sample family if left out")
    parser.add_argument("--model", help="provider:name, instead of MODEL in .env")
    options = parser.parse_args()

    # Gemini's client repeats a harmless note about each tool's schema on every call.
    logging.getLogger("langchain_google_genai").setLevel(logging.ERROR)
    engine = get_engine()  # also reads .env
    try:
        model = get_model(options.model)
        backup = get_backup_model()
        kitchen = Kitchen.of(engine, find_family(engine, options.family))
    except ModelSetupError as problem:
        raise SystemExit(str(problem)) from None
    except OperationalError:
        raise SystemExit("The database is not running. See Set up in README.md.") from None
    try:
        outcome = await ask(
            " ".join(options.request),
            kitchen,
            model,
            backup=backup,
            on_tool=lambda name: print(f"- {STEPS.get(name, 'Working')}", file=sys.stderr),
        )
    except Exception as problem:  # every provider has its own kinds of error
        raise SystemExit(f"The model failed ({type(problem).__name__}): {problem}") from None
    print(show(outcome))


if __name__ == "__main__":
    asyncio.run(main())
