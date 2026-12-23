"""Find foods in text. The longest name wins, and what is left over is reported."""

import re
from collections.abc import Iterable
from dataclasses import dataclass

from backend.rules.types import Ingredient, Line, Recipe
from backend.rules.vocabulary import FILLER, NOT_MISSPELT, TERMS, Food
from backend.text import normalise

_IRREGULAR = {"leaves": "leaf", "halves": "half", "loaves": "loaf", "anchovies": "anchovy"}
_AMOUNT = re.compile(r"\d+(g|gm|gms|kg|ml|l|cm|tsp|tbsp|x)?")
_CLAUSE_END = re.compile(r"[;:!?()\[\]\n•–—]|[.,](?!\d)")


def singular(word: str) -> str:
    if word in _IRREGULAR:
        return _IRREGULAR[word]
    if len(word) <= 3 or word.endswith(("ss", "us", "is")):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("oes", "ches", "shes", "xes", "sses")):
        return word[:-2]
    return word[:-1] if word.endswith("s") else word


def words_of(text: str) -> list[str]:
    text = re.sub(r"['’ʼ`]", "", text)
    return [singular(word) for word in normalise(text).split()]


def _one_slip(word: str, target: str) -> bool:
    """One letter added, dropped, changed or swapped, allowing "f" for "ph"."""
    word, target = word.replace("ph", "f"), target.replace("ph", "f")
    if word == target:
        return True
    if abs(len(word) - len(target)) > 1 or word[0] != target[0]:
        return False
    start = next((i for i, (a, b) in enumerate(zip(word, target, strict=False)) if a != b), None)
    if start is None:
        return True
    a, b = word[start:], target[start:]
    return a[1:] == b[1:] or a[1:] == b or a == b[1:] or (a[:2] == b[1::-1] and a[2:] == b[2:])


@dataclass(frozen=True)
class Match:
    words: str
    food: Food
    start: int
    end: int


class Catalogue:
    """Every name the rules know: the ingredient table plus the general words."""

    def __init__(self, ingredients: Iterable[Ingredient]):
        self.ingredients = {i.key: i for i in ingredients}
        self._names: dict[tuple[str, ...], Food] = {}
        for term, food in TERMS.items():
            self._add(term, food)
        for item in self.ingredients.values():
            for name in item.names:
                self._add(name, self.food(item.key))
        self._longest = max(map(len, self._names))
        # Single allergen words long enough that a near miss is probably a misspelling.
        self._alarming = {
            words[0]
            for words, food in self._names.items()
            if len(words) == 1 and len(words[0]) >= 6 and food.allergens
        }
        self._filler = {singular(word) for word in FILLER} | FILLER

    def food(self, key: str) -> Food:
        item = self.ingredients[key]
        return Food(item.allergens, item.possible_allergens, item.diet_flags, keys=frozenset({key}))

    def _add(self, name: str, food: Food) -> None:
        words = tuple(words_of(name))
        old = self._names.get(words)
        if old:
            # Two meanings for one name: keep the dangers of both.
            food = Food(
                old.allergens | food.allergens,
                old.possible_allergens | food.possible_allergens,
                old.diet_flags | food.diet_flags,
                old.keys | food.keys,
            )
        self._names[words] = food

    def find(self, words: list[str]) -> list[Match]:
        taken = [False] * len(words)
        found = []
        for size in range(min(self._longest, len(words)), 0, -1):
            for start in range(len(words) - size + 1):
                end = start + size
                food = self._names.get(tuple(words[start:end]))
                if food and not any(taken[start:end]):
                    taken[start:end] = [True] * size
                    found.append(Match(" ".join(words[start:end]), food, start, end))
        return sorted(found, key=lambda m: m.start)

    def misspelt_allergens(self, text: str) -> list[str]:
        """Words one slip away from an allergen: "penuts", "moongfali"."""
        return [
            word
            for word in dict.fromkeys(words_of(text))
            if (word,) not in self._names
            and word not in NOT_MISSPELT
            and any(_one_slip(word, alarming) for alarming in self._alarming)
        ]

    def unknown_words(self, words: list[str], matches: list[Match]) -> list[str]:
        """Words in an ingredient line that nothing accounts for."""
        # A general word such as "cheddar" tells us a danger, but not what the food is.
        named = [m for m in matches if m.food.keys or m.food.harmless]
        covered = {i for m in named for i in range(m.start, m.end)}
        return [
            word
            for i, word in enumerate(words)
            if i not in covered and word not in self._filler and not _AMOUNT.fullmatch(word)
        ]


# --- Negatives, for titles and steps only ---

_NEGATORS = {
    ("without",), ("no",), ("omit",), ("skip",), ("avoid",), ("bina",),
    ("leave", "out"), ("instead", "of"), ("free", "of"), ("free", "from"),
    ("not", "add"), ("not", "use"), ("not", "include"),
    ("dont", "add"), ("dont", "use"), ("dont", "include"),
    ("never", "add"), ("never", "use"),
}  # fmt: skip
_NOT = {"not", "dont", "never", "isnt", "cannot", "cant", "wont", "until", "doesnt"}
_BETWEEN = {"the", "any", "a", "an", "or", "nor", "added", "extra", "fresh", "chopped", "roasted"}
_FINISHERS = {"at", "all", "please", "here", "entirely", "altogether", "completely"}
_CONDITIONS = {"if", "unless", "until", "when", "but", "except", "yet", "first", "before"}


def _is_negated(words: list[str], matches: list[Match], index: int) -> bool:
    """True only when the clause plainly says this food is left out.

    Anything unusual counts as "not negated", because a needless block is a nuisance and a
    missed allergen is a danger.
    """
    match = matches[index]
    after = words[match.end : match.end + 2]
    if after[:1] == ["free"] and not set(after[1:]) & {"range", "of", "from"}:
        return not _NOT & set(words[max(0, match.start - 3) : match.start])

    # Walk left over "peanuts or any cashews" to reach the word that negates the list.
    ends = {m.end: m for m in matches[:index]}
    position, joined = match.start, False
    while position > 0:
        if words[position - 1] in _BETWEEN:
            joined = joined or words[position - 1] in ("or", "nor")
            position -= 1
        elif position in ends and joined:
            position, joined = ends[position].start, False
        else:
            break
    negator = next(
        (n for n in _NEGATORS if tuple(words[max(0, position - len(n)) : position]) == n), None
    )
    if negator is None:
        return False
    before = words[: position - len(negator)]
    if _NOT & set(before[-2:]):  # "do not skip the peanuts"
        return False

    # Then right, to the end of the same list.
    starts = {m.start: m for m in matches[index + 1 :]}
    position, joined = match.end, False
    while position < len(words):
        if words[position] in _BETWEEN:
            joined = joined or words[position] in ("or", "nor")
            position += 1
        elif position in starts and joined:
            position, joined = starts[position].end, False
        else:
            break
    rest = set(words[position:])
    if negator in {("without",), ("instead", "of")}:
        return not rest & _CONDITIONS
    return rest <= _FINISHERS


@dataclass(frozen=True)
class Finding:
    """One food, and where in the recipe it was found."""

    where: str
    words: str
    food: Food
    optional: bool = False


@dataclass(frozen=True)
class Scan:
    findings: tuple[Finding, ...]
    # Ingredient lines that are not fully understood, each with the reason.
    unknown: tuple[str, ...]


def scan_prose(text: str, where: str, catalogue: Catalogue) -> list[Finding]:
    found = []
    for clause in _CLAUSE_END.split(text):
        words = words_of(clause)
        matches = catalogue.find(words)
        found += [
            Finding(where, m.words, m.food)
            for i, m in enumerate(matches)
            if not _is_negated(words, matches, i)
        ]
    return found


def _scan_line(line: Line, catalogue: Catalogue) -> tuple[list[Finding], list[str]]:
    where = f"the ingredient {line.text!r}"
    words = words_of(line.text)
    matches = catalogue.find(words)
    # No negatives here: a line that lists a food has that food in it.
    findings = [Finding(where, m.words, m.food, line.optional) for m in matches]
    problems = []

    if line.ingredient in catalogue.ingredients:
        name = catalogue.ingredients[line.ingredient].names[0].lower()
        findings.append(Finding(where, name, catalogue.food(line.ingredient), line.optional))
    elif line.ingredient is not None:
        problems.append(f"{line.text!r} is linked to an ingredient that does not exist")

    unknown = catalogue.unknown_words(words, matches)
    if unknown:
        problems.append(f"{line.text!r} has words we do not know: {', '.join(unknown)}")
    elif not matches and line.ingredient is None:
        problems.append(f"{line.text!r} does not name an ingredient")
    if line.prep:
        note = f"the note on {line.text!r}"
        findings += scan_prose(line.prep, note, catalogue)
    return findings, problems


def scan_recipe(recipe: Recipe, catalogue: Catalogue) -> Scan:
    listed: list[Finding] = []
    unknown: list[str] = [] if recipe.lines else ["the recipe lists no ingredients"]
    for line in recipe.lines:
        findings, problems = _scan_line(line, catalogue)
        listed += findings
        unknown += problems

    prose = scan_prose(recipe.title, "the title", catalogue)
    for number, step in enumerate(recipe.steps, start=1):
        prose += scan_prose(step, f"step {number}", catalogue)

    # "Add the noodles" is settled by "200 g rice noodles" in the list.
    settled = {word for f in listed if f.food.keys for word in f.words.split()}
    prose = [f for f in prose if not (f.food.settled_by_listing and f.words in settled)]
    return Scan(tuple(listed + prose), tuple(unknown))
