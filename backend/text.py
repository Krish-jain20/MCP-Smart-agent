"""One way to compare names, used by the loader now and by the safety checks later."""

import unicodedata


def normalise(text: str) -> str:
    """Lower-case, with punctuation turned into spaces.

    Combining marks are kept, because Hindi vowel signs are marks and not letters.
    """
    folded = unicodedata.normalize("NFKC", text).casefold()
    kept = (c if unicodedata.category(c)[0] in "LMN" else " " for c in folded)
    return " ".join("".join(kept).split())
