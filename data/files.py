"""Read the data files and check that they agree with each other. No database needed."""

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from backend.text import normalise
from backend.units import UnitError, to_grams
from data.schemas import IngredientFile, RecipeFile, SubstituteFile

DATA_DIR = Path(__file__).parent

# Words that mean several different ingredients. Matching one would be a guess.
TOO_VAGUE = {
    "dal", "chilli", "chili", "mirch", "mirchi", "pepper", "masala", "coriander", "dhania", "methi",
    "chana", "flour", "nuts", "cheese", "beans", "lentils", "herbs", "sauce",
    "chutney", "stock", "meat", "fish", "chicken", "noodles",
}  # fmt: skip

# "200 g", "1.2 litres": the amount a person reads, checked against the stored quantity.
MEASURE = re.compile(r"(\d+(?:\.\d+)?) (g|ml|litres?)\b")


class DataError(Exception):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


@dataclass
class DataSet:
    ingredients: dict[str, IngredientFile]
    recipes: dict[str, RecipeFile]
    # normalised alias -> ingredient key
    names: dict[str, str]
    substitutes: list[SubstituteFile] = field(default_factory=list)


def all_names(ingredient: IngredientFile) -> list[tuple[str, str]]:
    """(name, language) for the ingredient's own name and every alias."""
    named = [(ingredient.name, "en")]
    for language in ("en", "indian", "hi"):
        named += [(alias, language) for alias in getattr(ingredient.aliases, language)]
    return named


def _parse(model, raw: dict, where: str, problems: list[str]):
    try:
        return model.model_validate(raw)
    except ValidationError as error:
        for e in error.errors():
            problems.append(f"{where}: {'.'.join(map(str, e['loc'])) or 'record'}: {e['msg']}")
        return None


def longest_match(text: str, names: dict[str, str]) -> str | None:
    """The ingredient whose name is the longest run of whole words in `text`.

    Longest first, so that "coconut milk" is never read as "milk".
    """
    words = normalise(text).split()
    for size in range(len(words), 0, -1):
        for start in range(len(words) - size + 1):
            key = names.get(" ".join(words[start : start + size]))
            if key:
                return key
    return None


def build_names(ingredients: dict[str, IngredientFile], problems: list[str]) -> dict[str, str]:
    names: dict[str, str] = {}
    for key, ingredient in ingredients.items():
        for name, _ in all_names(ingredient):
            word = normalise(name)
            if word in TOO_VAGUE:
                problems.append(f"{key}: alias {name!r} is too vague")
            elif word in names:
                problems.append(f"{key}: alias {name!r} already belongs to {names[word]}")
            else:
                names[word] = key
    return names


def check_recipe(recipe: RecipeFile, data: DataSet) -> list[str]:
    problems = []
    flags: set[str] = set()
    counts = Counter(line.ingredient for line in recipe.ingredients)
    problems += [f"{key} is listed {n} times" for key, n in counts.items() if n > 1]

    for line in recipe.ingredients:
        ingredient = data.ingredients.get(line.ingredient)
        if ingredient is None:
            problems.append(f"{line.text!r}: no ingredient {line.ingredient!r}")
            continue
        flags |= set(ingredient.diet_flags)

        named = longest_match(line.text, data.names)
        if named != line.ingredient:
            problems.append(f"{line.text!r} is linked to {line.ingredient} but names {named}")
        try:
            to_grams(
                line.qty,
                line.unit,
                grams_per_piece=ingredient.grams_per_piece,
                grams_per_ml=ingredient.grams_per_ml,
            )
        except UnitError as error:
            problems.append(f"{line.text!r}: {error}")

        written = MEASURE.search(line.text)
        if written:
            amount, unit = float(written[1]), written[2]
            if unit.startswith("litre"):
                amount, unit = amount * 1000, "ml"
            if (amount, unit) != (line.qty, line.unit):
                problems.append(f"{line.text!r} does not agree with {line.qty} {line.unit}")

    steps = " ".join(step.text.lower() for step in recipe.steps)
    if flags & {"meat", "seafood", "egg"} and "cooked through" not in steps:
        problems.append("a meat, fish or egg recipe must say 'cooked through'")
    return problems


def read_all(folder: Path = DATA_DIR) -> DataSet:
    """Read everything, or raise DataError listing every problem at once."""
    problems: list[str] = []
    ingredients: dict[str, IngredientFile] = {}
    for raw in json.loads((folder / "ingredients.json").read_text(encoding="utf-8")):
        where = f"ingredient {raw.get('key', '?')}"
        ingredient = _parse(IngredientFile, raw, where, problems)
        if ingredient is None:
            continue
        if ingredient.key in ingredients:
            problems.append(f"{where}: key is used twice")
        ingredients[ingredient.key] = ingredient

    data = DataSet(ingredients, {}, build_names(ingredients, problems))
    for path in sorted((folder / "recipes").glob("*.json")):
        recipe = _parse(
            RecipeFile, json.loads(path.read_text(encoding="utf-8")), path.name, problems
        )
        if recipe is None:
            continue
        if recipe.slug != path.stem:
            problems.append(f"{path.name}: slug is {recipe.slug!r}")
        data.recipes[recipe.slug] = recipe
        problems += [f"{path.name}: {p}" for p in check_recipe(recipe, data)]

    pairs = set()
    for raw in json.loads((folder / "substitutes.json").read_text(encoding="utf-8")):
        where = f"substitute {raw.get('ingredient', '?')} -> {raw.get('substitute', '?')}"
        swap = _parse(SubstituteFile, raw, where, problems)
        if swap is None:
            continue
        pair = (swap.ingredient, swap.substitute)
        problems += [f"{where}: no ingredient {key!r}" for key in pair if key not in ingredients]
        if pair[0] == pair[1] or pair in pairs:
            problems.append(f"{where}: repeated, or the same ingredient twice")
        pairs.add(pair)
        data.substitutes.append(swap)

    if problems:
        raise DataError(problems)
    return data
