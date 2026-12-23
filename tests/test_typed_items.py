"""Reading "bought 1 kg rice and 6 eggs", with no model."""

import pytest

from backend.typed_items import read_items


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("bought 1 kg rice and 6 eggs", [("rice", 1, "kg"), ("eggs", 6, "piece")]),
        ("Milk 500ml, half kg paneer", [("Milk", 500, "ml"), ("paneer", 0.5, "kg")]),
        ("half a kg of tomatoes", [("tomatoes", 0.5, "kg")]),
        ("1 1/2 kg potatoes", [("potatoes", 1.5, "kg")]),
        ("1½ litres milk", [("milk", 1.5, "litre")]),
        ("1,000 g sugar", [("sugar", 1000, "g")]),
        ("a dozen bananas", [("bananas", 1, "dozen")]),
        ("2 500 g packs of poha", [("poha", 1000, "g")]),
        ("ek kilo chawal aur do pyaaz", [("chawal", 1, "kg"), ("pyaaz", 2, "piece")]),
        ("१ kg चावल", [("चावल", 1, "kg")]),
        ("atta 5 kg\ncurd 400 g.", [("atta", 5, "kg"), ("curd", 400, "g")]),
        ("We need 2 onions please", [("onions", 2, "piece")]),
        ("1.5 kg black-eyed beans", [("black-eyed beans", 1.5, "kg")]),
    ],
)
def test_amounts(text, expected):
    read = read_items(text)
    assert [(i.name, i.qty, i.unit) for i in read] == expected
    assert not any(i.unsure for i in read)


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("milk", "milk"),
        ("some coriander", "coriander"),
        ("a little salt", "salt"),
        ("2 packets of biscuits", "biscuits"),
        ("0 kg rice", "rice"),
        ("kg rice", "kg rice"),
    ],
)
def test_a_missing_amount_is_asked_for_and_never_guessed(text, name):
    [item] = read_items(text)
    assert item.name == name and item.qty is None and item.unsure


def test_nothing_to_read():
    assert read_items("  , and . 5 kg") == []
