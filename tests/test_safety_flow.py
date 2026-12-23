"""Retry, approval, saving and undo, with a scripted model and no real one."""

from datetime import timedelta
from uuid import uuid4

import pytest
from fastmcp import Client
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import delete, func, insert, select, update

from backend.agent import changes
from backend.agent.__main__ import read_choice, show
from backend.agent.graph import MAX_MODEL_CALLS, MAX_TRIES, Chef
from backend.db.checkpoints import open_checkpointer
from backend.db.models import (
    ChangeHistory,
    CookedLog,
    Family,
    PantryItem,
    Person,
    Rating,
    Recipe,
    ShoppingItem,
)
from backend.db.undo import UndoError, undo
from backend.mcp_servers import pantry, profiles, recipes, shopping
from backend.mcp_servers.recipes import plan_recipe
from backend.rules import Limits
from data import sample_kitchen
from tests.test_agent import model, turn
from tests.test_mcp_servers import NEW, TODAY, kitchen_for, recipe_id

HOUSEHOLD = (PantryItem, ShoppingItem, Rating, CookedLog)


@pytest.fixture
def family(connection):
    return sample_kitchen.reset(connection, TODAY)


@pytest.fixture
def kitchen(connection, family):
    return kitchen_for(connection, family)


@pytest.fixture
def ids(connection):
    return lambda *slugs: [recipe_id(connection, slug) for slug in slugs]


@pytest.fixture
def snapshot(connection, family):
    """Everything this family has, to prove that nothing changed."""

    def _snapshot():
        return {
            m.__tablename__: connection.execute(
                select(m.__table__).where(m.family_id == family).order_by(m.id)
            ).all()
            for m in HOUSEHOLD
        }

    return _snapshot


def say(reply="Here you go.", picks=(), changes=(), cooked=None):
    return turn(
        "Answer",
        reply=reply,
        picks=[{"recipe_id": i, "why": "It fits."} for i in picks],
        changes=[dict(zip(("action", "name", "qty", "unit"), c, strict=True)) for c in changes],
        cooked_recipe_id=cooked,
    )


def chef_with(kitchen, *turns, **options):
    fake = model(*turns)
    return Chef(kitchen, fake, InMemorySaver(), **options), fake


# --- Trying again ---


async def test_an_unsafe_dish_triggers_a_retry_with_the_reason(kitchen, ids):
    [poha, dal] = ids("kanda-poha", "moong-dal-tadka")
    steps = []
    chef, fake = chef_with(kitchen, say(picks=[poha]), say(picks=[dal]), on_step=steps.append)
    outcome = await chef.ask("Dinner?", "a")
    assert [d.facts.id for d in outcome.dishes] == [dal]
    assert outcome.tries == 2 and steps == ["retry"]
    told = fake.seen[1][-1].content
    assert f"recipe {poha}" in told and "peanut" in told
    assert "Poha" not in show(outcome)


async def test_the_second_answer_is_checked_too(kitchen, ids):
    unsafe = ids("kanda-poha", "chicken-curry", "palak-paneer")
    chef, fake = chef_with(kitchen, *[say("Safe!", picks=[i]) for i in unsafe])
    outcome = await chef.ask("Dinner?", "a")
    assert len(fake.seen) == MAX_TRIES == outcome.tries
    assert outcome.dishes == [] and "After 3 tries" in outcome.reply
    text = show(outcome)
    assert "Safe!" not in text
    assert not any(title in text for title in ("Poha", "Chicken curry", "Palak paneer"))


async def test_retries_share_one_limit_on_model_calls(kitchen, ids):
    [poha] = ids("kanda-poha")

    def busy():
        while True:
            yield from [turn("get_family")] * 4
            yield say(picks=[poha])

    fake = model()
    fake.messages = busy()
    outcome = await Chef(kitchen, fake, InMemorySaver()).ask("Dinner?", "a")
    assert outcome.dishes == [] and len(fake.seen) <= MAX_MODEL_CALLS


# --- Approval ---


async def test_nothing_is_saved_before_approval(kitchen, ids, snapshot, connection):
    [thepla] = ids("methi-thepla")
    before = snapshot()
    chef, _ = chef_with(kitchen, say(picks=[thepla], changes=[("add_to_kitchen", "rice", 1, "kg")]))
    outcome = await chef.ask("I bought 1 kg rice. Dinner?", "a")
    assert [p.text.split(",")[0] for p in outcome.proposals] == [
        "Add to the kitchen: Rice",
        "Add to the shopping list: Cumin powder",
        "Add to the shopping list: Ajwain",
    ]
    assert snapshot() == before
    history = select(func.count(ChangeHistory.id)).where(
        ChangeHistory.family_id == kitchen.family_id
    )
    assert connection.scalar(history) == 0
    assert "Not saved yet" in show(outcome)


async def test_only_approved_items_are_saved(kitchen, ids, snapshot):
    before = snapshot()
    chef, _ = chef_with(kitchen, say(picks=ids("methi-thepla")))
    outcome = await chef.ask("Dinner?", "a")
    done = await chef.approve("a", outcome.batch, [2])
    assert done.reply.startswith("Saved")
    after = snapshot()
    assert [row.label for row in after["shopping_items"]] == ["Ajwain"]
    assert after["shopping_items"][0].recipe_id == ids("methi-thepla")[0]
    assert after["pantry_items"] == before["pantry_items"]


@pytest.mark.parametrize("numbers", [[], [99], [1, 99], [-1], [0]])
async def test_no_or_an_unknown_number_saves_nothing(kitchen, ids, snapshot, numbers):
    before = snapshot()
    chef, _ = chef_with(kitchen, say(picks=ids("methi-thepla")))
    outcome = await chef.ask("Dinner?", "a")
    assert "Nothing was saved" in (await chef.approve("a", outcome.batch, numbers)).reply
    assert snapshot() == before


async def test_an_approval_works_once_and_only_for_its_own_request(kitchen, ids, snapshot):
    chef, _ = chef_with(
        kitchen, say(picks=ids("methi-thepla")), say(picks=ids("khaman-dhokla")), say("Hello")
    )
    old = await chef.ask("Dinner?", "a")
    new = await chef.ask("Something else?", "a")
    assert "nothing waiting" in (await chef.approve("a", old.batch, [1])).reply
    assert "nothing waiting" in (await chef.approve("b", new.batch, [1])).reply
    assert snapshot()["shopping_items"] == []
    assert (await chef.approve("a", new.batch, [1])).reply.startswith("Saved")
    assert "nothing waiting" in (await chef.approve("a", new.batch, [1])).reply
    assert len(snapshot()["shopping_items"]) == 1


async def test_a_new_question_drops_what_was_waiting(kitchen, ids, snapshot):
    chef, _ = chef_with(kitchen, say(picks=ids("methi-thepla")), say("Hello"))
    old = await chef.ask("Dinner?", "a")
    assert (await chef.ask("Hi", "a")).proposals == []
    assert "nothing waiting" in (await chef.approve("a", old.batch, [1])).reply
    assert snapshot()["shopping_items"] == []


async def test_another_family_cannot_approve_or_read_the_chat(connection, kitchen, ids):
    other = connection.scalar(insert(Family).values(name="Other").returning(Family.id))
    connection.execute(insert(Person).values(family_id=other, name="Zed", diet="any"))
    saver = InMemorySaver()
    mine = Chef(kitchen, model(say(picks=ids("methi-thepla"))), saver)
    fake = model(say("Hi"))
    theirs = Chef(kitchen_for(connection, other), fake, saver)
    outcome = await mine.ask("A secret dinner?", "a")
    assert "nothing waiting" in (await theirs.approve("a", outcome.batch, [1])).reply
    await theirs.ask("Hello", "a")
    assert "secret" not in str(fake.seen)


async def test_if_one_change_fails_none_is_saved(connection, kitchen, family, snapshot):
    chef, _ = chef_with(
        kitchen,
        say(
            changes=[
                ("add_to_shopping_list", "rice", 1, "kg"),
                ("use_from_kitchen", "milk", 100, "ml"),
            ]
        ),
    )
    outcome = await chef.ask("Add rice to the list, and I used 100 ml milk", "a")
    # Someone else finishes the milk before the approval.
    connection.execute(
        delete(PantryItem).where(PantryItem.family_id == family, PantryItem.label == "Milk")
    )
    before = snapshot()
    done = await chef.approve("a", outcome.batch, [1, 2])
    assert "Nothing was saved" in done.reply and "milk" in done.reply
    assert snapshot() == before


async def test_a_change_that_cannot_work_is_explained_and_not_offered(kitchen):
    chef, _ = chef_with(
        kitchen,
        say(
            changes=[
                ("use_from_kitchen", "milk", 50, "litre"),
                ("add_to_kitchen", "rice", 1, "handful"),
                ("add_to_kitchen", "vegan cheese", 200, "g"),
            ]
        ),
    )
    outcome = await chef.ask("...", "a")
    assert len(outcome.warnings) == 2
    [cheese] = outcome.proposals
    assert cheese.number == 1 and "Not verified for allergies" in cheese.text


async def test_saving_the_same_batch_twice_saves_it_once(kitchen, snapshot):
    proposal = changes.Proposal(
        number=1, tool="add_item", arguments={"name": "rice", "qty": 1, "unit": "kg"}, text=""
    )
    batch = uuid4()
    await changes.save([proposal], batch, kitchen)
    once = snapshot()
    await changes.save([proposal], batch, kitchen)
    assert snapshot() == once


# --- Cooking a dish ---


async def test_cooking_a_dish_uses_what_is_at_home(kitchen, ids, snapshot):
    [dal] = ids("moong-dal-tadka")
    chef, _ = chef_with(kitchen, say("Enjoy!", cooked=dal))
    before = {r.label: r.qty for r in snapshot()["pantry_items"]}
    outcome = await chef.ask("I cooked moong dal tadka", "a")
    assert outcome.proposals[0].text == "Record that you cooked Moong dal tadka for 4"
    await chef.approve("a", outcome.batch, [p.number for p in outcome.proposals])
    after = snapshot()
    left = {r.label: r.qty for r in after["pantry_items"]}
    moong = next(label for label in before if "moong" in label.lower())
    assert left.get(moong, 0) < before[moong]
    assert [r.recipe_id for r in after["cooked_log"]].count(dal) >= 1
    assert after["shopping_items"] == []


def test_a_plan_never_uses_food_past_its_date(connection, kitchen, family, ids):
    [thepla] = ids("methi-thepla")
    connection.execute(
        update(PantryItem)
        .where(PantryItem.family_id == family, PantryItem.label == "Fenugreek leaves")
        .values(expires_on=TODAY - timedelta(days=1))
    )
    plan = plan_recipe(kitchen, thepla)
    assert "Fenugreek leaves" not in {a.name for a in plan.to_use}
    assert "Fenugreek leaves" in {a.name for a in plan.to_buy}


async def test_every_planned_amount_can_really_be_used(connection, kitchen):
    """For all 50 recipes: the plan never asks for more than there is."""
    with kitchen.together(keep=False) as rehearsal:
        async with Client(pantry.build(rehearsal, allow_writes=True)) as client:
            for rid in connection.scalars(select(Recipe.id).where(Recipe.family_id.is_(None))):
                with connection.begin_nested() as one_recipe:
                    for amount in plan_recipe(rehearsal, rid).to_use:
                        await client.call_tool("use_item", vars(amount))
                    one_recipe.rollback()


async def test_items_already_on_the_list_are_not_offered_again(kitchen, ids):
    chef, _ = chef_with(kitchen, *[say(picks=ids("methi-thepla"))] * 2)
    first = await chef.ask("Dinner?", "a")
    await chef.approve("a", first.batch, [1])
    assert len((await chef.ask("Dinner?", "a")).proposals) == len(first.proposals) - 1


# --- Memory ---


async def test_an_allergy_said_once_is_remembered(kitchen, ids):
    [kadhi, dal] = ids("gujarati-kadhi", "moong-dal-tadka")
    chef, fake = chef_with(
        kitchen, say(picks=[dal]), say(picks=[kadhi]), say(picks=[dal]), say(picks=[kadhi])
    )
    await chef.ask("Dinner without curd", "a")
    second = await chef.ask("Something else?", "a")
    assert [d.facts.id for d in second.dishes] == [dal]
    assert "without curd" in str(fake.seen[1])
    # A new chat starts without it.
    assert [d.facts.id for d in (await chef.ask("Dinner?", "b")).dishes] == [kadhi]


def test_later_limits_replace_time_and_money_but_only_add_to_avoid():
    first = Limits(max_minutes=20, max_rupees=50, per_person=True, avoid_allergens={"milk"})
    second = Limits(max_minutes=60, avoid_ingredients={"onion"}, diets={"vegan"})
    both = first.then(second)
    assert (both.max_minutes, both.max_rupees, both.per_person) == (60, 50, True)
    assert both.avoid_allergens == {"milk"} and both.avoid_ingredients == {"onion"}
    assert not both.then(Limits(max_rupees=200)).per_person


async def test_a_search_obeys_known_limits_whatever_the_model_asks(kitchen):
    server = recipes.build(kitchen, limits=Limits(max_minutes=25))
    async with Client(server) as client:
        result = await client.call_tool("search_recipes", {"max_minutes": 600, "limit": 50})
    found = result.structured_content["recipes"]
    assert found and all(r["minutes"]["total"] <= 25 for r in found)


async def test_the_chat_and_a_waiting_approval_survive_a_restart(engine):
    """With the real checkpointer, and a second `Chef` that shares nothing with the first."""
    with engine.begin() as connection:
        family = sample_kitchen.reset(connection, TODAY)
        [thepla] = [recipe_id(connection, "methi-thepla")]
    try:
        from backend.mcp_servers.common import Kitchen

        kitchen = Kitchen(engine.begin, family, lambda: TODAY)
        async with open_checkpointer(engine) as saver:
            outcome = await Chef(kitchen, model(say(picks=[thepla])), saver).ask("Dinner?", "a")
        async with open_checkpointer(engine) as saver:
            fake = model(say("Hi"))
            chef = Chef(kitchen, fake, saver)
            assert (await chef.approve("a", outcome.batch, [1])).reply.startswith("Saved")
            await chef.ask("What did I say?", "a")
            assert "Dinner?" in str(fake.seen[0]) and "Methi thepla" in str(fake.seen[0])
        with engine.connect() as connection:
            count = select(func.count()).where(ShoppingItem.family_id == family)
            assert connection.scalar(count) == 1
    finally:
        with engine.begin() as connection:
            connection.execute(delete(Family).where(Family.id == family))


# --- Undo ---


async def do(kitchen, server, tool, **arguments):
    async with Client(server.build(kitchen, allow_writes=True)) as client:
        return (await client.call_tool(tool, arguments)).structured_content


async def test_every_kind_of_change_can_be_undone(connection, kitchen, family, ids, snapshot):
    [rajma, guacamole] = ids("rajma", "guacamole")
    count = select(func.count(Recipe.id))
    states = [(snapshot(), connection.scalar(count))]
    rice = {"name": "rice", "qty": 1, "unit": "kg"}
    for server, tool, arguments in [
        (pantry, "add_item", rice),
        (pantry, "use_item", {"name": "spinach", "qty": 250, "unit": "g"}),  # deletes the row
        (pantry, "use_item", {"name": "milk", "qty": 100, "unit": "ml"}),
        (shopping, "add_to_list", {"items": [rice]}),
        (shopping, "add_to_list", {"items": [rice]}),  # adds to the same row
        (profiles, "save_rating", {"person": "Meera", "recipe_id": guacamole, "stars": 2}),
        (profiles, "save_rating", {"person": "Arjun", "recipe_id": rajma, "stars": 1}),
        (recipes, "log_cooked", {"recipe_id": rajma, "servings": 4}),
        (recipes, "save_recipe", {"recipe": NEW}),
    ]:
        await do(kitchen, server, tool, **arguments)
        states.append((snapshot(), connection.scalar(count)))
    assert len({str(state) for state in states}) == len(states)
    while len(states) > 1:
        states.pop()
        assert undo(connection, family).lines
        assert (snapshot(), connection.scalar(count)) == states[-1]
    with pytest.raises(UndoError, match="nothing to undo"):
        undo(connection, family)


async def test_one_approval_is_undone_as_one(connection, kitchen, family, ids, snapshot):
    before = snapshot()
    chef, _ = chef_with(kitchen, say(cooked=ids("moong-dal-tadka")[0]))
    outcome = await chef.ask("I cooked moong dal tadka", "a")
    await chef.approve("a", outcome.batch, [p.number for p in outcome.proposals])
    assert snapshot() != before
    assert len(undo(connection, family).lines) == len(outcome.proposals)
    assert snapshot() == before


async def test_undo_does_not_wipe_out_a_newer_change(connection, kitchen, family, snapshot):
    rice = {"items": [{"name": "rice", "qty": 1, "unit": "kg"}]}
    await do(kitchen, shopping, "add_to_list", **rice)
    first = connection.scalar(
        select(ChangeHistory.batch_id).where(ChangeHistory.family_id == family)
    )
    await do(kitchen, shopping, "add_to_list", **rice)
    now = snapshot()
    with pytest.raises(UndoError, match="Rice, .* has changed since"):
        undo(connection, family, first)
    assert snapshot() == now


async def test_a_recipe_in_use_is_not_removed_by_undo(connection, kitchen, family):
    saved = await do(kitchen, recipes, "save_recipe", recipe=NEW)
    batch = connection.scalar(
        select(ChangeHistory.batch_id).where(ChangeHistory.family_id == family)
    )
    await do(kitchen, profiles, "save_rating", person="Meera", recipe_id=saved["id"], stars=5)
    with pytest.raises(UndoError, match="has been used"):
        undo(connection, family, batch)


async def test_one_family_cannot_undo_for_another(connection, kitchen, snapshot):
    other = connection.scalar(insert(Family).values(name="Other").returning(Family.id))
    await do(kitchen, pantry, "add_item", name="rice", qty=1, unit="kg")
    batch = connection.scalar(select(ChangeHistory.batch_id).order_by(ChangeHistory.id.desc()))
    now = snapshot()
    for which in (None, batch):
        with pytest.raises(UndoError, match="nothing to undo"):
            undo(connection, other, which)
    assert snapshot() == now


# --- What a person types at the approval question ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("all", [1, 2, 3]),
        ("Yes", [1, 2, 3]),
        ("none", []),
        ("1,3", [1, 3]),
        ("2 3", [2, 3]),
        ("", None),
        ("4", None),
        ("0", None),
        ("1-3", None),
        ("maybe", None),
    ],
)
def test_only_a_clear_answer_counts(text, expected):
    assert read_choice(text, 3) == expected
