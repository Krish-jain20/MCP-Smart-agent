"""The checks. Plain Python: no model decides any of this.

Each returns a `Result`. Anything that is not a clear pass must not be shown as safe.
"""

import math
import re
from collections.abc import Sequence

from backend.rules.durations import find_durations, spoken
from backend.rules.scan import Catalogue, Finding, scan_prose, scan_recipe, words_of
from backend.rules.types import Diner, Limits, Line, Recipe, Result, Status, Verdict
from backend.rules.vocabulary import FREE_KEYS, NO_COOKING_NEEDED, READY_MADE_KEYS
from backend.units import UnitError, to_grams

# What each diet leaves out. "veg" leaves out egg, as Indian food labels do (Krish, Dec 2026).
FORBIDDEN = {
    "any": frozenset(),
    "veg": frozenset({"meat", "seafood", "egg"}),
    "eggless": frozenset({"meat", "seafood", "egg"}),
    "vegan": frozenset({"meat", "seafood", "egg", "dairy", "honey"}),
    "jain": frozenset({"meat", "seafood", "egg", "honey", "root", "mushroom"}),
}

# An ingredient with no price is only noted if the whole dish uses no more than this much of it.
SMALL_AMOUNT_GRAMS = 10


def _unique(reasons: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(reasons))


def _describe(finding: Finding, verb: str, what: str) -> str:
    said = "" if finding.where.startswith("the ingredient") else f" ({finding.words!r})"
    optional = ", which is optional and could be left out" if finding.optional else ""
    return f"{finding.where}{said} {verb} {what}{optional}"


def check_allergens(recipe: Recipe, diners: Sequence[Diner], catalogue: Catalogue) -> Result:
    if not any(d.allergies for d in diners):
        return Result("allergens", Status.PASS)
    scan = scan_recipe(recipe, catalogue)

    # Tips are shown too, and one could say "top with peanuts".
    findings = list(scan.findings)
    for number, tip in enumerate(recipe.tips, start=1):
        findings += scan_prose(tip, f"tip {number}", catalogue)

    reasons = []
    for allergen in sorted({a for d in diners for a in d.allergies}):
        who = ", ".join(d.name for d in diners if allergen in d.allergies)
        for finding in findings:
            if allergen in finding.food.allergens:
                reasons.append(f"{who}: {_describe(finding, 'contains', allergen)}")
            elif allergen in finding.food.possible_allergens:
                reasons.append(f"{who}: {_describe(finding, 'may contain', allergen)}")
    if reasons:
        return Result("allergens", Status.FAIL, _unique(reasons + list(scan.unknown)))
    # A misspelt allergen in the title or steps would otherwise slip through.
    prose = " ".join(
        [recipe.title, *recipe.steps, *recipe.tips, *(line.prep or "" for line in recipe.lines)]
    )
    unsure = list(scan.unknown)
    unsure += [f"{w!r} may be a misspelt allergen" for w in catalogue.misspelt_allergens(prose)]
    if unsure:
        return Result("allergens", Status.NOT_VERIFIED, _unique(unsure))
    return Result(
        "allergens",
        Status.PASS,
        note="Packaged food varies, so check the label of everything you use.",
    )


def check_diet(recipe: Recipe, diners: Sequence[Diner], catalogue: Catalogue) -> Result:
    restricted = [d for d in diners if FORBIDDEN[d.diet]]
    if not restricted:
        return Result("diet", Status.PASS)
    scan = scan_recipe(recipe, catalogue)

    reasons = []
    for diner in restricted:
        for finding in scan.findings:
            clash = sorted(finding.food.diet_flags & FORBIDDEN[diner.diet])
            if clash:
                kinds = " and ".join("root vegetable" if c == "root" else c for c in clash)
                reasons.append(f"{diner.name} ({diner.diet}): {_describe(finding, 'is', kinds)}")
    if reasons:
        return Result("diet", Status.FAIL, _unique(reasons + list(scan.unknown)))
    if scan.unknown:
        return Result("diet", Status.NOT_VERIFIED, _unique(list(scan.unknown)))
    return Result("diet", Status.PASS)


# --- Cooked through ---

_DONE = re.compile(
    r"\b(?:cook(?:ed|s)? (?:all the way )?through|(?:fully|completely|thoroughly) cooked"
    r"|cook(?:ed)? (?:fully|completely|thoroughly))\b"
)
_UNDONE = re.compile(r"\b(?:not|never|almost|nearly|barely|until just|n[o']t)\b[\w\s]{0,20}$")
_TEMPERATURE = re.compile(
    r"\b(?:reach\w*|internal|inside|centre|center|core)\b[^.;]{0,40}?(\d{2,3})\s*(?:°|degrees)?\s*([cf])\b"
)


def _done_positions(steps: str) -> list[int]:
    found = [m.start() for m in _DONE.finditer(steps) if not _UNDONE.search(steps[: m.start()])]
    for match in _TEMPERATURE.finditer(steps):
        if int(match[1]) >= (74 if match[2] == "c" else 165):
            found.append(match.start())
    return found


def check_cooked_through(recipe: Recipe, catalogue: Catalogue) -> Result:
    """Meat, fish and egg need a clear instruction, given after they go in."""

    def needs_cooking(finding: Finding) -> bool:
        food = finding.food
        return (
            bool(food.diet_flags & {"meat", "seafood", "egg"})
            and finding.words not in NO_COOKING_NEEDED
            and not (food.keys and food.keys <= READY_MADE_KEYS)
        )

    raw = [f for f in scan_recipe(recipe, catalogue).findings if needs_cooking(f)]
    if not raw:
        return Result("cooked through", Status.PASS)

    done: list[tuple[int, int]] = []
    seen_words: set[str] = set()
    last_added = (0, 0)
    for number, step in enumerate(recipe.steps):
        text = step.lower()
        done += [(number, position) for position in _done_positions(text)]
        # Where the last new raw food goes in.
        for sentence in re.finditer(r"[^,.;]+", text):
            for finding in scan_prose(sentence[0], "", catalogue):
                words = set(finding.words.split())
                # "The chicken" later on is the chicken breast from before, not something new.
                if needs_cooking(finding) and not words & seen_words:
                    last_added = (number, sentence.start())
                if needs_cooking(finding):
                    seen_words |= words

    if any(position >= last_added for position in done):
        return Result("cooked through", Status.PASS)
    names = ", ".join(sorted({f.words for f in raw}))
    return Result(
        "cooked through",
        Status.FAIL,
        (f"no step after adding the {names} says to cook until it is cooked through",),
    )


# --- Time ---


def check_time(recipe: Recipe, max_minutes: float | None) -> Result:
    if max_minutes is None:
        return Result("time", Status.PASS)
    stated = (recipe.minutes_prep, recipe.minutes_cook, recipe.minutes_wait)
    total = sum(stated)
    if min(stated) < 0 or total <= 0:
        return Result("time", Status.NOT_VERIFIED, ("the recipe does not say how long it takes",))

    reasons = []
    if total > max_minutes:
        waiting = (
            f", including {spoken(recipe.minutes_wait)} of waiting" if recipe.minutes_wait else ""
        )
        reasons.append(f"it takes {spoken(total)}{waiting}, and the limit is {spoken(max_minutes)}")

    # A recipe can claim 25 minutes and then say "soak overnight".
    texts = [(f"step {n}", step) for n, step in enumerate(recipe.steps, start=1)]
    texts += [(f"the note on {line.text!r}", line.prep) for line in recipe.lines if line.prep]
    texts += [(f"the ingredient {line.text!r}", line.text) for line in recipe.lines]
    for where, text in texts:
        longest = max((low for low, _ in find_durations(text)), default=0)
        if longest > total:
            reasons.append(
                f"{where} takes {spoken(longest)}, but the stated total is {spoken(total)}"
            )
    longest_timer = max(recipe.timer_seconds, default=0) / 60
    if longest_timer > total:
        reasons.append(f"one timer runs {spoken(longest_timer)}, longer than the stated total")

    if reasons:
        return Result("time", Status.FAIL, _unique(reasons))
    return Result("time", Status.PASS)


# --- Budget ---


class _NoCost(Exception):
    pass


def _keys_in(line: Line, catalogue: Catalogue) -> tuple[set[str], list[str]]:
    words = words_of(line.text)
    matches = catalogue.find(words)
    return {k for m in matches for k in m.food.keys}, catalogue.unknown_words(words, matches)


def _line_cost(line: Line, scale: float, catalogue: Catalogue) -> float:
    """Estimated rupees for one line. Raises `_NoCost` with the reason if there is no price."""
    keys = {line.ingredient} if line.ingredient in catalogue.ingredients else set()
    if not keys:
        keys, unknown = _keys_in(line, catalogue)
        if unknown:
            raise _NoCost(f"{line.text!r} has words we do not know: {', '.join(unknown)}")
    if len(keys) != 1:
        raise _NoCost(f"{line.text!r} does not match one ingredient")
    item = catalogue.ingredients[next(iter(keys))]
    if item.key in FREE_KEYS:
        return 0.0
    if not math.isfinite(line.qty) or line.qty <= 0:
        raise _NoCost(f"{line.text!r} has no usable amount")

    qty = line.qty * scale
    sizes = {"grams_per_piece": item.grams_per_piece, "grams_per_ml": item.grams_per_ml}
    if item.price_per_unit is None:
        raise _NoCost(f"no price for {item.names[0].lower()}")
    try:
        if item.price_unit == "piece" and line.unit == "piece":
            units = qty
        elif item.price_unit == "litre" and line.unit == "ml":
            units = qty / 1000
        else:
            grams = to_grams(qty, line.unit, **sizes)
            per_unit = {"kg": 1000, "piece": item.grams_per_piece}.get(item.price_unit)
            if item.price_unit == "litre" and item.grams_per_ml:
                per_unit = 1000 * item.grams_per_ml
            if not per_unit:
                raise _NoCost(f"cannot work out the cost of {line.text!r}")
            units = grams / per_unit
    except UnitError as error:
        raise _NoCost(f"cannot work out the cost of {line.text!r}: {error}") from None
    return units * item.price_per_unit


def _is_small(line: Line, scale: float, catalogue: Catalogue) -> bool:
    keys, unknown = _keys_in(line, catalogue)
    if unknown or len(keys) != 1:
        return False
    item = catalogue.ingredients[next(iter(keys))]
    try:
        grams = to_grams(
            line.qty * scale,
            line.unit,
            grams_per_piece=item.grams_per_piece,
            grams_per_ml=item.grams_per_ml,
        )
    except UnitError:
        return False
    return 0 < grams <= SMALL_AMOUNT_GRAMS


def check_budget(
    recipe: Recipe, max_rupees: float | None, people: int, catalogue: Catalogue
) -> Result:
    """The whole dish, scaled to the people eating, including what is already in the kitchen."""
    if max_rupees is None:
        return Result("budget", Status.PASS)
    if recipe.servings <= 0 or people <= 0 or not recipe.lines:
        return Result("budget", Status.NOT_VERIFIED, ("the cost cannot be worked out",))

    scale = people / recipe.servings
    cost, missing, small = 0.0, [], []
    for line in recipe.lines:
        try:
            cost += _line_cost(line, scale, catalogue)
        except _NoCost as reason:
            (small if _is_small(line, scale, catalogue) else missing).append(str(reason))

    if cost > max_rupees + 0.005:
        at_least = "at least " if missing or small else ""
        return Result(
            "budget",
            Status.FAIL,
            (f"it costs an estimated {at_least}₹{cost:.0f}, and the limit is ₹{max_rupees:g}",),
        )
    if missing:
        return Result("budget", Status.NOT_VERIFIED, _unique(missing))
    note = f"About ₹{cost:.0f}. This is an estimate."
    if small:
        note += f" Not counted: {'; '.join(small)}."
    return Result("budget", Status.PASS, note=note)


# --- Everything together ---


def check_request(recipe: Recipe, limits: Limits, catalogue: Catalogue) -> Result:
    """Ingredients the person asked to leave out, and typed limits nobody could understand."""
    if limits.unrecognised:
        asked = ", ".join(limits.unrecognised)
        return Result(
            "request", Status.NOT_VERIFIED, (f"we do not know how to check for: {asked}",)
        )
    if not limits.avoid_ingredients:
        return Result("request", Status.PASS)
    scan = scan_recipe(recipe, catalogue)
    reasons = [
        f"{finding.where} has {finding.words}, which you asked to leave out"
        for finding in scan.findings
        if finding.food.keys & limits.avoid_ingredients
    ]
    if reasons:
        return Result("request", Status.FAIL, _unique(reasons))
    if scan.unknown:
        return Result("request", Status.NOT_VERIFIED, _unique(list(scan.unknown)))
    return Result("request", Status.PASS)


def check_recipe(
    recipe: Recipe, diners: Sequence[Diner], limits: Limits, catalogue: Catalogue
) -> Verdict:
    """Run every check. Show the recipe only if the verdict passed."""
    if not diners:
        raise ValueError("say who is eating before checking a recipe")
    everyone = [*diners, Diner("your request", "any", limits.avoid_allergens)]
    everyone += [Diner("your request", diet) for diet in sorted(limits.diets)]
    budget = limits.max_rupees
    if budget is not None and limits.per_person:
        budget *= len(diners)
    return Verdict(
        (
            check_request(recipe, limits, catalogue),
            check_allergens(recipe, everyone, catalogue),
            check_diet(recipe, everyone, catalogue),
            check_cooked_through(recipe, catalogue),
            check_time(recipe, limits.max_minutes),
            check_budget(recipe, budget, len(diners), catalogue),
        )
    )
