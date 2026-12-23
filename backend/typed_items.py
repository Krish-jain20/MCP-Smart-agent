"""Read what someone types about food they bought: "bought 1 kg rice and 6 eggs".

Plain code, so it is quick, free and works with no model. What it is unsure of is handed back for
the person to fill in, never guessed.
"""

import re
from dataclasses import dataclass

_NUMBERS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "half": 0.5, "quarter": 0.25,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "panch": 5, "aadha": 0.5, "adha": 0.5,
    "½": 0.5, "¼": 0.25, "¾": 0.75,
}  # fmt: skip

_UNITS = {
    "g": "g", "gm": "g", "gms": "g", "gram": "g", "grams": "g",
    "kg": "kg", "kgs": "kg", "kilo": "kg", "kilos": "kg", "kilogram": "kg", "kilograms": "kg",
    "ml": "ml", "l": "litre", "ltr": "litre", "litre": "litre", "litres": "litre",
    "liter": "litre", "liters": "litre",
    "piece": "piece", "pieces": "piece", "pc": "piece", "pcs": "piece",
    "dozen": "dozen", "darjan": "dozen",
}  # fmt: skip

# These say how it was packed and not how much it was.
_PACKS = set(
    "packet packets pack packs bag bags bottle bottles jar jars tin tins can cans box boxes bunch"
    " bunches tray trays carton cartons loaf loaves".split()
)
_BEFORE = set(
    "i we also just bought got get buy need added add have has some the more fresh of please"
    " to for and today yesterday".split()
)
_VAGUE = {"few", "little", "bit", "couple", "lots", "lot"}
_AFTER = {"today", "yesterday", "please", "too", "also"}
_SPLIT = re.compile(r"\s*(?:[;\n&+]|,(?!\d)|\.(?=\s|$)|\band\b|\baur\b)\s*", re.IGNORECASE)
_TOKEN = re.compile(r"\d+\s*/\s*\d+|\d+(?:\.\d+)?|[½¼¾]|[^\s\d½¼¾]+")


@dataclass(frozen=True)
class TypedItem:
    text: str
    name: str
    qty: float | None
    unit: str | None
    # What is missing, in words for the person. Empty if nothing is.
    unsure: str = ""


def read_items(text: str) -> list[TypedItem]:
    # "1,000 g" is one number.
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    parts = [part.strip() for part in _SPLIT.split(text)]
    return [item for part in parts if part and (item := _read(part))]


def _number(token: str) -> float | None:
    if "/" in token and re.fullmatch(r"\d+\s*/\s*\d+", token):
        above, below = (float(n) for n in token.split("/"))
        return above / below if below else None
    try:
        return float(token)
    except ValueError:
        return _NUMBERS.get(token.lower())


def _read(part: str) -> TypedItem | None:
    words = _TOKEN.findall(part)
    while words and words[0].lower() in _BEFORE:
        words.pop(0)
    while words and words[-1].lower() in _AFTER:
        words.pop()

    qty: float | None = None
    unit = None
    packed = vague = False
    name = []
    for i, word in enumerate(words):
        value = _number(word)
        lower = word.lower().rstrip(".")
        # After the name only digits count, because "a" or "do" may be part of it.
        if value is not None and unit is None and (not name or not word.isalpha()):
            following = words[i + 1].lower().rstrip(".") if i + 1 < len(words) else ""
            if qty is None:
                qty = value
            elif word[0] in "½¼¾" or "/" in word:
                qty += value  # "1 1/2 kg"
            elif following in _UNITS or following in _PACKS or qty in (0.5, 0.25):
                qty *= value  # "2 500 g" and "half a kg"
            else:
                return TypedItem(part, " ".join(name) or part, None, None, "How much is it?")
        elif qty is not None and unit is None and lower in _UNITS:
            unit = _UNITS[lower]
        elif lower in _PACKS:
            packed = True
        elif lower in _VAGUE:
            vague = True
        elif lower != "of" or name:
            name.append(word)

    label = " ".join(name).strip(" .:-")
    if not label:
        return None
    if vague or (qty is not None and qty <= 0):
        qty = None
    if packed and unit is None:
        return TypedItem(part, label, None, None, "How much is in it?")
    if qty is None:
        return TypedItem(part, label, None, unit, "How much is it?")
    # "6 eggs" has no unit because it is a count.
    return TypedItem(part, label, qty, unit or "piece")
