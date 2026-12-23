"""Every table in the app.

Household tables all carry `family_id`, because every query on them must filter by it.
On `recipes`, an empty `family_id` means the recipe is shared with everyone.
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    MetaData,
    Numeric,
    SmallInteger,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TEXT
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from backend.constants import (
    ALIAS_LANGUAGES,
    ALLERGENS,
    DIET_FLAGS,
    DIETS,
    DIFFICULTIES,
    PRICE_UNITS,
    RECIPE_SOURCES,
    STORAGE_PLACES,
    UNITS,
)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_N_label)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {
        str: TEXT,
        list[str]: ARRAY(TEXT),
        list[int]: ARRAY(SmallInteger),
        datetime: DateTime(timezone=True),
        Decimal: Numeric(12, 3),
        dict: JSONB,
    }


def _quoted(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def one_of(column: str, values: tuple[str, ...]) -> CheckConstraint:
    return CheckConstraint(f"{column} IN ({_quoted(values)})", name=column)


def subset_of(column: str, values: tuple[str, ...]) -> CheckConstraint:
    return CheckConstraint(f"{column} <@ ARRAY[{_quoted(values)}]::text[]", name=column)


def pk() -> Mapped[int]:
    return mapped_column(Identity(), primary_key=True)


def family_fk() -> Mapped[int]:
    return mapped_column(ForeignKey("families.id", ondelete="CASCADE"), index=True)


def created() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())


def empty_list() -> Mapped[list[str]]:
    return mapped_column(server_default=text("'{}'"))


# --- Households ---


class Family(Base):
    __tablename__ = "families"
    id: Mapped[int] = pk()
    name: Mapped[str]
    is_sample: Mapped[bool] = mapped_column(server_default=text("false"))
    weekly_budget: Mapped[Decimal | None]
    created_at: Mapped[datetime] = created()


class User(Base):
    """Someone who logs in. The people being cooked for are in `people`."""

    __tablename__ = "users"
    id: Mapped[int] = pk()
    family_id: Mapped[int] = family_fk()
    email: Mapped[str] = mapped_column(unique=True)
    display_name: Mapped[str]
    created_at: Mapped[datetime] = created()


class Person(Base):
    __tablename__ = "people"
    __table_args__ = (
        one_of("diet", DIETS),
        subset_of("allergies", ALLERGENS),
        # Lets other tables prove that a person belongs to the same family.
        UniqueConstraint("family_id", "id"),
    )
    id: Mapped[int] = pk()
    family_id: Mapped[int] = family_fk()
    name: Mapped[str]
    diet: Mapped[str]
    allergies: Mapped[list[str]] = empty_list()
    language: Mapped[str] = mapped_column(server_default=text("'en'"))
    eating_today: Mapped[bool] = mapped_column(server_default=text("true"))


# --- Ingredients ---


class Ingredient(Base):
    __tablename__ = "ingredients"
    __table_args__ = (
        one_of("base_unit", UNITS),
        subset_of("allergens", ALLERGENS),
        subset_of("possible_allergens", ALLERGENS),
        subset_of("diet_flags", DIET_FLAGS),
        one_of("price_unit", PRICE_UNITS),
        # A price without a date and a source cannot be shown honestly.
        CheckConstraint(
            "num_nulls(price_per_unit, price_unit, price_updated_on, price_source) IN (0, 4)",
            name="price_complete",
        ),
    )
    id: Mapped[int] = pk()
    key: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    section: Mapped[str]
    base_unit: Mapped[str]
    grams_per_piece: Mapped[Decimal | None]
    grams_per_ml: Mapped[Decimal | None]

    # Rupees for one price_unit: kg, litre or piece. Always an estimate.
    price_per_unit: Mapped[Decimal | None]
    price_unit: Mapped[str | None]
    price_updated_on: Mapped[date | None]
    price_source: Mapped[str | None]

    # Days. Empty means "do not store it here" or "not known". Always an estimate.
    shelf_life_room: Mapped[int | None]
    shelf_life_fridge: Mapped[int | None]
    shelf_life_freezer: Mapped[int | None]
    shelf_life_source: Mapped[str | None]

    # Per 100 g. Always an estimate.
    kcal: Mapped[Decimal | None]
    protein: Mapped[Decimal | None]
    carbs: Mapped[Decimal | None]
    fat: Mapped[Decimal | None]
    fibre: Mapped[Decimal | None]
    nutrition_source: Mapped[str | None]

    allergens: Mapped[list[str]]
    # Often, but not always, present. Hing cut with wheat flour is the usual example.
    possible_allergens: Mapped[list[str]]
    diet_flags: Mapped[list[str]]
    # Empty means available all year.
    season_months: Mapped[list[int]]


class IngredientAlias(Base):
    """Every name an ingredient goes by, including its own. One name, one ingredient."""

    __tablename__ = "ingredient_aliases"
    __table_args__ = (one_of("language", ALIAS_LANGUAGES),)
    id: Mapped[int] = pk()
    ingredient_id: Mapped[int] = mapped_column(
        ForeignKey("ingredients.id", ondelete="CASCADE"), index=True
    )
    alias: Mapped[str]
    normalised: Mapped[str] = mapped_column(unique=True)
    language: Mapped[str]


class Substitute(Base):
    __tablename__ = "substitutes"
    __table_args__ = (
        UniqueConstraint("ingredient_id", "substitute_id"),
        CheckConstraint("ingredient_id <> substitute_id", name="different"),
    )
    id: Mapped[int] = pk()
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id", ondelete="CASCADE"))
    substitute_id: Mapped[int] = mapped_column(
        ForeignKey("ingredients.id", ondelete="CASCADE"), index=True
    )
    ratio: Mapped[Decimal] = mapped_column(server_default=text("1"))
    note: Mapped[str | None]


# --- Recipes ---


class Recipe(Base):
    __tablename__ = "recipes"
    __table_args__ = (
        UniqueConstraint("family_id", "slug", postgresql_nulls_not_distinct=True),
        one_of("difficulty", DIFFICULTIES),
        one_of("source", RECIPE_SOURCES),
        CheckConstraint("spice BETWEEN 0 AND 3", name="spice"),
        CheckConstraint("servings > 0", name="servings"),
        CheckConstraint("NOT verified OR source = 'hand-checked'", name="verified_by_person"),
    )
    id: Mapped[int] = pk()
    family_id: Mapped[int | None] = mapped_column(
        ForeignKey("families.id", ondelete="CASCADE"), index=True
    )
    slug: Mapped[str]
    title: Mapped[str]
    aliases: Mapped[list[str]]
    cuisine: Mapped[str] = mapped_column(index=True)
    meal: Mapped[list[str]]
    moods: Mapped[list[str]]
    minutes_prep: Mapped[int]
    minutes_cook: Mapped[int]
    minutes_wait: Mapped[int]
    spice: Mapped[int]
    difficulty: Mapped[str]
    equipment: Mapped[list[str]]
    servings: Mapped[int]
    steps: Mapped[list[dict]] = mapped_column(JSONB)
    tips: Mapped[list[str]]
    storage: Mapped[str]
    source: Mapped[str]
    source_url: Mapped[str | None]
    licence: Mapped[str]
    verified: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = created()


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"
    __table_args__ = (
        one_of("unit", UNITS),
        CheckConstraint("qty > 0", name="qty"),
        UniqueConstraint("recipe_id", "position"),
    )
    id: Mapped[int] = pk()
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"))
    position: Mapped[int]
    # Empty means "not verified": no ingredient matched, so no safety claim can be made.
    ingredient_id: Mapped[int | None] = mapped_column(ForeignKey("ingredients.id"), index=True)
    text: Mapped[str]
    qty: Mapped[Decimal]
    unit: Mapped[str]
    prep: Mapped[str | None]
    optional: Mapped[bool] = mapped_column(server_default=text("false"))


class RecipeEmbedding(Base):
    """Stays empty until Phase 7. The vector size is fixed once a model is chosen."""

    __tablename__ = "recipe_embeddings"
    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"), primary_key=True
    )
    model: Mapped[str] = mapped_column(primary_key=True)
    content: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(Vector())
    created_at: Mapped[datetime] = created()


class FestivalMenu(Base):
    __tablename__ = "festival_menus"
    id: Mapped[int] = pk()
    slug: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    description: Mapped[str]
    is_fast: Mapped[bool] = mapped_column(server_default=text("false"))


class FestivalMenuRecipe(Base):
    __tablename__ = "festival_menu_recipes"
    menu_id: Mapped[int] = mapped_column(
        ForeignKey("festival_menus.id", ondelete="CASCADE"), primary_key=True
    )
    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    position: Mapped[int]


class CookingFix(Base):
    __tablename__ = "cooking_fixes"
    id: Mapped[int] = pk()
    problem: Mapped[str] = mapped_column(unique=True)
    keywords: Mapped[list[str]] = empty_list()
    fix: Mapped[str]


# --- What a household owns, buys, plans and cooks ---


class PantryItem(Base):
    __tablename__ = "pantry_items"
    __table_args__ = (
        one_of("unit", UNITS),
        one_of("place", STORAGE_PLACES),
        CheckConstraint("qty >= 0", name="qty"),
        Index("ix_pantry_items_family_id_expires_on", "family_id", "expires_on"),
    )
    id: Mapped[int] = pk()
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    ingredient_id: Mapped[int | None] = mapped_column(ForeignKey("ingredients.id"), index=True)
    label: Mapped[str]
    qty: Mapped[Decimal]
    unit: Mapped[str]
    place: Mapped[str]
    bought_on: Mapped[date | None]
    expires_on: Mapped[date | None]
    expiry_is_estimate: Mapped[bool] = mapped_column(server_default=text("true"))
    low_stock_below: Mapped[Decimal | None]
    created_at: Mapped[datetime] = created()


class ShoppingItem(Base):
    __tablename__ = "shopping_items"
    __table_args__ = (one_of("unit", UNITS), CheckConstraint("qty > 0", name="qty"))
    id: Mapped[int] = pk()
    family_id: Mapped[int] = family_fk()
    ingredient_id: Mapped[int | None] = mapped_column(ForeignKey("ingredients.id"), index=True)
    recipe_id: Mapped[int | None] = mapped_column(ForeignKey("recipes.id", ondelete="SET NULL"))
    label: Mapped[str]
    qty: Mapped[Decimal]
    unit: Mapped[str]
    estimated_cost: Mapped[Decimal | None]
    ticked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created()


class Rating(Base):
    __tablename__ = "ratings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["family_id", "person_id"], ["people.family_id", "people.id"], ondelete="CASCADE"
        ),
        UniqueConstraint("person_id", "recipe_id"),
        CheckConstraint("stars BETWEEN 1 AND 5", name="stars"),
    )
    id: Mapped[int] = pk()
    family_id: Mapped[int] = family_fk()
    person_id: Mapped[int]
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"))
    stars: Mapped[int]
    rated_at: Mapped[datetime] = created()


class MealPlan(Base):
    __tablename__ = "meal_plans"
    __table_args__ = (UniqueConstraint("family_id", "planned_for", "meal", "recipe_id"),)
    id: Mapped[int] = pk()
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    planned_for: Mapped[date]
    meal: Mapped[str]
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"))
    servings: Mapped[int]


class CookedLog(Base):
    __tablename__ = "cooked_log"
    __table_args__ = (Index("ix_cooked_log_family_id_cooked_on", "family_id", "cooked_on"),)
    id: Mapped[int] = pk()
    family_id: Mapped[int] = mapped_column(ForeignKey("families.id", ondelete="CASCADE"))
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"))
    cooked_on: Mapped[date]
    servings: Mapped[int]


class WasteLog(Base):
    __tablename__ = "waste_log"
    __table_args__ = (one_of("unit", UNITS),)
    id: Mapped[int] = pk()
    family_id: Mapped[int] = family_fk()
    ingredient_id: Mapped[int | None] = mapped_column(ForeignKey("ingredients.id"))
    label: Mapped[str]
    qty: Mapped[Decimal]
    unit: Mapped[str]
    estimated_cost: Mapped[Decimal | None]
    wasted_on: Mapped[date]


class ChangeHistory(Base):
    """One row per changed row, so any change can be undone. `batch_id` groups one action."""

    __tablename__ = "change_history"
    __table_args__ = (one_of("action", ("insert", "update", "delete")),)
    id: Mapped[int] = pk()
    family_id: Mapped[int] = family_fk()
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    batch_id: Mapped[UUID] = mapped_column(index=True)
    table_name: Mapped[str]
    row_id: Mapped[int]
    action: Mapped[str]
    before: Mapped[dict | None]
    after: Mapped[dict | None]
    changed_at: Mapped[datetime] = created()
    undone_at: Mapped[datetime | None]
