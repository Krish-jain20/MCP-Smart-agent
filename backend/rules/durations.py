"""Read lengths of time, such as "1-2 hours" or "overnight", as (shortest, longest) minutes."""

import re
import unicodedata

OVERNIGHT = 8 * 60

_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30,
    "forty": 40, "fifty": 50, "sixty": 60, "half an": 0.5, "half a": 0.5,
}  # fmt: skip
_NUMBER = r"\d+(?:\.\d+)?|half an?|" + "|".join(w for w in _WORDS if " " not in w and len(w) > 2)
_NUMBER += r"|an?"
_UNITS = {
    1: r"minutes?|mins?|मिनट|minat",
    60: r"hours?|hrs?|hr|घंटे|घंटा|ghante|ghanta",
    24 * 60: r"days?|दिन",
}
_ONE = re.compile(
    rf"(?<![\w.])({_NUMBER})(?:\s*(?:-|–|to|or)\s*({_NUMBER}))?[\s-]*"
    rf"(?:({_UNITS[1]})|({_UNITS[60]})|({_UNITS[1440]}))(?!\w)"
)


def _value(number: str) -> float:
    return _WORDS[number] if number in _WORDS else float(number)


def find_durations(text: str) -> list[tuple[float, float]]:
    text = unicodedata.normalize("NFKC", text).lower()
    found: list[tuple[float, float]] = [(OVERNIGHT, OVERNIGHT)] * len(
        re.findall(r"\bovernight\b", text)
    )
    previous_end, previous_scale = -1, 0
    for match in _ONE.finditer(text):
        scale = next(s for s, g in ((1, 3), (60, 4), (1440, 5)) if match[g])
        low = _value(match[1]) * scale
        high = _value(match[2]) * scale if match[2] else low
        between = text[previous_end : match.start()] if previous_end >= 0 else None
        # "1 hour 15 minutes" is one length of time, not two.
        if between is not None and scale < previous_scale and between.strip() in ("", "and", ","):
            found[-1] = (found[-1][0] + low, found[-1][1] + high)
        else:
            found.append((min(low, high), max(low, high)))
        previous_end, previous_scale = match.end(), scale
    return found


def spoken(minutes: float) -> str:
    hours, rest = divmod(round(minutes), 60)
    parts = [f"{hours} hour{'s' * (hours != 1)}"] if hours else []
    if rest or not hours:
        parts.append(f"{rest} minute{'s' * (rest != 1)}")
    return " ".join(parts)
