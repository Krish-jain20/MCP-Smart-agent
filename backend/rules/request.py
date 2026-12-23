"""Read the limits a person typed, so that a forgetful model cannot drop one."""

import re
import unicodedata

from backend.rules.durations import find_durations
from backend.rules.scan import Catalogue, Match, words_of
from backend.rules.types import Limits

_AMOUNT = r"(\d[\d,]*(?:\.\d+)?)"
_MONEY = re.compile(
    rf"(?:₹|\brs\.?|\binr|रु\.?)\s*{_AMOUNT}"
    rf"|{_AMOUNT}\s*(?:rupees?|rupaye|rs\b|inr\b|bucks|/-|₹|रुपये|रुपए|रु)"
    rf"|\bbudget\s*(?:is|of|:|=)?\s*{_AMOUNT}(?!\s*(?:min|hour|hr|people))"
)
_PER_PERSON = re.compile(r"\b(?:per (?:person|head|plate)|each|a head)\b")

_DIET_WORDS = {
    "vegan": "vegan", "jain": "jain", "eggless": "eggless",
    "veg": "veg", "vegetarian": "veg", "shakahari": "veg",
}  # fmt: skip

_AVOID = [
    ("allergic", "to"), ("allergy", "to"), ("intolerant", "to"), ("allergy",), ("allergic",),
    ("cant", "have"), ("cannot", "have"), ("nothing", "with"), ("anything", "but"), ("except",),
    ("cant", "eat"), ("cannot", "eat"), ("can", "not", "eat"), ("dont", "eat"), ("doesnt", "eat"),
    ("do", "not", "eat"), ("not", "add"), ("not", "use"), ("dont", "add"), ("dont", "use"),
    ("dont", "want"), ("dont", "like"), ("doesnt", "like"), ("hate",), ("leave", "out"),
    ("free", "of"), ("free", "from"),
    ("no",), ("without",), ("avoid",), ("skip",), ("omit",), ("bina",), ("minus",),
]  # fmt: skip
_JOIN = {"or", "nor", "and", "aur", "ya"}
_SKIP = {"the", "any", "a", "an", "to", "is", "are", "all", "both", "of", "eat", "eating", "food"}
_POLITE = {"please", "thanks", "today", "tonight", "tomorrow", "dish", "food", "stuff", "item"}
# "No problem" is not a food to avoid.
_NOT_FOOD = {
    "problem", "rush", "idea", "more", "need", "time", "hurry", "worry", "one", "matter", "limit",
    "issue", "preference", "restriction", "allergy", "allergic", "less", "longer", "other", "meal",
    "fuss", "cook", "bake", "special", "particular", "budget", "way", "doubt", "big", "deal",
    "too", "much", "spicy", "hot", "oily", "fried", "heavy", "fancy",
    "leftover", "waste", "repeat", "my", "our", "me", "it", "that", "this",
}  # fmt: skip

# "No milk" from a person means no dairy at all, not only no glasses of milk.
_MEANS_ALLERGEN = {"milk", "egg", "peanut", "sesame_seeds", "mustard_seeds"}


def parse_request(text: str, catalogue: Catalogue) -> Limits:
    plain = unicodedata.normalize("NFKC", text).lower()

    # "Food for 2 days" is not a cooking time.
    minutes = [high for _, high in find_durations(plain) if high < 24 * 60]
    amounts = [
        float(next(g for g in m.groups() if g).replace(",", "")) for m in _MONEY.finditer(plain)
    ]
    reader = _Reader(plain, catalogue)
    reader.read()
    return Limits(
        max_minutes=int(min(minutes)) if minutes else None,
        max_rupees=min(amounts) if amounts else None,
        per_person=bool(amounts and _PER_PERSON.search(plain)),
        avoid_allergens=frozenset(reader.allergens),
        avoid_ingredients=frozenset(reader.ingredients),
        diets=frozenset(reader.diets),
        unrecognised=tuple(dict.fromkeys(reader.unrecognised)),
    )


class _Reader:
    """Walks the words once, keeping commas and full stops, which decide where a list ends."""

    def __init__(self, text: str, catalogue: Catalogue):
        self.catalogue = catalogue
        self.words: list[str] = []
        for part in re.split(r"((?<!\d)[.,;!?\n&/]|[.,;!?\n&/](?!\d))", text):
            if part in {",", "/"}:
                self.words.append(",")
            elif part == "&":
                self.words.append("and")
            elif part and part in ".;!?\n":
                self.words.append(".")
            else:
                self.words += words_of(part or "")
        self.matches = {m.start: m for m in catalogue.find(self.words)}
        self.allergens: set[str] = set()
        self.ingredients: set[str] = set()
        self.diets: set[str] = set()
        self.unrecognised: list[str] = []

    def word(self, i: int) -> str:
        return self.words[i] if 0 <= i < len(self.words) else "."

    def read(self) -> None:
        for i, word in enumerate(self.words):
            if word in _DIET_WORDS and self.word(i - 1) not in {"non", "not", "no", "isnt"}:
                self.diets.add(_DIET_WORDS[word])
        if {"celiac", "coeliac"} & set(self.words):
            self.allergens.add("gluten")
        for match in self.matches.values():
            self._read_suffix(match)
        i = 0
        while i < len(self.words):
            cue = next((c for c in _AVOID if tuple(self.words[i : i + len(c)]) == c), None)
            if cue and not self._cancelled(i, cue):
                self._read_list(i + len(cue), is_allergy=cue[0] in {"allergic", "allergy"})
            i += len(cue) if cue else 1

    def _cancelled(self, i: int, cue: tuple[str, ...]) -> bool:
        return cue[0].startswith("allerg") and self.word(i - 1) in {"not", "no", "isnt", "never"}

    def _read_suffix(self, match: Match) -> None:
        """ "nut-free", "a peanut allergy", "gluten intolerant"."""
        after, before = self.word(match.end), self.word(match.start - 1)
        if after == "free" and self.word(match.end + 1) != "range":
            self._avoid(match, is_allergy=True)
        elif after in {"allergy", "allergic", "intolerance", "intolerant"} and before != "no":
            self._avoid(match, is_allergy=True)
        elif after in {"nahi", "nahin", "mat"} or (
            after in {"not", "arent", "isnt"} and self.word(match.end + 1) in {"allowed", "ok"}
        ):
            self._avoid(match, is_allergy=False)

    def _read_list(self, i: int, *, is_allergy: bool) -> None:
        first = True
        while True:
            while self.word(i) in _SKIP:
                i += 1
            match = self.matches.get(i)
            if match:
                if not is_allergy and self.word(match.end) == "allergy":  # "no nut allergy"
                    return
                self._avoid(match, is_allergy=is_allergy)
                i = match.end
            else:
                i = self._read_unknown(i, first=first, is_allergy=is_allergy)
                if i < 0:
                    return
            first = False
            while self.word(i) in _POLITE:
                i += 1

            if self.word(i) == "," and self.word(i + 1) in _JOIN:
                i += 1
            if self.word(i) in _JOIN:
                i += 1
            elif self.word(i) == "," and self._continues(i + 1, is_allergy):
                i += 1
            else:
                return

    def _continues(self, i: int, is_allergy: bool) -> bool:
        """Is what follows the comma another item, or the start of something else?

        "no nuts, dairy" goes on. "no onion, paneer curry" does not.
        """
        match = self.matches.get(i)
        end = match.end if match else i + 1
        ends_there = self.word(end) in _JOIN | _POLITE | {",", "."}
        return ends_there and (match is not None or is_allergy)

    def _read_unknown(self, i: int, *, first: bool, is_allergy: bool) -> int:
        """Record a food we do not know. Returns where to go on, or -1 to stop."""
        word = self.word(i)
        cues = {c[0] for c in _AVOID}
        if word in {",", "."} or word in _NOT_FOOD | _JOIN | cues or word in _DIET_WORDS:
            return -1
        if word.endswith("ing") or word.isdigit() or not (first or is_allergy):
            return -1
        end = i
        while self.word(end) not in {",", "."} | _JOIN | _POLITE and end - i < 3:
            if end in self.matches:
                break
            end += 1
        end = max(end, i + 1)
        self.unrecognised.append(" ".join(self.words[i:end]))
        return end

    def _avoid(self, match: Match, *, is_allergy: bool) -> None:
        food = match.food
        if not food.keys:
            self.allergens |= food.allergens
            if food.diet_flags & {"meat"}:
                self.diets.add("veg")
            elif not food.allergens:
                self.unrecognised.append(match.words)
        elif food.allergens and (is_allergy or food.keys & _MEANS_ALLERGEN):
            self.allergens |= food.allergens
            self.ingredients |= food.keys if is_allergy else set()
        elif match.words == "oil":
            self.ingredients |= {key for key in self.catalogue.ingredients if key.endswith("_oil")}
        else:
            self.ingredients |= food.keys
