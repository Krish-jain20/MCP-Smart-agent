"""Every tool, called through a real MCP client, with no model anywhere."""

import asyncio
import sys
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.exceptions import ToolError
from sqlalchemy import func, insert, select, update

from backend.db.models import (
    ChangeHistory,
    Family,
    Ingredient,
    PantryItem,
    Person,
    Rating,
    Recipe,
    ShoppingItem,
)
from backend.mcp_servers import pantry, profiles, recipes, shopping
from backend.mcp_servers.common import Kitchen
from data import sample_kitchen

TODAY = date(2026, 12, 23)
SERVERS = {"pantry": pantry, "recipes": recipes, "profiles": profiles, "shopping": shopping}
READ_TOOLS = {
    "pantry": {"list_items", "expiring_soon"},
    "recipes": {"search_recipes", "get_recipe", "find_substitute"},
    "profiles": {"get_family", "get_favourites"},
    "shopping": {"view_list", "estimate_cost"},
}
WRITE_TOOLS = {
    "pantry": {"add_item", "use_item"},
    "recipes": {"save_recipe", "log_cooked"},
    "profiles": {"save_rating"},
    "shopping": {"add_to_list"},
}


def kitchen_for(connection, family_id):
    """Like the real one, but inside the test's transaction, so that it is rolled back."""

    @contextmanager
    def begin():
        with connection.begin_nested():
            yield connection

    return Kitchen(begin, family_id, lambda: TODAY)


@pytest.fixture
def family(connection):
    return sample_kitchen.reset(connection, TODAY)


@pytest.fixture
def other(connection):
    """A second family, to prove that nothing crosses over."""
    family_id = connection.scalar(insert(Family).values(name="Other").returning(Family.id))
    connection.execute(insert(Person).values(family_id=family_id, name="Zed", diet="any"))
    return family_id


@pytest.fixture
def call(connection, family):
    async def _call(server, tool, *, who=None, writes=True, **arguments):
        built = SERVERS[server].build(kitchen_for(connection, who or family), allow_writes=writes)
        async with Client(built) as client:
            return (await client.call_tool(tool, arguments)).structured_content

    return _call


def recipe_id(connection, slug):
    return connection.scalar(select(Recipe.id).where(Recipe.slug == slug))


# --- Which tools are offered ---


@pytest.mark.parametrize("name", SERVERS)
async def test_write_tools_are_hidden_unless_asked_for(connection, family, name):
    kitchen = kitchen_for(connection, family)
    async with Client(SERVERS[name].build(kitchen)) as client:
        assert {t.name for t in await client.list_tools()} == READ_TOOLS[name]
    async with Client(SERVERS[name].build(kitchen, allow_writes=True)) as client:
        assert {t.name for t in await client.list_tools()} == READ_TOOLS[name] | WRITE_TOOLS[name]


@pytest.mark.parametrize("name", SERVERS)
async def test_a_hidden_write_tool_cannot_be_called_by_name(connection, call, name):
    before = connection.scalar(select(func.count(ChangeHistory.id)))
    for tool in WRITE_TOOLS[name]:
        with pytest.raises(ToolError, match="(?i)unknown|not found|disabled"):
            await call(name, tool, writes=False)
    assert connection.scalar(select(func.count(ChangeHistory.id))) == before


@pytest.mark.parametrize("name", SERVERS)
async def test_every_tool_is_described_and_none_lets_the_caller_choose_a_family(
    connection, family, name
):
    built = SERVERS[name].build(kitchen_for(connection, family), allow_writes=True)
    async with Client(built) as client:
        for tool in await client.list_tools():
            assert tool.description
            assert "family" not in str(list(tool.input_schema["properties"]))
            assert tool.annotations.read_only_hint == (tool.name in READ_TOOLS[name])


# --- Pantry ---


async def test_list_items(call):
    items = (await call("pantry", "list_items"))["items"]
    assert len(items) == 30
    assert items[0]["name"] == "Spinach" and items[0]["days_left"] == 1
    assert all(i["expiry_is_estimate"] for i in items)
    vegetables = (await call("pantry", "list_items", section="vegetables"))["items"]
    assert {i["section"] for i in vegetables} == {"vegetables"}
    assert {i["name"] for i in items if i["low_stock"]} == {
        "Whole wheat flour",
        "Toor dal",
        "Sunflower oil",
    }


async def test_expiring_soon_keeps_old_food_apart(connection, call, family):
    connection.execute(
        update(PantryItem)
        .where(PantryItem.family_id == family, PantryItem.label == "Paneer")
        .values(expires_on=TODAY - timedelta(days=1))
    )
    result = await call("pantry", "expiring_soon", days=2)
    assert {i["name"] for i in result["use_soon"]} == {
        "Spinach",
        "Fenugreek leaves",
        "Coriander leaves",
        "Milk",
    }
    assert [i["name"] for i in result["past_their_date"]] == ["Paneer"]
    assert "Never say" in result["note"]


async def test_add_item_estimates_the_expiry(call):
    added = await call("pantry", "add_item", name="palak", qty=0.5, unit="kg")
    assert added["verified"]
    assert added["item"] | {"id": 0} == added["item"] | {
        "id": 0,
        "name": "Spinach",
        "qty": 500,
        "unit": "g",
        "place": "fridge",
        "expires_on": "2026-12-26",
        "expiry_is_estimate": True,
    }


async def test_add_item_keeps_a_printed_date(call):
    added = await call(
        "pantry", "add_item", name="milk", qty=1, unit="litre", expires_on="2027-01-05"
    )
    assert added["item"]["expires_on"] == "2027-01-05"
    assert not added["item"]["expiry_is_estimate"]


async def test_add_item_never_guesses_what_something_is(call):
    added = await call("pantry", "add_item", name="vegan cheese", qty=200, unit="g")
    assert not added["verified"]
    assert added["item"]["ingredient"] is None
    assert added["item"]["expires_on"] is None
    assert "not verified" in added["message"]


async def test_use_item_takes_the_soonest_to_expire_first(connection, call, family):
    await call("pantry", "add_item", name="spinach", qty=300, unit="g")
    used = await call("pantry", "use_item", name="spinach", qty=300, unit="g")
    assert [(i["qty"], i["days_left"]) for i in used["left"]] == [(250, 3)]


async def test_use_item_leaves_old_food_until_last(connection, call, family):
    await call("pantry", "add_item", name="spinach", qty=100, unit="g", expires_on="2026-12-20")
    used = await call("pantry", "use_item", name="spinach", qty=250, unit="g")
    assert [i["status"] for i in used["left"]] == ["past its date"]
    assert "past its" not in used["message"]
    used = await call("pantry", "use_item", name="spinach", qty=50, unit="g")
    assert "past its estimated date" in used["message"]


async def test_use_item_converts_units(call):
    # Six eggs at 50 g each.
    used = await call("pantry", "use_item", name="eggs", qty=100, unit="g")
    assert used["left"][0]["qty"] == 4
    used = await call("pantry", "use_item", name="egg", qty=2, unit="pieces")
    assert used["left"][0]["qty"] == 2


async def test_using_too_much_changes_nothing(connection, call, family):
    await call("pantry", "add_item", name="spinach", qty=100, unit="g")
    before = await call("pantry", "list_items")
    with pytest.raises(ToolError, match="not enough"):
        await call("pantry", "use_item", name="spinach", qty=5, unit="kg")
    assert await call("pantry", "list_items") == before


async def test_using_something_that_is_not_there(call):
    with pytest.raises(ToolError, match="no avocado"):
        await call("pantry", "use_item", name="avocado", qty=1, unit="piece")


@pytest.mark.parametrize(
    "bad",
    [
        {"qty": 0, "unit": "g"},
        {"qty": -5, "unit": "g"},
        {"qty": 1, "unit": "handful"},
        {"qty": 1, "unit": "g", "bought_on": "2030-01-01"},
    ],
)
async def test_bad_amounts_are_refused(connection, call, family, bad):
    with pytest.raises(ToolError):
        await call("pantry", "add_item", name="rice", **bad)
    count = select(func.count(PantryItem.id)).where(PantryItem.family_id == family)
    assert connection.scalar(count) == 30


# --- Recipes ---


async def test_search_only_returns_what_everyone_can_eat(call):
    result = await call("recipes", "search_recipes", limit=50)
    assert result["checked_for"] == ["Arjun", "Meera", "Kabir", "Nirmala"]
    assert result["recipes"] and all(r["suitable"] for r in result["recipes"])
    assert result["blocked"] + len(result["recipes"]) == 50
    titles = {r["title"] for r in result["recipes"]}
    assert "Moong dal tadka" in titles
    assert not titles & {"Chicken curry", "Poha", "Palak paneer", "Egg fried rice"}


async def test_search_answers_the_example_request(call):
    result = await call("recipes", "search_recipes", meal="dinner", max_minutes=30, max_rupees=200)
    assert len(result["recipes"]) >= 3
    assert all(r["minutes"]["total"] <= 30 for r in result["recipes"])
    assert any("estimate" in note for r in result["recipes"] for note in r["notes"])


async def test_search_puts_food_to_use_soon_first(call):
    found = (await call("recipes", "search_recipes"))["recipes"]
    counts = [len(r["uses_soon"]) for r in found]
    assert counts[0] >= 2 and counts == sorted(counts, reverse=True)


async def test_blocked_recipes_can_be_shown_with_the_reason(call):
    result = await call("recipes", "search_recipes", query="poha", include_unsuitable=True)
    poha = next(r for r in result["recipes"] if r["title"] == "Poha")
    assert not poha["suitable"]
    assert any("Arjun" in p and "peanut" in p for p in poha["problems"])


async def test_search_follows_who_is_eating_today(connection, call, family):
    connection.execute(
        update(Person)
        .where(Person.family_id == family, Person.name != "Meera")
        .values(eating_today=False)
    )
    result = await call("recipes", "search_recipes", query="palak paneer")
    assert result["checked_for"] == ["Meera"]
    assert result["recipes"][0]["title"] == "Palak paneer"
    assert result["recipes"][0]["label"] == "Checked by a person"


async def test_search_understands_indian_names_and_filters(call):
    found = await call(
        "recipes", "search_recipes", query="मूंग दाल", include_unsuitable=True, limit=50
    )
    assert "Moong dal tadka" in {r["title"] for r in found["recipes"]}
    thai = await call(
        "recipes", "search_recipes", cuisine="Thai", include_unsuitable=True, limit=50
    )
    assert len(thai["recipes"]) == 5
    no_oven = await call(
        "recipes", "search_recipes", equipment=["stove"], include_unsuitable=True, limit=50
    )
    assert "Margherita pizza" not in {r["title"] for r in no_oven["recipes"]}


async def test_an_empty_search_says_why(call):
    unknown = await call("recipes", "search_recipes", query="sushi")
    assert "No saved recipe matches" in unknown["note"]
    blocked = await call("recipes", "search_recipes", query="chicken curry", cuisine="North Indian")
    assert blocked["recipes"] == [] and "none suits everyone" in blocked["note"]
    assert (await call("recipes", "search_recipes"))["note"] is None


async def test_food_past_its_date_does_not_count_as_food_at_home(connection, call, family):
    wanted = {"query": "methi thepla", "limit": 1}
    before = (await call("recipes", "search_recipes", **wanted))["recipes"][0]
    assert "Fenugreek leaves" not in before["missing"]
    connection.execute(
        update(PantryItem)
        .where(PantryItem.family_id == family, PantryItem.label == "Fenugreek leaves")
        .values(expires_on=TODAY - timedelta(days=1))
    )
    after = (await call("recipes", "search_recipes", **wanted))["recipes"][0]
    assert "Fenugreek leaves" in after["missing"] and "Fenugreek leaves" not in after["uses_soon"]


async def test_get_recipe_scales(connection, call):
    rid = recipe_id(connection, "palak-paneer")
    full = await call("recipes", "get_recipe", recipe_id=rid, servings=6)
    spinach = next(i for i in full["ingredients"] if i["ingredient"] == "spinach")
    assert spinach["qty"] == 750 and full["servings"] == 6
    assert full["steps"] and not full["summary"]["suitable"]


async def test_get_recipe_shows_waiting_time(connection, call):
    full = await call("recipes", "get_recipe", recipe_id=recipe_id(connection, "rajma"))
    assert full["summary"]["minutes"]["wait"] == 480


async def test_find_substitute_checks_the_family(call):
    result = await call("recipes", "find_substitute", ingredient="moongphali")
    assert result["ingredient"] == "Peanuts"
    by_name = {s["name"]: s for s in result["substitutes"]}
    assert by_name["Makhana"]["suitable"]
    assert by_name["Cashews"]["problems"] == ["Arjun: may contain peanut"]
    assert result["substitutes"][0]["suitable"]


async def test_find_substitute_does_not_invent(call):
    with pytest.raises(ToolError, match="do not know"):
        await call("recipes", "find_substitute", ingredient="dragon scales")
    assert (await call("recipes", "find_substitute", ingredient="water"))["substitutes"] == []


NEW = {
    "title": "Quick jeera rice",
    "cuisine": "North Indian",
    "meal": ["dinner"],
    "minutes_prep": 5,
    "minutes_cook": 20,
    "minutes_wait": 0,
    "servings": 4,
    "ingredients": [
        {"text": "0.3 kg basmati rice", "qty": 0.3, "unit": "kg"},
        {"text": "1 tsp jeera", "qty": 2, "unit": "g"},
    ],
    "steps": [{"text": "Fry the jeera, add the rice and cook."}],
    "source": "ai-created",
}


async def test_a_saved_recipe_can_be_found_and_is_labelled(call):
    saved = await call("recipes", "save_recipe", recipe=NEW)
    assert saved["label"] == "AI-created, not tested" and saved["not_verified"] == []
    found = (await call("recipes", "search_recipes", query="quick jeera rice"))["recipes"][0]
    assert found["id"] == saved["id"] and found["suitable"]
    full = await call("recipes", "get_recipe", recipe_id=saved["id"])
    assert full["ingredients"][0]["qty"] == 300
    again = await call("recipes", "save_recipe", recipe=NEW)
    assert again["id"] != saved["id"]


async def test_a_saved_recipe_with_an_unknown_ingredient_is_blocked(call):
    odd = NEW | {"ingredients": [{"text": "100 g vegan cheese", "qty": 100, "unit": "g"}]}
    saved = await call("recipes", "save_recipe", recipe=odd)
    assert saved["not_verified"] == ["100 g vegan cheese"]
    full = await call("recipes", "get_recipe", recipe_id=saved["id"])
    assert not full["summary"]["suitable"]


@pytest.mark.parametrize(
    "change",
    [
        {"source": "hand-checked"},
        {"source": "imported"},
        {"source_url": "javascript:alert(1)"},
        {"verified": True},
        {"servings": 0},
        {"ingredients": []},
    ],
)
async def test_a_bad_recipe_is_refused(call, change):
    with pytest.raises(ToolError):
        await call("recipes", "save_recipe", recipe=NEW | change)


async def test_nobody_in_the_family_means_no_recipes(connection, call):
    empty = connection.scalar(insert(Family).values(name="Empty").returning(Family.id))
    with pytest.raises(ToolError, match="Add the people"):
        await call("recipes", "search_recipes", who=empty)


# --- Profiles ---


async def test_get_family(call):
    info = await call("profiles", "get_family")
    assert info["weekly_budget"] == 2500
    arjun = info["people"][0]
    assert (arjun["name"], arjun["diet"], arjun["allergies"]) == ("Arjun", "any", ["peanut"])


async def test_get_favourites(call):
    found = (await call("profiles", "get_favourites"))["favourites"]
    assert {f["title"] for f in found} == {"Rajma", "Gujarati kadhi", "Palak paneer"}
    assert found[-1]["stars"] == {"Meera": 5, "Kabir": 4}


async def test_save_rating_adds_then_replaces(connection, call, family):
    rid = recipe_id(connection, "guacamole")
    first = await call("profiles", "save_rating", person="meera", recipe_id=rid, stars=2)
    assert first["replaced"] is None
    second = await call("profiles", "save_rating", person="Meera", recipe_id=rid, stars=5)
    assert second["replaced"] == 2
    count = select(func.count(Rating.id)).where(Rating.recipe_id == rid)
    assert connection.scalar(count) == 1


@pytest.mark.parametrize("bad", [{"person": "Nobody"}, {"stars": 6}, {"recipe_id": 10**6}])
async def test_a_bad_rating_is_refused(connection, call, bad):
    good = {"person": "Meera", "recipe_id": recipe_id(connection, "rajma"), "stars": 3}
    with pytest.raises(ToolError):
        await call("profiles", "save_rating", **good | bad)


# --- Shopping ---


async def test_the_list_is_grouped_and_merged(call):
    empty = await call("shopping", "view_list")
    assert empty["sections"] == [] and empty["estimated_total_rupees"] == 0
    await call("shopping", "add_to_list", items=[{"name": "pyaaz", "qty": 1, "unit": "kg"}])
    added = await call(
        "shopping",
        "add_to_list",
        items=[
            {"name": "onions", "qty": 500, "unit": "g"},
            {"name": "avocado", "qty": 2, "unit": "pieces"},
            {"name": "birthday candles", "qty": 1, "unit": "piece"},
        ],
    )
    assert added["not_verified"] == ["birthday candles"]
    seen = await call("shopping", "view_list")
    assert [s["section"] for s in seen["sections"]] == ["fruit", "not known", "vegetables"]
    onion = seen["sections"][2]["items"][0]
    assert onion["qty"] == 1500 and onion["estimated_rupees"] == pytest.approx(65.46)
    assert seen["without_a_price"] == ["Avocado", "birthday candles"]


async def test_estimate_cost_never_guesses(connection, call):
    result = await call(
        "shopping",
        "estimate_cost",
        items=[
            {"name": "rice", "qty": 1, "unit": "kg"},
            {"name": "eggs", "qty": 1, "unit": "dozen"},
            {"name": "avocado", "qty": 1, "unit": "piece"},
            {"name": "unicorn", "qty": 1, "unit": "piece"},
        ],
    )
    rice, eggs, avocado, unicorn = result["items"]
    assert rice["estimated_rupees"] == 48.46 and rice["price_date"] == "2026-12-23"
    assert eggs["estimated_rupees"] == pytest.approx(115.56)
    assert avocado["estimated_rupees"] is None and "no price" in avocado["problem"]
    assert "do not know" in unicorn["problem"]
    assert not result["complete"] and "estimate" in result["note"]


# --- Families are kept apart ---


async def test_one_family_cannot_see_or_change_another(connection, call, family, other):
    mine = await call("recipes", "save_recipe", recipe=NEW)
    await call("shopping", "add_to_list", items=[{"name": "rice", "qty": 1, "unit": "kg"}])

    assert (await call("pantry", "list_items", who=other))["items"] == []
    assert (await call("pantry", "expiring_soon", who=other))["use_soon"] == []
    assert (await call("shopping", "view_list", who=other))["sections"] == []
    assert (await call("profiles", "get_favourites", who=other))["favourites"] == []
    assert [p["name"] for p in (await call("profiles", "get_family", who=other))["people"]] == [
        "Zed"
    ]
    titles = await call("recipes", "search_recipes", who=other, query="quick jeera", limit=50)
    assert "Quick jeera rice" not in {r["title"] for r in titles["recipes"]}

    with pytest.raises(ToolError):
        await call("recipes", "get_recipe", who=other, recipe_id=mine["id"])
    with pytest.raises(ToolError):
        await call("pantry", "use_item", who=other, name="spinach", qty=1, unit="g")
    with pytest.raises(ToolError):
        await call("profiles", "save_rating", who=other, person="Meera", recipe_id=1, stars=1)
    with pytest.raises(ToolError):
        await call(
            "profiles", "save_rating", who=other, person="Zed", recipe_id=mine["id"], stars=1
        )
    with pytest.raises(ToolError):
        await call(
            "shopping",
            "add_to_list",
            who=other,
            items=[{"name": "rice", "qty": 1, "unit": "kg"}],
            recipe_id=mine["id"],
        )
    await call(
        "shopping", "add_to_list", who=other, items=[{"name": "rice", "qty": 5, "unit": "kg"}]
    )
    mine_only = select(ShoppingItem.qty).where(ShoppingItem.family_id == family)
    assert connection.scalars(mine_only).all() == [1000]


# --- Every write leaves what undo needs ---


async def test_every_write_is_recorded(connection, call, family):
    await call("pantry", "add_item", name="spinach", qty=100, unit="g")
    await call("pantry", "use_item", name="spinach", qty=300, unit="g")
    await call("shopping", "add_to_list", items=[{"name": "rice", "qty": 1, "unit": "kg"}])
    await call("recipes", "save_recipe", recipe=NEW)
    rid = recipe_id(connection, "rajma")
    await call("profiles", "save_rating", person="Arjun", recipe_id=rid, stars=1)

    history = connection.execute(
        select(ChangeHistory.__table__)
        .where(ChangeHistory.family_id == family)
        .order_by(ChangeHistory.id)
    ).all()
    assert [(h.table_name, h.action) for h in history] == [
        ("pantry_items", "insert"),
        ("pantry_items", "delete"),
        ("pantry_items", "update"),
        ("shopping_items", "insert"),
        ("recipes", "insert"),
        ("ratings", "update"),
    ]
    used = history[1:3]
    assert used[0].batch_id == used[1].batch_id != history[0].batch_id
    assert used[0].before["label"] == "Spinach" and used[0].before["qty"] == "250.000"
    assert history[-1].before["stars"] == 5 and history[-1].after["stars"] == 1


async def test_a_database_error_is_not_shown_to_the_caller(connection, family):
    @contextmanager
    def broken():
        raise RuntimeError("password=secret host=10.0.0.1")
        yield

    async with Client(pantry.build(Kitchen(broken, family))) as client:
        with pytest.raises(ToolError) as error:
            await client.call_tool("list_items", {})
    assert "secret" not in str(error.value)


# --- Each server runs by itself, on data that is really saved ---


@pytest.fixture
def sample_on_disk(engine):
    """The servers run in another process, so this family has to be really saved."""
    with engine.begin() as connection:
        family_id = sample_kitchen.reset(connection, TODAY)
    yield family_id
    with engine.begin() as connection:
        connection.execute(Family.__table__.delete().where(Family.id == family_id))


@pytest.mark.parametrize("name", SERVERS)
async def test_each_server_runs_on_its_own(engine, sample_on_disk, name):
    transport = StdioTransport(
        sys.executable,
        ["-m", f"backend.mcp_servers.{name}"],
        cwd=str(Path(__file__).parent.parent),
        env={"DATABASE_URL": engine.url.render_as_string(hide_password=False)},
        keep_alive=False,
    )
    async with Client(transport) as client:
        assert {t.name for t in await client.list_tools()} == READ_TOOLS[name]
        first = {"pantry": "list_items", "recipes": "search_recipes"}
        tool = first.get(name) or {"profiles": "get_family", "shopping": "view_list"}[name]
        assert (await client.call_tool(tool, {})).structured_content


async def test_two_people_at_once_do_not_lose_each_others_changes(engine, sample_on_disk):
    kitchen = Kitchen(engine.begin, sample_on_disk, lambda: TODAY)
    rice = {"items": [{"name": "rice", "qty": 100, "unit": "g"}]}
    egg = {"name": "egg", "qty": 1, "unit": "piece"}
    async with (
        Client(shopping.build(kitchen, allow_writes=True)) as shop,
        Client(pantry.build(kitchen, allow_writes=True)) as food,
    ):
        await asyncio.gather(*[shop.call_tool("add_to_list", rice) for _ in range(8)])
        # Nine people reach for six eggs.
        eggs = await asyncio.gather(
            *[food.call_tool("use_item", egg) for _ in range(9)], return_exceptions=True
        )
        assert sum(isinstance(result, ToolError) for result in eggs) == 3
    with engine.connect() as connection:
        listed = select(ShoppingItem.qty).where(ShoppingItem.family_id == sample_on_disk)
        assert connection.scalars(listed).all() == [800]


def test_ingredient_places_are_sensible(connection):
    rows = {r.key: r for r in connection.execute(select(Ingredient.__table__))}
    places = {k: pantry.usual_place(rows[k]) for k in ("milk", "spinach", "onion", "rice", "egg")}
    assert places == {
        "milk": "fridge",
        "spinach": "fridge",
        "onion": "room",
        "rice": "room",
        "egg": "fridge",
    }
