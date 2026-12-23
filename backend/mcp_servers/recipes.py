"""Find and save recipes: `uv run python -m backend.mcp_servers.recipes`.

Every recipe is checked for the people eating today, whatever its source.
"""

import re
from collections import Counter
from dataclasses import replace
from datetime import timedelta
from typing import Annotated, Any, Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, func, insert, or_, select

from backend.constants import CUISINES, DIFFICULTIES, EQUIPMENT, MEALS
from backend.db.models import (
    CookedLog,
    Ingredient,
    PantryItem,
    Rating,
    Recipe,
    RecipeIngredient,
    Substitute,
)
from backend.db.rules_input import load_catalogue, load_diners, load_recipes, visible_to
from backend.mcp_servers.common import (
    READ,
    WRITE,
    Kitchen,
    Name,
    Quantity,
    UnitName,
    find_ingredient,
    finish,
    grams,
    make_server,
    run,
    standard_amount,
)
from backend.mcp_servers.pantry import USE_SOON_DAYS, pantry_rows
from backend.rules import FORBIDDEN, Catalogue, Diner, Limits, Verdict, check_recipe, parse_request
from backend.rules import Recipe as RuleRecipe
from backend.rules.scan import words_of
from backend.rules.vocabulary import FREE_KEYS

LABELS = {
    "hand-checked": "Checked by a person",
    "draft": "Draft, not tested",
    "imported": "Imported, not tested",
    "ai-created": "AI-created, not tested",
}
RECENT_DAYS = 7

Cuisine = Literal[CUISINES]
Meal = Literal[MEALS]
Equipment = Literal[EQUIPMENT]


class Minutes(BaseModel):
    prep: int
    cook: int
    wait: int = Field(description="Soaking, rising or chilling. Always mention it")
    total: int


class Summary(BaseModel):
    id: int
    title: str
    cuisine: str
    minutes: Minutes
    servings: int
    spice: int
    label: str = Field(description="How far the recipe can be trusted. Always show it")
    suitable: bool = Field(description="True only if every check passed for the people eating")
    problems: list[str]
    notes: list[str]
    uses_soon: list[str] = Field(description="Food at home that should be used soon")
    missing: list[str] = Field(description="Needed, but not at home in a large enough amount")
    family_rating: float | None
    cooked_recently: bool


class SearchResult(BaseModel):
    recipes: list[Summary]
    checked_for: list[str]
    blocked: int = Field(description="Matching recipes that failed a check")
    blocked_reasons: dict[str, int]
    note: str | None = Field(description="Why nothing was found, if nothing was")


class RecipeLine(BaseModel):
    text: str = Field(description="As written, for the original number of servings")
    ingredient: str | None = Field(description="Empty if not verified")
    qty: float
    unit: str
    prep: str | None
    optional: bool


class StepText(BaseModel):
    text: str
    timer_seconds: int | None = None


class FullRecipe(BaseModel):
    summary: Summary
    servings: int
    ingredients: list[RecipeLine] = Field(description="qty is scaled to the servings asked for")
    steps: list[StepText]
    equipment: list[str]
    tips: list[str]
    storage: str
    source_url: str | None
    licence: str


class Swap(BaseModel):
    name: str
    grams_per_100g: float = Field(description="Grams to use in place of 100 g")
    note: str | None
    suitable: bool
    problems: list[str]


class Swaps(BaseModel):
    ingredient: str
    substitutes: list[Swap]
    note: str


class NewLine(BaseModel):
    text: Name
    qty: Quantity
    unit: UnitName
    prep: Annotated[str, Field(max_length=200)] | None = None
    optional: bool = False


class NewStep(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=1000)]
    timer_seconds: Annotated[int, Field(gt=0, le=172_800)] | None = None


class NewRecipe(BaseModel):
    # So a caller that sends "verified" is told no, and does not think it worked.
    model_config = ConfigDict(extra="forbid")

    title: Name
    cuisine: Annotated[str, Field(min_length=1, max_length=60)]
    meal: Annotated[list[Meal], Field(min_length=1)]
    minutes_prep: Annotated[int, Field(ge=0, le=10_000)]
    minutes_cook: Annotated[int, Field(ge=0, le=10_000)]
    minutes_wait: Annotated[int, Field(ge=0, le=10_000)]
    servings: Annotated[int, Field(gt=0, le=100)]
    ingredients: Annotated[list[NewLine], Field(min_length=1, max_length=60)]
    steps: Annotated[list[NewStep], Field(min_length=1, max_length=60)]
    spice: Annotated[int, Field(ge=0, le=3)] = 1
    difficulty: Literal[DIFFICULTIES] = "medium"
    equipment: list[Equipment] = ["stove"]
    tips: Annotated[list[Annotated[str, Field(max_length=500)]], Field(max_length=20)] = []
    storage: Annotated[str, Field(max_length=300)] = "Refrigerate and use within 1 day"
    source: Literal["ai-created", "imported"]
    source_url: Annotated[str, Field(max_length=500, pattern=r"^https?://")] | None = None
    licence: Annotated[str, Field(max_length=200)] | None = None


class Saved(BaseModel):
    id: int
    title: str
    label: str
    not_verified: list[str] = Field(description="Lines that matched no known ingredient")


class _Home:
    """What the family has, and how it has liked and cooked each recipe."""

    def __init__(self, connection: Connection, kitchen: Kitchen):
        today = kitchen.today()
        self.stock: Counter[str] = Counter()
        self.soon: dict[str, str] = {}
        # Food past its date does not count as food you have.
        for row in pantry_rows(
            connection,
            kitchen.family_id,
            PantryItem.qty > 0,
            or_(PantryItem.expires_on.is_(None), PantryItem.expires_on >= today),
        ):
            if row.key is None:
                continue
            self.stock[row.key] += grams(row.qty, row.unit, row) or 0
            if row.expires_on and (row.expires_on - today).days <= USE_SOON_DAYS:
                self.soon[row.key] = row.label
        self.ratings = {
            recipe_id: float(average)
            for recipe_id, average in connection.execute(
                select(Rating.recipe_id, func.avg(Rating.stars))
                .where(Rating.family_id == kitchen.family_id)
                .group_by(Rating.recipe_id)
            )
        }
        self.recent = set(
            connection.scalars(
                select(CookedLog.recipe_id).where(
                    CookedLog.family_id == kitchen.family_id,
                    CookedLog.cooked_on >= today - timedelta(days=RECENT_DAYS),
                )
            )
        )


def _summary(
    row: Any, recipe: RuleRecipe, verdict: Verdict, home: _Home, catalogue: Catalogue, people: int
) -> Summary:
    needed: Counter[str] = Counter()
    missing, uses_soon = [], []
    for line in recipe.lines:
        if line.ingredient in FREE_KEYS:
            continue
        if line.ingredient in home.soon:
            uses_soon.append(home.soon[line.ingredient])
        if line.optional:
            continue
        if line.ingredient is None:
            missing.append(line.text)
            continue
        item = catalogue.ingredients[line.ingredient]
        needed[line.ingredient] += grams(line.qty, line.unit, item) or 0
    for key, amount in needed.items():
        have = home.stock.get(key, 0)
        if not have or have + 0.5 < amount * people / recipe.servings:
            missing.append(catalogue.ingredients[key].names[0])
    return Summary(
        id=row.id,
        title=row.title,
        cuisine=row.cuisine,
        minutes=Minutes(
            prep=row.minutes_prep,
            cook=row.minutes_cook,
            wait=row.minutes_wait,
            total=row.minutes_prep + row.minutes_cook + row.minutes_wait,
        ),
        servings=row.servings,
        spice=row.spice,
        label=LABELS[row.source],
        suitable=verdict.passed,
        problems=[reason for result in verdict.problems for reason in result.reasons],
        notes=[result.note for result in verdict.results if result.note],
        uses_soon=list(dict.fromkeys(uses_soon)),
        missing=list(dict.fromkeys(missing)),
        family_rating=home.ratings.get(row.id),
        cooked_recently=row.id in home.recent,
    )


def _text_score(wanted: list[str], row: Any, recipe: RuleRecipe, catalogue: Catalogue) -> int:
    title = set(words_of(" ".join([row.title, *row.aliases])))
    other = set(words_of(" ".join([row.cuisine, *row.meal, *row.moods])))
    for line in recipe.lines:
        other |= set(words_of(line.text))
        if line.ingredient:
            other |= {w for n in catalogue.ingredients[line.ingredient].names for w in words_of(n)}
    return sum(3 if word in title else 1 for word in wanted if word in title | other)


def _limits(typed: Limits, max_minutes: int | None, max_rupees: float | None) -> Limits:
    """What the person typed, made stricter by the filters but never looser."""
    minutes = [m for m in (typed.max_minutes, max_minutes) if m is not None]
    if max_rupees is not None and typed.max_rupees is None:
        typed = replace(typed, max_rupees=max_rupees)
    elif max_rupees is not None and not typed.per_person:
        typed = replace(typed, max_rupees=min(typed.max_rupees, max_rupees))
    return replace(typed, max_minutes=min(minutes, default=None))


def _diners(connection: Connection, kitchen: Kitchen) -> list[Diner]:
    diners = list(load_diners(connection, kitchen.family_id))
    if not diners:
        raise ToolError("Add the people in the family first, so that recipes can be checked.")
    return diners


def check_recipes(kitchen: Kitchen, ids: list[int], limits: Limits) -> dict[int, Summary]:
    """Check some recipes again, for whoever is eating today. Unknown ids are left out."""
    if not ids:
        return {}
    with kitchen.begin() as connection:
        rows = connection.execute(
            select(Recipe.__table__).where(Recipe.id.in_(ids), visible_to(kitchen.family_id))
        ).all()
        catalogue = load_catalogue(connection)
        found = load_recipes(connection, kitchen.family_id, ids)
        diners = _diners(connection, kitchen)
        home = _Home(connection, kitchen)
    return {
        row.id: _summary(
            row,
            found[row.id],
            check_recipe(found[row.id], diners, limits, catalogue),
            home,
            catalogue,
            len(diners),
        )
        for row in rows
    }


# Words in a search that say nothing about the food.
_IGNORED = set(
    "a an the of and or with for some something want make cook dish recipe food me us i we my to in"
    " using please can what tonight today".split()
)


def build(kitchen: Kitchen, *, allow_writes: bool = False) -> FastMCP:
    server = make_server(
        "Recipes",
        "Recipes, checked for the people eating today. Never offer one that is not suitable. "
        "Always show its label. Costs are estimates.",
    )

    @server.tool(**READ)
    def search_recipes(
        query: Annotated[
            str, Field(description="Dish, ingredient, cuisine or mood", max_length=200)
        ] = "",
        request: Annotated[
            str,
            Field(
                description="The person's own words, copied exactly. Limits in them are applied: "
                "time, budget, diet, and things to avoid",
                max_length=2000,
            ),
        ] = "",
        cuisine: Cuisine | None = None,
        meal: Meal | None = None,
        equipment: Annotated[
            list[Equipment] | None, Field(description="All the equipment the family has")
        ] = None,
        max_minutes: Annotated[int | None, Field(gt=0, description="Includes waiting")] = None,
        max_rupees: Annotated[float | None, Field(gt=0, description="For the whole dish")] = None,
        max_spice: Annotated[int | None, Field(ge=0, le=3)] = None,
        include_unsuitable: Annotated[
            bool, Field(description="Also return recipes that failed a check, with the reasons")
        ] = False,
        limit: Annotated[int, Field(ge=1, le=50)] = 10,
    ) -> SearchResult:
        """Search saved recipes. Best first: food to use soon, food at home, ratings, then time."""
        where = [visible_to(kitchen.family_id)]
        if cuisine:
            where.append(Recipe.cuisine == cuisine)
        if meal:
            where.append(Recipe.meal.contains([meal]))
        if max_spice is not None:
            where.append(Recipe.spice <= max_spice)
        if equipment is not None:
            where.append(Recipe.equipment.contained_by([*equipment, "none"]))
        wanted = [w for w in dict.fromkeys(words_of(query)) if w not in _IGNORED]

        with kitchen.begin() as connection:
            rows = connection.execute(select(Recipe.__table__).where(*where)).all()
            catalogue = load_catalogue(connection)
            recipes = load_recipes(connection, kitchen.family_id, [r.id for r in rows])
            diners = _diners(connection, kitchen)
            home = _Home(connection, kitchen)
        limits = _limits(parse_request(request, catalogue), max_minutes, max_rupees)

        found: list[tuple[int, Summary]] = []
        blocked, reasons = 0, Counter()
        for row in rows:
            recipe = recipes[row.id]
            score = _text_score(wanted, row, recipe, catalogue) if wanted else 0
            if wanted and not score:
                continue
            verdict = check_recipe(recipe, diners, limits, catalogue)
            if not verdict.passed:
                blocked += 1
                reasons.update(result.check for result in verdict.problems)
                if not include_unsuitable:
                    continue
            found.append((score, _summary(row, recipe, verdict, home, catalogue, len(diners))))

        found.sort(
            key=lambda pair: (
                not pair[1].suitable,
                -pair[0],
                -len(pair[1].uses_soon),
                len(pair[1].missing),
                -(pair[1].family_rating or 3),
                pair[1].cooked_recently,
                pair[1].minutes.total,
                pair[1].id,
            )
        )
        note = None
        if not found and blocked:
            note = "Saved recipes matched, but none suits everyone eating and every limit."
        elif not found and wanted:
            note = f"No saved recipe matches {query!r}. Leave query empty to see what is suitable."
        elif not found:
            note = "No saved recipe matches these filters."
        return SearchResult(
            note=note,
            recipes=[summary for _, summary in found[:limit]],
            checked_for=[d.name for d in diners],
            blocked=blocked,
            blocked_reasons=dict(reasons),
        )

    @server.tool(**READ)
    def get_recipe(
        recipe_id: int, servings: Annotated[int | None, Field(gt=0, le=100)] = None
    ) -> FullRecipe:
        """Get one recipe in full, with amounts scaled to the servings asked for."""
        with kitchen.begin() as connection:
            row = connection.execute(
                select(Recipe.__table__).where(
                    Recipe.id == recipe_id, visible_to(kitchen.family_id)
                )
            ).one_or_none()
            if row is None:
                raise ToolError(f"There is no recipe {recipe_id}.")
            catalogue = load_catalogue(connection)
            recipe = load_recipes(connection, kitchen.family_id, [recipe_id])[recipe_id]
            diners = _diners(connection, kitchen)
            home = _Home(connection, kitchen)
        verdict = check_recipe(recipe, diners, Limits(), catalogue)
        people = servings or row.servings
        return FullRecipe(
            summary=_summary(row, recipe, verdict, home, catalogue, people),
            servings=people,
            ingredients=[
                RecipeLine(
                    text=line.text,
                    ingredient=line.ingredient,
                    qty=round(line.qty * people / row.servings, 2),
                    unit=line.unit,
                    prep=line.prep,
                    optional=line.optional,
                )
                for line in recipe.lines
            ],
            steps=[StepText(**step) for step in row.steps],
            equipment=row.equipment,
            tips=row.tips,
            storage=row.storage,
            source_url=row.source_url,
            licence=row.licence,
        )

    @server.tool(**READ)
    def find_substitute(ingredient: Name) -> Swaps:
        """Find what can replace an ingredient, checked for the people eating today."""
        with kitchen.begin() as connection:
            catalogue = load_catalogue(connection)
            found = find_ingredient(connection, catalogue, ingredient)
            if found is None:
                raise ToolError(f"We do not know the ingredient {ingredient!r}.")
            diners = _diners(connection, kitchen)
            rows = connection.execute(
                select(Ingredient.key, Ingredient.name, Substitute.ratio, Substitute.note)
                .join(Ingredient, Ingredient.id == Substitute.substitute_id)
                .where(Substitute.ingredient_id == found.id)
                .order_by(Substitute.id)
            ).all()

        swaps = []
        for row in rows:
            food = catalogue.food(row.key)
            problems = []
            for diner in diners:
                problems += [
                    f"{diner.name}: contains {a}" for a in diner.allergies & food.allergens
                ]
                problems += [
                    f"{diner.name}: may contain {a}"
                    for a in diner.allergies & food.possible_allergens
                ]
                if food.diet_flags & FORBIDDEN[diner.diet]:
                    problems.append(f"{diner.name}: not {diner.diet}")
            swaps.append(
                Swap(
                    name=row.name,
                    grams_per_100g=float(row.ratio * 100),
                    note=row.note,
                    suitable=not problems,
                    problems=sorted(problems),
                )
            )
        swaps.sort(key=lambda s: not s.suitable)
        note = "Amounts are rough. Check the whole recipe again after a swap."
        if not any(s.suitable for s in swaps):
            note = "We have no substitute that suits everyone eating. Do not invent one as safe."
        return Swaps(ingredient=found.name, substitutes=swaps, note=note)

    @server.tool(**WRITE)
    def save_recipe(recipe: NewRecipe) -> Saved:
        """Save a new recipe for this family. Call only after the person approves."""
        if recipe.source == "imported" and not (recipe.source_url and recipe.licence):
            raise ToolError("An imported recipe needs its source_url and licence.")
        with kitchen.begin() as connection:
            changes = kitchen.changes(connection)
            catalogue = load_catalogue(connection)
            slug = re.sub(r"[^a-z0-9]+", "-", recipe.title.lower()).strip("-") or "recipe"
            taken = set(
                connection.scalars(select(Recipe.slug).where(Recipe.family_id == kitchen.family_id))
            )
            number, unique = 1, slug
            while unique in taken:
                number += 1
                unique = f"{slug}-{number}"

            new_id = changes.insert(
                Recipe,
                slug=unique,
                aliases=[],
                moods=[],
                # Only a person reading it can make a recipe "verified".
                verified=False,
                steps=[step.model_dump() for step in recipe.steps],
                licence=recipe.licence or "own",
                **recipe.model_dump(exclude={"ingredients", "steps", "licence"}),
            )
            not_verified, lines = [], []
            for position, line in enumerate(recipe.ingredients, start=1):
                found = find_ingredient(connection, catalogue, line.text)
                if found is None:
                    not_verified.append(line.text)
                qty, unit = standard_amount(line.qty, line.unit)
                lines.append(
                    {
                        "recipe_id": new_id,
                        "position": position,
                        "ingredient_id": found.id if found else None,
                        "text": line.text,
                        "qty": qty,
                        "unit": unit,
                        "prep": line.prep,
                        "optional": line.optional,
                    }
                )
            connection.execute(insert(RecipeIngredient), lines)
        return Saved(
            id=new_id, title=recipe.title, label=LABELS[recipe.source], not_verified=not_verified
        )

    return finish(server, allow_writes=allow_writes)


if __name__ == "__main__":
    run(build)
