"""The web API with a scripted model."""

import json
from uuid import uuid4

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select

from backend.api.app import app, the_checkpointer, the_kitchen, the_models
from backend.db.models import ShoppingItem
from backend.mcp_servers.recipes import bowls_for
from data import sample_kitchen
from tests.test_agent import ScriptedModel, model, turn
from tests.test_mcp_servers import TODAY, kitchen_for, recipe_id
from tests.test_safety_flow import say

CHAT = "test-chat-1"


@pytest.fixture
def kitchen(connection):
    return kitchen_for(connection, sample_kitchen.reset(connection, TODAY))


@pytest.fixture
def ids(connection):
    return lambda *slugs: [recipe_id(connection, slug) for slug in slugs]


@pytest.fixture
def client(kitchen):
    saver = InMemorySaver()
    app.dependency_overrides = {
        the_kitchen: lambda: kitchen,
        the_checkpointer: lambda: saver,
        the_models: lambda: (model(), None),
    }
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    yield httpx.AsyncClient(transport=transport, base_url="http://localhost")
    app.dependency_overrides = {}


async def stream(client, *turns, request="Dinner?", fake=None):
    fake = fake or model(*turns)
    app.dependency_overrides[the_models] = lambda: (fake, None)
    response = await client.post("/api/ask", json={"chat": CHAT, "request": request})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    events = []
    for block in response.text.split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line[1:])
        if "event" in fields:
            events.append((fields["event"], json.loads(fields["data"])))
    return events


async def test_the_kitchen_before_anyone_asks(client):
    now = (await client.get("/api/kitchen")).json()
    assert [p["name"] for p in now["people"]] == ["Arjun", "Meera", "Kabir", "Nirmala"]
    assert now["use_soon"][0]["name"] == "Spinach"


async def test_steps_and_checks_stream_before_the_answer(client, ids):
    [poha, thepla] = ids("kanda-poha", "methi-thepla")
    events = await stream(client, turn("expiring_soon"), say(picks=[poha]), say(picks=[thepla]))
    assert [name for name, _ in events] == [
        "step", "found", "checks", "retry", "checks", "answer",
    ]  # fmt: skip
    assert events[1][1]["tool"] == "expiring_soon" and events[1][1]["count"] > 0
    assert events[2][1]["allergens"] is False and events[4][1]["allergens"] is True
    answer = events[-1][1]
    assert "poha" not in json.dumps(events).lower()
    [dish] = answer["dishes"]
    assert dish["facts"]["title"] == "Methi thepla"
    assert dish["bowls"][0]["share_at_home"] == 0
    assert len(answer["proposals"]) == 2


async def test_approve_then_undo(client, connection, kitchen, ids):
    listed = select(ShoppingItem.label).where(ShoppingItem.family_id == kitchen.family_id)
    answer = (await stream(client, say(picks=ids("methi-thepla"))))[-1][1]
    assert connection.scalars(listed).all() == []
    body = {"chat": CHAT, "batch": answer["batch"], "numbers": [2]}
    assert (await client.post("/api/approve", json=body)).json()["saved"]
    assert connection.scalars(listed).all() == ["Ajwain"]
    assert not (await client.post("/api/approve", json=body)).json()["saved"]
    undone = await client.post("/api/undo", json={"batch": answer["batch"]})
    assert undone.json()["lines"] == ["Removed Ajwain from the shopping list"]
    assert connection.scalars(listed).all() == []
    assert (await client.post("/api/undo", json={"batch": answer["batch"]})).status_code == 409


async def test_what_the_chat_remembers_is_shown(client):
    text = "Dinner in 30 minutes under ₹200 without onion, I'm allergic to nuts"
    answer = (await stream(client, say(), request=text))[-1][1]
    assert answer["limits"][:2] == ["30 minutes", "₹200"]
    assert "no onion" in answer["limits"] and any("nut" in x for x in answer["limits"])


async def test_an_error_does_not_leak_details(client):
    class Broken(ScriptedModel):
        def _generate(self, *args, **kwargs):
            raise RuntimeError("key=secret-123")

    events = await stream(client, fake=Broken(messages=iter(()), offered=[], seen=[]))
    assert events[-1][0] == "problem" and "secret" not in str(events)


@pytest.mark.parametrize(("status", "says"), [(429, "limit"), (401, "key"), (500, "again")])
async def test_a_model_error_says_what_to_do(client, status, says):
    class ProviderError(Exception):
        status_code = status

    class Broken(ScriptedModel):
        def _generate(self, *args, **kwargs):
            raise RuntimeError("wrapped") from ProviderError()

    events = await stream(client, fake=Broken(messages=iter(()), offered=[], seen=[]))
    assert says in events[-1][1]["message"]


@pytest.mark.parametrize(
    "body",
    [
        {"chat": CHAT, "request": ""},
        {"chat": CHAT, "request": "a" * 3000},
        {"chat": "../x", "request": "Hi"},
        {"request": "Hi"},
    ],
)
async def test_bad_input_is_refused(client, body):
    assert (await client.post("/api/ask", json=body)).status_code == 422


async def test_a_recipe_is_scaled_to_who_is_eating(client, ids):
    [rajma] = ids("rajma")
    assert (await client.get(f"/api/recipes/{rajma}")).json()["servings"] == 4
    assert (await client.get("/api/recipes/99999999")).status_code == 404


async def test_another_website_cannot_use_the_api(client):
    response = await client.get("/api/kitchen", headers={"host": "evil.example"})
    assert response.status_code == 400
    preflight = await client.options(
        "/api/ask",
        headers={"origin": "https://evil.example", "access-control-request-method": "POST"},
    )
    assert "access-control-allow-origin" not in preflight.headers


async def test_undo_needs_a_real_batch(client):
    assert (await client.post("/api/undo", json={"batch": str(uuid4())})).status_code == 409


def test_bowls_put_what_to_buy_and_use_soon_first(kitchen, ids):
    bowls = bowls_for(kitchen, ids("methi-thepla")[0])
    missing = [b.share_at_home < 1 for b in bowls]
    assert missing == sorted(missing, reverse=True) and missing[0] and not missing[-1]
    methi = next(b for b in bowls if b.key == "methi_leaves")
    assert methi.days_left == 2 and methi.section == "vegetables"
