from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from enum import Enum

from backend.constants import ALLERGENS, DIETS


class Status(Enum):
    PASS = "pass"
    FAIL = "fail"
    # Something could not be understood. Treated as a failure, never as a pass.
    NOT_VERIFIED = "not verified"


@dataclass(frozen=True)
class Result:
    check: str
    status: Status
    reasons: tuple[str, ...] = ()
    # Something to show the person even when the check passes.
    note: str = ""

    @property
    def passed(self) -> bool:
        return self.status is Status.PASS

    @property
    def reason(self) -> str:
        return "; ".join(self.reasons)


@dataclass(frozen=True)
class Verdict:
    results: tuple[Result, ...]

    @property
    def problems(self) -> tuple[Result, ...]:
        return tuple(r for r in self.results if not r.passed)

    @property
    def passed(self) -> bool:
        return bool(self.results) and not self.problems


@dataclass(frozen=True)
class Ingredient:
    """What the ingredient table says about one ingredient."""

    key: str
    names: tuple[str, ...]
    allergens: frozenset[str]
    possible_allergens: frozenset[str]
    diet_flags: frozenset[str]
    grams_per_piece: float | None = None
    grams_per_ml: float | None = None
    price_per_unit: float | None = None
    price_unit: str | None = None


@dataclass(frozen=True)
class Line:
    text: str
    qty: float
    unit: str
    # The key of the matching ingredient, if someone has matched it. The text is still checked.
    ingredient: str | None = None
    prep: str | None = None
    optional: bool = False


@dataclass(frozen=True)
class Recipe:
    """A recipe from any source: saved, imported, or written by a model a second ago."""

    title: str
    lines: tuple[Line, ...]
    steps: tuple[str, ...]
    minutes_prep: int
    minutes_cook: int
    minutes_wait: int
    servings: int
    timer_seconds: tuple[int, ...] = ()
    tips: tuple[str, ...] = ()

    def with_timers(self, seconds: Iterable[int]) -> "Recipe":
        return replace(self, timer_seconds=tuple(seconds))


@dataclass(frozen=True)
class Diner:
    name: str
    diet: str
    allergies: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        # A diet or allergy with no rule would be ignored silently, so it is an error instead.
        if self.diet not in DIETS:
            raise ValueError(f"unknown diet {self.diet!r}")
        unknown = set(self.allergies) - set(ALLERGENS)
        if unknown:
            raise ValueError(f"unknown allergy {', '.join(sorted(unknown))}")


@dataclass(frozen=True)
class Limits:
    """What a person typed, as read by code."""

    max_minutes: int | None = None
    max_rupees: float | None = None
    per_person: bool = False
    avoid_allergens: frozenset[str] = frozenset()
    avoid_ingredients: frozenset[str] = frozenset()
    diets: frozenset[str] = frozenset()
    # Things to avoid that match nothing we know. Ask about them; never drop them.
    unrecognised: tuple[str, ...] = field(default=())

    def then(self, newer: "Limits") -> "Limits":
        """These limits, and what the person said next in the same chat.

        A new time or budget replaces the old one. Things to avoid only ever add up, so that an
        allergy named once is not forgotten.
        """
        money = newer if newer.max_rupees is not None else self
        return Limits(
            max_minutes=self.max_minutes if newer.max_minutes is None else newer.max_minutes,
            max_rupees=money.max_rupees,
            per_person=money.per_person,
            avoid_allergens=self.avoid_allergens | newer.avoid_allergens,
            avoid_ingredients=self.avoid_ingredients | newer.avoid_ingredients,
            diets=self.diets | newer.diets,
            unrecognised=tuple(dict.fromkeys(self.unrecognised + newer.unrecognised)),
        )


Ingredients = Mapping[str, Ingredient]
