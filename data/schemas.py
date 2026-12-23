"""The shape of the JSON files in this folder. Loading fails on anything that does not fit."""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.constants import (
    ALLERGENS,
    CUISINES,
    DIET_FLAGS,
    DIFFICULTIES,
    EQUIPMENT,
    MEALS,
    PRICE_UNITS,
    RECIPE_SOURCES,
    SECTIONS,
    UNITS,
)

Key = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
Text = Annotated[str, Field(min_length=1)]
Positive = Annotated[float, Field(gt=0)]
NotNegative = Annotated[float, Field(ge=0)]
Percent = Annotated[float, Field(ge=0, le=100)]
Days = Annotated[int, Field(gt=0)]
Minutes = Annotated[int, Field(ge=0)]
Month = Annotated[int, Field(ge=1, le=12)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Aliases(Strict):
    en: list[Text]
    indian: list[Text]
    hi: list[Text]


class Price(Strict):
    """Rupees for one unit."""

    per_unit: Positive
    unit: Literal[PRICE_UNITS]
    updated_on: date
    source: Text


class ShelfLife(Strict):
    room: Days | None
    fridge: Days | None
    freezer: Days | None
    source: Text


class Nutrition(Strict):
    """Per 100 g."""

    kcal: Annotated[float, Field(ge=0, le=902)]
    protein: Percent
    carbs: Percent
    fat: Percent
    fibre: Percent | None
    source: Text


class IngredientFile(Strict):
    key: Key
    name: Text
    aliases: Aliases
    section: Literal[SECTIONS]
    base_unit: Literal[UNITS]
    grams_per_piece: Positive | None
    grams_per_ml: Positive | None
    price: Price | None
    shelf_life_days: ShelfLife
    nutrition: Nutrition | None
    # Required, so that "none" is always written down as [] and never just forgotten.
    allergens: list[Literal[ALLERGENS]]
    possible_allergens: list[Literal[ALLERGENS]]
    diet_flags: list[Literal[DIET_FLAGS]]
    season_months: list[Month]

    @model_validator(mode="after")
    def check(self) -> Self:
        if set(self.allergens) & set(self.possible_allergens):
            raise ValueError("an allergen is listed as both certain and possible")
        # Allergens and diet flags describe the same facts twice, so they must agree.
        for allergen, flag in (("dairy", "dairy"), ("egg", "egg")):
            if (allergen in self.allergens) != (flag in self.diet_flags):
                raise ValueError(f"allergen {allergen!r} and diet flag {flag!r} disagree")
        if {"fish", "shellfish"} & set(self.allergens) and "seafood" not in self.diet_flags:
            raise ValueError("fish and shellfish need the 'seafood' diet flag")
        if self.base_unit == "piece" and self.grams_per_piece is None:
            raise ValueError("base_unit 'piece' needs grams_per_piece")
        if self.base_unit == "ml" and self.grams_per_ml is None:
            raise ValueError("base_unit 'ml' needs grams_per_ml")
        return self


class SubstituteFile(Strict):
    """`ratio` is grams of the substitute for each gram of the ingredient."""

    ingredient: Key
    substitute: Key
    ratio: Positive
    note: Text


class RecipeMinutes(Strict):
    prep: Minutes
    cook: Minutes
    wait: Minutes


class RecipeLine(Strict):
    ingredient: Key
    text: Text
    qty: Positive
    unit: Literal[UNITS]
    prep: Text | None
    optional: bool


class Step(Strict):
    text: Text
    timer_seconds: Annotated[int, Field(gt=0)] | None


class RecipeFile(Strict):
    slug: Slug
    title: Text
    aliases: list[Text]
    cuisine: Literal[CUISINES]
    meal: Annotated[list[Literal[MEALS]], Field(min_length=1)]
    moods: list[Text]
    minutes: RecipeMinutes
    spice: Annotated[int, Field(ge=0, le=3)]
    difficulty: Literal[DIFFICULTIES]
    equipment: Annotated[list[Literal[EQUIPMENT]], Field(min_length=1)]
    servings: Annotated[int, Field(gt=0)]
    ingredients: Annotated[list[RecipeLine], Field(min_length=1)]
    steps: Annotated[list[Step], Field(min_length=1)]
    tips: list[Text]
    storage: Text
    source: Literal[RECIPE_SOURCES]
    source_url: str | None
    licence: Text
    verified: bool

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.verified and self.source != "hand-checked":
            raise ValueError("only a hand-checked recipe can be verified")
        return self
