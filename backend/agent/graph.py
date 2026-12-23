"""One request from start to finish.

choose -> check -> prepare -> approve -> save
  ^         |
  +---------+  a dish failed: try again with the reason, at most 3 times

The graph pauses at `approve`. Its state is kept by the checkpointer, so the person can answer
later, and the chat remembers what was said.
"""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypedDict
from uuid import UUID, uuid4

from fastmcp import FastMCP
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from backend.agent.changes import Proposal, SaveError, prepare, save
from backend.agent.check import Dish, check_picks, describe_limits, limits_of, named_but_unsuitable
from backend.agent.choose import Answer, Found, run_model, servers_for
from backend.mcp_servers.common import Kitchen
from backend.mcp_servers.recipes import CheckedRecipe

MAX_TRIES = 3
MAX_MODEL_CALLS = 12  # for one request, over all tries
MAX_SECONDS = 120
MAX_REQUEST = 2000
REMEMBERED = 10  # earlier turns that the model sees; limits are read from all of them


class State(TypedDict):
    # Kept for the whole chat.
    turns: list[dict[str, str]]
    # Started afresh for each request. Plain values only, so that any checkpointer can store them.
    request: str
    started: float
    tries: int
    calls: int
    talk: list[Any]
    answer: dict[str, Any] | None
    retry: bool
    late: bool
    reply: str
    dishes: list[dict[str, Any]]
    warnings: list[str]
    proposals: list[dict[str, Any]]
    batch: str
    approved: list[int]
    saved: list[str]
    tools_used: list[str]
    tokens: list[int]
    limits: list[str]


@dataclass
class Outcome:
    reply: str
    dishes: list[Dish] = field(default_factory=list)
    # Written by code, never by the model.
    warnings: list[str] = field(default_factory=list)
    # Waiting for the person. Nothing here has been saved.
    proposals: list[Proposal] = field(default_factory=list)
    batch: str | None = None
    tries: int = 0
    tools_used: list[str] = field(default_factory=list)
    seconds: float = 0
    input_tokens: int = 0
    output_tokens: int = 0
    # What code read from everything said in this chat.
    limits: list[str] = field(default_factory=list)


class Chef:
    """Answers one family. Every chat it opens belongs to that family and no other."""

    def __init__(
        self,
        kitchen: Kitchen,
        model: BaseChatModel | None,  # not needed to approve
        checkpointer: BaseCheckpointSaver,
        *,
        backup: BaseChatModel | None = None,
        servers: dict[str, FastMCP] | None = None,
        on_step: Callable[[str], None] = lambda step: None,
        on_checks: Callable[[dict[str, bool]], None] = lambda checks: None,
        on_found: Callable[[Found], None] = lambda found: None,
    ):
        """`on_step` hears each tool the model uses, and "retry" when a dish fails a check.

        `on_checks` hears the result of each check by name, and `on_found` how
        many things a tool returned. All may be called from any thread.
        """
        self.kitchen = kitchen
        self.model = model
        self.backup = backup
        self.servers = servers
        self.on_step = on_step
        self.on_checks = on_checks
        self.on_found = on_found
        graph = StateGraph(State)
        for node in (self._choose, self._check, self._prepare, self._approve, self._save):
            graph.add_node(node.__name__.strip("_"), node)
        graph.add_edge(START, "choose")
        graph.add_edge("choose", "check")
        graph.add_conditional_edges(
            "check", lambda s: "choose" if s["retry"] else "prepare", ["choose", "prepare"]
        )
        graph.add_conditional_edges(
            "prepare", lambda s: "approve" if s["proposals"] else END, ["approve", END]
        )
        graph.add_edge("approve", "save")
        graph.add_edge("save", END)
        self.graph = graph.compile(checkpointer=checkpointer)

    def _config(self, chat: str) -> dict[str, Any]:
        # The family is part of the key, so a guessed chat name never opens another family's chat.
        return {"configurable": {"thread_id": f"{self.kitchen.family_id}:{chat}"}}

    async def ask(self, request: str, chat: str) -> Outcome:
        """Answer one request. Anything still waiting for approval in this chat is dropped."""
        request = request.strip()
        if not request or len(request) > MAX_REQUEST:
            return Outcome(f"Please ask something, in at most {MAX_REQUEST} characters.")
        config = self._config(chat)
        before = (await self.graph.aget_state(config)).values
        started = time.time()
        state = await self.graph.ainvoke(
            State(
                turns=[*before.get("turns", []), {"request": request, "reply": ""}],
                request=request,
                started=started,
                tries=0,
                calls=0,
                talk=[],
                answer=None,
                retry=False,
                late=False,
                reply="",
                dishes=[],
                warnings=[],
                proposals=[],
                batch=str(uuid4()),
                approved=[],
                saved=[],
                tools_used=[],
                tokens=[0, 0],
                limits=[],
            ),
            config,
        )
        return Outcome(
            reply=state["reply"],
            dishes=[Dish(CheckedRecipe(**d["facts"]), d["why"]) for d in state["dishes"]],
            warnings=state["warnings"],
            proposals=[Proposal(**p) for p in state["proposals"]],
            batch=state["batch"] if state["proposals"] else None,
            tries=state["tries"],
            tools_used=state["tools_used"],
            seconds=time.time() - started,
            input_tokens=state["tokens"][0],
            output_tokens=state["tokens"][1],
            limits=state["limits"],
        )

    async def approve(self, chat: str, batch: str, numbers: list[int]) -> Outcome:
        """Save the approved changes, by number. An empty list saves nothing."""
        config = self._config(chat)
        now = await self.graph.aget_state(config)
        if now.next != ("approve",) or now.values["batch"] != batch:
            return Outcome("There is nothing waiting for your approval. Nothing was saved.")
        unknown = set(numbers) - {p["number"] for p in now.values["proposals"]}
        if unknown:
            return Outcome(f"There is no change number {min(unknown)}. Nothing was saved.")
        state = await self.graph.ainvoke(Command(resume=sorted(set(numbers))), config)
        return Outcome(state["reply"], batch=batch if state["saved"] else None)

    # --- The steps ---

    async def _choose(self, state: State) -> dict[str, Any]:
        limits = await asyncio.to_thread(self._limits, state)
        earlier: list[Any] = []
        for turn in state["turns"][:-1][-REMEMBERED:]:
            earlier += [HumanMessage(turn["request"]), AIMessage(turn["reply"] or "(no answer)")]
        turn = await run_model(
            [*earlier, HumanMessage(state["request"]), *state["talk"]],
            self.model,
            self.servers if self.servers is not None else servers_for(self.kitchen, limits),
            backup=self.backup,
            max_calls=max(MAX_MODEL_CALLS - state["calls"], 1),
            seconds=MAX_SECONDS - (time.time() - state["started"]),
            on_step=self.on_step,
            on_found=self.on_found,
        )
        warnings = [
            f"I could not reach the {' or '.join(turn.down)} data, "
            "so this answer may be incomplete."
        ]
        return {
            "limits": await asyncio.to_thread(describe_limits, limits, self.kitchen),
            "answer": turn.answer.model_dump() if turn.answer else None,
            "late": turn.late,
            "tries": state["tries"] + 1,
            "calls": state["calls"] + sum(isinstance(m, AIMessage) for m in turn.messages),
            "talk": state["talk"] + turn.messages,
            "warnings": warnings if turn.down else [],
            "tools_used": state["tools_used"] + turn.tools_used,
            "tokens": [
                state["tokens"][0] + turn.input_tokens,
                state["tokens"][1] + turn.output_tokens,
            ],
        }

    def _limits(self, state: State):
        return limits_of([turn["request"] for turn in state["turns"]], self.kitchen)

    def _check(self, state: State) -> dict[str, Any]:
        if state["answer"] is None:
            reason = "it took too long" if state["late"] else "it needed too many steps"
            return self._settle(
                state, f"I could not finish this request, because {reason}. Please try again."
            )
        answer = Answer(**state["answer"])
        limits = self._limits(state)
        checked = check_picks(answer, limits, self.kitchen)
        if checked.results:
            self.on_checks(checked.results)
        reasons = list(dict.fromkeys(r for problems in checked.bad.values() for r in problems))

        if limits.unrecognised and checked.bad:
            # No dish can pass, so trying again would not help.
            unknown = ", ".join(limits.unrecognised)
            return self._settle(
                state,
                f"I do not know {unknown}, so I cannot check any dish for it. "
                "Start a new chat and say it another way.",
            )
        if checked.bad and state["tries"] < MAX_TRIES and state["calls"] < MAX_MODEL_CALLS:
            self.on_step("retry")
            failed = "\n".join(f"- recipe {i}: {'; '.join(p[:4])}" for i, p in checked.bad.items())
            return {
                "retry": True,
                "talk": [
                    *state["talk"],
                    HumanMessage(
                        f"The app's checks rejected part of your answer:\n{failed}\n"
                        "Answer again in full. Choose other recipes that search_recipes returned "
                        "as suitable, or none. Do not mention the rejected ones."
                    ),
                ],
            }
        if checked.bad and not checked.good:
            tries = f"{state['tries']} tries" if state["tries"] > 1 else "one try"
            return self._settle(
                state,
                f"I have no dish to suggest. After {tries}, my choice still did not pass the "
                f"checks: {'; '.join(reasons[:4])}.",
            )
        if checked.bad:
            # The reply also talks about the dish that failed, so it cannot be used.
            return self._settle(state, "This is what passed the checks.", checked.good)
        warnings = named_but_unsuitable(answer.reply, checked.good, limits, self.kitchen)
        return self._settle(state, answer.reply, checked.good, warnings)

    def _settle(
        self,
        state: State,
        reply: str,
        dishes: list[Dish] | None = None,
        warnings: list[str] | None = None,
    ) -> dict[str, Any]:
        dishes = dishes or []
        shown = "".join(
            f"\n{n}. {d.facts.title} (recipe {d.facts.id})" for n, d in enumerate(dishes, start=1)
        )
        return {
            "retry": False,
            "reply": reply,
            "dishes": [{"facts": d.facts.model_dump(), "why": d.why} for d in dishes],
            "warnings": state["warnings"] + (warnings or []),
            "turns": [*state["turns"][:-1], {"request": state["request"], "reply": reply + shown}],
            "talk": [],  # no longer needed, and it is large
        }

    async def _prepare(self, state: State) -> dict[str, Any]:
        if state["answer"] is None:
            return {}
        first = state["dishes"][0]["facts"]["id"] if state["dishes"] else None
        proposals, problems = await prepare(Answer(**state["answer"]), first, self.kitchen)
        return {
            "proposals": [p.model_dump() for p in proposals],
            "warnings": state["warnings"] + problems,
        }

    def _approve(self, state: State) -> dict[str, Any]:
        return {"approved": interrupt([p["text"] for p in state["proposals"]])}

    async def _save(self, state: State) -> dict[str, Any]:
        approved = [Proposal(**p) for p in state["proposals"] if p["number"] in state["approved"]]
        reply = "Nothing was saved."
        saved = []
        if approved:
            try:
                await save(approved, UUID(state["batch"]), self.kitchen)
                saved = [p.text for p in approved]
                reply = "Saved. You can undo this."
            except SaveError as problem:
                reply = str(problem)
        last = state["turns"][-1]
        note = f"\n(The person was asked to approve changes. {reply} {'; '.join(saved)})"
        return {
            "reply": reply,
            "saved": saved,
            "turns": [*state["turns"][:-1], last | {"reply": last["reply"] + note}],
        }
