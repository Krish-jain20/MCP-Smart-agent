import pytest

from backend.text import normalise
from backend.units import UnitError, to_grams


def test_grams_pass_through():
    assert to_grams(250, "g") == 250


def test_millilitres_use_density():
    assert to_grams(100, "ml", grams_per_ml=0.92) == pytest.approx(92)


def test_pieces_use_piece_weight():
    assert to_grams(3, "piece", grams_per_piece=50) == 150


@pytest.mark.parametrize("unit", ["ml", "piece", "cup"])
def test_what_cannot_be_converted_is_an_error_and_not_a_guess(unit):
    with pytest.raises(UnitError):
        to_grams(1, unit)


def test_normalise_ignores_case_punctuation_and_spacing():
    assert normalise("  Chicken,  Curry-Cut ") == "chicken curry cut"


def test_normalise_keeps_hindi_vowel_signs():
    # Without them, different Hindi words would become the same.
    assert normalise("पालक") == "पालक"
    assert normalise("मिर्च") == "मिर्च"
