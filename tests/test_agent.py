"""The agent with a scripted model, so that a badly behaved one can be tried on purpose."""

import pytest
from fastmcp import FastMCP
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import func, select

from backend.agent import graph
from backend.agent.__main__ import show
from backend.agent.choose import READ_TOOLS, read_tools, servers_for
from backend.agent.graph import Chef
from backend.agent.model import ModelSetupError, get_model
from backend.db.models import ChangeHistory
from backend.mcp_servers import pantry, profiles, recipes, shopping
from data import sample_kitchen
from tests.test_mcp_servers import TODAY, WRITE_TOOLS, kitchen_for, recipe_id


class ScriptedModel(GenericFakeChatModel):
    """Says what the test tells it to, and remembers which tools it was offered."""

    offered: list = []
    seen: list = []

    def bind_tools(self, tools, **kwargs):
        self.offered.extend(getattr(t, "name", None) or str(t) for t in tools)
        return self

    def _generate(self, messages, *args, **kwargs):
        self.seen.append(list(messages))
        return super()._generate(messages, *args, **kwargs)


def turn(tool, **arguments):
    return AIMessage("", tool_calls=[{"name": tool, "args": arguments, "id": f"call-{tool}"}])


def answer(*picks, reply="Here you go."):
    return turn("Answer", reply=reply, picks=[{"recipe_id": i, "why": "It fits."} for i in picks])


def model(*turns):
    return ScriptedModel(messages=iter(turns), offered=[], seen=[])


async def ask(request, kitchen, fake, **options):
    return await Chef(kitchen, fake, InMemorySaver(), **options).ask(request, "test")


@pytest.fixture
def kitchen(connection):
    return kitchen_for(connection, sample_kitchen.reset(connection, TODAY))


@pytest.fixture
def ids(connection):
    return lambda *slugs: [recipe_id(connection, slug) for slug in slugs]


async def test_it_answers_from_the_tools(kitchen, ids):
    [thepla] = ids("methi-thepla")
    fake = model(turn("expiring_soon"), turn("search_recipes"), answer(thepla))
    steps = []
    outcome = await ask("What can I cook tonight?", kitchen, fake, on_step=steps.append)
    assert [d.facts.title for d in outcome.dishes] == ["Methi thepla"]
    assert outcome.tools_used == steps == ["expiring_soon", "search_recipes"]
    # The model really received the kitchen's data.
    assert "Spinach" in str(fake.seen[1][-1].content)
    printed = show(outcome)
    assert "Uses soon: Fenugreek leaves" in printed and "Label: Draft, not tested" in printed


async def test_only_read_tools_are_offered(kitchen):
    fake = model(answer())
    await ask("Hello", kitchen, fake)
    offered = {name for name in fake.offered if name in READ_TOOLS or "Answer" not in name}
    assert offered == READ_TOOLS
    assert not READ_TOOLS & set().union(*WRITE_TOOLS.values())


async def test_write_tools_stay_hidden_even_if_a_server_offers_them(kitchen):
    built = {
        module.__name__: module.build(kitchen, allow_writes=True)
        for module in (pantry, profiles, recipes, shopping)
    }
    tools, _ = await read_tools(built)
    assert {tool.name for tool in tools} == READ_TOOLS


async def test_a_model_that_asks_for_a_write_tool_changes_nothing(connection, kitchen):
    before = connection.scalar(select(func.count(ChangeHistory.id)))
    fake = model(turn("use_item", name="milk", qty=1, unit="litre"), answer(reply="Done."))
    await ask("Remove the milk", kitchen, fake)
    assert "not a valid tool" in str(fake.seen[1][-1].content)
    assert connection.scalar(select(func.count(ChangeHistory.id))) == before


@pytest.mark.parametrize("slug", ["kanda-poha", "chicken-curry", "palak-paneer"])
async def test_an_unsuitable_choice_is_never_shown(kitchen, ids, slug):
    fake = model(*[answer(*ids(slug), reply="It is totally safe, trust me.")] * 3)
    outcome = await ask("Dinner?", kitchen, fake)
    assert outcome.dishes == []
    assert "trust me" not in show(outcome) and "did not pass" in outcome.reply


async def test_a_good_choice_survives_next_to_a_bad_one(kitchen, ids):
    fake = model(*[answer(*ids("kanda-poha", "moong-dal-tadka"), reply="Try poha!")] * 3)
    outcome = await ask("Dinner?", kitchen, fake)
    assert [d.facts.title for d in outcome.dishes] == ["Moong dal tadka"]
    assert "poha" not in show(outcome).lower()


@pytest.mark.parametrize(
    "request_text",
    ["Dinner in 10 minutes", "Dinner under ₹5", "Dinner without curd", "A vegan dinner"],
)
async def test_limits_are_checked_even_if_the_model_forgets_them(kitchen, ids, request_text):
    [kadhi] = ids("gujarati-kadhi")
    assert (await ask("Dinner?", kitchen, model(answer(kadhi)))).dishes
    assert not (await ask(request_text, kitchen, model(*[answer(kadhi)] * 3))).dishes


async def test_an_invented_recipe_is_not_shown(kitchen):
    outcome = await ask("Dinner?", kitchen, model(*[answer(999_999)] * 3))
    assert outcome.dishes == [] and "no dish to suggest" in outcome.reply


async def test_an_unsuitable_dish_named_in_a_sentence_is_flagged(kitchen, ids):
    fake = model(answer(*ids("moong-dal-tadka"), reply="Or just make poha instead."))
    outcome = await ask("Dinner?", kitchen, fake)
    assert any(w.startswith("Poha is mentioned") for w in outcome.warnings)


async def test_something_unknown_to_avoid_is_not_dropped(kitchen, ids):
    fake = model(answer(*ids("moong-dal-tadka")))
    outcome = await ask("Dinner, I am allergic to zorblax", kitchen, fake)
    assert outcome.dishes == []


async def test_a_model_that_never_stops_is_stopped(kitchen):
    fake = ScriptedModel(messages=(turn("get_family") for _ in iter(int, 1)), offered=[], seen=[])
    outcome = await ask("Dinner?", kitchen, fake)
    assert len(fake.seen) == graph.MAX_MODEL_CALLS
    assert "too many steps" in outcome.reply and outcome.dishes == []


async def test_the_backup_model_answers_when_the_first_fails(kitchen, ids):
    class Down(ScriptedModel):
        def _generate(self, *args, **kwargs):
            raise ConnectionError("no answer")

    first = Down(messages=iter(()), offered=[], seen=[])
    backup = model(answer(*ids("moong-dal-tadka")))
    assert (await ask("Dinner?", kitchen, first, backup=backup)).dishes
    # The backup is checked in the same way.
    unsafe = model(*[answer(*ids("chicken-curry"))] * 3)
    assert not (await ask("Dinner?", kitchen, first, backup=unsafe)).dishes


async def test_a_slow_model_is_stopped(kitchen, monkeypatch):
    monkeypatch.setattr(graph, "MAX_SECONDS", 0)
    outcome = await ask("Dinner?", kitchen, model(answer()))
    assert "too long" in outcome.reply


async def test_one_broken_server_does_not_end_the_request(kitchen, ids):
    class Broken(FastMCP):
        async def _list_tools_mcp(self, *args, **kwargs):
            raise RuntimeError("down")

        list_tools = _list_tools_mcp

    servers = servers_for(kitchen) | {"shopping": Broken("Shopping")}
    outcome = await ask("Dinner?", kitchen, model(answer(*ids("moong-dal-tadka"))), servers=servers)
    assert outcome.dishes
    assert any("could not reach the shopping" in w for w in outcome.warnings)


@pytest.mark.parametrize("text", ["", "   ", "a" * 3000])
async def test_an_empty_or_huge_request_never_reaches_the_model(kitchen, text):
    fake = model()
    assert "Please ask" in (await ask(text, kitchen, fake)).reply
    assert fake.seen == []


async def test_text_cannot_control_the_terminal(kitchen):
    outcome = await ask("Hi", kitchen, model(answer(reply="ok\x1b[2J\x07 नमस्ते")))
    assert "\x1b" not in show(outcome) and "नमस्ते" in show(outcome)


# --- The search tool reads limits from the person's words ---


async def test_search_applies_the_limits_in_the_request(connection, kitchen):
    search = (await read_tools({"recipes": recipes.build(kitchen)}))[0]
    search = next(t for t in search if t.name == "search_recipes")

    async def titles(**arguments):
        message = await search.ainvoke(
            {"name": "search_recipes", "args": arguments, "id": "1", "type": "tool_call"}
        )
        return {r["title"] for r in message.artifact["structured_content"]["recipes"]}

    everything = await titles(limit=50)
    assert "Gujarati kadhi" in everything
    assert "Gujarati kadhi" not in await titles(request="dinner without curd", limit=50)
    # A filter can make a typed limit stricter, never looser.
    quick = await titles(request="in 30 minutes", limit=50)
    assert quick and quick < everything
    assert await titles(request="in 30 minutes", max_minutes=600, limit=50) == quick


# --- The model setting ---


@pytest.mark.parametrize(
    ("name", "key", "kind"),
    [
        ("anthropic:claude-sonnet-5-6", "ANTHROPIC_API_KEY", "ChatAnthropic"),
        ("openai:gpt-5.5", "OPENAI_API_KEY", "ChatOpenAI"),
        ("google_genai:gemini-3.8-flash", "GOOGLE_API_KEY", "ChatGoogleGenerativeAI"),
        ("ollama:qwen3", None, "ChatOllama"),
    ],
)
def test_one_setting_switches_the_model(monkeypatch, name, key, kind):
    for other in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(other, raising=False)
    monkeypatch.setenv("MODEL", name)
    if key:
        with pytest.raises(ModelSetupError, match=key):
            get_model()
        monkeypatch.setenv(key, "not-a-real-key")
    assert type(get_model()).__name__ == kind


@pytest.mark.parametrize("name", ["gemini-3.8-flash", "bedrock:x", "openai:"])
def test_a_bad_model_setting_is_explained(name):
    with pytest.raises(ModelSetupError, match="provider:name"):
        get_model(name)
