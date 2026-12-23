"""The Pantry, Shopping, Recipes and Family screens' routes. No model is involved."""

import pytest
from sqlalchemy import insert, select

from backend.db.models import Family, PantryItem, Person, ShoppingItem, WasteLog


async def good(request):
    response = await request
    assert response.status_code == 200, response.text
    return response.json()


async def undo(client, batch):
    return await good(client.post("/api/undo", json={"batch": batch}))


@pytest.fixture
def stranger(connection):
    """An item of another family."""
    family_id = connection.scalar(insert(Family).values(name="Other").returning(Family.id))
    item = {"family_id": family_id, "label": "Rice", "qty": 1, "unit": "g"}
    return {
        "pantry": connection.scalar(
            insert(PantryItem).values(place="room", **item).returning(PantryItem.id)
        ),
        "shopping": connection.scalar(
            insert(ShoppingItem).values(**item).returning(ShoppingItem.id)
        ),
        "person": connection.scalar(
            insert(Person).values(family_id=family_id, name="Zed", diet="any").returning(Person.id)
        ),
    }


async def test_typed_food_is_only_read_until_it_is_added(client):
    before = await good(client.get("/api/pantry"))
    text = "bought 1 kg rice, 2 packets of milk and 200 g dragonstone"
    body = {"text": text, "to": "pantry"}
    rice, milk, unknown = await good(client.post("/api/read-items", json=body))
    assert (rice["qty"], rice["unit"], rice["verified"]) == (1, "kg", True)
    assert rice["expires_on"] and rice["place"] == "room"
    assert milk["qty"] is None and milk["unsure"] and milk["place"] == "fridge"
    assert not unknown["verified"] and unknown["expires_on"] is None
    assert await good(client.get("/api/pantry")) == before

    items = [
        {"name": rice["name"], "qty": 1, "unit": "kg"},
        {"name": "Milk", "qty": 2, "unit": "l"},
    ]
    done = await good(client.post("/api/pantry", json={"items": items}))
    assert len(await good(client.get("/api/pantry"))) == len(before) + 2
    await undo(client, done["batch"])
    assert await good(client.get("/api/pantry")) == before


async def test_one_bad_item_means_nothing_is_added(client):
    before = await good(client.get("/api/pantry"))
    items = [{"name": "Rice", "qty": 1, "unit": "kg"}, {"name": "Milk", "qty": 1, "unit": "bucket"}]
    response = await client.post("/api/pantry", json={"items": items})
    assert response.status_code == 422 and "bucket" in response.json()["detail"]
    assert await good(client.get("/api/pantry")) == before


async def test_used_and_thrown_away(client, connection, kitchen):
    before = await good(client.get("/api/pantry"))
    spinach = before[0]
    path = f"/api/pantry/{spinach['id']}/finish"
    assert (await client.post(path, json={"how": "used", "qty": 9999})).status_code == 422
    await good(client.post(path, json={"how": "used", "qty": 100}))
    wasted = select(WasteLog.qty, WasteLog.estimated_cost).where(
        WasteLog.family_id == kitchen.family_id
    )
    assert connection.execute(wasted).all() == []
    done = await good(client.post(path, json={"how": "wasted"}))
    [(qty, cost)] = connection.execute(wasted).all()
    assert qty == 150 and cost > 0
    assert spinach["id"] not in [i["id"] for i in await good(client.get("/api/pantry"))]
    await undo(client, done["batch"])
    assert connection.execute(wasted).all() == []
    assert (await good(client.get("/api/pantry")))[0]["qty"] == 150


async def test_the_shopping_list_from_adding_to_putting_away(client):
    items = [
        {"name": "Onion", "qty": 1, "unit": "kg"},
        {"name": "Dragonstone", "qty": 1, "unit": "g"},
    ]
    await good(client.post("/api/shopping", json={"items": items}))
    page = await good(client.get("/api/shopping"))
    assert page["weekly_budget"] == 2500
    entries = {e["name"]: e for s in page["list"]["sections"] for e in s["items"]}
    assert entries["Onion"]["estimated_rupees"] and not entries["Dragonstone"]["verified"]
    assert (await client.put("/api/shopping-put-away")).status_code == 409

    onion = f"/api/shopping/{entries['Onion']['id']}"
    for _ in range(2):  # pressing twice is harmless
        await good(client.put(onion, json={"ticked": True}))
    before = len(await good(client.get("/api/pantry")))
    done = await good(client.put("/api/shopping-put-away"))
    left = (await good(client.get("/api/shopping")))["list"]["sections"]
    assert [e["name"] for s in left for e in s["items"]] == ["Dragonstone"]
    assert len(await good(client.get("/api/pantry"))) == before + 1
    await undo(client, done["batch"])
    assert len(await good(client.get("/api/pantry"))) == before

    done = await good(client.delete(onion))
    await undo(client, done["batch"])


async def test_recipes_that_do_not_suit_are_apart_and_say_why(client):
    page = await good(client.get("/api/recipes"))
    assert page["recipes"] and page["not_suitable"]
    assert all(r["suitable"] and r["bowls"] for r in page["recipes"])
    assert all(r["problems"] and not r["suitable"] for r in page["not_suitable"])
    quick = await good(client.get("/api/recipes?max_minutes=20&query=poha"))
    assert "Poha" in [r["title"] for r in quick["not_suitable"]]
    assert (await client.get("/api/recipes?cuisine=Martian")).status_code == 422


async def test_stars_and_missing_food(client, ids):
    [thepla] = ids("methi-thepla")
    await good(client.post(f"/api/recipes/{thepla}/stars", json={"person": "Kabir", "stars": 4}))
    page = await good(client.get(f"/api/recipes/{thepla}"))
    assert {"person": "Kabir", "stars": 4} in page["stars"] and len(page["stars"]) == 4
    done = await good(client.put(f"/api/recipes/{thepla}/missing-to-list"))
    assert done["batch"]
    again = await good(client.put(f"/api/recipes/{thepla}/missing-to-list"))
    assert again["batch"] is None
    assert (await client.put("/api/recipes/99999999/missing-to-list")).status_code == 404


async def test_changing_the_family_changes_what_suits(client):
    page = await good(client.get("/api/family"))
    assert 0 < page["suitable"] < page["recipes"]
    nirmala = next(p for p in page["people"] if p["name"] == "Nirmala")
    path = f"/api/family/people/{nirmala['id']}"
    out = await good(client.put(path, json=nirmala | {"eating_today": False}))
    assert out["suitable"] > page["suitable"]
    strict = nirmala | {"allergies": ["dairy", "gluten"]}
    assert (await good(client.put(path, json=strict)))["suitable"] < page["suitable"]
    assert (await client.put(path, json=nirmala | {"allergies": ["air"]})).status_code == 422
    assert (await client.put(path, json=nirmala | {"name": " arjun "})).status_code == 409


async def test_adding_and_removing_people(client):
    page = await good(client.post("/api/family/people", json={"name": " Tara ", "diet": "vegan"}))
    assert page["people"][-1]["name"] == "Tara"
    for person in page["people"][:-1]:
        await good(client.delete(f"/api/family/people/{person['id']}"))
    last = await client.delete(f"/api/family/people/{page['people'][-1]['id']}")
    assert last.status_code == 409
    assert (await good(client.put("/api/family", json={"weekly_budget": None})))["people"]
    assert (await client.put("/api/family", json={"weekly_budget": -5})).status_code == 422


async def test_another_familys_things_cannot_be_reached(client, stranger):
    tries = [
        client.post(f"/api/pantry/{stranger['pantry']}/finish", json={"how": "used"}),
        client.put(f"/api/shopping/{stranger['shopping']}", json={"ticked": True}),
        client.delete(f"/api/shopping/{stranger['shopping']}"),
        client.put(f"/api/family/people/{stranger['person']}", json={"name": "Z", "diet": "any"}),
        client.delete(f"/api/family/people/{stranger['person']}"),
    ]
    assert [(await t).status_code for t in tries] == [404] * len(tries)


async def test_another_website_cannot_send_a_form(client, ids):
    """A form can only be sent as one of these types, and never with PUT or DELETE."""
    for kind in ("text/plain", "application/x-www-form-urlencoded"):
        response = await client.post(
            "/api/pantry",
            content='{"items":[{"name":"Rice","qty":1,"unit":"kg"}]}',
            headers={"content-type": kind},
        )
        assert response.status_code == 422
