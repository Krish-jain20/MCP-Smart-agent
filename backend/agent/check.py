"""Check what the model chose. It cannot skip this, and its opinion is not asked."""

from dataclasses import dataclass, field

from sqlalchemy import select

from backend.agent.choose import Answer
from backend.db.models import Recipe
from backend.db.rules_input import load_catalogue, visible_to
from backend.mcp_servers.common import Kitchen
from backend.mcp_servers.recipes import Summary, check_recipes
from backend.rules import Limits, parse_request
from backend.rules.scan import words_of


@dataclass(frozen=True)
class Dish:
    facts: Summary
    why: str


@dataclass(frozen=True)
class Checked:
    good: list[Dish]
    # Recipe id, and why it failed.
    bad: dict[int, list[str]] = field(default_factory=dict)


def limits_of(requests: list[str], kitchen: Kitchen) -> Limits:
    """Everything the person has asked for in this chat, read by code."""
    limits = Limits()
    with kitchen.begin() as connection:
        catalogue = load_catalogue(connection)
    for request in requests:
        limits = limits.then(parse_request(request, catalogue))
    return limits


def check_picks(answer: Answer, limits: Limits, kitchen: Kitchen) -> Checked:
    why = {pick.recipe_id: pick.why for pick in reversed(answer.picks)}
    ids = list(dict.fromkeys(pick.recipe_id for pick in answer.picks))
    facts = check_recipes(kitchen, ids, limits)
    return Checked(
        good=[Dish(facts[i], why[i]) for i in ids if i in facts and facts[i].suitable],
        bad={
            i: facts[i].problems if i in facts else ["there is no recipe with this id"]
            for i in ids
            if i not in facts or not facts[i].suitable
        },
    )


def named_but_unsuitable(
    reply: str, dishes: list[Dish], limits: Limits, kitchen: Kitchen
) -> list[str]:
    """A model can also suggest a dish in passing, inside a sentence. Say so if it is unsuitable."""
    with kitchen.begin() as connection:
        titles = connection.execute(
            select(Recipe.id, Recipe.title).where(visible_to(kitchen.family_id))
        ).all()
    shown = {dish.facts.id for dish in dishes}
    text = " ".join(words_of(" . ".join([reply, *(dish.why for dish in dishes)])))
    named = [
        i
        for i, title in titles
        if i not in shown and f" {' '.join(words_of(title))} " in f" {text} "
    ]
    return [
        f"{facts.title} is mentioned above but is not suitable: {'; '.join(facts.problems[:3])}."
        for facts in check_recipes(kitchen, named, limits).values()
        if not facts.suitable
    ]
