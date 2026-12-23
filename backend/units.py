"""Convert recipe and pantry quantities to grams, the one unit nutrition values use."""


class UnitError(ValueError):
    """The quantity cannot be converted with what we know about the ingredient."""


def to_grams(
    qty: float,
    unit: str,
    *,
    grams_per_piece: float | None = None,
    grams_per_ml: float | None = None,
) -> float:
    if unit == "g":
        return float(qty)
    if unit == "ml":
        if grams_per_ml is None:
            raise UnitError("grams_per_ml is not known")
        return float(qty) * float(grams_per_ml)
    if unit == "piece":
        if grams_per_piece is None:
            raise UnitError("grams_per_piece is not known")
        return float(qty) * float(grams_per_piece)
    raise UnitError(f"unknown unit {unit!r}")
